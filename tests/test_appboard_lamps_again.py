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

"""Lamps that go out and come back as they were: blinking, or the answer to a piece that was moved meanwhile."""

import unittest
from itertools import product

import chess

from appboard.emulation import Lights
from appboard.moves import Pieces, Reading, lamps_of, placements_during
from tests.appboard_table import ALL_BOARDS, Table, line_of, squares

# Black takes on f2 with check, and White takes the rook with the king.
POSITION = "rnbq1rk1/1p1p2pp/2p1p2n/p3N3/4p3/P1P4P/P2PKPP1/R1BQ1B1R b - - 0 10"


class Steps:
    """A table on which every change has its moment, a tenth of a second apart or more."""

    def __init__(self, corners: bool):
        self.table = Table(POSITION, corners)
        self.said: list[str] = []

    def look_until(self, moment: float) -> None:
        """Let the time go by, twenty looks a second as the app board does."""
        table = self.table
        while table.now < moment - 0.001:
            table.now = round(table.now + 0.05, 2)
            reading = table.reader.look(table.now)
            if reading is not None:
                self.said.append(reading.move.uci() if reading.move else "squares")

    def lamps(self, moment: float, names: str) -> None:
        self.look_until(moment)
        lit = lamps_of(squares(names), self.table.corners)
        self.table.reader.set_lights(Lights(tuple(sorted(lit)), self.table.corners), moment)

    def pieces(self, moment: float, square: str, symbol: str = "") -> Pieces:
        """Lift the piece on this square, or put one there."""
        self.look_until(moment)
        pieces = self.table.reader.pieces.copy()
        pieces.remove_piece_at(chess.parse_square(square))
        if symbol:
            pieces.set_piece_at(chess.parse_square(square), chess.Piece.from_symbol(symbol))
        return self.table.reader.set_pieces(pieces.board_fen(), moment)


class TestLampsThatComeBack(unittest.TestCase):
    """The same lamps again, within the time in which lamps blink."""

    def play(self, corners: bool) -> Steps:
        """The app's rook takes on f2, and a second later the player takes it with the king.

        The lamps said that something is gone from f8 and from f2. That is the rook on f2, or the rook taken there
        after Ke3 and Re2+: the reader had both readings in a game of the test bench, and begins with them here.
        """
        steps = Steps(corners)
        reader = steps.table.reader
        reader.wanted = line_of(reader.board, "f8f2", "f8f2 e2e3 f2e2 e3e2", whole=True)
        steps.lamps(100.4, "f2 f8")
        self.assertIs(steps.pieces(102.7, "f8"), Pieces.NOTHING)  # the hand lifts the rook
        steps.lamps(102.75, "f2")
        self.assertIs(steps.pieces(102.8, "f2"), Pieces.NOTHING)  # and takes the pawn away
        self.assertIs(steps.pieces(103.2, "f2", "r"), Pieces.APP_MOVE)
        steps.lamps(103.5, "")  # the app has seen its move
        self.assertEqual(steps.said, ["f8f2"])
        return steps

    def test_a_lamp_for_a_piece_that_was_lifted_meanwhile_is_no_blinking(self):
        """It was read with the rook still on f2, so that only the long reading was left, and Ke3 was announced."""
        for corners in (True, False):
            with self.subTest(corners=corners):
                steps = self.play(corners)
                self.assertIs(steps.pieces(104.25, "f2"), Pieces.NOTHING)  # the player lifts the rook
                steps.lamps(104.35, "f2")  # the app has seen that: the same lamps as a second ago
                self.assertIs(steps.pieces(104.45, "e2"), Pieces.NOTHING)  # then the king
                steps.look_until(104.9)
                self.assertEqual(steps.said, ["f8f2"])
                self.assertIs(steps.pieces(104.9, "f2", "K"), Pieces.OWN_MOVE)
                self.assert_taken(steps)

    def test_the_lamp_comes_when_the_next_piece_is_in_the_hand_already(self):
        """As it was in the game of the test bench. The lamp can also mean that the app has made Kxf2 itself."""
        for corners in (True, False):
            with self.subTest(corners=corners):
                steps = self.play(corners)
                self.assertIs(steps.pieces(104.25, "f2"), Pieces.NOTHING)
                self.assertIs(steps.pieces(104.45, "e2"), Pieces.NOTHING)
                steps.lamps(104.55, "f2")
                steps.look_until(104.9)
                self.assertEqual(steps.said, ["f8f2"])
                self.assertIn(steps.pieces(104.9, "f2", "K"), (Pieces.OWN_MOVE, Pieces.APP_MOVE))
                self.assert_taken(steps)

    def assert_taken(self, steps: Steps) -> None:
        """The app takes Kxf2 from the board, and nothing more is said."""
        steps.lamps(105.2, "")
        steps.look_until(108.0)
        self.assertEqual(steps.said, ["f8f2"])
        self.assertEqual(steps.table.board.peek().uci(), "e2f2")
        self.assertFalse(steps.table.reader.wanted)
        self.assertFalse(steps.table.reader.missed)

    def test_lamps_that_blink_while_nothing_moves_are_read_once(self):
        """Without a piece that was moved in the dark, the same lamps again are the same statement."""
        steps = self.play(corners=False)
        reader = steps.table.reader
        steps.lamps(104.0, "f2")
        since = reader._sign_since
        steps.lamps(104.5, "")
        steps.lamps(105.0, "f2")
        self.assertEqual(reader._sign_since, since)
        self.assertIs(steps.pieces(105.6, "h3"), Pieces.NOTHING)  # a piece is lifted while they are on, not in the dark
        steps.lamps(105.7, "")
        steps.lamps(106.0, "f2")
        self.assertEqual(reader._sign_since, since)
        self.assertIs(steps.pieces(106.3, "h3", "P"), Pieces.NOTHING)
        steps.lamps(106.4, "")
        self.assertIs(steps.pieces(106.6, "h3"), Pieces.NOTHING)  # and now in the dark
        steps.lamps(106.8, "f2")
        self.assertEqual(reader._sign_since, 106.8)


class TestLampsThatAreClearedFirst(unittest.TestCase):
    """Many programs switch all lamps off just before they light others. That does not mean that they are done."""

    def table_with(self, board: str) -> Table:
        """The app has shown the move of its knight, and nobody has made it yet."""
        table = Table(corners=board == "Millennium", pegasus=board == "Pegasus")
        table.make("e2e4")
        reading = table.light("b8 c6")
        assert reading is not None and reading.move is not None
        self.assertEqual(reading.move.uci(), "b8c6")
        self.assertEqual(table.wait(3), [])
        return table

    def light_again(self, table: Table, meanwhile: str = "", names: str = "b8 c6") -> Reading | None:
        """The app lights the same squares again. Bluetooth needs a moment between the two commands."""
        self.assertIsNone(table.light(""))
        if meanwhile:
            table.put(meanwhile, 0.04)
            self.assertIsNone(table.look())
        table.now += 0.04
        return table.light(names)

    def move_meanwhile(self, table: Table, uci: str, step: int) -> None:
        """Make a move. This step of it falls into the moment in which the lamps are off."""
        for number, placement in enumerate(list(placements_during(table.board, chess.Move.from_uci(uci)))):
            if number == step:
                self.assertIsNone(self.light_again(table, placement))
            else:
                table.put(placement)
        self.assertEqual(table.board.peek().uci(), uci)

    def assert_silent(self, table: Table, seconds: float) -> None:
        """Nothing is said, and nothing is found out about the pieces."""
        self.assertEqual(table.wait(seconds), [])
        self.assertEqual(table.found, [])

    def test_the_player_answers_before_the_app_has_seen_its_own_move(self):
        """It lights that move once more then. The knight could go back, and that was announced."""
        for board, later in product(ALL_BOARDS, (0, 0.5, 1)):  # it gets the reports one by one
            with self.subTest(board=board, later=later):
                table = self.table_with(board)
                self.assertEqual(table.make("b8c6"), [Pieces.APP_MOVE])
                self.assertEqual(table.make("g1f3"), [Pieces.OWN_MOVE])
                self.assert_silent(table, later)
                self.assertIsNone(self.light_again(table))
                self.assert_silent(table, 0.3)
                self.assertIsNone(table.light(""))
                self.assert_silent(table, 3)

    def test_the_answer_is_made_while_they_are_off(self):
        """The app cannot know of a piece as soon as that, so its lamps are no answer to it."""
        for board, step in product(ALL_BOARDS, range(2)):  # the knight is lifted then, or put down
            with self.subTest(board=board, step=step):
                table = self.table_with(board)
                table.make("b8c6")
                self.move_meanwhile(table, "g1f3", step)
                if step:  # otherwise they may stay on for good
                    self.assert_silent(table, 0.3)
                    self.assertIsNone(table.light(""))
                self.assert_silent(table, 4)

    def test_the_move_of_the_app_is_made_while_they_are_off(self):
        """It has not seen that yet when the player has already answered."""
        for board, step in product(ALL_BOARDS, range(2)):
            with self.subTest(board=board, step=step):
                table = self.table_with(board)
                self.move_meanwhile(table, "b8c6", step)
                table.make("g1f3")
                self.assertIsNone(self.light_again(table))
                self.assert_silent(table, 0.3)
                self.assertIsNone(table.light(""))
                self.assert_silent(table, 3)

    def test_the_move_of_the_app_is_taken_back_while_they_are_off(self):
        """The lamps show it, so it has to be made again, and the player soon hears that."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table = self.table_with(board)
                before = table.board.board_fen()
                table.make("b8c6")
                table.lift("c6")
                said = [self.light_again(table, before), *table.wait(1)]
                self.assertEqual([str(reading.move) for reading in said if reading is not None], ["b8c6"])

    def test_squares_are_not_shown_twice(self):
        """Those that are no move stay on, whatever happens to a piece in that moment."""
        table = Table()
        table.light("a1 d4 h8")
        self.assertEqual([reading.squares for reading in table.wait(3)], [tuple(squares("a1 d4 h8"))])
        table.lift("b1")
        self.assertIsNone(self.light_again(table, chess.STARTING_BOARD_FEN, "a1 d4 h8"))
        self.assert_silent(table, 4)

    def test_the_position_before_a_move_is_forgotten(self):
        """The app had switched its lamps off in that position, so both had agreed on it."""
        table = Table()
        table.light("e7 e5")
        table.light("")
        self.assertTrue(table.reader._agreed_on)
        table.lift("e2")
        table.light("e2")
        self.light_again(table, "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR", "e2")
        self.assertEqual(table.board.peek().uci(), "e2e4")
        self.assertEqual(table.reader._agreed_on, ())

    def test_a_pause_says_that_the_move_was_seen(self):
        """The same lamps mean another move then: the knight goes back."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table = self.table_with(board)
                table.make("b8c6")
                table.wait(0.3)
                table.light("")
                table.make("g1f3")
                table.wait(2)
                reading = table.light("b8 c6")
                assert reading is not None and reading.move is not None
                self.assertEqual(reading.move.uci(), "c6b8")


if __name__ == "__main__":
    unittest.main()
