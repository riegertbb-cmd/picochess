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

"""Another position in the app: it is set up on the board, or found out for a virtual one.

On the evening of 2026-12-25 WhitePawn went on from a position that it had ready, after moves from its opening book.
The board stood somewhere else then, and there was no way to make up for that.
"""

import random
import unittest
from unittest import mock

import chess

from appboard.finder import MOST_TRIES, PositionFinder
from appboard.moves import Pieces, changed_squares, placements_during, with_turn
from tests.appboard_table import ALL_BOARDS, AheadTestCase, Listener, Mirror, Table, after, names_of, squares

# what WhitePawn had: an Italian game after 5. Ng5, with Black to move
ITALIAN = "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 d2d3 g8f6 f3g5"
LIT_BY_WHITE_PAWN = "b8 f8 g8 e7 c6 f6 c5 e5 g5 c4 e4 d3 d2 e2 f1 g1"  # when the pieces were in the starting position
OTHER_GAME = "d2d4 d7d5 c2c4 e7e6"


def position(moves: str) -> chess.Board:
    """Return the position after these moves."""
    board = chess.Board()
    for uci in moves.split():
        board.push_uci(uci)
    return board


class SetUpCase(AheadTestCase):
    """Offers an app that has another position than the board."""

    def app_elsewhere(self, board: str, game: chess.Board, moves: str = OTHER_GAME) -> tuple[Table, Mirror]:
        """The app has gone on from another position, while the board stands where these moves have led to."""
        table, app = self.table_and_app(moves, board=board, kind=Listener if board == "Pegasus" else Mirror)
        app.game = game.copy()
        app.look()
        app.wait(3)
        differ = set(chess.scan_forward(changed_squares(app.game, table.reader.pieces)))
        said = [set(squares(words)) for words in app.new_words()]
        self.assertEqual(said if board == "Chessnut" else len(said), [differ] if board == "Chessnut" else 1)
        return table, app

    def set_up(self, app: Mirror, chance: random.Random) -> None:
        """The hand takes away what stands wrong and puts down what is missing, in any order."""
        while wrong := changed_squares(app.game, app.table.reader.pieces):
            square = chance.choice(list(chess.scan_forward(wrong)))
            pieces = app.table.reader.pieces.copy()
            pieces.set_piece_at(square, None if pieces.piece_at(square) else app.game.piece_at(square))
            app.put(pieces.board_fen())
            app.wait(chance.choice((0.2, 0.5, 1)))

    def make_own(self, app: Mirror, uci: str) -> None:
        """The player moves in the position of the app. The reader may not know it yet."""
        for placement in placements_during(app.game, chess.Move.from_uci(uci)):
            app.put(placement)
        app.game.push_uci(uci)
        app.look()
        app.wait(2)
        self.assertEqual(app.new_words(), [])

    def assert_no_move_was_said(self, app: Mirror) -> None:
        """Squares may have been shown, but nothing was taken for a move."""
        self.assertEqual([word for word in app.new_words() if len(word) in (4, 5) and " " not in word], [])


class TestAPositionThatIsSetUp(SetUpCase):
    """The player puts the pieces as the phone shows them. Then the game goes on, whoever is to move."""

    def test_what_white_pawn_had(self):
        lit = changed_squares(position(ITALIAN), chess.BaseBoard())
        self.assertEqual(set(chess.scan_forward(lit)), set(squares(LIT_BY_WHITE_PAWN)))

    def test_black_is_to_move(self):
        """The pieces do not tell that. The next move does, no matter where it is made."""
        for board in ALL_BOARDS:
            for in_the_app in (True, False):
                for seed in range(5):
                    with self.subTest(board=board, in_the_app=in_the_app, seed=seed):
                        table, app = self.app_elsewhere(board, position(ITALIAN))
                        self.set_up(app, random.Random(seed))
                        self.assertNotIn(Pieces.AGREED, table.found)
                        app.wait(2)
                        self.assertEqual(table.found, [Pieces.AGREED])
                        self.assert_no_move_was_said(app)
                        if in_the_app:
                            self.assertEqual(app.play("d7d5"), ["d7d5"])
                            self.assertEqual(app.make("d7d5"), [Pieces.APP_MOVE])
                        else:
                            self.make_own(app, "d7d5")
                        self.assert_caught_up(table, app)
                        app.make_own("e4d5")
                        self.assertEqual(app.play("c6a5"), ["c6a5"])
                        self.assertEqual(app.make_all(), ["c6a5"])
                        self.assert_caught_up(table, app)

    def test_the_move_comes_at_once(self):
        """Nobody has to wait until the clock has said that the position is right."""
        for board in ALL_BOARDS:
            for in_the_app in (True, False):
                with self.subTest(board=board, in_the_app=in_the_app):
                    table, app = self.app_elsewhere(board, position(ITALIAN))
                    self.set_up(app, random.Random(1))
                    self.assert_no_move_was_said(app)
                    if in_the_app:
                        self.assertEqual(app.play("d7d5"), ["d7d5"])
                        app.make("d7d5")
                    else:
                        self.make_own(app, "d7d5")
                    self.assert_caught_up(table, app)

    def test_a_game_at_odds(self):
        """One or two pieces are missing in the app. Once they are off the board they are not in somebody's hand."""
        for board in ("Chessnut", "Millennium"):
            for lacking in ("d1", "d1 a2"):
                for seed in range(3):
                    with self.subTest(board=board, lacking=lacking, seed=seed):
                        table, app = self.table_and_app(board=board)
                        app.play_and_make("b1c3 g8f6")
                        app.wait(2)  # that has told what the lamps of this app mean
                        for square in squares(lacking):
                            app.game.remove_piece_at(square)
                        app.look()
                        app.wait(3)
                        self.assertEqual(app.new_words(), [lacking])
                        self.set_up(app, random.Random(seed))
                        app.wait(2)
                        self.assertEqual(table.found, [Pieces.AGREED])
                        self.assertEqual(app.play("e2e4"), ["e2e4"])
                        app.make("e2e4")
                        self.assert_caught_up(table, app)

    def test_the_last_lamp_goes_out_a_moment_after_the_piece_has_come(self):
        """Until then the lamps look like a move of that piece. An app that lights all differences does not mean it."""
        # two moves can be read in several ways from lamps on corners, so nothing is known about this app yet
        table, app = self.table_and_app(board="Millennium")
        self.assertEqual(app.play("g2g4 g7g5", pause=3), ["g2 g4 g6 g7"])
        pawn = app.lift("g2")
        app.lift("g7")
        app.set_down(pawn, "g4")
        app.wait(1)
        self.assert_no_move_was_said(app)

        # the board was switched on in this position, and the app has begun a new game
        table, app = self.table_and_app(fen=after("a2a4 g8f6") + " w KQkq - 0 1", board="Chessnut")
        app.game = chess.Board()
        app.look()
        app.wait(3)
        self.assertEqual(app.new_words(), ["a2 a4 f6 g8"])
        app.carry("f6 g8")
        self.assertEqual(app.carry("a4 a2"), Pieces.NEW_GAME)
        app.wait(1)
        self.assertEqual(app.new_words(), [])

    def test_the_app_has_a_move_when_the_last_piece_comes(self):
        """This app only lights its move, so the lamps stay on. It is said a moment later."""
        for board in ("Chessnut", "Millennium"):
            for moves, uci in (("", "c2c3"), (ITALIAN, "d7d5")):
                with self.subTest(board=board, moves=moves):
                    table, _ = self.table_and_app(OTHER_GAME, board=board)
                    self.assertIsNone(table.light(f"{uci[:2]} {uci[2:]}"))
                    game = position(moves)
                    pieces = game.copy()
                    for square in squares("d1 b8"):  # the last ones to come
                        pieces.remove_piece_at(square)
                    table.put(pieces.board_fen())
                    pieces.set_piece_at(chess.D1, game.piece_at(chess.D1))
                    table.put(pieces.board_fen())
                    table.put(game.board_fen())
                    self.assertIsNone(table.look())
                    self.assertEqual([reading.move.uci() for reading in table.wait(1)], [uci])

    def test_two_pieces_can_take_each_other(self):
        """Then nobody knows whose turn it is, so the squares are shown. The move itself makes it clear."""
        for board in ("Chessnut", "Millennium"):
            for turn, uci in ((chess.WHITE, "e4d5"), (chess.BLACK, "d5e4")):
                with self.subTest(board=board, turn=turn):
                    table, app = self.app_elsewhere(board, with_turn(position("e2e4 d7d5 b1c3 g8f6"), turn))
                    self.set_up(app, random.Random(3))
                    app.wait(2)
                    app.new_words()
                    self.assertEqual(app.play(uci, pause=3), ["e4 d5"])
                    app.make(uci) if table.board.turn == turn else app.put(app.game.board_fen())
                    app.wait(1)
                    self.assertEqual(table.board.peek().uci(), uci)
                    self.assert_caught_up(table, app)

    def test_the_app_goes_on_while_the_pieces_are_set_up(self):
        table, app = self.app_elsewhere("Chessnut", position("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 d2d3 g8f6"))
        table.lift("d5 c4 e6")
        app.game.push_uci("f3g5")
        self.set_up(app, random.Random(4))
        app.wait(2)
        self.assertEqual(table.found, [Pieces.AGREED])
        self.assert_no_move_was_said(app)
        self.assertEqual(app.play("d7d5"), ["d7d5"])

    def test_the_app_comes_back_to_the_position_of_the_board(self):
        """Somebody has only looked at another game there."""
        table, app = self.app_elsewhere("Chessnut", position(ITALIAN))
        app.game = table.board.copy()
        app.look()
        app.wait(2)
        self.assertEqual(table.found, [Pieces.AGREED])
        self.assertEqual(app.play("b1c3"), ["b1c3"])


@mock.patch.object(Table, "clears_first", True)
class TestLampsThatAreClearedFirst(TestAPositionThatIsSetUp):
    """The same with an app that switches its lamps off each time before it lights the next ones."""


class TestAnotherPhone(AheadTestCase):
    """The next app may have other habits and another game."""

    def test_what_the_last_one_wanted_is_forgotten(self):
        table, app = self.table_and_app(OTHER_GAME)
        app.play_and_make("b1c3 g8f6")
        self.assertTrue(table.reader.shows_all)
        self.assertEqual(app.play("c1g5 f8e7"), ["c1g5"])
        table.reader.app_left()
        self.assertFalse(table.reader.shows_all or table.reader.wanted or table.reader.announced)
        self.assertEqual(table.wait(5), [])
        # this one lights only the latest move, on one square after the other
        self.assertIsNone(table.light("g1"))
        self.assertEqual(table.light("g1 f3").move, chess.Move.from_uci("g1f3"))

    def test_moves_that_are_taken_back(self):
        table, app = self.table_and_app(OTHER_GAME)
        app.play_and_make("b1c3 g8f6")
        app.take_back(2)
        self.assertEqual(len(table.reader.undone), 2)
        table.reader.app_left()
        self.assertEqual(table.reader.undone, [])
        self.assertEqual(table.board.board_fen(), after(OTHER_GAME + " b1c3 g8f6"))

    def test_nobody_agrees_while_no_phone_is_there(self):
        table, app = self.table_and_app(OTHER_GAME)
        app.play_and_make("b1c3 g8f6")
        table.light("")
        table.reader.app_left()
        table.put(after(ITALIAN))
        table.wait(5)
        self.assertEqual(table.found, [])
        # and when one comes, it has the position that was set up meanwhile
        table.light("")
        self.assertEqual(table.light("d7 d5").move, chess.Move.from_uci("d7d5"))


class TestFinder(unittest.TestCase):
    """Pieces are tried until the app does not light anything any more."""

    def find(self, pieces: chess.BaseBoard, game: chess.Board, moves: dict[int, str] | None = None) -> PositionFinder:
        """Let the app answer to all that is tried. After some of the tries it makes a move meanwhile."""
        finder = PositionFinder(pieces, squares(names_of(chess.scan_forward(changed_squares(game, pieces)))))
        while True:
            last, shown = finder.found, finder.next_try()
            assert shown is not None
            if moves and finder.tries in moves:
                game.push_uci(moves[finder.tries])
            self.assertTrue(last or not any(self._leads_to(game, move, shown) for move in game.legal_moves))
            lit = frozenset(chess.scan_forward(changed_squares(game, shown)))
            if finder.answer(lit):
                if last:
                    return finder
            else:
                self.assertTrue(finder.no_answer(lit))

    @staticmethod
    def _leads_to(game: chess.Board, move: chess.Move, shown: chess.BaseBoard) -> bool:
        after_it = game.copy(stack=False)
        after_it.push(move)
        return not changed_squares(after_it, shown)

    def test_what_white_pawn_had(self):
        finder = self.find(chess.BaseBoard(), position(ITALIAN))
        self.assertEqual(finder.known.board_fen(), after(ITALIAN))
        self.assertLess(finder.tries, 12)

    def test_many_positions(self):
        """No try looks like a move in the app, and there are not too many of them."""
        chance = random.Random(5)
        for number in range(30):
            boards = chess.Board(), chess.Board()
            for board in boards:
                for _ in range(chance.randrange(80)):
                    if not board.is_game_over():
                        board.push(chance.choice(list(board.legal_moves)))
            with self.subTest(number=number, fen=boards[1].fen()):
                finder = self.find(chess.BaseBoard(boards[0].board_fen()), boards[1])
                self.assertEqual(finder.known.board_fen(), boards[1].board_fen())
                self.assertLess(finder.tries, MOST_TRIES / 2)

    def test_more_queens_than_a_set_has(self):
        game = chess.Board("QQ4k1/8/8/8/8/8/5qq1/QK6 w - - 0 1")
        self.assertEqual(self.find(chess.BaseBoard(), game).known.board_fen(), game.board_fen())

    def test_the_app_moves_meanwhile(self):
        for moves in ({1: "d7d5"}, {2: "d7d5", 4: "e4d5"}, {3: "e8g8", 7: "e1g1"}):
            with self.subTest(moves=moves):
                game = position(ITALIAN)
                self.assertEqual(self.find(chess.BaseBoard(), game, moves).known.board_fen(), game.board_fen())

    def test_lamps_that_do_not_belong_to_the_try(self):
        """An app needs a moment. Until then its lamps are those of the last try."""
        game, pieces = position(ITALIAN), chess.BaseBoard()
        lit = list(chess.scan_forward(changed_squares(game, pieces)))
        finder = PositionFinder(pieces, lit)
        finder.next_try()
        self.assertFalse(finder.answer(lit))
        self.assertFalse(finder.no_answer(lit))  # and if nothing else comes, it is over

    def test_an_app_that_never_agrees(self):
        finder = PositionFinder(chess.BaseBoard(), [chess.E4])
        while (shown := finder.next_try()) is not None:
            lit = {chess.E4} | set(shown.pieces(chess.KNIGHT, chess.WHITE))
            self.assertTrue(finder.answer(lit - {chess.B1, chess.G1}))
        self.assertEqual(finder.tries, MOST_TRIES + 1)


if __name__ == "__main__":
    unittest.main()
