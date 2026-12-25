# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

import random
import unittest

import chess

from appboard.emulation import Lights
from appboard.millennium import corner_lamps
from appboard.moves import (
    SQUARES_AFTER,
    Pieces,
    Reading,
    lamps_of,
    lit_squares,
    moves_shown,
    placements_during,
    shows_only,
    with_turn,
)
from tests.appboard_table import ALL_BOARDS, Table, after, squares


class TestMovesOfTheApp(unittest.TestCase):
    """The app shows a move, the hand makes it."""

    def test_a_move_is_read_once(self):
        for corners in (False, True):
            with self.subTest(corners=corners):
                table = Table(corners=corners)
                reading = table.light("e2 e4")
                self.assertEqual(reading.move, chess.Move.from_uci("e2e4"))
                self.assertEqual(reading.board.board_fen(), chess.STARTING_BOARD_FEN)
                self.assertEqual(table.wait(5), [])
                self.assertEqual(table.make("e2e4"), [Pieces.APP_MOVE])
                self.assertEqual(table.wait(5), [])  # the app has not switched them off yet
                self.assertIsNone(table.light(""))

    def test_the_order_of_the_lamps_does_not_matter(self):
        self.assertEqual(Table().light("e4 e2").move, chess.Move.from_uci("e2e4"))

    def test_lamps_that_blink(self):
        table = Table()
        readings = []
        for _ in range(8):
            readings.append(table.light("g1 f3"))
            readings += table.wait(0.5)
            readings.append(table.light(""))
            readings += table.wait(0.5)
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["g1f3"])

    def test_lamps_that_take_turns(self):
        table = Table()
        readings = []
        for _ in range(4):
            readings.append(table.light("g1"))
            readings += table.wait(0.5)
            readings.append(table.light("f3"))
            readings += table.wait(0.5)
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["g1f3"])

    def test_one_square_after_the_other(self):
        """The second one is also where the last move has ended, because the app takes back or steps out of check."""
        for fen, own, name in (
            ("4k3/8/8/8/3p4/2N5/1P6/4K3 b - - 0 1", "d4c3", "b2 c3"),
            ("4k3/8/8/8/3p4/2N5/3K4/8 b - - 0 1", "d4c3", "d2 c3"),
        ):
            for order in (name.split(), name.split()[::-1]):
                for board in ALL_BOARDS:
                    with self.subTest(order=order, board=board):
                        table = Table(fen, board == "Millennium", board == "Pegasus")
                        self.assertEqual(table.make(own), [Pieces.OWN_MOVE])
                        table.wait(2)
                        readings = []
                        for square in order * 2 if order[1] == "d2" else order:  # a king may only be marked at first
                            readings += [table.light(square), *table.wait(0.5)]
                        move = name.replace(" ", "")
                        self.assertEqual([reading.move.uci() for reading in readings if reading], [move])
                        self.assertEqual(table.make(move), [Pieces.APP_MOVE])

    def test_lamps_that_take_turns_do_not_answer_the_hand(self):
        """The queen is lifted while only the square of the knight is lit. The app has not moved her there."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table = Table(corners=board == "Millennium", pegasus=board == "Pegasus")
                said = []

                def take_turns(names: str) -> None:
                    for name in names.split():
                        said.append(table.light(name))
                        said.extend(table.wait(0.5))

                take_turns("e2 e4 e2")
                table.lift("e2")
                take_turns("e4 e2 e4")
                self.assertIs(table.put(after("e2e4")), Pieces.APP_MOVE)
                table.light("")
                table.wait(2)
                table.make("e7e5")
                table.wait(2)
                take_turns("g1 f3 g1")
                table.lift("d1")
                take_turns("f3 g1 f3")
                table.put(after("e2e4 e7e5"))
                take_turns("g1 f3 g1 f3")
                self.assertEqual([reading.move.uci() for reading in said if reading], ["e2e4", "g1f3"])
                self.assertEqual(table.make("g1f3"), [Pieces.APP_MOVE])

    def test_an_app_repeats_the_move_that_gives_check(self):
        """One square after the other, and then it marks the king, who could take the rook."""
        table = Table("4k3/8/8/8/8/8/8/3RK3 w - - 0 1")
        self.assertEqual(table.make("d1d8"), [Pieces.OWN_MOVE])
        table.wait(3)
        for names in ("d1", "d8", "e8"):
            self.assertIsNone(table.light(names))
            self.assertEqual(table.wait(0.5), [])
        self.assertEqual(table.wait(5), [])
        self.assertEqual(table.light("e8 d8").move.uci(), "e8d8")

    def test_a_king_steps_out_of_check(self):
        """His lamp alone may be a mark. But when another one takes turns with it he moves."""
        table = Table("4k3/8/8/8/8/8/R7/3K4 w - - 0 1")
        table.make("a2e2")
        readings = []
        for name in ("e8", "e8", "d8"):
            readings += [table.light(name), *table.wait(0.5)]
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["e8d8"])

    def test_a_piece_goes_where_a_king_in_check_has_been(self):
        """That is no mark of his: the app knows that he has gone, it has lit another square since then."""
        for pause in (0, 2):
            with self.subTest(pause=pause):
                table = Table("4k3/8/8/8/8/6q1/8/4K3 w - - 0 1")
                self.assertEqual(table.make("e1f1"), [Pieces.OWN_MOVE])
                table.wait(pause)
                readings = [table.light("g3"), *table.wait(0.5), table.light("e1"), *table.wait(1)]
                self.assertEqual([reading.move.uci() for reading in readings if reading], ["g3e1"])

    def test_the_mark_of_a_king_in_check_does_not_begin_a_move(self):
        """An app that lets it blink lights it once more before it has seen that he has gone."""
        table = Table("4k3/8/8/8/8/6q1/8/4K3 w - - 0 1")
        table.make("e1f1")
        table.light("e1")
        table.wait(1)
        table.light("")
        table.wait(0.5)
        readings = [table.light("g3"), *table.wait(0.5), table.light("d6"), *table.wait(1)]
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["g3d6"])

    def test_the_lamp_of_a_lifted_piece_does_not_begin_a_move(self):
        """The player adjusts a piece while the app is thinking."""
        table = Table("4k1n1/4p3/8/8/8/8/8/4K1R1 b - - 0 1")
        table.make("e7e5")
        pieces = table.reader.pieces.board_fen()
        table.lift("g8")
        table.light("g8")
        table.put(pieces)
        table.light("")
        table.wait(0.2)
        readings = [table.light("g1"), *table.wait(0.5), table.light("g5"), *table.wait(1)]
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["g1g5"])

    def test_a_move_back_and_forth_lights_the_same_squares(self):
        table = Table()
        table.make("g1f3")
        table.light("g8 f6")
        table.wait(2)
        table.make("g8f6")
        table.light("")
        table.make("f3g1")
        self.assertEqual(table.light("f6 g8").move.uci(), "f6g8")

    def test_lamps_that_blink_a_little_too_long(self):
        """The player answers before the app has seen that its move was made."""
        table = Table()
        table.make("g1f3")
        readings = []

        def blink(times: int) -> None:
            for names in ("g8 f6", "") * times:
                readings.append(table.light(names))
                readings.extend(table.wait(0.3))

        blink(4)
        table.make("g8f6")
        table.make("d2d4")
        blink(2)
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["g8f6"])
        blink(3)  # this long means that the app wants to have the knight back
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["g8f6", "f6g8"])

    def test_lamps_that_take_turns_a_little_too_long(self):
        """The first square of a move does not belong to the last one of the move before."""
        table = Table("rnbqkbnr/ppp1pppp/3p4/8/8/7P/PPPPPPP1/RNBQKBNR b KQkq - 0 2")
        readings = []

        def take_turns(*squares_shown: str) -> None:
            for name in squares_shown:
                readings.append(table.light(name))
                readings.extend(table.wait(0.5))

        take_turns("c8", "e6", "c8", "e6")
        table.make("c8e6")
        table.make("g1f3")
        take_turns("c8", "")
        table.wait(0.5)
        take_turns("e6", "h3", "e6", "h3")
        self.assertEqual([reading.move.uci() for reading in readings if reading], ["c8e6", "e6h3"])

    def test_the_lamps_of_the_last_move_are_not_a_move_back(self):
        """An app switches its lamps off a moment after the move was made, or shows the last move for ever."""
        table = Table("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1")
        table.light("e8 d8")
        self.assertEqual(table.make("e8d8"), [Pieces.APP_MOVE])
        self.assertEqual(table.wait(10), [])
        table = Table()
        table.make("e2e4")
        self.assertIsNone(table.light("e2 e4"))  # the app confirms the player's own move
        self.assertEqual(table.wait(5), [])

    def test_an_app_that_never_switches_its_lamps_off(self):
        """The lamps of a move stay on until the next one is shown. Every piece could go back, but does not."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table = Table(corners=corners)
                table.make("e2e4")
                self.assertEqual(table.light("b8 c6").move.uci(), "b8c6")
                table.make("b8c6")
                self.assertEqual(table.wait(5), [])
                table.make("g1f3")
                self.assertEqual(table.wait(10), [])
                self.assertEqual(table.light("g8 f6").move.uci(), "g8f6")
                table.make("g8h6")  # the wrong square ...
                self.assertEqual(table.wait(5), [Reading(squares=lit_squares(table.reader._lights))])
                corrected = table.board.copy()
                corrected.pop()
                corrected.push_uci("g8f6")
                table.lift("h6")
                self.assertIs(table.put(corrected.board_fen()), Pieces.APP_MOVE)  # ... corrected
                table.make("d2d4")
                self.assertEqual(table.wait(10), [])

    def test_the_lamps_of_the_players_own_move_stay_on(self):
        table = Table()
        table.make("g1f3")
        table.light("g1 f3")
        self.assertEqual(table.wait(5), [])
        table.make("g8f6")  # the app has not shown this one
        self.assertEqual(table.wait(10), [])

    def test_the_answer_comes_before_the_lamps_go_off(self):
        table = Table()
        self.assertEqual(table.light("g1 f3").move.uci(), "g1f3")
        after = chess.Board()
        after.push_uci("g1f3")
        after.push_uci("e7e5")
        table.put(after.board_fen())
        self.assertEqual(table.wait(10), [])

    def test_lamps_that_go_off_by_themselves(self):
        """A Pegasus ends a flash alone. The app says the same again when the piece goes back."""
        table = Table()
        table.make("g1f3")
        self.assertEqual(table.light("g8 f6", brief=True).move.uci(), "g8f6")
        table.wait(3)
        self.assertIsNone(table.light("g8 f6", brief=True))  # the app gets impatient
        table.make("g8f6")
        self.assertEqual(table.wait(5), [])
        table.make("f3g1")
        self.assertEqual(table.wait(5), [])
        self.assertEqual(table.light("f6 g8", brief=True).move.uci(), "f6g8")

    def test_lamps_that_the_board_switches_off(self):
        """A Pegasus does so when a piece leaves or reaches a lit square. Some apps light them again."""
        for lit_again in (False, True):
            with self.subTest(lit_again=lit_again):
                table = Table()
                table.make("g1f3")
                self.assertEqual(table.light("g8 f6").move.uci(), "g8f6")
                self.assertEqual(table.wait(3), [])
                table.lift("g8")
                table.light("", brief=True)
                if lit_again:
                    self.assertIsNone(table.light("g8 f6"))
                self.assertEqual(table.wait(3), [])
                table.make("g8f6")
                table.light("", brief=True)
                table.make("f3g1")  # the player answers at once
                if lit_again:
                    self.assertIsNone(table.light("g8 f6"))  # the app has not seen its move yet
                    self.assertEqual(table.wait(0.5), [])
                    table.light("")
                self.assertEqual(table.wait(5), [])
                self.assertEqual(table.light("f6 g8").move.uci(), "f6g8")

    def test_a_move_that_is_taken_back_and_still_wanted(self):
        table = Table()
        table.make("e2e4")
        before = table.board.board_fen()
        table.light("g8 f6")
        table.make("g8f6")
        self.assertEqual(table.wait(3), [])
        self.assertIs(table.put(before), Pieces.TAKEBACK)
        self.assertEqual([reading.move.uci() for reading in table.wait(3)], ["g8f6"])

    def test_the_first_move_is_shown_before_the_pieces_are_set_up(self):
        for king in ("3k4", "4k3"):
            with self.subTest(king=king):
                table = Table(king + "/8/8/8/8/8/4R3/4K3 w - - 0 1")
                reading = table.light("e2 e4")
                if king == "3k4":
                    self.assertEqual(reading.move.uci(), "e2e4")  # a rook, as far as one can tell
                else:
                    self.assertIsNone(reading)  # with the king in check the rook cannot be to move
                self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)
                self.assertEqual([reading.board.piece_type_at(chess.E2) for reading in table.wait(3)], [chess.PAWN])

    def test_black_does_not_begin(self):
        """Lamps of the game before are still on when the pieces are set up for the next one."""
        table = Table("4k1n1/8/8/8/8/8/8/4K3 b - - 0 40")
        table.light("g8 f6")
        table.put(chess.STARTING_BOARD_FEN)
        self.assertEqual([reading.move for reading in table.wait(5)], [None])

    def test_the_lamps_of_the_last_move_may_stay_on_next_to_the_new_ones(self):
        table = Table()
        table.make("e2e4")
        self.assertEqual(table.light("e2 e4 e7 e5").move, chess.Move.from_uci("e7e5"))

    def test_lamps_that_could_mean_two_moves(self):
        """They are shown as squares. Once one of the moves was made, they mean nothing more."""
        table = Table("4k3/8/8/8/8/6r1/8/4K1R1 b - - 0 1")
        table.make("g3g7")
        self.assertIsNone(table.light("g3 g7 g1"))  # the last move next to g1g3, or to g1g7
        self.assertEqual(table.wait(5), [Reading(squares=(chess.G1, chess.G3, chess.G7))])
        table.make("g1g3")
        self.assertEqual(table.wait(5), [])

    def test_lamps_with_two_meanings_say_nothing_about_the_player(self):
        """The app shows its move and the one before. The hand knows better and pushes the bishop over g4."""
        table = Table("k6r/8/8/5Q2/8/7b/8/4K3 b - - 0 1")
        self.assertEqual(table.light("h8 g8").move.uci(), "h8g8")
        table.make("h8g8")
        table.light("")
        table.make("f5e6")
        self.assertIsNone(table.light("h3 f5 e6"))  # Bf5 or Bxe6
        for placement in ("k5r1/8/4Q3/8/6b1/8/8/4K3", "k5r1/8/4Q3/5b2/8/8/8/4K3"):
            table.put(placement)
            self.assertEqual([reading for reading in table.wait(1) if reading.move], [])

    def test_the_piece_is_pushed_over_the_squares_between(self):
        for lamps in (("a1 a4",), ("a1", "a4", "a1")):
            with self.subTest(lamps=lamps):
                table = Table("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
                readings = []
                for names in lamps:
                    readings.append(table.light(names))
                    readings.extend(table.wait(0.5))
                self.assertEqual([reading.move.uci() for reading in readings if reading], ["a1a4"])
                on_the_way = [f"4k3/8/8/8/{rows}/4K3" for rows in ("8/8/R7", "8/R7/8", "R7/8/8")]
                self.assertEqual(
                    [table.put(placement) for placement in on_the_way],
                    [Pieces.OWN_MOVE, Pieces.OWN_MOVE, Pieces.APP_MOVE],
                )
                self.assertEqual(table.board.move_stack, [chess.Move.from_uci("a1a4")])
                table.make("e8e7")
                self.assertEqual(table.wait(5), [])

    def test_the_app_corrects_itself(self):
        for corners in (False, True):  # those of e3 belong to e2 or e4 as well
            for uci in ("d2d4", "e2e3"):
                with self.subTest(corners=corners, move=uci):
                    table = Table(corners=corners)
                    self.assertEqual(table.light("e2 e4").move.uci(), "e2e4")
                    table.wait(1)
                    self.assertEqual(table.light(f"{uci[:2]} {uci[2:]}").move.uci(), uci)
                    self.assertEqual(table.make(uci), [Pieces.APP_MOVE])

    def test_castling_in_all_the_ways_apps_show_it(self):
        fen = "r3k2r/pppqpppp/2npbn2/8/8/2NPBN2/PPPQPPPP/R3K2R {} KQkq - 0 1"
        for turn, uci, ways in (
            ("w", "e1g1", ("e1 g1", "e1 h1", "e1 g1 h1 f1")),
            ("w", "e1c1", ("e1 c1", "e1 a1", "e1 c1 a1 d1")),
            ("b", "e8g8", ("e8 g8", "e8 h8", "e8 g8 h8 f8")),
            ("b", "e8c8", ("e8 c8", "e8 a8", "e8 c8 a8 d8")),
        ):
            for way in ways:
                for corners in (False, True):
                    with self.subTest(way=way, corners=corners):
                        table = Table(fen.format(turn), corners)
                        self.assertEqual(table.light(way).move, chess.Move.from_uci(uci))
                        # the king alone is enough to know the move, the rook follows
                        self.assertEqual(table.make(uci)[0], Pieces.APP_MOVE)
                        self.assertEqual(table.board.board_fen(), table.reader.pieces.board_fen())
                        self.assertFalse(table.reader.in_hand())

    def test_en_passant(self):
        fen = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"
        for way in ("e5 d6", "e5 d6 d5"):
            for corners in (False, True):
                with self.subTest(way=way, corners=corners):
                    table = Table(fen, corners)
                    self.assertEqual(table.light(way).move, chess.Move.from_uci("e5d6"))
                    self.assertIn(Pieces.APP_MOVE, table.make("e5d6"))
                    self.assertEqual(table.board.board_fen(), "4k3/8/3P4/8/8/8/8/4K3")

    def test_a_promotion_is_a_queen_until_another_piece_stands_there(self):
        fen = "7k/P7/8/8/8/8/8/K7 w - - 0 1"
        table = Table(fen)
        self.assertEqual(table.light("a7 a8").move, chess.Move.from_uci("a7a8q"))
        self.assertEqual(table.make("a7a8n"), [Pieces.APP_MOVE])
        self.assertEqual(table.board.peek(), chess.Move.from_uci("a7a8n"))

    def test_the_answer_comes_at_once(self):
        """Both moves stand on the board before it has reported the first of them."""
        table = Table()
        table.light("e2 e4")
        after = chess.Board()
        after.push_uci("e2e4")
        after.push_uci("e7e5")
        self.assertIs(table.put(after.board_fen()), Pieces.OWN_MOVE)
        self.assertEqual([move.uci() for move in table.board.move_stack], ["e2e4", "e7e5"])

    def test_another_move_than_the_one_shown(self):
        table = Table()
        table.light("e2 e4")
        self.assertEqual(table.make("d2d4"), [Pieces.OWN_MOVE])

    def test_another_move_than_the_suggested_one(self):
        """The app shows the player a good move, which is not made, and then its answer to the other one."""
        table = Table()
        self.assertEqual(table.light("e2 e4").move.uci(), "e2e4")
        table.make("d2d4")
        table.light("")
        self.assertEqual(table.light("d7 d5").move.uci(), "d7d5")


class TestLampsThatAreNoMove(unittest.TestCase):
    """What an app lights for other reasons."""

    def test_the_move_of_the_app_is_made_wrongly(self):
        """The queen stops beside the rook that it takes. The lamps now show where it stands and where it belongs."""
        legal, illegal = "4k3/8/8/8/8/8/5q2/K4R2", "4k3/8/8/8/8/8/8/K3qR2"
        for corners in (False, True):
            for placement, what, lamps, shown in (
                (legal, Pieces.OWN_MOVE, "f1 f2", "f1 f2"),
                (legal, Pieces.OWN_MOVE, "f3 f1", "f1 f2" if corners else "f1 f3"),  # the corners are those of f2 too
                (illegal, Pieces.OTHER, "f1 e1", "e1 f1"),
            ):
                with self.subTest(corners=corners, what=what, lamps=lamps):
                    table = Table("4k3/8/8/8/8/5q2/8/K4R2 b - - 0 1", corners)
                    self.assertEqual(table.light("f3 f1").move.uci(), "f3f1")
                    self.assertEqual(table.put(placement), what)
                    table.light("")
                    table.wait(1)
                    self.assertIsNone(table.light(lamps))  # nobody takes anything
                    self.assertEqual(table.wait(5), [Reading(squares=squares(shown))])
                    self.assertEqual(table.put("4k3/8/8/8/8/8/8/K4q2"), Pieces.APP_MOVE)

    def test_lamps_that_stay_on_after_a_wrong_move(self):
        """The app still wants its move. But the queen may only be on its way, so this takes a moment."""
        table = Table("4k3/8/8/8/8/5q2/8/K4R2 b - - 0 1")
        table.light("f3 f1")
        self.assertEqual(table.wait(5), [])
        self.assertEqual(table.put("4k3/8/8/8/8/8/5q2/K4R2"), Pieces.OWN_MOVE)
        self.assertEqual(table.wait(1.5), [])
        self.assertEqual([reading.squares for reading in table.wait(1)], [squares("f1 f3")])

    def test_lamps_that_are_older_than_the_move(self):
        """The app has lit them for a wrong move. They are no answer to the right one."""
        table = Table("7k/8/8/8/Qq6/8/8/7K w - - 0 1", corners=True)
        self.assertEqual(table.put("7k/8/8/8/1qQ5/8/8/7K"), Pieces.OTHER)
        self.assertIsNone(table.light("a4 c4"))  # and with them all corners of b4
        table.wait(1)
        self.assertEqual(table.put("7k/8/8/1Q6/1q6/8/8/7K"), Pieces.OWN_MOVE)
        self.assertEqual(table.wait(1), [])
        table.light("")
        self.assertEqual(table.light("b4 c4").move.uci(), "b4c4")

    def test_an_answer_to_a_wrong_move(self):
        """The app does not insist on its move. The lamps on the corners of b3 belong to a3 or c3 as well."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table = Table("7k/8/8/8/8/1r6/8/1N5K w - - 0 1", corners)
                self.assertEqual(table.light("b1 c3").move.uci(), "b1c3")
                self.assertEqual(table.make("b1a3"), [Pieces.OWN_MOVE])
                self.assertEqual(table.light("b3 a3").move.uci(), "b3a3")

    def test_wrong_squares_one_after_the_other(self):
        """The queen could go from the first one to the second, but that is no move. The app still waits for its own."""
        table = Table("r3k3/1Q6/8/8/8/8/8/4K3 w - - 0 1")
        self.assertEqual(table.light("b7 a8").move.uci(), "b7a8")
        in_hand = "4k3/8/8/8/8/8/8/4K3"
        for placement, what in (
            (in_hand, Pieces.NOTHING),
            ("4k3/Q7/8/8/8/8/8/4K3", Pieces.OTHER),
            (in_hand, Pieces.NOTHING),
            ("4k3/8/1Q6/8/8/8/8/4K3", Pieces.OTHER),
            (in_hand, Pieces.NOTHING),
            ("Q3k3/8/8/8/8/8/8/4K3", Pieces.APP_MOVE),
        ):
            self.assertEqual(table.put(placement), what, placement)

    def test_a_wrong_move_that_goes_on(self):
        """The knight could have gone to the first square, but not to the second. It is not White that moves it on."""
        table = Table("1n2k3/8/2R5/8/8/8/8/4K3 b - - 0 1")
        self.assertEqual(table.light("b8 c6").move.uci(), "b8c6")
        self.assertEqual(table.put("4k3/8/n1R5/8/8/8/8/4K3"), Pieces.OWN_MOVE)
        table.wait(1)
        self.assertIsNone(table.light("a6 c6"))
        self.assertEqual(table.put("4k3/8/2R5/8/1n6/8/8/4K3"), Pieces.OTHER)
        self.assertEqual(table.wait(1), [])  # not the rook to a6
        self.assertEqual(table.put("4k3/8/2n5/8/8/8/8/4K3"), Pieces.APP_MOVE)

    def test_another_piece_after_a_wrong_move(self):
        """Black moves twice, neither time what the app has shown."""
        table = Table("1n2k3/8/8/8/8/8/8/4K3 b - - 0 1")
        self.assertEqual(table.light("b8 c6").move.uci(), "b8c6")
        self.assertEqual(table.put("4k3/8/n7/8/8/8/8/4K3"), Pieces.OWN_MOVE)
        self.assertEqual(table.put("8/4k3/n7/8/8/8/8/4K3"), Pieces.OWN_MOVE)

    def test_the_king_castles_wrongly(self):
        """The rook that still has to move belongs to what the app corrects."""
        for placement, what in (
            ("4k3/8/8/8/8/8/8/5K1R", Pieces.OWN_MOVE),
            ("4k3/8/8/8/8/6K1/8/7R", Pieces.OTHER),
        ):
            with self.subTest(what=what):
                table = Table("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
                self.assertEqual(table.light("e1 f1 g1 h1").move.uci(), "e1g1")
                self.assertEqual(table.put(placement), what)
                self.assertIsNone(table.light("f1 g1 h1"))
                self.assertIsNone(table.light("g1 h1"))  # not the rook to g1
                self.assertEqual(table.put("4k3/8/8/8/8/8/8/6KR"), Pieces.APP_MOVE)
                self.assertEqual(table.put("4k3/8/8/8/8/8/8/5RK1"), Pieces.NOTHING)

    def test_a_wrong_move_that_is_taken_back(self):
        """The lamps have asked for that. With the king back at home they would show the castling."""
        table = Table("4k3/8/8/8/8/8/8/4K2R w K - 0 1", corners=True)
        self.assertEqual(table.light("h1 f1").move.uci(), "h1f1")
        self.assertEqual(table.put("4k3/8/8/8/8/8/3K4/7R"), Pieces.OWN_MOVE)
        self.assertIsNone(table.light("d2 e1 f1 h1"))
        table.lift("d2")
        self.assertIsNone(table.light("e1 f1 h1"))
        self.assertEqual(table.put("4k3/8/8/8/8/8/8/4K2R"), Pieces.TAKEBACK)
        self.assertEqual([reading.move.uci() for reading in table.wait(1)], ["h1f1"])  # still wanted, so it is said again
        self.assertIsNone(table.light("h1 f1"))
        self.assertEqual(table.make("h1f1"), [Pieces.APP_MOVE])

    def test_a_move_made_too_early_is_taken_back(self):
        """White moves twice. The app shows its answer to the first move, and it still does afterwards."""
        table = Table()
        table.make("e2e4")
        before = table.board.board_fen()
        self.assertEqual(table.put("rnbqkbnr/pppppppp/8/8/3PP3/8/PPP2PPP/RNBQKBNR"), Pieces.OWN_MOVE)
        table.wait(1)
        self.assertEqual(table.light("e7 e5").move.uci(), "e7e5")
        self.assertEqual(table.put(before), Pieces.TAKEBACK)
        self.assertEqual([reading.move.uci() for reading in table.wait(1)], ["e7e5"])

    def test_an_illegal_move(self):
        """The knight is pinned. Back to c3 it would be a legal move, but the app only shows what is wrong."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table = Table("4k3/8/8/8/1b6/2N5/8/4K3 w - - 0 1", corners)
                self.assertEqual(table.put("4k3/8/8/3N4/1b6/8/8/4K3"), Pieces.OTHER)
                self.assertIsNone(table.light("c3 d5"))
                self.assertEqual([reading.move for reading in table.wait(5)], [None])
                self.assertEqual(table.put("4k3/8/8/8/1b6/2N5/8/4K3"), Pieces.NOTHING)
                table.light("")
                self.assertEqual(table.make("e1e2"), [Pieces.OWN_MOVE])

    def test_hints_for_a_lifted_piece(self):
        table = Table()
        table.make("e2e4")
        table.light("e7 e5")
        table.make("e7e5")
        table.light("")
        table.lift("g1")
        self.assertIsNone(table.light("g1"))  # an echo
        self.assertIsNone(table.light("g1 f3 h3 e2"))  # where it may go
        self.assertIsNone(table.light("g1 f3"))  # only one square left: still no move of the app
        self.assertEqual(table.wait(5), [])
        self.assertEqual(table.make("g1f3"), [Pieces.OWN_MOVE])

    def test_a_hint_for_a_piece_that_is_put_back(self):
        """The king has only one square to go to. That is no move of the app, which plays Black."""
        table = Table()
        table.make("e2e4")
        table.light("e7 e5")
        table.make("e7e5")
        table.light("")
        table.lift("e1")
        self.assertIsNone(table.light("e1 e2"))
        self.assertEqual(table.put(table.board.board_fen()), Pieces.NOTHING)
        self.assertEqual(table.wait(1), [])

    def test_the_app_shows_its_move_while_the_player_still_holds_a_piece(self):
        table = Table()
        table.light("e2 e4")
        table.make("e2e4")
        table.light("")
        table.make("e7e5")
        table.lift("d7")
        self.assertEqual(table.light("g1 f3").move, chess.Move.from_uci("g1f3"))

    def test_nobody_takes_a_king(self):
        """An app may mark the piece that gives check as well. The other side could go from there to the king."""
        table = Table("rnbqkbnr/pppp2pp/8/4pp2/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3")
        table.make("d1h5")
        table.light("h5 e8")
        self.assertEqual([reading.move for reading in table.wait(5)], [None])

    def test_a_king_in_check(self):
        """Some apps mark it until the next move. The clock keeps the move that gives check."""
        for corners in (False, True):
            for answer in ("g7g6", "e8d8"):
                with self.subTest(corners=corners, answer=answer):
                    table = Table("rnbqkbnr/pppp2pp/8/4pp2/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3", corners)
                    table.make("d1h5")
                    self.assertIsNone(table.light("e8"))
                    self.assertEqual(table.wait(5), [])
                    table.make(answer)
                    self.assertEqual(table.wait(1), [])  # the app has not seen the answer yet
        table = Table()
        table.light("e8")  # without a check it is a hint like any other
        self.assertEqual([reading.squares for reading in table.wait(5)], [squares("e8")])

    def test_a_lamp_that_points_at_a_square(self):
        table = Table()
        self.assertIsNone(table.light("a1"))
        self.assertEqual(table.wait(SQUARES_AFTER - 0.3), [])
        self.assertEqual(table.wait(1), [Reading(squares=squares("a1"))])
        self.assertEqual(table.wait(5), [])  # said once

    def test_short_flashes_are_not_worth_a_word(self):
        table = Table()
        for _ in range(5):
            table.light("a1 h8")
            self.assertEqual(table.wait(0.5), [])
            table.light("")
            self.assertEqual(table.wait(2), [])

    def test_squares_between_two_corner_lamps(self):
        for names in ("e2 e4", "a1 h8", "g8 f6", "d1 d2", "a1 b1", "e1 g1"):
            with self.subTest(squares=names):
                lights = Lights(tuple(lamps_of(squares(names), True)), corners=True)
                self.assertEqual(set(lit_squares(lights)), set(squares(names)))

    def test_a_square_between_two_others(self):
        """All lamps on its corners belong to them as well, but they do not show the two."""

        def lamps(names: str) -> Lights:
            return Lights(tuple(lamps_of(squares(names), True)), corners=True)

        for shown, others, only in (
            ("f6", "f5 f7", False),
            ("f5 f6", "f5 f7", False),
            ("f5", "f5 f7", True),
            ("f5 f7", "f5 f7", True),
            ("f5 f7", "f5 f7 g1", True),
            ("f5 g1", "f5 f7", False),
        ):
            with self.subTest(shown=shown, others=others):
                self.assertEqual(shows_only(lamps(shown), squares(others)), only)
        board = chess.Board()
        board.push_uci("e2e4")
        board.push_uci("f7f5")
        last_move = frozenset(squares("f7 f5"))
        shown = moves_shown(board, lamps("f7 f5 b1 c3"), last_move)
        self.assertEqual(shown, [chess.Move.from_uci("b1c3")])  # the lamps of the last move are on as well
        self.assertEqual(moves_shown(board, lamps("f6 f5 b1 c3"), last_move), [])  # that is not the last move

    def test_the_corners_of_all_squares_differ(self):
        self.assertEqual(len({corner_lamps(square) for square in chess.SQUARES}), 64)
        self.assertEqual(corner_lamps(chess.H1), {0, 1, 9, 10})
        self.assertEqual(corner_lamps(chess.A8), {70, 71, 79, 80})


class TestPieces(unittest.TestCase):
    """What the hands do."""

    def test_a_piece_that_is_lifted_and_put_back(self):
        table = Table()
        self.assertIs(table.lift("e2"), Pieces.NOTHING)
        self.assertEqual(table.reader.in_hand(), {chess.E2})
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NOTHING)
        self.assertFalse(table.reader.in_hand())

    def test_a_new_game(self):
        table = Table()
        table.make("e2e4")
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)
        self.assertEqual(table.board, chess.Board())

    def test_the_first_move_goes_wrong(self):
        """An app that leaves it to a Pegasus to switch the lamps off does not light them again."""
        table = Table(pegasus=True)
        self.assertEqual(table.light("e2 e4").move.uci(), "e2e4")
        self.assertIs(table.put("rnbqkbnr/pppppppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR"), Pieces.OTHER)
        table.wait(3)
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NOTHING)
        self.assertEqual(table.make("e2e4"), [Pieces.APP_MOVE])

    def test_the_first_move_is_not_wanted_any_more(self):
        """The app has switched its lamps off, so the pieces are set up for another game."""
        table = Table()
        table.light("e2 e4")
        table.light("")
        self.assertIs(table.put("rnbqkbnr/pppppppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR"), Pieces.OTHER)
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)

    def test_a_new_game_after_a_position_that_led_nowhere(self):
        """The pieces are set up one by one, from a position nobody knows."""
        table = Table()
        self.assertIs(table.put("8/8/4k3/8/8/4K3/8/7R"), Pieces.OTHER)
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NOTHING)

    def test_a_takeback(self):
        table = Table()
        for uci in ("e2e4", "e7e5", "g1f3"):
            table.make(uci)
        board = table.board.copy()
        board.pop()
        self.assertIs(table.put(board.board_fen()), Pieces.TAKEBACK)
        self.assertEqual(len(table.board.move_stack), 2)
        table.make("f1c4")
        board = chess.Board()
        board.push_uci("e2e4")
        self.assertIs(table.put(board.board_fen()), Pieces.TAKEBACK)  # two half-moves at once
        self.assertEqual(table.board.turn, chess.BLACK)

    def test_the_last_piece_is_moved_on(self):
        table = Table()
        table.make("e2e3")
        after = chess.Board()
        after.push_uci("e2e4")
        self.assertIs(table.put(after.board_fen()), Pieces.OWN_MOVE)
        self.assertEqual([move.uci() for move in table.board.move_stack], ["e2e4"])

    def test_castling_with_the_rook_first(self):
        table = Table("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        self.assertEqual(table.make("h1f1"), [Pieces.OWN_MOVE])
        after = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        after.push_uci("e1g1")
        self.assertIs(table.put(after.board_fen()), Pieces.OWN_MOVE)
        self.assertEqual(table.board.peek(), chess.Move.from_uci("e1g1"))

    def test_a_position_that_is_set_up_and_played_on(self):
        for turn in ("w", "b"):
            with self.subTest(turn=turn):
                board = chess.Board(f"r3k2r/ppp2ppp/8/8/8/8/PPP2PPP/R3K2R {turn} KQkq - 0 1")
                table = Table()
                self.assertIs(table.put(board.board_fen()), Pieces.OTHER)
                move = chess.Move.from_uci("e1g1" if board.turn else "e8c8")
                board.push(move)
                self.assertIs(table.put(board.board_fen()), Pieces.OWN_MOVE)
                self.assertEqual(table.board.turn, board.turn)
                self.assertEqual(table.board.peek(), move)

    def test_the_app_moves_first_in_a_position_that_was_set_up(self):
        table = Table()
        table.put("6k1/5ppp/8/8/8/8/5PPP/3R2K1")
        self.assertEqual(table.light("d1 d8").move, chess.Move.from_uci("d1d8"))
        self.assertEqual(table.make("d1d8"), [Pieces.APP_MOVE])

    def test_the_other_side_moves(self):
        """A position was set up and the reader has guessed the wrong side."""
        table = Table()
        table.put("6k1/5ppp/8/8/8/8/5PPP/3R2K1")
        table.light("d1 d8")
        table.light("")
        self.assertIs(table.put("8/5ppp/5k2/8/8/8/5PPP/3R2K1"), Pieces.OTHER)  # that is no move at all
        table.put("6k1/5ppp/8/8/8/8/5PPP/3R2K1")
        self.assertIs(table.put("7k/5ppp/8/8/8/8/5PPP/3R2K1"), Pieces.OWN_MOVE)
        self.assertEqual(table.board.turn, chess.WHITE)

    def test_a_whole_game_is_followed_lift_by_lift(self):
        for seed in range(6):
            with self.subTest(seed=seed):
                moves = random.Random(seed)
                table, board = Table(), chess.Board()
                while not board.is_game_over() and len(board.move_stack) < 120:
                    move = moves.choice(list(board.legal_moves))
                    *_, last = [table.put(placement) for placement in placements_during(board, move)]
                    board.push(move)
                    self.assertEqual(table.board.board_fen(), board.board_fen())
                    self.assertEqual(table.board.turn, board.turn)

    def test_a_guessed_position_keeps_the_castling_it_can_still_have(self):
        self.assertEqual(with_turn(chess.BaseBoard("r3k2r/8/8/8/8/8/8/4K2R"), chess.WHITE).castling_xfen(), "Kkq")


if __name__ == "__main__":
    unittest.main()
