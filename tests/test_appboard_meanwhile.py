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

"""Moves are taken back in the app while the board is behind, or while a hand is at work."""

import itertools
import unittest

import chess

from appboard.moves import SQUARES_AFTER, Pieces
from tests.appboard_table import ALL_BOARDS, AheadTestCase, after


def uci(moves: list[chess.Move]) -> str:
    """Return these moves as text."""
    return " ".join(move.uci() for move in moves)


class TestTheHandIsAtWork(AheadTestCase):
    """The hand makes the move that was said, and the app takes it back meanwhile."""

    def test_the_own_move_is_taken_back_as_well(self):
        """The bishop of the app is in the air then, or it is about to be. No moves are said that lead backwards."""
        for board in ALL_BOARDS:
            for in_the_air, seen, pause in itertools.product((True, False), (0.1, 1), (0, 0.3, 1)):
                with self.subTest(board=board, in_the_air=in_the_air, seen=seen, pause=pause):
                    table, app = self.table_and_app("e2e4 e7e5", board=board)
                    app.play_and_make("g1f3 b8c6")
                    app.make_own("f1c4")
                    self.assertEqual(app.play("f8c5", seen), ["f8c5"])
                    if in_the_air:
                        bishop = app.lift("f8")
                        app.take_back(2, pause=pause)
                    else:
                        app.take_back(2, pause=pause)
                        bishop = app.lift("f8")
                    app.set_down(bishop, "c5")
                    app.wait(3)
                    self.assertEqual(app.new_words(), ["c4 f1 c5 f8"])
                    self.assertEqual(uci(table.reader.undone), "f1c4 f8c5")
                    self.assertIs(app.carry("c4 f1"), Pieces.NOTHING)
                    self.assertIs(app.carry("c5 f8"), Pieces.TAKEBACK)
                    self.assert_caught_up(table, app)

    def test_another_piece_was_in_the_hand_when_the_answer_came(self):
        """Its square was lit as well then."""
        for board in ALL_BOARDS:
            for pause in (0, 0.3, 1):
                with self.subTest(board=board, pause=pause):
                    table, app = self.table_and_app("e2e4 e7e5", board=board)
                    app.play_and_make("g1f3 b8c6")
                    app.make_own("f1c4")
                    knight = app.lift("f3")
                    self.assertEqual(app.play("f8c5", 0.1), ["f8c5"])
                    app.set_down(knight, "f3")
                    app.take_back(2, pause=pause)
                    app.carry("f8 c5")
                    app.wait(3)
                    self.assertEqual(app.new_words(), ["c4 f1 c5 f8"])
                    self.assertEqual(uci(table.reader.undone), "f1c4 f8c5")

    def test_a_capture_is_finished(self):
        """The last piece leaves the lamps as they were. Another move that the app has made at once comes later."""
        for board in ALL_BOARDS:
            for then, pause in (("", 0), ("", 1), ("h7h5", 0), ("h7h5", 1)):
                with self.subTest(board=board, then=then, pause=pause):
                    table, app = self.table_and_app("e2e4 d7d5", board=board)
                    app.play_and_make("b1c3")
                    app.make_own("a7a6")
                    self.assertEqual(app.play("e4d5"), ["e4d5"])
                    app.lift("d5")
                    self.assertEqual(app.take_back(2, then, pause), [])
                    app.set_down(app.lift("e4"), "d5")
                    app.wait(3)
                    self.assertEqual(app.new_words(), ["a6 a7 d5 e4"])
                    self.assertEqual(uci(table.reader.undone), "a7a6 e4d5")
                    app.carry("a6 a7")
                    app.carry("d5 e4")
                    self.assertIs(app.set_down(chess.Piece.from_symbol("p"), "d5"), Pieces.TAKEBACK)
                    app.wait(1)
                    self.assertEqual(app.new_words(), then.split())
                    app.make_all()
                    self.assert_caught_up(table, app)

    def test_both_pieces_of_a_capture_are_in_the_air(self):
        """They are lit as if the app still waited for the move. But it does not have the answer any more."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(fen="6k1/1B5p/8/3q4/8/R7/8/6K1 w - - 0 1", board=board)
                app.make_own("g1h2")
                app.play_and_make("h7h6")
                app.make_own("h2g1")
                self.assertEqual(app.play("d5b7"), ["d5b7"])
                queen = app.lift("d5")
                app.play("a3a6")
                app.lift("b7")
                app.wait(1)
                app.take_back(2, pause=0.5)
                self.assertIs(app.set_down(queen, "b7"), Pieces.OWN_MOVE)
                app.game.push_uci("d5b7")
                app.look()
                app.wait(3)
                self.assertEqual(app.new_words(), [])
                self.assert_caught_up(table, app)

    def test_the_knight_is_set_down_just_then(self):
        """The rook could go back to h8 if the lamps were about the time when the knight was still in the air."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(fen="4k2r/8/8/4p3/8/5N2/8/4K3 b - - 0 1", board=board)
                app.make_own("h8f8")
                self.assertEqual(app.play("f3e5"), ["f3e5"])
                app.lift("e5")
                knight = app.lift("f3")
                self.assertEqual(app.take_back(2, pause=0), [])
                app.set_down(knight, "e5")
                app.wait(3)
                self.assertEqual(app.new_words(), ["f8 h8 e5 f3"])
                self.assertEqual(uci(table.reader.undone), "h8f8 f3e5")

    def test_before_the_hand_begins(self):
        """The answer is not wanted any more, and the own move has to go back."""
        for board in ALL_BOARDS:
            for first in ("", "b1c3 b8c6"):  # no move of the app before, or some that have told how it lights its lamps
                for pause in (0, 2):  # the answer comes at once, or after a while without lamps
                    with self.subTest(board=board, first=first, pause=pause):
                        table, app = self.table_and_app("e2e4 d7d5", board=board)
                        app.play_and_make(first)
                        app.make_own("a2a3", pause)
                        self.assertEqual(app.play("d5e4"), ["d5e4"])
                        self.assertEqual(app.take_back(2), [])
                        self.assertIsNone(table.reader.announced)
                        app.wait(1.2)
                        self.assertEqual(app.new_words(), ["a3 a2"])
                        self.assertIs(app.carry("a3 a2"), Pieces.TAKEBACK)
                        self.assert_caught_up(table, app)

    def test_only_the_move_that_was_said(self):
        table, app = self.table_and_app("e2e4")
        app.play_and_make("e7e5")
        self.assertEqual(app.play("g1f3"), ["g1f3"])
        self.assertEqual(app.take_back(1), [])
        app.wait(1)
        self.assertIsNone(table.reader.announced)
        self.assertEqual(app.play("d2d4"), ["d2d4"])

    def test_both_moves_of_the_app(self):
        """The first of them stands on the board. That the app has it was clear when the second one was said."""
        table, app = self.table_and_app("e2e4 e7e5")
        app.play_and_make("g1f3 b8c6")
        self.assertEqual(app.play("f1c4 g8f6"), ["f1c4"])
        self.assertEqual(app.make("f1c4"), [Pieces.APP_MOVE])
        self.assertEqual(app.new_words(), ["g8f6"])
        self.assertEqual(app.take_back(2), [])
        self.assertEqual(uci(table.reader.undone), "f1c4")
        app.wait(SQUARES_AFTER - 0.9)
        self.assertEqual(app.new_words(), ["c4 f1"])

    def test_the_rook_castles_first(self):
        """The app goes back before the king has followed. Nothing is left of the castling then."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app("e2e4 e7e5 g1f3 b8c6", board=board)
                app.play_and_make("f1c4")
                app.make_own("g8f6")
                self.assertEqual(app.play("e1g1"), ["e1g1"])
                app.carry("h1 f1")
                app.take_back(2)
                app.carry("e1 g1")
                app.wait(4)
                self.assertEqual(app.new_words(), ["f6 g8 g1 e1 f1 h1"])
                self.assertEqual(uci(table.reader.undone), "g8f6 e1g1")
                self.assertFalse(table.reader.missed)


class TestAnotherMoveInstead(AheadTestCase):
    """The app has gone on after it has taken moves back."""

    def test_the_hand_makes_the_old_move_nevertheless(self):
        """The new move is made on top of it. The one after it waits until the wrong piece has gone."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(fen="6k1/6p1/8/3N4/1n6/8/8/6K1 b - - 0 1", board=board)
                app.play_and_make("g8h8")
                app.make_own("g1h1")
                self.assertEqual(app.play("b4d5"), ["b4d5"])
                self.assertEqual(app.take_back(1, "g7g6"), ["g7g6"])
                self.assertEqual(app.play("d5b4"), [])
                self.assertEqual(app.make("b4d5"), [Pieces.OWN_MOVE])
                app.wait(3)
                self.assertEqual(app.new_words(), ["b4 d5 g6 g7"])
                self.assertIs(app.carry("g7 g6"), Pieces.APP_MOVE)
                self.assertEqual(uci(table.board.move_stack), "g8h8 g1h1 g7g6")
                app.wait(3)
                self.assertEqual(app.new_words(), ["b4 d5"])  # not d5b4, which would be Black's knight
                app.lift("d5")
                self.assertIs(app.set_down(chess.Piece.from_symbol("N"), "b4"), Pieces.APP_MOVE)
                self.assert_caught_up(table, app)

    def test_a_wrong_move_and_the_right_one_on_top_of_it(self):
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app("e2e4", board=board)
                app.play_and_make("e7e5")
                self.assertEqual(app.play("g1f3"), ["g1f3"])
                self.assertEqual(app.make("f1c4"), [Pieces.OWN_MOVE])
                self.assertIs(app.carry("g1 f3"), Pieces.APP_MOVE)
                self.assertEqual(uci(table.board.move_stack), "e2e4 e7e5 g1f3")
                app.wait(3)
                self.assertEqual(app.new_words(), ["f1 c4"])
                app.carry("c4 f1")
                self.assert_caught_up(table, app)

    def test_the_piece_goes_on(self):
        """The rook has gone to f1, and the app has it on f2 now. That is no move from f1 to f2."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(fen="6k1/8/8/8/8/7R/8/6K1 b - - 0 1", board=board)
                app.make_own("g8g7")
                app.play_and_make("h3f3")
                app.make_own("g7g6")
                app.play_and_make("f3f1")
                self.assertEqual(app.take_back(1, "f3f2"), [])
                self.assertEqual(uci(table.reader.undone), "f3f1")
                app.wait(3)
                self.assertEqual(app.new_words(), ["f1"])
                self.assertIs(app.carry("f1 f3"), Pieces.TAKEBACK)
                app.wait(1)
                self.assertEqual(app.new_words(), ["f3f2"])
                app.make_all()
                self.assert_caught_up(table, app)

    def test_one_step_instead_of_two(self):
        """All lamps on the corners of f3 belong to f2 or f4 as well."""
        for made in (False, True):
            with self.subTest(made=made):
                table, app = self.table_and_app("e2e4", board="Millennium")
                app.play_and_make("e7e5")
                self.assertEqual(app.play("f2f4"), ["f2f4"])
                if made:
                    app.make_all()
                self.assertEqual(app.take_back(1, "f2f3"), [] if made else ["f2f3"])
                self.assertEqual(uci(table.reader.undone), "f2f4" if made else "")
                if made:
                    app.wait(2)
                    self.assertEqual(app.new_words(), ["f4"])
                self.assertEqual(app.carry("f4 f3" if made else "f2 f3"), Pieces.APP_MOVE)
                self.assert_caught_up(table, app)


class TestOtherPieces(AheadTestCase):
    """The hand does something else than the app waits for."""

    def test_the_game_is_not_forgotten(self):
        """The app has gone back, and another piece is moved. This is no new game with that move."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app("e2e4 e7e5 g1f3 b8c6", board=board)
                app.take_back(2)
                app.wait(2)
                self.assertEqual(app.new_words(), ["f3 g1 c6 b8"])
                self.assertIs(app.carry("a7 a6"), Pieces.OTHER)
                app.wait(3)
                self.assertEqual(app.new_words(), ["f3 g1 c6 b8 a6 a7"])
                app.carry("a6 a7")
                app.carry("f3 g1")
                self.assertIs(app.carry("c6 b8"), Pieces.TAKEBACK)
                self.assertEqual(uci(table.board.move_stack), "e2e4 e7e5")

    def test_many_pieces_stand_wrong(self):
        table, app = self.table_and_app("e2e4 e7e5 g1f3 b8c6")
        app.take_back(2)
        for way in ("c6 a5", "f3 h4", "a7 a6", "a2 a3"):
            self.assertIs(app.carry(way), Pieces.OTHER)
        self.assertEqual(uci(table.reader.undone), "g1f3 b8c6")
        self.assertIs(app.put(app.game.board_fen()), Pieces.TAKEBACK)
        self.assertEqual(uci(table.board.move_stack), "e2e4 e7e5")

    def test_the_pieces_are_put_as_the_phone_shows_them(self):
        """Nobody has made the moves in between on the board. The game goes on from here, for both sides."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(fen="r1b1k3/8/8/1P6/8/8/8/4K2N b - - 0 1", board=board)
                app.play_and_make("e8e7")
                app.make_own("e1e2")
                app.carry("h1 h5")
                app.play("a8a6 b5a6")
                app.wait(3)
                self.assertEqual(app.new_words(), ["h1 b5 h5 a6 a8"])
                app.lift("a8")
                app.set_down(app.lift("b5"), "a6")
                app.set_down(app.lift("h5"), "h1")
                self.assertEqual(app.play("c8a6", 0.3), ["c8a6"])
                self.assertEqual(app.play("e2e3", 0.3), [])
                self.assertEqual(app.make_all(), ["c8a6", "e2e3"])
                app.wait(3)
                self.assertEqual(app.new_words(), ["e2e3"])
                self.assert_caught_up(table, app)
                self.assertEqual(table.board.turn, chess.BLACK)


class TestAnAppThatIsNew(AheadTestCase):
    """The reader finds out how the app lights its lamps."""

    def test_the_first_move_of_the_app(self):
        """It lights one square less when the piece is lifted, and does the same for all others."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(board=board)
                app.play_and_make("e2e4")
                app.make_own("e7e5")
                app.take_back(1)
                app.wait(2)
                self.assertEqual(app.new_words(), ["e5 e7"])

    def test_only_moves_on_the_phone(self):
        """The hand makes them all. In the end the app switches its lamps off, or finds that the board has done so."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(board=board)
                for move in ("e2e4", "e7e5", "g1f3", "b8c6"):
                    app.play_and_make(move)
                    app.wait(1)
                app.take_back(1)
                app.wait(2)
                self.assertEqual(app.new_words(), ["c6 b8"])
                self.assertIs(app.carry("c6 b8"), Pieces.TAKEBACK)
                self.assert_caught_up(table, app)

    def test_the_other_side_is_to_move(self):
        """However that came about: the app knows better."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app("e2e4 e7e5", board=board)
                app.play_and_make("g1f3 b8c6")
                table.board.turn = chess.BLACK
                self.assertEqual(app.play("f1c4"), ["f1c4"])
                app.make_all()
                self.assert_caught_up(table, app)


class TestAnAppThatLeavesOutSquares(AheadTestCase):
    """It lights the squares of all moves that are missing, but only two of them for each move."""

    def test_castling_and_en_passant(self):
        for board in ALL_BOARDS:
            for moves, ahead, move, lamps in (
                ("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5", "d2d3 g8f6", "e1g1", "e1 g1"),
                ("e2e4 a7a6 e4e5 a6a5", "h2h3 d7d5", "e5d6", "e5 d6"),
            ):
                with self.subTest(board=board, move=move):
                    table, app = self.table_and_app(moves, board=board)
                    app.play_and_make(ahead)
                    app.wait(2)
                    app.positions.add(after(f"{moves} {ahead} {move}"))
                    reading = table.light(lamps)
                    self.assertIsNotNone(reading)
                    self.assertEqual(reading.move, chess.Move.from_uci(move))
                    self.assertIn(Pieces.APP_MOVE, app.make(move))


class TestAnEnding(AheadTestCase):
    """Few pieces, and they come back to where they were."""

    def test_the_king_goes_back(self):
        """The last two moves could have been taken back as well. But the app has only made one more."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(fen="r5k1/8/8/8/8/8/8/5K2 w - - 0 1", board=board)
                app.play_and_make("f1g1")
                self.assertEqual(app.play("a8b8 g1f1"), ["a8b8"])
                self.assertEqual(app.make_all(1), ["a8b8"])
                app.wait(1)
                self.assertEqual(app.new_words(), ["g1f1"])
                app.play("b8a8")
                app.wait(3)
                self.assertEqual(table.reader.undone, [])
                self.assertEqual(app.make_all(), ["g1f1", "b8a8"])
                self.assert_caught_up(table, app)


if __name__ == "__main__":
    unittest.main()
