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

"""Moves that stand on the board and that the app does not have, because they were taken back there."""

import random
import unittest

import chess

from appboard.moves import TAKEOVER_TIME, Pieces
from tests.appboard_table import ALL_BOARDS, AheadTestCase, Listener, Mirror, Table, after, names_of, squares

GAME = "e2e4 e7e5 g1f3 b8c6"


def uci(moves: list[chess.Move]) -> str:
    """Return these moves as text."""
    return " ".join(move.uci() for move in moves)


class TestTheWayBack(AheadTestCase):
    """The pieces follow the app back."""

    def test_the_squares_of_one_move_after_the_other(self):
        """The own move comes first. With only the answer back, the app would take it as made once more."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app(GAME, corners=corners)
                self.assertEqual(app.take_back(2), [])
                self.assertEqual(uci(table.reader.undone), "g1f3 b8c6")
                self.assertFalse(table.reader.your_move)
                app.wait(1.5)
                self.assertEqual(app.new_words(), ["f3 g1 c6 b8"])
                self.assertIs(app.carry("f3 g1"), Pieces.NOTHING)
                app.wait(2.5)
                self.assertEqual(app.new_words(), ["c6 b8"])
                self.assertIs(app.carry("c6 b8"), Pieces.TAKEBACK)
                app.wait(5)
                self.assertEqual(app.new_words(), [])
                self.assertEqual(table.reader.undone, [])
                self.assert_caught_up(table, app)
                self.assertEqual(app.make("g1f3"), [Pieces.OWN_MOVE])  # the same move as before

    def test_a_lifted_piece_tells_how_the_app_lights_its_lamps(self):
        """It is lit beside the move, so all differences are. Then it is clear at once what was taken back."""
        for board in ALL_BOARDS:
            with self.subTest(board=board):
                table, app = self.table_and_app(board=board)
                app.play("b1a3")
                app.set_down(app.lift("a2"), "a2")
                table.make("b1a3")  # too quickly for the app
                app.wait(0.2)
                app.look()
                app.wait(2)
                app.make_own("b8a6")
                app.play("b2b4")
                app.take_back(2, pause=0)
                self.assertEqual(uci(table.reader.undone), "b8a6")

    def test_more_moves_than_the_clock_can_show(self):
        table, app = self.table_and_app(GAME + " f1c4 g8f6")
        app.take_back(4)
        app.wait(2)
        self.assertEqual(app.new_words(), ["f3 g1 c6 b8 c4 f1 f6 g8"])
        for way in ("f3 g1", "c6 b8", "c4 f1"):
            self.assertIs(app.carry(way), Pieces.NOTHING)
        self.assertIs(app.carry("f6 g8"), Pieces.TAKEBACK)
        self.assert_caught_up(table, app)

    def test_the_pieces_go_back_in_any_order(self):
        for order in (("f3 g1", "c6 b8"), ("c6 b8", "f3 g1")):
            with self.subTest(order=order):
                table, app = self.table_and_app(GAME)
                app.take_back(2)
                self.assertEqual([app.carry(way) for way in order], [Pieces.NOTHING, Pieces.TAKEBACK])
                self.assert_caught_up(table, app)

    def test_only_the_last_move(self):
        """An app that is known to light all differences does not have the last move if it lights its squares."""
        for corners in (False, True):
            for own, other in (("g8f6", "b8c6"), ("d7d6", "d7d5")):
                with self.subTest(own=own, corners=corners):
                    table, app = self.table_and_app("e2e4", corners=corners)
                    app.play("e7e5")
                    app.play("g1f3")
                    app.make_all()
                    self.assertEqual(app.make(own), [Pieces.OWN_MOVE])
                    app.game.push_uci(own)
                    app.play("")
                    app.wait(2)
                    app.new_words()
                    app.take_back(1)
                    app.wait(1.5)
                    self.assertEqual(app.new_words(), [f"{own[2:]} {own[:2]}"])
                    self.assertEqual(app.play(other), [])
                    self.assertIs(app.carry(f"{own[2:]} {own[:2]}"), Pieces.TAKEBACK)
                    app.wait(1)
                    self.assertEqual(app.new_words(), [other])
                    app.make_all()
                    self.assert_caught_up(table, app)

    def test_back_to_the_beginning(self):
        """The pieces stand in the starting position then, and the app may have gone on from there."""
        for then, said in (("", []), ("d2d4", ["d2d4"]), ("d2d4 d7d5", ["d2d4"])):
            with self.subTest(then=then):
                table, app = self.table_and_app("e2e4 e7e5")
                app.take_back(2)
                app.play(then)
                app.wait(2)
                self.assertEqual(app.new_words(), ["e4 e2 e5 e7"])
                self.assertIs(app.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)
                app.wait(1)
                self.assertEqual(app.new_words(), said)
                self.assertEqual(app.make_all(), then.split())
                self.assert_caught_up(table, app)

    def test_captures_that_leave_the_lamps_as_they_are(self):
        """The rook has gone to where the queen came from. So it is not certain how far the app went back."""
        fen = "3qk3/8/8/3p4/8/8/8/R2QK3 w - - 0 1"
        for moves_back in (2, 3):
            with self.subTest(moves_back=moves_back):
                table, app = self.table_and_app(fen=fen)
                for move in ("d1d5", "d8d5", "a1d1"):
                    app.play(move)
                app.make_all()
                app.wait(1)
                app.new_words()
                app.take_back(moves_back)
                app.wait(2)
                self.assertEqual([set(squares(words)) for words in app.new_words()], [set(squares("a1 d1 d5 d8"))])
                self.assertIs(app.put(after("d1d5", fen)), Pieces.TAKEBACK)
                app.wait(TAKEOVER_TIME + 1)
                self.assertEqual(app.new_words(), [] if moves_back == 2 else ["d5 d1"])
                if moves_back == 3:
                    self.assertIs(app.put(chess.Board(fen).board_fen()), Pieces.TAKEBACK)
                self.assert_caught_up(table, app)

    def test_a_piece_that_has_moved_twice(self):
        """The square in between is not lit."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app("e2e4 e7e5 g1f3 b8c6 f3g5 c6d4", corners=corners)
                app.take_back(4)
                app.wait(2)
                self.assertEqual(uci(table.reader.undone), "g1f3 b8c6 f3g5 c6d4")
                self.assertEqual(app.new_words(), ["g1 b8 g5 d4"])
                self.assertIs(app.carry("g5 g1"), Pieces.NOTHING)
                self.assertIs(app.carry("d4 b8"), Pieces.TAKEBACK)
                self.assert_caught_up(table, app)

    def test_the_pieces_go_back_further_than_the_app(self):
        """The moves that the app still has are said again."""
        for undone, then in ((3, ""), (4, ""), (3, "f1e2")):
            with self.subTest(undone=undone, then=then):
                table, app = self.table_and_app("d2d3 " + GAME.replace("e2e4", "a7a6 e2e4"))
                moves = table.board.move_stack
                app.take_back(2, then)
                self.assertIs(app.put(after(uci(moves[: len(moves) - undone]))), Pieces.TAKEBACK)
                app.wait(1)
                self.assertEqual(app.make_all(), uci(moves[len(moves) - undone : -2]).split() + then.split())  # noqa: E203
                self.assert_caught_up(table, app)

    def test_taken_back_again_and_again(self):
        """While the pieces are on their way already."""
        table, app = self.table_and_app(GAME + " f1c4 g8f6")
        app.take_back(2)
        self.assertEqual(uci(table.reader.undone), "f1c4 g8f6")
        app.carry("c4 f1")
        app.take_back(1)
        self.assertEqual(uci(table.reader.undone), "b8c6 f1c4 g8f6")
        app.carry("f6 g8")
        app.take_back(1, "d2d4")
        self.assertEqual(uci(table.reader.undone), "g1f3 b8c6")
        app.wait(2)
        self.assertEqual(app.new_words()[-1], "f3 g1 c6 b8")
        app.carry("f3 g1")
        self.assertIs(app.carry("c6 b8"), Pieces.TAKEBACK)
        app.wait(1)
        self.assertEqual(app.make_all(), ["d2d4"])
        self.assert_caught_up(table, app)


class TestOtherMoves(AheadTestCase):
    """The app does not wait for the pieces but goes on."""

    def test_another_move_is_made_in_the_app(self):
        """One or several of them, one by one or all at once. They are said when the pieces are back."""
        for pictures in ("2 d2d4", "2/d2d4", "2/d2d4/e5d4", "2/d2d4 e5d4", "2/d2d4/e5d4/f1c4", "1 g8f6", "4/c2c4", "3/c7c5/b1c3"):
            for corners in (False, True):
                with self.subTest(pictures, corners=corners):
                    table, app = self.table_and_app(GAME, corners=corners)
                    first, *others = pictures.split("/")
                    moves_back, *then = first.split()
                    self.assertEqual(app.take_back(int(moves_back), " ".join(then)), [])
                    for moves in others:
                        self.assertEqual(app.play(moves), [])
                    app.wait(TAKEOVER_TIME)
                    earlier = table.reader.earlier
                    self.assertEqual(len(table.reader.undone), int(moves_back))
                    self.assertEqual(app.new_words()[-1], names_of(s for m in table.reader.undone for s in (m.to_square, m.from_square)))
                    self.assertIn(app.put(earlier.board_fen()), (Pieces.TAKEBACK, Pieces.NEW_GAME))
                    app.wait(1)
                    moves = then + " ".join(others).split()
                    self.assertEqual(app.new_words(), moves[:1])
                    self.assertEqual(app.make_all(), moves)
                    self.assert_caught_up(table, app)

    def test_the_pieces_are_put_as_the_phone_shows_them(self):
        """Piece by piece, without the way back."""
        for pictures, ways in (
            ("2/d2d4", ("f3 g1", "c6 b8", "d2 d4")),
            ("2/d2d4", ("d2 d4", "f3 g1", "c6 b8")),
            ("2/b1c3 g8f6", ("f3 g1", "b1 c3", "c6 b8", "g8 f6")),
            ("2/b1c3 g8f6", ("g8 f6", "b1 c3", "c6 b8", "f3 g1")),
        ):
            for corners in (False, True):
                with self.subTest(pictures, ways=ways, corners=corners):
                    table, app = self.table_and_app(GAME, corners=corners)
                    first, *others = pictures.split("/")
                    moves_back, *then = first.split()
                    app.take_back(int(moves_back), " ".join(then))
                    for moves in others:
                        app.play(moves)
                    for way in ways:
                        app.carry(way)
                    app.wait(3)
                    self.assertIsNone(table.reader.announced)
                    self.assert_caught_up(table, app)

    def test_the_moves_are_made_again(self):
        """All of them, or only the first. The next move of the player is not mistaken for something else."""
        for again, left in (("g1f3 b8c6", ""), ("g1f3", "b8c6")):
            for pause in (0.1, 2.0):
                with self.subTest(again=again, pause=pause):
                    table, app = self.table_and_app(GAME)
                    app.take_back(2)
                    app.wait(2)
                    self.assertEqual(app.new_words(), ["f3 g1 c6 b8"])
                    for move in again.split():
                        app.game.push_uci(move)
                        app.look()
                        app.wait(pause)
                    app.wait(1.5)
                    self.assertEqual(uci(table.reader.undone), left)
                    if left:
                        app.wait(TAKEOVER_TIME)
                        self.assertEqual(app.new_words()[-1], "c6 b8")
                        self.assertIs(app.carry("c6 b8"), Pieces.TAKEBACK)
                        self.assertEqual(app.play("g8f6"), ["g8f6"])
                    else:
                        self.assertEqual(app.make("f1c4"), [Pieces.OWN_MOVE])
                        self.assertEqual(app.new_words(), [])
                        self.assertEqual(uci(table.board.move_stack), GAME + " f1c4")

    def test_the_moves_are_made_again_without_a_word(self):
        """The lamps have only gone off, and the player moves at once."""
        for pause in (0.1, 1.0, 2.0):
            with self.subTest(pause=pause):
                table, app = self.table_and_app(GAME)
                app.take_back(2)
                app.play("g1f3 b8c6")
                app.wait(pause)
                self.assertEqual(app.make("f1c4"), [Pieces.OWN_MOVE])
                app.wait(0.5)
                app.game.push_uci("f1c4")
                self.assertEqual(app.play("g8f6"), ["g8f6"])
                app.make_all()
                self.assert_caught_up(table, app)

    def test_the_player_moves_from_there_at_once(self):
        """The hand puts one piece back while it makes the move, so nobody has ever seen the position before it."""
        table, app = self.table_and_app(GAME)
        app.take_back(2)
        table.put(after("e2e4 e7e5 b1c3"))
        app.look()
        found = []
        app.game.push_uci("b1c3")  # the app takes it
        table.now += 0.5
        app.look()
        for _ in range(30):
            app.wait(0.1)
            found.append(table.reader.found)
        self.assertEqual([what for what in found if what is not Pieces.NOTHING], [Pieces.OWN_MOVE])
        self.assert_caught_up(table, app)
        self.assertEqual(app.new_words(), [])
        self.assertEqual(app.play("b8c6"), ["b8c6"])


class TestMovesTakenBackByHand(AheadTestCase):
    """The app still has them, as far as one knows how it lights its lamps."""

    def test_the_move_is_said_again(self):
        table, app = self.table_and_app("e2e4")
        app.play("e7e5")
        app.play("g1f3")
        self.assertEqual(app.make_all(), ["e7e5", "g1f3"])  # by now it is clear that the app lights all differences
        app.new_words()
        self.assertEqual(app.play("b8c6"), ["b8c6"])
        app.make_all()
        app.new_words()
        self.assertIs(app.put(after("e2e4 e7e5")), Pieces.TAKEBACK)
        app.wait(1)
        self.assertEqual(app.new_words(), ["g1f3"])
        self.assertEqual(app.make_all(), ["g1f3", "b8c6"])
        self.assert_caught_up(table, app)

    def test_an_own_move_that_is_corrected_at_once(self):
        """The app has not taken it over yet. Nothing is said about the first one."""
        table, app = self.table_and_app("d2d4 d7d5")
        app.play("c2c4")
        app.play("e7e6")
        app.make_all()
        app.new_words()
        self.assertEqual(app.make("e2e3"), [Pieces.OWN_MOVE])
        self.assertIs(app.put(after("d2d4 d7d5 c2c4 e7e6")), Pieces.TAKEBACK)
        self.assertEqual(app.make("e2e4"), [Pieces.OWN_MOVE])
        self.assertIsNone(table.reader.passed_over)
        app.game.push_uci("e2e4")
        self.assertEqual(app.play("d5e4"), ["d5e4"])
        app.make_all()
        self.assert_caught_up(table, app)


class TestAMoveThatTheAppDoesNotTake(AheadTestCase):
    """The game is over there, or it is not the player's turn, or the move is not allowed."""

    def shown(self, table: Table, app: Mirror, own: str) -> list[str]:
        self.assertEqual(app.make(own)[0], Pieces.OWN_MOVE)
        app.wait(TAKEOVER_TIME + 1)
        return app.new_words()

    def test_its_squares_are_shown(self):
        for before, own, words in (("e2e4 e7e5", "g1f3", "f3 g1"), ("e2e4 d7d5", "e4d5", "d5 e4")):
            for corners in (False, True):
                with self.subTest(own=own, corners=corners):
                    table, app = self.table_and_app(before, corners=corners)
                    app.play("a2a3")
                    app.play("h7h6")  # now it is known how the app lights its lamps
                    app.make_all()
                    app.wait(1)
                    app.new_words()
                    self.assertEqual(self.shown(table, app, own), [words])
                    self.assertEqual(uci(table.reader.undone), own)
                    self.assertIs(app.put(app.game.board_fen()), Pieces.TAKEBACK)
                    app.wait(3)
                    self.assertEqual(app.new_words(), [])
                    self.assert_caught_up(table, app)

    def test_it_is_only_slow(self):
        table, app = self.table_and_app("e2e4 e7e5")
        app.play("a2a3")
        app.play("h7h6")
        app.make_all()
        app.wait(1)
        app.new_words()
        self.assertEqual(self.shown(table, app, "g1f3"), ["f3 g1"])
        app.game.push_uci("g1f3")
        self.assertEqual(app.play("b8c6"), ["b8c6"])
        self.assertEqual(app.make("b8c6"), [Pieces.APP_MOVE])
        self.assert_caught_up(table, app)

    def test_an_app_that_repeats_the_last_move(self):
        """As long as it is not known to light all differences, nothing is said about that."""
        table = Table()
        for own, answer in (("e2e4", "e7e5"), ("g1f3", "b8c6"), ("f1c4", "g8f6")):
            table.make(own)
            self.assertIsNone(table.light(f"{own[:2]} {own[2:]}"))
            self.assertEqual(table.wait(TAKEOVER_TIME + 2), [])
            reading = table.light(f"{answer[:2]} {answer[2:]}")
            self.assertEqual(reading.move.uci() if reading else "", answer)
            table.make(answer)
            self.assertEqual(table.wait(TAKEOVER_TIME + 2), [])

    def test_an_app_that_lights_the_last_move_as_well(self):
        """When it is ahead it looks like one that lights all differences. The next lamps tell that it is not."""
        for own, answer in (("d2d4", "g8f6"), ("f1c4", "f8c5")):
            for corners in (False, True):
                with self.subTest(own=own, corners=corners):
                    table = Table(corners=corners)
                    table.make("e2e4")
                    self.assertEqual(table.light("e7 e5").move.uci(), "e7e5")
                    self.assertIsNone(table.light("e7 e5 g1 f3"))
                    self.assertEqual(table.make("e7e5"), [Pieces.APP_MOVE])
                    self.assertEqual([reading.move.uci() for reading in table.wait(1)], ["g1f3"])
                    self.assertEqual(table.make("g1f3"), [Pieces.APP_MOVE])
                    for move, lamps in (("b8c6", "g1 f3 b8 c6"), (answer, f"{own[:2]} {own[2:]} {answer[:2]} {answer[2:]}")):
                        table.light("")
                        table.wait(2)
                        if move == answer:
                            self.assertEqual(table.make(own), [Pieces.OWN_MOVE])
                        said = [table.light(lamps), *table.wait(3)]
                        self.assertEqual([r.move.uci() if r.move else names_of(r.squares) for r in said if r], [move])
                        self.assertEqual(table.make(move), [Pieces.APP_MOVE])


class TestUnclearLamps(AheadTestCase):
    """Lamps that can mean more than one thing."""

    def test_a_bishop_on_a_wrong_square_that_is_lifted_again(self):
        """The app shows where it belongs. That is no move of the app to the square on which it stood."""
        table = Table("4k3/pppppppp/8/8/8/8/PP1P1PPP/2B1K3 w - - 0 1", corners=True)
        app = Mirror(table)
        app.look()
        pieces = table.reader.pieces.copy()
        bishop = pieces.remove_piece_at(chess.C1)
        app.put(pieces.board_fen())
        for wrong in (chess.B3, chess.C3):
            pieces.set_piece_at(wrong, bishop)
            app.put(pieces.board_fen())
            app.wait(3)
            pieces.remove_piece_at(wrong)
            app.put(pieces.board_fen())
            app.wait(1)
        pieces.set_piece_at(chess.C1, bishop)
        app.put(pieces.board_fen())
        app.wait(3)
        self.assertEqual([words for words in app.new_words() if " " not in words], [])  # squares, but no move
        self.assertIsNone(table.reader.announced)
        self.assertEqual(app.play("d2d3"), ["d2d3"])

    def test_the_last_two_moves_in_the_app(self):
        """Its own piece may go back as well, but then most apps do not light the last move of the player with it."""
        for board, kind in zip(ALL_BOARDS, (Mirror, Mirror, Listener)):
            for own, words in (("f1c4", "c6 b8 c4 f1"), ("f3e5", "c6 b8 e5 f3")):
                with self.subTest(board=board, own=own):
                    table, app = self.table_and_app("e2e4", board=board, kind=kind)
                    app.quick_hand = True  # so nothing tells yet that all differences are lit
                    for answer, move in (("e7e5", "g1f3"), ("b8c6", own)):
                        self.assertEqual(app.play(answer), [answer])
                        self.assertEqual(app.make(answer), [Pieces.APP_MOVE])
                        app.wait(2)
                        app.make_own(move)
                    self.assertEqual(app.take_back(2, pause=3), [words])
                    self.assertEqual(uci(table.reader.undone), "b8c6 " + own)
                    app.lift(own[2:])
                    self.assertIs(app.put(app.game.board_fen()), Pieces.TAKEBACK)
                    self.assertEqual(app.play("d7d6"), ["d7d6"])

    def test_an_app_that_lights_the_last_move_with_its_own(self):
        """If it is known to do that, its piece goes back."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table = Table(corners=corners)
                for own, answer in (("g1f3", "g8f6"), ("b1c3", "f6g8")):
                    table.make(own)
                    table.wait(1)
                    reading = table.light(f"{own[:2]} {own[2:]} {answer[:2]} {answer[2:]}")
                    self.assertEqual(reading and reading.move, chess.Move.from_uci(answer))
                    table.make(answer)
                    table.light("")

    def test_one_square_of_the_move_after_the_other(self):
        """If the last move had been taken back, a Pegasus would only have to light the square that it has left.

        But that is also where the piece of the app goes to.
        """
        table = Table("1nbqk3/8/1N6/8/8/2n5/8/4K3 b - - 0 1", pegasus=True)
        self.assertEqual(self.in_turns(table, "c3a4"), ["c3a4"])
        self.assertEqual(table.make("c3a4"), [Pieces.APP_MOVE])
        table.light("")
        self.assertEqual(table.make("b6c8"), [Pieces.OWN_MOVE])
        table.wait(1)
        self.assertEqual(self.in_turns(table, "d8b6"), ["d8b6"])
        self.assertEqual(table.make("d8b6"), [Pieces.APP_MOVE])

    def in_turns(self, table: Table, move: str) -> list[str]:
        """The app lights the two squares of its move in turns. Returns what the reader says to that."""
        said = []
        for square in (move[:2], move[2:]) * 3:
            said += [table.light(square), *table.wait(0.5)]
        return [reading.move.uci() if reading.move else names_of(reading.squares) for reading in said if reading]

    def test_a_king_that_comes_back_on_another_way(self):
        """The pieces of the app stand as they did three moves before, but no move was taken back."""
        fen = "8/6k1/7p/1N2K2P/8/8/1P6/2n5 b - - 0 1"
        for first, then in (("h8g8", "d4e5 g8g7"), ("h8g8 d4e5", "g8g7")):
            for corners in (False, True):
                with self.subTest(first=first, corners=corners):
                    table, app = self.table_and_app("g7h8 e5d4", fen, corners)
                    app.play(first)
                    self.assertEqual(app.make_all(1), ["h8g8"])
                    app.play(then)
                    self.assertEqual(table.reader.undone, [])
                    self.assertEqual(app.make_all(), ["d4e5", "g8g7"])
                    self.assert_caught_up(table, app)


class TestWholeGames(AheadTestCase):
    """The player takes moves back on the phone, now and then, and goes on there or on the board."""

    def play(self, seed: int, corners: bool) -> tuple[int, int]:
        """One game with 50 moves. The hand does what the reader says.

        Returns how often moves were taken back, and how often a look at the phone was needed after that.
        """
        chance = random.Random(seed)
        table, app = self.table_and_app(corners=corners)
        undone = helpless = 0
        while len(app.game.move_stack) < 50 and not app.game.is_game_over():
            if len(app.game.move_stack) > 6 and chance.random() < 0.4:
                undone += 1
                app.take_back(chance.choice([1, 2, 2, 3, 4]))
                app.wait(chance.choice([0, 1, 5]))
            for _ in range(chance.choice([1, 1, 2, 3])):
                if not app.game.is_game_over():
                    app.game.push(chance.choice(list(app.game.legal_moves)))
                    app.look()
                    app.wait(chance.choice([0.1, 0.5, 2]))
            app.wait(TAKEOVER_TIME)
            app.new_words()
            if table.reader.earlier is not None:
                app.put((table.reader.earlier if chance.random() < 0.7 else app.game).board_fen())
            app.make_all()
            if table.reader.pieces.board_fen() != app.game.board_fen():
                helpless += 1
                app.put(app.game.board_fen())
            app.wait(2)
            self.assertEqual((table.reader.undone, table.reader.announced), ([], None))
        return undone, helpless

    def test_games(self):
        for corners in (False, True):
            undone, helpless = map(sum, zip(*(self.play(seed, corners) for seed in range(12))))
            self.assertGreater(undone, 100)
            self.assertLess(helpless, 5, f"of {undone}, corners={corners}")


if __name__ == "__main__":
    unittest.main()
