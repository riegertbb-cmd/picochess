# Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
"""Tests of the board view in the game: what counts as wrong, who is asked to move pieces, and what the page gets."""

import asyncio
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chess
from tornado.websocket import WebSocketClosedError

from boardview import host as board_help
from boardview.follow import (
    HAND_WAIT,
    OTHER_MOVE_WAIT,
    Follower,
    Known,
    in_hand,
    is_finished,
    on_the_way,
    what_is_wrong,
    wrong_for_app,
)
from boardview.host import BoardHelp, no_hints, without_hints
from boardview.picture import WAYS, way_of_hints
from boardview.texts import MENU_TEXTS
from dgt.util import EBoard, Mode, PicoCoach
from server import WEB_PIECE_SETS, EventHandler
from tests.appboard_table import ALL_BOARDS, AheadTestCase, Table
from twoplayers.table import Stage

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web" / "picoweb"


def after(moves: str, fen: str = chess.STARTING_FEN) -> chess.Board:
    """Return the position after these moves."""
    board = chess.Board(fen)
    for uci in moves.split():
        board.push_uci(uci)
    return board


def with_changes(board: chess.BaseBoard, **squares: str) -> chess.BaseBoard:
    """Return the pieces with other ones on some squares; an empty text takes a piece away."""
    pieces = chess.BaseBoard(board.board_fen())
    for name, symbol in squares.items():
        pieces.set_piece_at(chess.parse_square(name), chess.Piece.from_symbol(symbol) if symbol else None)
    return pieces


def known(board: chess.Board, announced: str = "", asked: bool = False, other: bool = False) -> Known:
    """Return this position, with the move that the opponent wants to have made."""
    pieces = chess.BaseBoard(board.board_fen())
    if not announced:
        return Known(pieces, board, asked=asked)
    move = chess.Move.from_uci(announced)
    done = board.copy()
    done.push(move)
    return Known(pieces, board, move, chess.BaseBoard(done.board_fen()), asked, other)


class WrongTest(unittest.TestCase):
    """What stands wrong, and what is only on its way."""

    def assert_right(self, pieces: chess.BaseBoard, position: Known) -> None:
        self.assertEqual((None, None), what_is_wrong(pieces, position))

    def assert_wrong(self, pieces: chess.BaseBoard, position: Known, goal: chess.BaseBoard, busy: bool = False) -> None:
        target, wait = what_is_wrong(pieces, position)
        self.assertIsNotNone(target)
        assert target is not None
        self.assertEqual(goal.board_fen(), target.board_fen())
        self.assertEqual(HAND_WAIT if busy else None, wait)

    def test_right_pieces(self):
        board = after("e2e4")
        self.assert_right(board, known(board))
        self.assert_right(board, known(board, "e7e5"))
        self.assert_right(after("e2e4 e7e5"), known(board, "e7e5"))

    def test_every_step_of_every_legal_move_is_on_the_way(self):
        """In whatever order the hand lifts and puts down."""
        for fen in (
            "r3k2r/pPppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3",
        ):
            board = chess.Board(fen)
            before = chess.BaseBoard(board.board_fen())
            for move in board.legal_moves:
                done = board.copy()
                done.push(move)
                changed = [square for square in chess.SQUARES if board.piece_at(square) != done.piece_at(square)]
                for lifted in range(1 << len(changed)):
                    pieces = chess.BaseBoard(fen.split()[0])
                    for number, square in enumerate(changed):
                        if lifted >> number & 1:
                            pieces.remove_piece_at(square)
                    self.assertTrue(on_the_way(pieces, before, done), move)
                    target, busy = what_is_wrong(pieces, known(board))
                    self.assertTrue(target is None or busy, move)

    def test_an_illegal_move_is_wrong_at_once(self):
        board = after("")
        self.assert_wrong(with_changes(board, b1="", b5="N"), known(board), board)

    def test_two_lifted_pieces_may_be_in_the_hands(self):
        board = after("")
        self.assert_wrong(with_changes(board, a1="", h8=""), known(board), board, busy=True)
        self.assert_wrong(with_changes(board, a1="", h8="", a8=""), known(board), board)
        self.assertTrue(in_hand(with_changes(board, a1=""), board))
        self.assertFalse(in_hand(with_changes(board, a1="n"), board))

    def test_a_move_that_is_not_taken_over(self):
        """The game may not follow for a moment, or not at all. It is not made better by a hint at once."""
        self.assert_wrong(after("e2e4"), known(after("")), after(""), busy=True)

    def test_the_last_move_is_taken_back(self):
        """A capture: both pieces are off the board for a moment."""
        board = after("e2e4 d7d5 e4d5")
        pieces = with_changes(board, d5="", e4="P")
        self.assert_wrong(pieces, known(board), board, busy=True)

    def test_two_moves_are_taken_back_in_any_order(self):
        for moves in ("e2e4 e7e5", "e2e4 d7d5 e4d5 d8d5", "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 e1g1 f8c5"):
            board = after(moves)
            earlier = after(" ".join(moves.split()[:-2]))
            changed = [square for square in chess.SQUARES if board.piece_at(square) != earlier.piece_at(square)]
            for back in range(1 << len(changed)):
                pieces = chess.BaseBoard(board.board_fen())
                for number, square in enumerate(changed):
                    if back >> number & 1:
                        pieces.set_piece_at(square, earlier.piece_at(square))
                target, busy = what_is_wrong(pieces, known(board))
                self.assertTrue(target is None or busy == HAND_WAIT, pieces)

    def test_the_own_move_is_taken_back_while_an_answer_is_announced(self):
        board = after("e2e4")
        self.assert_wrong(after(""), known(board, "e7e5"), after("e2e4 e7e5"), busy=True)

    def test_a_move_that_was_made_by_half_is_completed(self):
        """Nobody needs to hear that the king has to go back when only the rook is missing."""
        fen = "r3k2r/ppp1pppp/8/3pP3/8/8/PPP2PPP/R3K2R w KQkq d6 0 9"
        board = chess.Board(fen)
        for move, changes in (
            ("e1g1", {"e1": "", "g1": "K"}),
            ("e1g1", {"e1": "", "g1": "K", "h1": ""}),
            ("e1c1", {"e1": "", "c1": "K"}),
            ("e5d6", {"e5": "", "d6": "P"}),
        ):
            with self.subTest(move=move, changes=changes):
                self.assert_wrong(with_changes(board, **changes), known(board), after(move, fen), busy=True)
        # the same as the answer to a move that was announced
        before = chess.Board("4k2r/pppppppp/8/8/8/8/PPPPPPPP/4K2R b Kk - 0 9")
        pieces = with_changes(after("a7a6", before.fen()), e1="", g1="K")
        self.assert_wrong(pieces, known(before, "a7a6"), after("a7a6 e1g1", before.fen()), busy=True)

    def test_a_king_that_may_only_have_moved_is_not_told_to_castle(self):
        board = chess.Board("4k3/8/8/8/8/8/8/5K1R w H - 0 1", chess960=True)
        self.assertIn(chess.Move.from_uci("f1h1"), board.legal_moves)
        target, _ = what_is_wrong(with_changes(board, f1="", g1="K"), known(board))
        self.assertEqual(board.board_fen(), target.board_fen())

    def test_a_pawn_on_the_last_rank_waits_for_its_queen(self):
        board = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        self.assert_right(with_changes(board, a7="", a8="P"), known(board))

    def test_the_announced_move_goes_to_a_wrong_square(self):
        board = after("e2e4")
        self.assert_wrong(with_changes(board, g8="", h5="n"), known(board, "g8f6"), after("e2e4 g8f6"))

    def test_the_announced_move_is_being_made(self):
        """Castling, the king first, and all the time in the world for the rook."""
        fen = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQ1RK1 b kq - 0 5"
        board = chess.Board(fen)
        pieces = with_changes(board, e8="", g8="k")
        self.assert_wrong(pieces, known(board, "e8g8"), after("e8g8", fen), busy=True)

    def test_the_answer_comes_right_after_the_announced_move(self):
        board = after("e2e4")
        self.assert_wrong(after("e2e4 e7e5 g1f3"), known(board, "e7e5"), after("e2e4 e7e5"), busy=True)

    def test_the_answer_comes_without_the_announced_move(self):
        """Only the forgotten move is asked for; the move of the player stays."""
        board = after("e2e4")
        pieces = after("e2e4 a7a6 g1f3")
        pieces = with_changes(pieces, a7="p", a6="")
        self.assert_wrong(pieces, known(board, "e7e5"), after("e2e4 e7e5 g1f3"))

    def test_another_move_that_may_be_taken_over(self):
        """PicoChess needs up to seven seconds for that. If it does not allow such moves, the announced one was meant."""
        board, other = after("e2e4"), after("e2e4 c7c5")
        goal = after("e2e4 e7e5").board_fen()
        for allowed, expected in ((True, OTHER_MOVE_WAIT), (False, None)):
            position = known(board, "e7e5", other=allowed)
            target, wait = what_is_wrong(other, position)
            self.assertEqual((goal, expected), (target and target.board_fen(), wait))
            self.assertEqual(allowed, is_finished(other, position))
            self.assertIsNone(what_is_wrong(with_changes(board, c7="", c4="p"), position)[1], "no legal move")

    def test_what_the_hand_has_finished(self):
        """Then the game needs a moment to follow, and nothing may ask to undo it."""
        castling = "4k2r/8/8/8/8/8/8/4K2R w K - 0 1"
        board = chess.Board(castling)
        for pieces, position, finished in (
            (after("e2e4"), known(after("")), True),
            (with_changes(after(""), e2=""), known(after("")), False),
            (with_changes(after(""), e2="", e5="P"), known(after("")), False),
            (after("e1g1", castling), known(board), True),
            (with_changes(board, e1="", h1="", g1="K"), known(board), False),
            (after("e2e4"), known(after("e2e4 e7e5")), True),
            (after(""), known(after("e2e4 e7e5")), True),
            (after("e2e4 e7e5"), known(after("e2e4 e7e5 g1f3 b8c6 f1b5")), False),
            (after("e2e4 e7e5 g1f3"), known(after("e2e4"), "e7e5"), True),
            (after(""), known(after("e2e4"), "e7e5"), True),
            (after("e2e4"), Known(chess.BaseBoard()), False),
        ):
            with self.subTest(pieces=pieces.board_fen(), known=position):
                self.assertEqual(finished, is_finished(pieces, position))
                if finished:
                    self.assertEqual(HAND_WAIT, what_is_wrong(pieces, position)[1])

    def test_only_the_pieces_are_known(self):
        board = after("")
        self.assert_wrong(after("e2e4"), Known(chess.BaseBoard()), board)

    def test_never_a_move_that_nobody_made(self):
        """Whatever stands on the board, only positions of the game are asked for."""
        board = after("e2e4 e7e5")
        for square in chess.SQUARES:
            pieces = with_changes(board, **{chess.square_name(square): "" if board.piece_at(square) else "Q"})
            target, _ = what_is_wrong(pieces, known(board))
            self.assertIn(target and target.board_fen(), (None, board.board_fen()))


class FollowerTest(unittest.TestCase):
    """Who has left the position: PicoChess, or the hand."""

    def test_patience_with_a_hand(self):
        board, follower = after(""), Follower()
        self.assertEqual((None, None), follower.look(chess.BaseBoard(), known(board)))
        target, wait = follower.look(with_changes(board, b1=""), known(board))
        self.assertEqual((board.board_fen(), HAND_WAIT), (target and target.board_fen(), wait))
        self.assertIsNone(follower.look(with_changes(board, b1="", b5="N"), known(board))[1])

    def test_no_patience_after_a_takeback_on_the_page(self):
        """The pieces have not moved, but the game has."""
        pieces, follower = after("e2e4 e7e5"), Follower()
        follower.look(pieces, known(pieces))
        target, wait = follower.look(pieces, known(after("e2e4")))
        self.assertEqual((after("e2e4").board_fen(), None), (target and target.board_fen(), wait))

    def test_who_puts_the_pieces_away_is_left_alone(self):
        board, follower = after("e2e4 e7e5 g1f3"), Follower()
        follower.look(board, known(board))
        pieces = chess.BaseBoard(board.board_fen())
        for square in list(pieces.piece_map())[:7]:
            pieces.remove_piece_at(square)
        self.assertEqual((None, None), follower.look(pieces, known(board)))
        self.assertIsNotNone(Follower().look(pieces, known(board, asked=True))[0])

    def test_who_sets_up_a_new_game_is_left_alone(self):
        board, follower = after("e2e4 e7e5 g1f3 b8c6"), Follower()
        follower.look(board, known(board))
        self.assertEqual((None, None), follower.look(after("e2e4"), known(board)))

    def test_a_new_game_on_the_page_needs_no_plan(self):
        """Everybody knows where all the pieces go. If only a few are wrong, they are named."""
        board = after("e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6")
        follower = Follower()
        follower.look(board, known(board))
        self.assertEqual((None, None), follower.look(board, known(chess.Board())))
        self.assertIsNotNone(follower.look(after("e2e4 e7e5"), known(chess.Board()))[0])

    def test_after_the_end_of_the_game(self):
        board = after("f2f3 e7e5 g2g4 d8h4")
        pieces = with_changes(board, e1="")
        self.assertEqual((None, None), Follower().look(pieces, known(board), lambda: True))
        follower = Follower()  # but a position that was loaded has to be set up
        follower.look(after("e2e4"), known(after("e2e4")))
        self.assertIsNotNone(follower.look(after("e2e4"), known(board), lambda: True)[0])


class AppTest(unittest.TestCase):
    """An app says less, so less is said about it."""

    def test_its_move_was_made_wrong(self):
        board = after("e2e4")
        target, wait = wrong_for_app(with_changes(board, e7="", d5="p"), board, chess.Move.from_uci("e7e5"))
        self.assertEqual((after("e2e4 e7e5").board_fen(), None), (target and target.board_fen(), wait))

    def test_nothing_about_lifted_pieces_and_whole_positions(self):
        board = after("e2e4")
        self.assertEqual((None, None), wrong_for_app(with_changes(board, d2=""), board, None))
        self.assertEqual((None, None), wrong_for_app(after("a2a4 a7a5 b2b4 b7b5 c2c4 c7c5 d2d4 d7d5"), board, None))
        self.assertIsNotNone(wrong_for_app(with_changes(board, d2="", d6="P"), board, None)[0])


class KnownGameTest(AheadTestCase):
    """When the position of an app is certain enough to ask somebody to move pieces."""

    def known(self, table: Table) -> str:
        """Return the position that the pieces would have to have, or nothing."""
        game = table.reader.known_game
        if game is None:
            return ""
        board, move = game
        if move is not None:
            board.push(move)
        return board.board_fen()

    def test_the_move_that_was_said(self):
        for name in ALL_BOARDS:
            with self.subTest(board=name):
                table, app = self.table_and_app("e2e4 e7e5", board=name)
                app.play("g1f3")
                self.assertEqual(after("e2e4 e7e5 g1f3").board_fen(), self.known(table))
                app.carry("g1 h3")
                app.wait(1)
                self.assertEqual(after("e2e4 e7e5 g1f3").board_fen(), self.known(table))
                app.carry("h3 f3")
                app.wait(1)
                self.assertEqual("", self.known(table))

    def test_an_illegal_move_that_the_app_lights(self):
        table, app = self.table_and_app("e2e4 e7e5")
        app.carry("g1 g5")
        app.wait(1)
        self.assertEqual(after("e2e4 e7e5").board_fen(), self.known(table))

    def test_nothing_is_certain_with_an_app_that_is_further_ahead(self):
        table, app = self.table_and_app("e2e4 e7e5")
        app.play("g1f3 b8c6")
        self.assertEqual("", self.known(table))

    def test_nor_what_a_pawn_has_become(self):
        table, app = self.table_and_app(fen="7k/P7/8/8/8/8/8/K7 w - - 0 1")
        self.assertEqual(["a7a8q"], app.play("a7a8n"))
        self.assertEqual("", self.known(table))

    def test_nor_after_moves_were_taken_back_in_the_app(self):
        table, app = self.table_and_app("e2e4 e7e5")
        app.play_and_make("g1f3 b8c6")
        app.take_back(2, pause=4)
        self.assertEqual("", self.known(table))

    def test_nor_a_move_that_the_app_has_taken_back_before_a_piece_was_put_wrong(self):
        """The lamps fit the position without that move, and following the hint would lead away from the game."""
        for name in ALL_BOARDS:
            with self.subTest(board=name):
                table, app = self.table_and_app("a2a4 g7g6 h2h4 c7c6", board=name)
                app.play("c2c4")
                app.take_back(1)
                app.carry("b8 g5")
                app.wait(1)
                self.assertIn(self.known(table), ("", app.game.board_fen()))

    def test_a_capture_with_both_pieces_in_the_hands(self):
        """The lamps of the move are on yet, and they are also the squares that differ from the position before it."""
        table, app = self.table_and_app("e2e4 d7d5")
        app.play("e4d5")
        table.put(with_changes(table.board, e4="", d5="").board_fen())
        self.assertEqual(after("e2e4 d7d5 e4d5").board_fen(), self.known(table))

    def test_nor_with_lamps_that_mean_something_else(self):
        table = Table()
        table.light("e2 e4")
        self.assertNotEqual("", self.known(table))
        table.light("a3 c5 h7")
        self.assertEqual("", self.known(table))
        table.wait(4)
        self.assertEqual("", self.known(table))

    def test_nor_without_an_app(self):
        table, app = self.table_and_app("e2e4 e7e5")
        app.play("g1f3")
        table.reader.app_left()
        self.assertEqual("", self.known(table))


class Reader:
    """What the lamps of an app have told."""

    def __init__(self) -> None:
        self.pieces = chess.BaseBoard()
        self.known_game: tuple[chess.Board, chess.Move | None] | None = None


class HostTest(unittest.TestCase):
    """The state of PicoChess, and what the pages hear."""

    def setUp(self):
        self.board, self.standing = after("e2e4 e7e5"), after("e2e4 e7e5").board_fen()
        self.state = SimpleNamespace(
            dgtmenu=SimpleNamespace(get_dgt_fen=lambda: self.standing, get_game_altmove=lambda: self.altmove),
            dgttranslate=SimpleNamespace(language="de"),
            get_fen=lambda: self.board.fen(),
            get_board_fen=lambda: self.board.board_fen(),
            get_move_check_board=lambda: self.board,
            check_game_state=lambda: False,
            interaction_mode=Mode.NORMAL,
            flag_startup=False,
            position_checkpoint_restore_pending=False,
            set_position_ack_pending=False,
            set_position_ack_target_fen="",
            game_declared=False,
            coach_triggered=False,
            done_computer_fen=None,
            done_move=chess.Move.null(),
        )
        self.coach, self.tutor, self.altmove, self.online = PicoCoach.COACH_OFF, True, False, False
        self.state.dgtmenu.get_picocoach = lambda: self.coach
        self.main = SimpleNamespace(
            state=self.state,
            shared={},
            appboard=None,
            board_type=EBoard.DGT,
            dgtboard=SimpleNamespace(connected=True),
            picotutor_mode=lambda: self.tutor,
            online_mode=lambda: self.online,
            emulation_mode=lambda: False,
            pgn_mode=lambda: False,
        )
        self.help = BoardHelp(self.main)
        self.sent = []
        self.write_to_clients = EventHandler.write_to_clients
        listening = patch.object(board_help.EventHandler, "write_to_clients", self.sent.append)
        listening.start()
        self.addCleanup(listening.stop)

    def look(self, standing: chess.BaseBoard | None = None):
        """Look at the board, twice as nothing may change by looking; returns what a page would draw."""
        if standing is not None:
            self.standing = standing.board_fen()
        self.help.look()
        heard = len(self.sent)
        self.help.look()
        self.assertEqual(heard, len(self.sent), "said twice")
        return self.main.shared.get("board_view")

    def wrong(self):
        """Put the king's knight on a square where it cannot go."""
        return with_changes(self.board, g1="", g5="N")

    def test_it_is_told_once_and_taken_back(self):
        self.assertIsNone(self.look())
        nothing = {"event": "BoardView", "msg": None}
        self.assertEqual([nothing], self.sent, "a page may still show what was wrong before a restart")
        shown = self.look(self.wrong())
        self.assertEqual("Springer (weiß): von g5 nach g1", shown["say"])
        self.assertTrue(shown["blink"])
        self.assertEqual([nothing, {"event": "BoardView", "msg": shown}], self.sent)
        json.dumps(self.sent)
        self.assertIsNone(self.look(self.board))
        self.assertEqual(nothing, self.sent[-1])

    def test_the_setting(self):
        self.look(self.wrong())
        for way, blinks in (("steady", False), ("Blink", True)):
            self.main.shared["board-hints"] = way
            self.assertEqual(blinks, self.look()["blink"], way)
        for way in ("off", "Off", " OFF "):
            self.main.shared["board-hints"] = way
            self.assertIsNone(self.look(), way)
        self.main.shared["board-hints"] = "nonsense"
        with self.assertLogs(board_help.logger) as log:
            self.assertTrue(self.look()["blink"])
        self.assertEqual(1, len(log.records), "said once, not at every look")
        self.assertIn("nonsense", log.output[0])

    def test_the_language_follows(self):
        self.state.dgttranslate.language = "fr"
        self.assertIn("g5", self.look(self.wrong())["say"])
        self.assertNotIn("Springer", self.look()["say"])

    def test_the_announced_move(self):
        done = after("e2e4 e7e5 g1f3")
        self.state.done_computer_fen, self.state.done_move = done.board_fen(), chess.Move.from_uci("g1f3")
        self.assertIsNone(self.look())
        self.assertEqual("Springer (weiß): von h3 nach f3", self.look(with_changes(self.board, g1="", h3="N"))["say"])
        self.assertIsNone(self.look(done))
        self.state.done_move = chess.Move.null()  # not to be explained: only the pieces count
        self.assertIsNotNone(self.look(with_changes(self.board, g1="", h3="N")))

    def test_a_finished_move_waits_anew(self):
        """A hint that is on the screen goes away, or it would ask to undo a move that PicoChess is about to take."""
        self.assertFalse(self.look(with_changes(self.board, g1=""))["anew"])
        shown = self.look(after("e2e4 e7e5 g1f3"))
        self.assertEqual((True, HAND_WAIT), (shown["anew"], shown["wait"]))
        self.assertFalse(self.look(self.wrong())["anew"])
        self.assertTrue(self.look(after("e2e4"))["anew"], "taken back")

    def test_what_was_asked_for_stays_on_the_screen(self):
        """Two moves were taken back on the page. The pieces look like a legal move when the first one is back."""
        self.look(self.board)
        self.board = after("")
        self.assertFalse(self.look()["anew"])
        shown = self.look(after("e2e4"))
        self.assertEqual((False, None), (shown["anew"], shown["wait"]))

    def test_another_move_instead_of_the_announced_one(self):
        self.board = after("e2e4")
        done, other = after("e2e4 e7e5"), after("e2e4 c7c5")
        self.state.done_computer_fen, self.state.done_move = done.board_fen(), chess.Move.from_uci("e7e5")
        for mode, setting, online, taken in (
            (Mode.NORMAL, False, False, False),
            (Mode.NORMAL, True, False, True),
            (Mode.BRAIN, True, False, True),
            (Mode.NORMAL, True, True, False),
            (Mode.OBSERVE, True, False, False),
            (Mode.TRAINING, False, False, True),
        ):
            with self.subTest(mode=mode, setting=setting, online=online):
                self.state.interaction_mode, self.altmove, self.online = mode, setting, online
                shown = self.look(other)
                self.assertEqual((taken, OTHER_MOVE_WAIT if taken else None), (shown["anew"], shown["wait"]))

    def test_a_position_that_was_set_up(self):
        target = after("d2d4 d7d5 c2c4 e7e6 b1c3")
        self.state.set_position_ack_pending = True
        self.state.set_position_ack_target_fen = target.board_fen()
        shown = self.look()
        self.assertIsNone(shown["wait"])
        self.assertGreater(shown["count"], 3)
        self.state.set_position_ack_target_fen = ""
        self.assertIsNone(self.look())

    def test_the_way_back_from_temporary_analysis(self):
        self.state.interaction_mode = Mode.PONDER
        self.assertIsNone(self.look(self.wrong()), "there the pieces may stand as they like")
        self.state.position_checkpoint_restore_pending = True
        self.assertIsNotNone(self.look())

    def test_boards_and_times_without_help(self):
        self.look(self.wrong())
        for name, value in (("board_type", EBoard.NOEBOARD), ("board_type", EBoard.CITRINE), ("board_type", EBoard.OSA)):
            with self.subTest(value=value), patch.object(self.main, name, value):
                self.assertIsNone(self.look())
        for name, value in (("flag_startup", True), ("dgtmenu", None), ("game_declared", True)):
            with self.subTest(name=name), patch.object(self.state, name, value):
                self.assertIsNone(self.look())
            self.assertIsNotNone(self.look(), name)
        with patch.object(self.state, "check_game_state", lambda: "mate"):
            self.board = after("e2e4 e7e5 a2a3")
            self.assertIsNone(self.look(self.wrong()))
        self.standing = ""
        self.assertIsNone(self.look())
        self.assertIsNone(self.look(chess.BaseBoard.empty()))

    def test_a_board_that_is_not_connected(self):
        """Nobody knows how its pieces stand, and the hints would lie over those that the player wants to move."""
        self.assertIsNotNone(self.look(self.wrong()))
        self.main.dgtboard.connected = False
        self.assertIsNone(self.look())
        self.main.dgtboard.connected = True
        self.assertIsNotNone(self.look())

    def test_two_players_have_the_board(self):
        table = SimpleNamespace(stage=Stage.OFF)
        with patch("twoplayers.host._host", SimpleNamespace(main=self.main, table=table)):
            self.assertIsNotNone(self.look(self.wrong()))
            for stage in (Stage.PLAYING, Stage.OVER):
                table.stage = stage
                self.assertIsNone(self.look())

    def test_a_lifted_piece_that_asks_the_coach(self):
        self.state.coach_triggered = True
        for coach in (PicoCoach.COACH_LIFT, PicoCoach.COACH_HAND):
            self.coach = coach
            self.assertIsNone(self.look(with_changes(self.board, e1="")))
            self.assertIsNotNone(self.look(self.wrong()))

    def test_a_king_that_nobody_is_asked_about(self):
        """The main loop notes a lifted king also when there is no coach."""
        self.state.coach_triggered = True
        without_king = with_changes(self.board, e1="")
        self.assertEqual("König (weiß): auf e1 stellen", self.look(without_king)["say"])
        self.coach = PicoCoach.COACH_LIFT
        self.assertIsNone(self.look())
        self.tutor = False
        self.assertIsNotNone(self.look())

    def test_a_game_is_being_read(self):
        """Until its moves are there, the game of PicoChess is not the one on the board."""
        self.standing, self.board = after("e2e4 e7e5 g1f3").board_fen(), after("")
        self.assertIsNotNone(self.look())
        with no_hints(self.main), no_hints(self.main):
            self.assertIsNone(self.look())
        self.assertIsNotNone(self.look())
        with self.assertRaises(OSError), no_hints(self.main):
            raise OSError
        self.assertIsNotNone(self.look())

    def test_a_game_that_was_read_has_to_be_set_up(self):
        """PicoChess has left the pieces, so many of them may be named."""
        self.assertIsNone(self.look())
        with no_hints(self.main):
            self.board = after("")
            self.assertIsNone(self.look())
            self.board = after("d2d4 d7d5 c2c4 e7e6 b1c3 g8f6 c1g5 f8e7")
            self.assertIsNone(self.look())
        self.assertGreater(self.look()["count"], 6)

    def test_reading_a_game_is_covered(self):
        async def read(main, name, *, headers):
            self.assertIsNone(self.look())
            return main, name, headers

        self.assertIsNotNone(self.look(self.wrong()))
        done = asyncio.run(without_hints(read)(self.main, "last_game.pgn", headers=True))
        self.assertEqual((self.main, "last_game.pgn", True), done)
        self.assertIsNotNone(self.look())

    def test_a_page_that_goes_does_not_end_the_program(self):
        gone, there = Mock(shared={}), Mock(shared={})
        gone.write_message.side_effect = WebSocketClosedError
        with patch.object(EventHandler, "clients", {gone, there}):
            with patch.object(board_help.EventHandler, "write_to_clients", self.write_to_clients):
                self.look(self.wrong())
        self.assertEqual(1, gone.write_message.call_count)
        self.assertEqual("BoardView", there.write_message.call_args.args[0]["event"])

    def test_nor_does_any_other_error(self):
        async def run():
            self.main.non_main_tasks = set()
            with patch.object(board_help, "LOOK_EVERY", 0.001):
                with patch.object(board_help.EventHandler, "write_to_clients", side_effect=RuntimeError) as send:
                    board_help.install(self.main)
                    (task,) = self.main.non_main_tasks
                    await asyncio.sleep(0.02)
                    self.standing = self.wrong().board_fen()
                    await asyncio.sleep(0.02)
                    self.assertFalse(task.done())
                    self.assertGreater(send.call_count, 1)
                    task.cancel()

        with self.assertLogs(board_help.logger) as log:
            asyncio.run(run())
        self.assertEqual(1, len(log.records))

    def test_an_error_does_not_end_it(self):
        self.look(self.wrong())
        with patch.object(self.state, "get_fen", side_effect=ValueError), self.assertLogs(board_help.logger) as log:
            self.assertIsNone(self.look())
        self.assertEqual(1, len(log.records))
        self.assertIsNotNone(self.look())

    def app(self):
        """A chess app that is connected."""
        self.main.appboard = SimpleNamespace(state="connected", asking=False, lit=(), reader=Reader())
        return self.main.appboard

    def test_the_lamps_of_an_app(self):
        """The board stays on the screen all the time, so that the lamps can blink. The game of PicoChess rests."""
        app = self.app()
        shown = self.look(self.wrong())
        self.assertEqual((True, [], chess.STARTING_BOARD_FEN), (shown["stay"], shown["marks"], shown["board"]))
        app.lit = (chess.E2, chess.E4)
        self.assertEqual(["e2", "e4"], [mark["square"] for mark in self.look()["marks"]])
        app.asking = True  # other pieces are shown to the app
        self.assertIsNone(self.look())
        app.asking, app.state = False, "waiting"
        self.assertIsNone(self.look())

    def test_no_word_about_pieces_unless_the_app_is_understood(self):
        app = self.app()
        app.reader.pieces, app.lit = with_changes(chess.BaseBoard(), e2="", e5="P"), (chess.E2, chess.E4, chess.E5)
        self.assertEqual({"lamp"}, {mark["kind"] for mark in self.look()["marks"]})
        app.reader.known_game = (chess.Board(), chess.Move.from_uci("e2e4"))
        shown = self.look()
        self.assertEqual("Bauer (weiß): von e5 nach e4", shown["say"])
        self.assertEqual({"lamp", "from", "to"}, {mark["kind"] for mark in shown["marks"]})
        self.assertFalse(shown["anew"])
        app.reader.pieces = after("e2e4 e7e5")  # the answer was made at once, and the app needs a moment
        shown = self.look()
        self.assertEqual((True, HAND_WAIT), (shown["anew"], shown["wait"]))

    def test_it_looks_again_and_again(self):
        async def run():
            self.main.non_main_tasks = set()
            with patch.object(board_help, "LOOK_EVERY", 0.001):
                board_help.install(self.main)
                self.standing = self.wrong().board_fen()
                await asyncio.sleep(0.05)
                for task in self.main.non_main_tasks:
                    task.cancel()

        asyncio.run(run())
        self.assertEqual(1, len(self.sent))


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge from
    upstream, put it back; do not change this test."""

    def _has(self, name: str, *texts: str) -> str:
        source = (ROOT / name).read_text(encoding="utf-8")
        for text in texts:
            self.assertIn(text, source, name)
        return source

    def test_the_board_of_the_page_keeps_its_height(self):
        # chessground takes it from #xboardsection; with a position of its own the container would have none
        style = re.sub(r"/\*.*?\*/", "", (ROOT / "web/picoweb/static/css/boardview.css").read_text(encoding="utf-8"), flags=re.S)
        self.assertNotIn(".board-container", style)
        self.assertNotIn("#xboardsection", style)

    def test_the_program(self):
        self._has("picochess.py", "install_board_help(my_main)", 'shared["board-hints"] = args.board_hints')
        self._has(
            "server.py",
            '{"event": "BoardView", "msg": self.shared["board_view"]}',
            'self.shared["board-hints"] = hints_entry["value"]',
            "board_hints=way_of_hints(self.shared or {}),",
        )
        main = self._has("mainloop.py", "                with no_hints(self):", "    @without_hints")
        self.assertLess(main.index("with no_hints(self):"), main.index("Message.RESTORE_GAME()"))
        self._has("configuration.py", '"--board-hints"')

    def test_the_page(self):
        page = self._has(
            "web/picoweb/templates/clock.html", "css/boardview.css?v=", "current: '{{ board_hints }}'", "key:'hints'"
        )
        order = [page.index(name) for name in ("js/ivory.js?v=", "js/boardview.js?v=", "js/board-hints.js?v=", "js/app.js?v=")]
        self.assertEqual(sorted(order), order, "the view is needed before the first message, the look before the view")
        self._has(
            "web/picoweb/static/js/app.js",
            "case 'BoardView':",
            "window.PicoBoardHints.show(data.msg);",
            "window.PicoBoardHints.refresh();",
        )
        self._has("web/picoweb/static/js/ivory.js", "window.PicoBoardHints.words", "'picoboardhints'")

    def test_the_setting_can_be_chosen(self):
        self.assertEqual("blink", way_of_hints({}))
        self.assertEqual("off", way_of_hints({"board-hints": "off"}))
        page = self._has("web/picoweb/templates/clock.html")
        for way in WAYS:
            self.assertIn(f"'{way}']", page)
        self._has("web/picoweb/templates/settings.html", 'return ["blink", "steady", "off"];')
        examples = list(ROOT.glob("picochess.ini.example*"))
        self.assertGreaterEqual(len(examples), 5)
        for example in examples:
            self.assertIn("#board-hints = blink", example.read_text(encoding="utf-8"), example.name)

    def test_the_words_of_the_menu(self):
        page = self._has("web/picoweb/templates/clock.html")
        for words in MENU_TEXTS.values():
            self.assertEqual(set(MENU_TEXTS["en"]), set(words))
        self.assertIn(f"label: '{MENU_TEXTS['en']['display.hints']}'", page)
        for name in ("display.hints_blink", "display.hints_steady"):
            self.assertIn(f"['{MENU_TEXTS['en'][name]}',", page)

    def test_the_script_of_the_page(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        script = WEB / "static" / "js" / "board-hints.js"
        done = subprocess.run(
            [node, str(ROOT / "tests" / "board_hints_test.js"), str(script)], capture_output=True, text=True, timeout=60
        )
        self.assertEqual("ok", done.stdout.strip(), done.stderr)
        for name in WEB_PIECE_SETS:
            self.assertIn(f"'{name}'", script.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
