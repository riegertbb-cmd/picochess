# Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
# This file is part of the PicoChess fork riegertbb-cmd/picochess.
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
"""The kings on the board end a game (kingsign.py), and only when somebody means it."""

import asyncio
import random
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import chess
import chess.variant

import kingsign
from boardview.host import BoardHelp
from boardview.texts import RESIGN_CLOCK_TEXTS, TEXTS
from dgt.translate import DgtTranslate
from dgt.util import EBoard, GameResult, Mode, PicoCoach, PlayMode
from kingsign import CENTRE_REST, RESIGN_REST, WRONG_REST, KingSigns, centre_result, squares_of_king
from pgn import ModeInfo
from server import EventHandler

ROOT = Path(__file__).resolve().parent.parent
WHITE, BLACK, DRAW = GameResult.WIN_WHITE, GameResult.WIN_BLACK, GameResult.DRAW


def with_kings(position: chess.BaseBoard, white: str = "", black: str = "") -> chess.BaseBoard:
    """Return the pieces with the kings on other squares; what stood there is put aside."""
    pieces = chess.BaseBoard(position.board_fen())
    for name, colour in ((white, chess.WHITE), (black, chess.BLACK)):
        if name:
            for square in pieces.pieces(chess.KING, colour):
                pieces.remove_piece_at(square)
            pieces.set_piece_at(chess.parse_square(name), chess.Piece(chess.KING, colour))
    return pieces


class Table(unittest.TestCase):
    """A game against the engine, the pieces on the board, and time that passes."""

    def setUp(self):
        ModeInfo.set_game_ending("*")
        self.addCleanup(ModeInfo.set_game_ending, "*")
        self.board = chess.Board()
        for move in "e4 d5 Nf3 Bg4 d4 e5".split():
            self.board.push_san(move)
        self.standing, self.menu, self.online, self.over, self.now = self.board.board_fen(), False, False, False, 100.0
        self.state = SimpleNamespace(
            dgtmenu=SimpleNamespace(
                get_dgt_fen=lambda: self.standing,
                inside_main_menu=lambda: self.menu,
                get_picocoach=lambda: PicoCoach.COACH_OFF,
                get_game_altmove=lambda: False,
            ),
            dgttranslate=DgtTranslate("none", 0, "de", "4"),
            get_fen=lambda: self.board.fen(),
            get_board_fen=lambda: self.board.board_fen(),
            get_move_check_board=lambda: self.board,
            check_game_state=lambda: self.over,
            interaction_mode=Mode.NORMAL,
            play_mode=PlayMode.USER_WHITE,
            variant="chess",
            game=self.board,
            game_started=True,
            game_declared=False,
            flag_startup=False,
            position_checkpoint_restore_pending=False,
            set_position_ack_pending=False,
            set_position_ack_target_fen="",
            coach_triggered=False,
            done_computer_fen=None,
            done_move=chess.Move.null(),
        )
        self.main = SimpleNamespace(
            state=self.state,
            shared={},
            appboard=None,
            board_type=EBoard.DGT,
            dgtboard=SimpleNamespace(connected=True),
            picotutor_mode=lambda: False,
            online_mode=lambda: self.online,
            emulation_mode=lambda: False,
            pgn_mode=lambda: False,
        )
        self.signs = KingSigns(self.main)

    def put(self, pieces: chess.BaseBoard) -> None:
        self.standing = pieces.board_fen()

    def after(self, seconds: float) -> GameResult | None:
        """Let time pass, with a look every quarter of a second; returns the result if there is one."""
        result = None
        for _ in range(round(seconds * 4)):
            self.now += 0.25
            found = self.signs.look(self.now)
            self.assertFalse(found and result, "said twice")
            result = result or found
        return result

    def announce(self, san: str) -> None:
        self.state.done_move = self.board.parse_san(san)
        after = self.board.copy()
        after.push(self.state.done_move)
        self.state.done_computer_fen = after.fen()


class CentreTest(Table):
    def test_the_results(self):
        for white, black, result in (
            ("e4", "d5", WHITE), ("d5", "e4", WHITE), ("d4", "e5", BLACK), ("e5", "d4", BLACK),
            ("d4", "e4", DRAW), ("e5", "d5", DRAW), ("d4", "d5", None), ("e4", "c5", None),
        ):  # fmt: skip
            with self.subTest(white=white, black=black):
                self.assertEqual(result, centre_result(with_kings(self.board, white, black)))
        self.assertIsNone(centre_result(chess.BaseBoard()))
        self.assertIsNone(centre_result(chess.BaseBoard.empty()))

    def test_other_pieces_may_stand_beside(self):
        self.put(with_kings(self.board, "e4", "d5"))
        self.assertIsNone(self.after(CENTRE_REST - 0.25), "the hand may still be on the way")
        self.assertEqual(WHITE, self.after(1))
        self.assertIsNone(self.after(20), "the kings stay there")

    def test_an_announced_move_changes_nothing(self):
        self.announce("dxe5")
        self.put(with_kings(self.board, "d4", "e5"))
        self.assertEqual(BLACK, self.after(2))

    def test_not_while_the_board_is_cleared_or_set_up(self):
        for squares in ("a2 b2 c2", "a7 g8 h1"):
            pieces = with_kings(self.board, "e4", "d5")
            for square in squares.split():
                pieces.remove_piece_at(chess.parse_square(square))
            self.put(pieces)
            self.assertIsNone(self.after(20), squares)

    def test_a_step_that_is_not_allowed_is_no_sign(self):
        self.board.set_fen("8/8/3k4/2p2p2/8/4K3/7P/8 w - - 0 1")
        self.put(with_kings(self.board, "e4"))
        self.assertIsNone(self.after(20))
        self.board.set_fen("8/8/8/2pk1p2/8/4K3/7P/8 w - - 0 1")
        self.put(with_kings(self.board, "e4"))
        self.assertIsNone(self.after(3), "one king stands there anyway")
        self.put(with_kings(self.board, "d4", "e5"))
        self.assertEqual(BLACK, self.after(2), "both were moved")

    def test_no_legal_position_is_a_sign(self):
        chance = random.Random(3)
        for _ in range(60):
            board = chess.Board()
            while not board.is_game_over() and board.ply() < 200:
                board.push(chance.choice(list(board.legal_moves)))
                self.assertIsNone(centre_result(board))

    def test_when_nobody_may_end_the_game_like_this(self):
        def refuse(**changes):
            for name, value in changes.items():
                where = next(place for place in (self, self.state, self.main) if hasattr(place, name))
                before = getattr(where, name)
                setattr(where, name, value)
                self.assertIsNone(self.after(20), name)
                setattr(where, name, before)

        for sign in (with_kings(self.board, "e4", "d5"), with_kings(self.board, "a5")):
            self.put(sign)
            refuse(online=True, menu=True, appboard=object(), board_type=EBoard.NOEBOARD, flag_startup=True)
            refuse(board_type=EBoard.CITRINE, game_declared=True, set_position_ack_pending=True)
            refuse(interaction_mode=Mode.PONDER, position_checkpoint_restore_pending=True, variant="antichess")
            self.main.shared["board_view_rests"] = 1
            self.assertIsNone(self.after(20))
            self.main.shared.clear()
            ModeInfo.set_game_ending("1-0")
            self.assertIsNone(self.after(20))
            ModeInfo.set_game_ending("*")
            for gate in ("trainer_on", "two_players_have_pieces"):  # a lesson, two players at the chess clock
                with patch.object(kingsign, gate, return_value=True):
                    self.assertIsNone(self.after(20), gate)
        self.over = True  # mate, and the kings are put into the centre
        self.put(with_kings(self.board, "e4", "d5"))
        self.assertIsNone(self.after(20))

    def test_kings_that_may_touch(self):
        self.state.variant = "atomic"
        self.put(with_kings(self.board, "e4", "d5"))
        self.assertIsNone(self.after(3))


class OwnKingTest(Table):
    def offer(self) -> str | None:
        offered = self.main.shared.get("resign_offer")
        return offered and offered[0]

    def test_a_square_is_named_and_the_king_resigns_there(self):
        for colour, result in ((PlayMode.USER_WHITE, BLACK), (PlayMode.USER_BLACK, WHITE)):
            self.state.play_mode = colour
            own = "white" if colour == PlayMode.USER_WHITE else "black"
            self.put(with_kings(self.board, **{own: "a5"}))
            self.assertIsNone(self.after(WRONG_REST))
            self.assertIsNone(self.offer())
            self.assertIsNone(self.after(0.5))
            square = self.offer()
            self.assertIsNone(self.board.piece_at(chess.parse_square(square)))
            self.put(with_kings(self.board, **{own: "a4"}))
            self.assertIsNone(self.after(30), "any other square means nothing")
            self.assertEqual(square, self.offer(), "it stays the same")
            pieces = with_kings(self.board, **{own: "a4"})
            pieces.remove_piece_at(chess.A4)
            self.put(pieces)
            self.after(5)
            self.assertEqual(square, self.offer(), "also with the king in the hand")
            self.put(with_kings(self.board, **{own: square}))
            self.assertIsNone(self.after(RESIGN_REST))
            self.assertEqual((square, True), self.main.shared["resign_offer"])
            self.assertEqual(result, self.after(0.5))
            self.assertIsNone(self.offer())
            self.put(self.board)
            self.after(1)

    def test_only_if_the_square_was_named_before(self):
        self.put(with_kings(self.board, "a5"))
        self.after(5)
        square = self.offer()
        self.put(self.board)
        self.after(1)
        self.assertIsNone(self.offer())
        self.put(with_kings(self.board, square))
        self.assertIsNone(self.after(30))
        self.assertNotIn(self.offer(), (None, square))

    def test_taken_away_in_time(self):
        self.put(with_kings(self.board, "a5"))
        self.after(5)
        square = self.offer()
        for _ in range(4):
            self.put(with_kings(self.board, square))
            self.assertIsNone(self.after(2))
            self.put(with_kings(self.board, "a5"))
            self.assertIsNone(self.after(1))

    def test_not_for_the_other_king_or_other_pieces(self):
        self.put(with_kings(self.board, black="a5"))
        self.after(20)
        self.assertIsNone(self.offer())
        pieces = chess.BaseBoard(self.board.board_fen())
        pieces.set_piece_at(chess.H5, pieces.remove_piece_at(chess.F3))
        self.put(pieces)
        self.after(20)
        self.assertIsNone(self.offer())

    def test_not_while_the_board_is_cleared(self):
        pieces = with_kings(self.board, "a5")
        for square in (chess.A2, chess.B2, chess.C2):
            pieces.remove_piece_at(square)
        self.put(pieces)
        self.after(20)
        self.assertIsNone(self.offer())

    def test_not_for_a_move_of_the_king(self):
        for text, fen in (("e2", self.board.fen()), ("g1", "4k3/8/8/8/8/8/8/4K2R w K - 0 1")):
            self.board.set_fen(fen)
            self.put(with_kings(self.board, text))
            self.after(20)
            self.assertIsNone(self.offer(), text)
        self.board.set_fen("4k3/8/8/8/8/8/8/4K2R b K - 0 1")  # too early: the engine thinks
        self.put(with_kings(self.board, "f2"))
        self.after(20)
        self.assertIsNone(self.offer())

    def test_not_only_in_playing_modes(self):
        self.state.interaction_mode = Mode.ANALYSIS
        self.put(with_kings(self.board, "a5"))
        self.after(20)
        self.assertIsNone(self.offer(), "nobody knows which king is the own one")

    def test_no_move_leads_to_the_square(self):
        chance = random.Random(8)
        named = 0
        for number in range(80):
            self.board = chess.Board() if number % 4 else chess.Board.from_chess960_pos(chance.randrange(960))
            self.state.game = self.board
            for _ in range(chance.randrange(4, 90)):
                if self.board.is_game_over():
                    break
                self.board.push(chance.choice(list(self.board.legal_moves)))
            if self.board.is_game_over():
                continue
            if number % 2:
                self.announce(self.board.san(chance.choice(list(self.board.legal_moves))))
            else:
                self.state.done_computer_fen = None
            colour = chance.choice(chess.COLORS)
            self.state.play_mode = PlayMode.USER_WHITE if colour else PlayMode.USER_BLACK
            known = kingsign.known_position(self.state)
            reach = squares_of_king(known, colour)
            wrong = [s for s in chess.SQUARES if not known.goal.piece_at(s) and not known.pieces.piece_at(s) and s not in reach]
            place = chance.choice(wrong)
            self.put(with_kings(known.goal, **{"white" if colour else "black": chess.square_name(place)}))
            self.after(5)
            offer = self.offer()
            self.assertIsNotNone(offer, self.board.fen())
            named += 1
            square = chess.parse_square(offer)
            self.assertNotEqual(place, square)
            self.assertFalse(known.goal.piece_at(square) or known.pieces.piece_at(square))
            # whatever is played next, the king does not get there with its next move, and it was never there
            for board in (known.board, chess.Board(self.state.done_computer_fen) if number % 2 else known.board):
                for turn in chess.COLORS:
                    other = board.copy(stack=False)
                    other.turn = turn
                    other.ep_square = None
                    for move in other.pseudo_legal_moves:
                        after = other.copy()
                        after.push(move)
                        self.assertNotEqual(square, after.king(colour), board.fen())
            earlier = known.board.copy()
            while earlier.move_stack:
                earlier.pop()
                self.assertNotEqual(square, earlier.king(colour))
        self.assertGreater(named, 40)

    def test_the_words(self):
        with patch.object(EventHandler, "write_to_clients"):
            help_ = BoardHelp(self.main)
            self.put(with_kings(self.board, "a5"))
            help_.look()
            self.assertEqual("König (weiß): von a5 nach e1", self.main.shared["board_view"]["say"])
            self.after(5)
            help_.look()
            square = self.offer()
            self.assertEqual(
                f"König (weiß): von a5 nach e1. Zum Aufgeben König auf {square}", self.main.shared["board_view"]["say"]
            )
            self.put(with_kings(self.board, square))
            self.after(1)
            help_.look()
            self.assertTrue(self.main.shared["board_view"]["say"].endswith(TEXTS["de"]["resigning"].format(target=square)))
        for lengths in RESIGN_CLOCK_TEXTS:
            for text, most in zip(lengths[1:], (11, 8, 6)):
                self.assertLessEqual(len(text.format("h5")), most)
                self.assertTrue(text.isascii())


class RunTest(Table):
    def test_the_clock_and_the_event(self):
        async def play():
            with (
                patch.object(kingsign, "LOOK_EVERY", 0),
                patch.object(kingsign.time, "monotonic", self.tick),
                patch.object(kingsign.DispatchDgt, "fire", new=AsyncMock()) as clock,
                patch.object(kingsign.Observable, "fire", new=AsyncMock()) as event,
                patch.object(kingsign.DisplayMsg, "show", new=AsyncMock()) as voice,
            ):
                self.put(with_kings(self.board, "a5"))
                task = asyncio.create_task(self.signs.run())
                await self.until(lambda: clock.await_count == 2)
                self.assertGreaterEqual(self.now, 100 + WRONG_REST + kingsign.SAY_EVERY)
                text = clock.await_args.args[0]
                square = self.main.shared["resign_offer"][0]
                self.assertEqual([square], [call.args[0].square for call in voice.await_args_list], "said once")
                self.put(with_kings(self.board, square))
                await self.until(lambda: event.await_count)
                task.cancel()
                return text, event.await_args.args[0], clock.await_count

        text, event, told = asyncio.run(play())
        self.assertEqual("Aufgeben: König auf " + text.web_text[-2:], text.web_text)
        self.assertTrue(text.wait)
        self.assertEqual((BLACK, 2), (event.result, told))

    def test_an_error_does_not_end_picochess(self):
        async def play():
            with patch.object(kingsign, "LOOK_EVERY", 0), patch.object(self.signs, "look", side_effect=[ValueError, None]):
                task = asyncio.create_task(self.signs.run())
                with self.assertLogs("kingsign", "ERROR"):
                    await asyncio.sleep(0.01)
                self.assertFalse(task.done())
                task.cancel()

        asyncio.run(play())

    def tick(self) -> float:
        self.now += 0.05
        return self.now

    async def until(self, reached) -> None:
        for _ in range(5000):
            if reached():
                return
            await asyncio.sleep(0)
        self.fail("it does not come")


class TwoSignsTest(unittest.IsolatedAsyncioTestCase):
    """The sign of the original and the one of this fork may both come for the same kings."""

    async def test_a_second_sign_while_the_clock_is_stopped_declares_nothing(self):
        import mainloop
        from dgt.api import Event

        loop = object.__new__(mainloop.MainLoop)
        loop.state = SimpleNamespace(position_checkpoint_restore_pending=False, game_declared=False, game_generation=0)
        declared = []

        async def stop():
            await asyncio.sleep(0.01)  # stopping the clock takes most of a second

        async def declare(result, generation):
            loop.state.game_declared = True
            declared.append(result)

        loop.stop_search_and_clock, loop._declare_game_result = stop, declare
        with patch.object(mainloop, "lichess_online", return_value=False):
            await asyncio.gather(
                loop.process_main_events(Event.DRAWRESIGN(result=BLACK)),
                loop.process_main_events(Event.DRAWRESIGN(result=BLACK)),
            )
        self.assertEqual([BLACK], declared)


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge from upstream, put it back."""

    def test_they_are_there(self):
        for name, text in (
            ("picochess.py", "install_king_signs(my_main)"),
            ("dgt/translate.py", "if text_id == RESIGN_TEXT_ID:"),
            ("mainloop.py", "elif self.state.game_declared:  # fork: a second sign of the kings"),
        ):
            self.assertIn(text, (ROOT / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
