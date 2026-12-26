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

"""The app takes the hand through one move after the other, and the hand makes mistakes."""

import random
from itertools import product
from unittest import mock

import chess

from appboard.moves import BLINK_TIME, LATENCY, SQUARES_AFTER, Pieces
from tests.appboard_table import ALL_BOARDS, AheadTestCase, Guide, Table, after


# every board, an app whose habits are known or not, and a hand that corrects itself soon or later
ALL_WAYS = tuple(product(ALL_BOARDS, (False, True), (0.1, 1, 3)))


class GuidedTestCase(AheadTestCase):
    """Offers a table and an app that guides the hand."""

    def table_and_guide(self, moves: str = "", fen: str = "", board: str = "") -> tuple[Table, Guide]:
        table, app = self.table_and_app(moves, fen, board=board, kind=Guide)
        assert isinstance(app, Guide)
        return table, app

    def begin(self, fen: str, board: str, clumsy: bool) -> tuple[Table, Guide]:
        """The app has moved its pawn from a7 to a6. A ``clumsy`` hand took another piece first, which was lit then."""
        table, app = self.table_and_guide(fen=fen, board=board)
        self.assertEqual(app.play("a7a6"), ["a7a6"])
        if clumsy:
            app.carry("h2 h5")
            app.wait(1)
            app.carry("h5 h2")
        app.make("a7a6")
        app.wait(BLINK_TIME + 1)
        app.new_words()
        return table, app

    def assert_your_move(self, table: Table, app: Guide) -> None:
        """The move of the app stands on the board, and nothing else is to be said or done."""
        app.wait(SQUARES_AFTER + 1)
        self.assertEqual(app.new_words(), [])
        self.assertTrue(table.reader.your_move)
        self.assert_caught_up(table, app)


class TestAWrongSquare(GuidedTestCase):
    """The piece is set down elsewhere first. Two lamps show the move all the time, or only what is different."""

    def test_the_king_stops_where_the_rook_belongs(self):
        """A Pegasus sees a piece on f8 then, and the app does not ask for another one there."""
        fen = "rnbqk2r/ppppppbp/5np1/8/8/2N1PN2/PPPP1PPP/R1BQKB1R b KQkq - 0 1"
        for (board, clumsy, pause), quick in product(ALL_WAYS, (False, True)):
            with self.subTest(board=board, clumsy=clumsy, pause=pause, quick=quick):
                table, app = self.begin(fen, board, clumsy)
                app.make_own("f1e2")
                self.assertEqual(app.play("e8g8"), ["e8g8"])
                carry = app.whisk if quick else app.carry
                self.assertIs(carry("e8 f8"), Pieces.OWN_MOVE)
                app.wait(pause)
                self.assertIs(carry("f8 g8"), Pieces.APP_MOVE)
                app.new_words()
                self.assertIs(carry("h8 f8"), Pieces.NOTHING)
                self.assert_your_move(table, app)

    def test_the_captured_piece_has_gone_already(self):
        """All lamps look as if the move had been taken back. But the app only waits."""
        fen = "rnbqkbnr/ppp1pppp/8/3p4/4P3/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 2"
        for board, clumsy, pause in ALL_WAYS:
            with self.subTest(board=board, clumsy=clumsy, pause=pause):
                table, app = self.begin(fen, board, clumsy)
                app.make_own("h2h3")
                self.assertEqual(app.play("d5e4"), ["d5e4"])
                app.lift("e4")
                app.carry("d5 f4")
                app.wait(pause)
                self.assertIs(app.carry("f4 e4"), Pieces.APP_MOVE)
                app.new_words()
                self.assert_your_move(table, app)

    def test_a_legal_square(self):
        """The queen goes to h3 instead of taking the pawn on g3. Nobody moves anything from there."""
        fen = "6k1/p7/8/8/7q/6P1/P4P1P/6K1 b - - 0 1"
        for board, clumsy, pause in ALL_WAYS:
            with self.subTest(board=board, clumsy=clumsy, pause=pause):
                table, app = self.begin(fen, board, clumsy)
                app.make_own("a2a3")
                self.assertEqual(app.play("h4g3"), ["h4g3"])
                self.assertIs(app.carry("h4 h3"), Pieces.OWN_MOVE)
                app.wait(pause)
                self.assertEqual([word for word in app.new_words() if len(word) == 4], [])
                self.assertEqual(table.reader.passed_over, chess.Move.from_uci("h4g3"))
                queen = app.lift("h3")
                app.lift("g3")
                self.assertIs(app.set_down(queen, "g3"), Pieces.APP_MOVE)
                app.new_words()
                self.assert_your_move(table, app)

    def test_the_square_that_the_captured_pawn_has_left(self):
        """The app was content with the pawn there. That was before the pawn moved, so it is not taken there now."""
        for board, clumsy, pause in ALL_WAYS:
            with self.subTest(board=board, clumsy=clumsy, pause=pause):
                table, app = self.begin("4k3/p7/8/7r/8/8/7P/4K3 b - - 0 1", board, clumsy)
                app.make_own("h2h3")
                self.assertEqual(app.play("h5h3"), ["h5h3"])
                app.lift("h3")
                self.assertIsNot(app.carry("h5 h2"), Pieces.OWN_MOVE)
                app.wait(pause)
                self.assertIs(app.carry("h2 h3"), Pieces.APP_MOVE)
                app.new_words()
                self.assert_your_move(table, app)

    def test_the_captured_piece_was_in_the_air_a_moment_ago(self):
        """The app may have seen the pieces without it. But then it goes on with its game."""
        for board, clumsy, pause in ALL_WAYS:
            if board == "Pegasus":
                continue  # its app would only light one square of the capture that is made on the phone
            with self.subTest(board=board, clumsy=clumsy, pause=pause):
                table, app = self.begin("4k3/p1p5/8/3n4/8/8/7P/2R1K3 b - - 0 1", board, clumsy)
                app.play_own("c1c7")
                self.assertEqual(app.new_words(), ["c1c7"])
                app.make("c1c7")
                self.assertEqual(app.play("d5c7"), ["d5c7"])
                app.lift("c7")
                self.assertIsNot(app.carry("d5 b4"), Pieces.OWN_MOVE)
                app.wait(pause)
                self.assertIs(app.carry("b4 c7"), Pieces.APP_MOVE)
                app.new_words()
                app.wait(SQUARES_AFTER + 1)
                self.assertEqual(app.new_words(), [])
                self.assert_caught_up(table, app)

    def test_a_square_on_the_way(self):
        """The queen stops on g3 before she takes on f2, and the pawn there could take her. Nobody has done that."""
        fen = "6k1/p7/8/8/7q/8/P4P1P/7K b - - 0 1"
        for board, clumsy, pause in ALL_WAYS:
            with self.subTest(board=board, clumsy=clumsy, pause=pause):
                table, app = self.begin(fen, board, clumsy)
                app.make_own("a2a3")
                self.assertEqual(app.play("h4f2"), ["h4f2"])
                self.assertIs(app.carry("h4 g3"), Pieces.OWN_MOVE)
                app.wait(pause)
                self.assertNotIn("f2g3", app.new_words())
                queen = app.lift("g3")
                app.lift("f2")
                self.assertIs(app.set_down(queen, "f2"), Pieces.APP_MOVE)
                app.new_words()
                self.assert_your_move(table, app)

    def test_the_hand_is_quicker_than_the_lamps(self):
        """They still show a square that the piece has left again."""
        fen = "rnbqkbnr/ppp1pppp/8/3p4/4P3/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 2"
        for board in ("Chessnut", "Millennium"):
            with self.subTest(board=board):
                table, app = self.begin(fen, board, clumsy=True)
                app.make_own("h2h3")
                app.play("d5e4")
                app.lift("e4")
                pawn = app.lift("d5")
                pieces = table.reader.pieces.copy()
                pieces.set_piece_at(chess.F4, pawn)
                table.put(pieces.board_fen())
                table.lift("f4")
                app.hear([table.light("d5 e4 f4")])
                app.wait(0.3)
                app.look()
                self.assertIs(app.set_down(pawn, "e4"), Pieces.APP_MOVE)
                app.new_words()
                self.assert_your_move(table, app)

    def test_what_is_shown_meanwhile(self):
        """The square where the piece stands, and the one where it belongs."""
        for board in ("Chessnut", "Millennium"):
            with self.subTest(board=board):
                table, app = self.table_and_guide("e2e4 d7d5 b1c3", board=board)
                self.assertEqual(app.play("d5e4"), ["d5e4"])
                app.lift("e4")
                app.carry("d5 f4")
                app.wait(SQUARES_AFTER + 1)
                self.assertEqual(app.new_words(), ["e4 f4"])
        table, app = self.table_and_guide("e2e4 g8f6 g1f3 g7g6 d2d4 f8g7 b1c3", board="Chessnut")
        self.assertEqual(app.play("e8g8"), ["e8g8"])
        app.carry("e8 f8")
        app.wait(SQUARES_AFTER + 1)
        self.assertEqual(app.new_words(), ["f8 g8 h8"])

    def test_the_first_move_of_a_game(self):
        """The pawn goes back to e2 before it goes to e4. That is no other game."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_guide(board=board)
                self.assertEqual(app.play("e2e4"), ["e2e4"])
                self.assertIs(app.carry("e2 d5"), Pieces.OTHER)
                self.assertIs(app.carry("d5 e2"), Pieces.NOTHING)
                self.assertEqual(app.make("e2e4"), [Pieces.APP_MOVE])
                app.new_words()
                self.assert_your_move(table, app)


class TestAPegasus(GuidedTestCase):
    """The app only sees which squares are occupied."""

    def test_the_piece_stays_in_the_hand(self):
        """With the attacker in the air everything looks as after the capture, and the app goes on after a second."""
        fen = "6k1/p7/8/8/7q/6P1/P4P1P/7K b - - 0 1"
        for clumsy in (False, True):
            for wrong_first in (False, True):
                with self.subTest(clumsy=clumsy, wrong_first=wrong_first):
                    table, app = self.begin(fen, "Pegasus", clumsy)
                    app.make_own("a2a3")
                    self.assertEqual(app.play("h4g3"), ["h4g3"])
                    if wrong_first:
                        app.carry("h4 h3")
                    queen = app.lift("h3" if wrong_first else "h4")
                    app.give_up_waiting()
                    self.assertEqual((table.asked_for, app.move), (set(), None))
                    app.lift("g3")
                    app.wait(BLINK_TIME + 1)
                    self.assertIs(app.set_down(queen, "g3"), Pieces.APP_MOVE)
                    self.assert_your_move(table, app)

    def test_a_pawn_stands_for_the_queen(self):
        """The app has seen the promotion. It takes a moment until there is a queen."""
        for clumsy in (False, True):
            with self.subTest(clumsy=clumsy):
                table, app = self.begin("6k1/p7/8/8/8/8/1p3PPP/6K1 b - - 0 1", "Pegasus", clumsy)
                app.make_own("g1h1" if clumsy else "h2h3")
                self.assertEqual(app.play("b2b1q"), ["b2b1q"])
                app.carry("b2 b1")
                self.assertIsNone(app.move)
                table.light("")  # the king is in check, but not every app marks him
                app.wait(BLINK_TIME + 1)
                app.lift("b1")
                self.assertIs(app.set_down(chess.Piece.from_symbol("q"), "b1"), Pieces.APP_MOVE)

    def test_a_king_in_check(self):
        """Its lamp and the first one of a capture are no move to the square that the king has left."""
        fen = "r3k3/8/8/8/1P2n3/2P5/5K2/8 w - - 0 1"
        for quick in (False, True):  # the app marks the king again after it has gone
            with self.subTest(quick=quick):
                table, app = self.table_and_guide(fen=fen, board="Pegasus")
                app.look()
                self.assertEqual(table.asked_for, {chess.F2})
                app.wait(1)
                self.assertEqual(table.make("f2g1"), [Pieces.OWN_MOVE])
                if quick:
                    app.wait(0.1)
                    app.hear([table.light("f2")])
                app.game.push_uci("f2g1")
                app.look()
                self.assertEqual(app.play("e4c3"), ["e4c3"])

    def test_the_next_capture_after_a_quick_answer(self):
        """The first lamp of it and the last one of the capture before are no move."""
        fen = "6k1/8/2n5/8/1r1P4/4P3/1P6/6K1 b - - 0 1"
        table, app = self.table_and_guide(fen=fen, board="Pegasus")
        self.assertEqual(app.play("c6d4"), ["c6d4"])
        knight = app.lift("c6")
        app.lift("d4")
        app.set_down(knight, "d4")
        table.put(after("e3d4", table.board.fen()))
        app.game.push_uci("e3d4")
        app.look()
        self.assertEqual(app.play("b4b2"), ["b4b2"])

    def test_an_own_capture_on_the_phone(self):
        """Only the square of the rook is lit then. It is not where the knight of the answer goes."""
        table, app = self.table_and_guide(fen="6k1/8/8/5n2/2p4R/4P3/8/6K1 w - - 0 1", board="Pegasus")
        app.play_own("h4c4")
        self.assertEqual(table.asked_for, {chess.H4})
        pieces = app.game.board_fen()
        app.lift("h4")
        self.assertIs(app.put(pieces), Pieces.OWN_MOVE)
        app.new_words()
        self.assertEqual(app.play("f5e3"), ["f5e3"])

    def test_the_king_can_take_the_piece_that_gives_check(self):
        """That the king's square is lit does not mean that the app has done so."""
        for clumsy in (False, True):
            with self.subTest(clumsy=clumsy):
                table, app = self.begin("4k3/p4p2/8/8/8/5Q2/7P/4K3 b - - 0 1", "Pegasus", clumsy)
                pieces = after("f3f7", table.board.fen())
                table.lift("f3")
                table.put(pieces)  # the pawn has not gone before
                app.game.push_uci("f3f7")
                app.look()
                app.wait(10)
                self.assertEqual(table.asked_for, {chess.E8})
                self.assertEqual(app.new_words(), [])
                self.assertEqual(app.play("e8f7"), ["e8f7"])

    def test_the_answer_comes_while_the_piece_is_in_the_air(self):
        """The board switches the lamps off as the piece reaches one of them. Then they are lit again, and count anew."""
        table, app = self.table_and_guide(fen="6r1/7k/8/6p1/7P/8/8/6K1 w - - 0 1", board="Pegasus")
        table.lift("g5")
        table.lift("h4")  # now the app knows the move
        app.game.push_uci("h4g5")
        self.assertEqual(app.play("g8g5", 0.2), [])
        self.assertIs(table.put(after("h4g5", "6r1/7k/8/6p1/7P/8/8/6K1 w - - 0 1")), Pieces.OWN_MOVE)
        app.wait(0.1)
        app.hear([table.light("g8 g5")])
        app.wait(LATENCY)
        self.assertEqual(app.new_words(), ["g8g5"])


class TestMovesTakenBack(GuidedTestCase):
    """The pieces follow, and nothing is said meanwhile."""

    def test_moves_are_taken_back(self):
        """A square on which something was captured stays occupied, and the Pegasus does not know what stands there."""
        for fen, own, answer, pieces, occupied in (
            ("6k1/8/3p4/4p3/8/5N2/8/6K1 w - - 0 1", "f3e5", "d6e5", "f3 d6", "f3 d6"),
            ("6k1/7p/3p4/4p3/8/5N2/8/6K1 w - - 0 1", "f3e5", "h7h6", "e5 f3 h6 h7", "f3 h6 h7"),
            ("6k1/8/8/2n5/8/3K4/8/8 w - - 0 1", "d3d4", "c5d3", "d4 d3 c5", "d4 c5"),
        ):
            for board in ALL_BOARDS:
                with self.subTest(own=own, answer=answer, board=board):
                    table, app = self.table_and_guide(fen=fen, board=board)
                    app.make_own(own)
                    app.play(answer)
                    app.make_all()
                    app.wait(1)
                    app.new_words()
                    self.assertEqual(app.take_back(2), [])
                    self.assertEqual([move.uci() for move in table.reader.undone], [own, answer])
                    app.wait(SQUARES_AFTER)
                    self.assertEqual(app.new_words(), [occupied if board == "Pegasus" else pieces])
                    self.assertIs(app.put(app.game.board_fen()), Pieces.TAKEBACK)
                    app.wait(3)
                    self.assertEqual(app.new_words(), [])
                    self.assert_caught_up(table, app)

    def test_back_to_a_king_in_check(self):
        """The app marks him once the pieces are right. He could take the queen, but nobody has done that."""
        fen = "6k1/8/8/8/2q5/3K4/8/8 w - - 0 1"
        for board, quick in (*product(ALL_BOARDS, (False,)), ("Chessnut", True), ("Millennium", True)):
            with self.subTest(board=board, quick=quick):
                table, app = self.table_and_guide(fen=fen, board=board)
                app.make_own("d3e3")
                app.play("c4c3")
                app.make_all()
                app.wait(1)
                app.take_back(2)
                app.new_words()
                if quick:  # the app sees both pieces only when they are back
                    self.assertIs(app.put(app.game.board_fen()), Pieces.TAKEBACK)
                else:
                    self.assertIs(app.carry("e3 d3"), Pieces.NOTHING)
                    self.assertIs(app.carry("c3 c4"), Pieces.TAKEBACK)
                app.wait(3)
                self.assertEqual(app.new_words(), [])
                self.assertEqual(table.asked_for, {chess.D3})
                self.assert_caught_up(table, app)


@mock.patch.object(Table, "clears_first", True)
class TestLampsThatAreClearedFirst(TestAWrongSquare, TestAPegasus, TestMovesTakenBack):
    """All that again with an app that switches its lamps off each time before it lights the next ones."""


class TestWholeGames(GuidedTestCase):
    """The app answers with random moves, and the hand often does something else first."""

    def play(self, seed: int, board: str) -> None:
        chance = random.Random(seed)
        table, app = self.table_and_guide(board=board)
        while len(app.game.move_stack) < 60 and not app.game.is_game_over():
            if app.game.turn == chess.WHITE:
                moves = [move for move in app.game.legal_moves if move.promotion in (None, chess.QUEEN)]
                app.make_own(chance.choice(moves).uci(), chance.choice([0.5, 3]))
                self.assertEqual(app.new_words(), [])
                continue
            move = chance.choice([move for move in app.game.legal_moves if move.promotion in (None, chess.QUEEN)])
            self.assertEqual(app.play(move.uci(), chance.choice([0.1, 1])), [move.uci()])
            if chance.random() < 0.5:
                self.slip(table, app, move, chance)
            self.assertIn(Pieces.APP_MOVE, app.make(move.uci()))
            app.wait(1)
            app.new_words()
            self.assert_your_move(table, app)

    def slip(self, table: Table, app: Guide, move: chess.Move, chance: random.Random) -> None:
        """The piece goes to a wrong square, or another one is moved, and all goes back."""
        before = table.reader.pieces.copy()
        start = move.from_square
        if chance.random() < 0.3:
            start = chance.choice(list(chess.scan_forward(before.occupied_co[table.board.turn])))
        if chance.random() < 0.3 and before.piece_at(move.to_square):
            app.lift(chess.square_name(move.to_square))
        end = chance.choice([square for square in chess.SQUARES if not before.piece_at(square)])
        app.carry(f"{chess.square_name(start)} {chess.square_name(end)}")
        app.wait(chance.choice([0.1, 0.5, 3]))
        app.put(before.board_fen())
        app.wait(chance.choice([0.1, 1]))

    def test_games(self):
        for board in ALL_BOARDS:
            for seed in range(6):
                with self.subTest(board=board, seed=seed):
                    self.play(seed, board)
