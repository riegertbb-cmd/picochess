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
from copy import deepcopy
from unittest import mock

import chess

from appboard.emulation import Lights
from appboard.moves import (
    MOST_WAYS,
    LampReader,
    Line,
    Pieces,
    Reading,
    changed_squares,
    placements_during,
    position_after,
)
from tests import appboard_records
from tests.appboard_table import AheadTestCase, Mirror, Table, after, line_of, names_of, squares

CASTLING = "r3k2r/pppqpppp/2npbn2/8/8/2NPBN2/PPPQPPPP/R3K2R w KQkq - 0 1"
CASTLES = chess.Move.from_uci("e1g1")


class TestRecords(AheadTestCase):
    """What real apps have shown."""

    def play(self, record: str) -> tuple[list[str], LampReader]:
        """Return what the reader says to a record, and the reader."""
        reader = LampReader()
        now, readings = 0.0, [reader.look(0.0)]
        for when, kind, what in appboard_records.events(record):
            while now + 0.1 < when:
                now += 0.1
                readings.append(reader.look(now))
            now = when
            if kind == "lamps":
                reader.set_lights(Lights(squares(what)), now)
            else:
                reader.set_pieces(what, now)
            readings.append(reader.look(now))
        for _ in range(50):
            now += 0.1
            readings.append(reader.look(now))
        said = [r.move.uci() if r.move else names_of(r.squares) for r in readings if r]
        return said, reader

    def test_white_pawn(self):
        """All moves are made on the phone, faster than on the board."""
        said, reader = self.play(appboard_records.WHITE_PAWN)
        self.assertEqual(said, "e2e4 e7e5 f1c4 g8f6 d2d3 f8c5 g1f3 e8g8".split())
        self.assertEqual(str(Line(reader.wanted.ways[:1])), "e8g8 f3e5 f8e8 c4f7 g8f8")

    def test_the_rest_of_the_moves_of_white_pawn(self):
        """What the board has missed can be made up for, one move after the other."""
        _said, reader = self.play(appboard_records.WHITE_PAWN)
        table = Table()
        table.reader, table.now = reader, 1000.0
        app = Mirror(table)
        for uci in "e8g8 f3e5 f8e8 c4f7 g8f8".split():
            app.game.push_uci(uci)
        self.assertEqual(app.make_all(), "e8g8 f3e5 f8e8 c4f7 g8f8".split())
        self.assertEqual(app.new_words(), "f3e5 f8e8 c4f7 g8f8".split())
        self.assertEqual(reader.board.fen(), app.game.fen())

    def test_white_pawn_with_moves_on_the_board(self):
        said, reader = self.play(appboard_records.WHITE_PAWN_WITH_BLACK)
        self.assertEqual(
            said,
            "d2d4 b1c3 e2e3 g1f3 h2h3 d1f3 f1b5 e5d4 b5c6 b7c6 e3d4 d8e7 c1e3 a8b8 e1g1 b8b2 c3a4 b2c2 a1b1 c2a2".split(),
        )
        self.assertEqual(str(reader.wanted), "c2a2 b1b8 e8d7 a4c5 d7d6 e3f4")

    def test_the_app_of_chessnut(self):
        """It lights the player's own moves for a while. They are never said, nor taken for a move back."""
        said, reader = self.play(appboard_records.CHESSNUT)
        self.assertEqual(said[:5], "e7e5 g8f6 f6e4 d7d5 f7f6".split())
        # Then the board got a capture and a recapture that the app did not have. They have to go back first.
        self.assertEqual([set(squares(words)) for words in said[5:]], [set(squares("f7 f6 e4 c3")), set(squares("e4 c3 b1"))])
        self.assertEqual([move.uci() for move in reader.board.move_stack][-3:], "f3e5 e4c3 b1c3".split())
        self.assertEqual([move.uci() for move in reader.undone], ["e4c3", "b1c3"])
        table = Table()
        table.reader, table.now = reader, 1000.0
        app = Mirror(table)
        app.game = reader.board.copy()
        app.game.pop()
        app.game.pop()
        app.game.push_uci("f7f6")
        self.assertIs(app.put(reader.earlier.board_fen()), Pieces.TAKEBACK)
        app.wait(1)
        self.assertEqual(app.new_words(), ["f7f6"])
        self.assertEqual(app.make("f7f6"), [Pieces.APP_MOVE])

    def test_white_pawn_far_ahead(self):
        """The app was more than 50 half-moves ahead, and every one of them can still be made up for."""
        said, reader = self.play(appboard_records.WHITE_PAWN_FAR_AHEAD)
        self.assertEqual(said.pop(), "d5d6")
        for number, uci in ((28, "d1d4"), (34, "a1d1"), (44, "d4d5")):  # the player has made these on the board
            said.insert(number, uci)
        self.assertEqual([move.uci() for move in reader.board.move_stack], said)
        ways = reader.wanted.ways
        self.assertEqual([len(way) for way in ways], [54, 54, 56, 56])
        for number, way in enumerate(ways):
            with self.subTest(way=number):
                table = Table()
                table.reader, table.now = deepcopy(reader), 1000.0
                app = Mirror(table)
                moves = [step.move.uci() for step in way]
                for uci in moves:
                    app.game.push_uci(uci)
                self.assertEqual(app.make_all(), moves)
                self.assertEqual(app.new_words(), moves[1:])
                self.assert_caught_up(table, app)

    def test_the_app_of_chessnut_castles(self):
        said, reader = self.play(appboard_records.CHESSNUT_CASTLES)
        self.assertEqual(said, ["b8 e7 c6 e5 c4 e4 f3 e2 f1 g1", "e2e4", "g1f3", "b1c3", "f1c4", "e1g1"])
        self.assertIsNone(reader.announced)  # the lamps have gone out
        for placement in placements_during(reader.board, CASTLES):  # and yet the hand makes the move
            reader.set_pieces(placement, 1000.0)
        self.assertEqual(reader.board.peek(), CASTLES)
        self.assertEqual(changed_squares(reader.board, reader.pieces), 0)


class TestAnAppThatIsAhead(AheadTestCase):
    """More than one move is missing on the board."""

    def test_the_missing_moves_are_said_one_after_the_other(self):
        for name, fen, before, pictures in (
            ("moves of different pieces", "", "", "e2e4/e7e5/g1f3/b8c6/f1c4"),
            ("two at once", "", "e2e4", "e7e5 g1f3/b8c6"),
            ("a capture and the recapture at once", "", "e2e4 d7d5", "e4d5 d8d5/b1c3/d5a5"),
            ("a capture and the recapture", "", "e2e4 d7d5", "e4d5/d8d5/b1c3/d5a5"),
            ("the same pieces again and again", "", "", "g1f3/b8c6/f3g5/c6e5/g5h7/h8h7"),
            ("castling", CASTLING, "", "e1g1/e8c8/h2h3"),
            ("castling of both at once", CASTLING, "", "e1g1 e8c8/h2h3"),
            ("en passant", "4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1", "", "d7d5/e5d6/e8d7"),
            ("a promotion", "7k/P7/8/8/8/8/8/K7 w - - 0 1", "", "a7a8q h8g7/a8a7/g7g6"),
        ):
            for corners in (False, True):
                with self.subTest(name, corners=corners):
                    table, app = self.table_and_app(before, fen, corners)
                    said = [words for moves in pictures.split("/") for words in app.play(moves)]
                    self.assertEqual(len(said), 1)  # the next one is said when this one stands on the board
                    said += app.make_all()[:0] + app.new_words()
                    self.assertEqual(said, pictures.replace("/", " ").split())
                    self.assert_caught_up(table, app)

    def test_when_the_next_move_is_said(self):
        """At once if the lamps have shown it already. If they are off, the app has to show first that it wants it."""
        for lamps_on in (True, False):
            with self.subTest(lamps_on=lamps_on):
                table, app = self.table_and_app("e2e4")
                self.assertEqual(app.play("e7e5"), ["e7e5"])
                self.assertEqual(app.play("g1f3"), [])
                if not lamps_on:
                    table.light("")
                self.assertEqual(table.make("e7e5"), [Pieces.APP_MOVE])  # the app has not seen it yet
                app.hear([table.reader.look(table.now)])
                self.assertEqual(app.new_words(), ["g1f3"] if lamps_on else [])
                self.assertEqual(table.reader.announced is not None, lamps_on)
                self.assertTrue(table.reader.wanted)
                app.look()
                self.assertEqual(app.new_words(), [] if lamps_on else ["g1f3"])
                self.assertEqual(table.reader.announced.uci(), "g1f3")

    def test_moves_that_lead_back_are_left_out(self):
        table, app = self.table_and_app("e2e4 e7e5")
        self.assertEqual([app.play(uci) for uci in ("g1f3", "g8f6", "f3g1", "f6g8")], [["g1f3"], [], [], []])
        app.wait(2)  # nothing is lit: the board is right as it is
        self.assertIsNone(table.reader.announced)
        self.assertEqual(app.play("d2d4"), ["d2d4"])
        self.assertEqual(app.make("d2d4"), [Pieces.APP_MOVE])
        self.assert_caught_up(table, app)

    def test_the_app_takes_moves_back(self):
        for moves_back, line in ((1, "e7e5 g1f3"), (2, "e7e5"), (3, "")):
            with self.subTest(moves_back=moves_back):
                table, app = self.table_and_app("e2e4")
                for uci in ("e7e5", "g1f3", "b8c6"):
                    app.play(uci)
                for _ in range(moves_back):
                    app.game.pop()
                    self.assertEqual(app.play(""), [])
                app.wait(1)
                self.assertEqual(str(table.reader.wanted), line)
                self.assertEqual(app.play("d7d6" if app.game.turn == chess.BLACK else "d2d4"), [] if line else ["d7d6"])
                app.make_all()
                self.assert_caught_up(table, app)

    def test_the_move_that_was_said_is_taken_back(self):
        """In the app, and another one is made instead, at once or later."""
        for pause in (False, True):
            with self.subTest(pause=pause):
                table, app = self.table_and_app("e2e4")
                self.assertEqual(app.play("e7e5"), ["e7e5"])
                app.game.pop()
                if pause:
                    self.assertEqual(app.play(""), [])
                self.assertEqual(app.play("c7c5"), ["c7c5"])
                self.assertEqual(app.make("c7c5"), [Pieces.APP_MOVE])
                self.assert_caught_up(table, app)

    def test_a_move_is_taken_back_after_it_was_made(self):
        """The board stands where the app was. The lamps show the way back, not a move."""
        table, app = self.table_and_app("e2e4")
        app.play("e7e5")
        app.make_all()
        app.game.pop()
        app.game.push_uci("c7c5")
        app.new_words()
        self.assertEqual(app.play(""), [])
        app.wait(3)
        self.assertEqual(app.new_words(), ["e5 e7"])  # what comes after that is said later
        self.assertIs(app.put(after("e2e4")), Pieces.TAKEBACK)
        app.wait(1)
        self.assertEqual(app.new_words(), ["c7c5"])
        self.assertEqual(app.make("c7c5"), [Pieces.APP_MOVE])
        self.assert_caught_up(table, app)

    def test_two_moves_are_taken_back_after_they_were_made(self):
        """The player's own and the answer. That is no move of a piece that goes back to where it was."""
        pieces = CASTLING.split()[0]
        for name, first in (
            ("the own piece is put back first", pieces.replace("r3k2r/", "1r2k2r/")),
            ("the other piece first", pieces.replace("/R3K2R", "/R3K1R1")),
        ):
            for corners in (False, True):
                with self.subTest(name, corners=corners):
                    table, app = self.table_and_app(fen=CASTLING, corners=corners)
                    app.make("h1g1")
                    self.assertEqual(app.play("h1g1 a8b8"), ["a8b8"])
                    app.make("a8b8")
                    app.game.pop()
                    app.game.pop()
                    self.assertEqual(app.play(""), [])
                    app.wait(3)
                    self.assertEqual([set(squares(words)) for words in app.new_words()], [set(squares("a8 b8 g1 h1"))])
                    self.assertIs(app.put(first), Pieces.NOTHING)
                    app.wait(1)
                    self.assertEqual(app.new_words(), [])
                    self.assertIs(app.put(pieces), Pieces.TAKEBACK)
                    app.wait(3)
                    self.assertEqual(app.new_words(), [])
                    self.assertEqual(app.make("e1g1")[0], Pieces.OWN_MOVE)  # the rook has never moved
                    self.assertEqual(app.play("e1g1 e8c8"), ["e8c8"])
                    app.make("e8c8")
                    self.assert_caught_up(table, app)

    def test_the_hand_tells_what_the_lamps_mean(self):
        """There are two ways to understand them. Once the hand has begun with a move, only one of them is left."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app(
                    fen="r1b1k2r/pp1p1ppp/5n2/4p3/1b1PP3/1Q3N2/PP1BKPPP/RNq4R b kq - 1 1", corners=corners
                )
                app.play_and_make("h7h6 a2a3")  # now it is known how the app lights its lamps
                app.wait(2)
                self.assertEqual(app.play("c1h1 d2b4"), [])  # or b4d2 and h1c1
                self.assertEqual(app.make("c1h1"), [Pieces.APP_MOVE])
                self.assertEqual(app.new_words(), ["c1h1", "d2b4"])
                app.make("d2b4")
                self.assert_caught_up(table, app)

    def test_a_piece_that_goes_back_to_where_it_was(self):
        """The same lamps are a move of the app if it is the app's turn and it lights the last move as well."""
        table, app = self.table_and_app("g1f3")
        self.assertEqual(app.play("g8f6"), ["g8f6"])
        app.make("g8f6")
        table.make("b1c3")
        app.hear([table.light("b1 c3 f6 g8")])
        self.assertEqual(app.new_words(), ["f6g8"])

    def test_an_app_that_has_another_game_when_it_connects(self):
        """Nobody can tell the moves that have led there. So only the squares are shown."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app(corners=corners)
                self.assertEqual(app.play("e2e4 e7e5 g1f3 b8c6 f1b5 a7a6"), [])
                app.wait(5)
                (words,) = app.new_words()
                self.assertLessEqual(set(squares("a7 e2 f1 g1 b8")), set(squares(words)))
                self.assertFalse(table.reader.wanted)

    def test_a_search_comes_to_an_end(self):
        """PicoChess does nothing else meanwhile. What was not found by then is shown as squares."""
        for limit in ("MOST_FOUND", "MOST_TRIED"):
            for most, said in ((0, ["e2 e4 e5 e7"]), (10000, ["e2e4"])):
                with self.subTest(limit=limit, most=most), mock.patch("appboard.moves." + limit, most):
                    _table, app = self.table_and_app()
                    self.assertEqual(app.play("e2e4 e7e5", pause=3), said)

    def test_the_searches_of_one_look_share_the_limit(self):
        """There are several of them, above all when a pawn may have become anything."""
        chance, look, most = random.Random(3), LampReader.look, 0

        def counted(reader: LampReader, now: float) -> Reading | None:
            nonlocal most
            made.reset_mock()
            reading = look(reader, now)
            most = max(most, made.call_count)
            return reading

        with (
            mock.patch("appboard.moves.MOST_TRIED", 100),
            mock.patch("appboard.moves.position_after", wraps=position_after) as made,
            mock.patch.object(LampReader, "look", counted),
        ):
            _table, app = self.table_and_app(fen="7k/PP4PP/8/8/8/8/pp4pp/7K w - - 0 1")
            for _ in range(14):
                app.game.push(chance.choice(list(app.game.legal_moves)))
                app.look()
                app.wait(1)
        self.assertLess(20, most)
        self.assertLessEqual(most, 100)

    def test_lamps_without_a_meaning(self):
        table = Table("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        table.light(names_of(chess.SQUARES))
        self.assertEqual([reading.move for reading in table.wait(5)], [None])

    def test_a_certain_move_before_uncertain_ones(self):
        """Lamps on the corners do not tell if a pawn went one step or two when the squares around are lit as well."""
        for most_ways in (1, MOST_WAYS):
            with self.subTest(most_ways=most_ways), mock.patch("appboard.moves.MOST_WAYS", most_ways):
                table, app = self.table_and_app("a2a3 g8f6", corners=True)
                self.assertEqual([app.play(uci) for uci in ("b2b3", "e7e5", "e2e4")], [["b2b3"], [], []])
                self.assertEqual(len(table.reader.wanted.ways), min(most_ways, 2))
                self.assertEqual(app.make("b2b3"), [Pieces.APP_MOVE])
                self.assertEqual(app.new_words(), ["e7e5"])

    def test_an_uncertain_move(self):
        """The clock shows the squares of the moves that may be meant. The player sees on the phone which one it is."""
        table, app = self.table_and_app("a2a3 g8f6 b2b3", corners=True)
        for uci in ("e7e5", "e2e4", "f6e4"):
            app.play(uci)
        app.make("e7e5")
        app.wait(3)
        self.assertEqual(app.new_words(), ["e2 e3 e4"])
        self.assertIsNone(table.reader.announced)
        self.assertEqual(app.make("e2e4"), [Pieces.APP_MOVE])
        self.assertEqual(app.new_words(), ["e2e4", "f6e4"])  # the first when the pawn was lifted, that made it clear
        self.assertEqual(app.make_all(), ["f6e4"])
        self.assert_caught_up(table, app)

    def test_what_a_pawn_has_become(self):
        """It is said to be a queen, until the moves after it tell that it is not. The player sees on the phone what it is."""
        for name, fen, pictures, said in (
            ("a queen would give check", "7k/P7/8/8/8/8/8/K7 w - - 0 1", "a7a8n/h8g8", "a7a8q a7a8n h8g8"),
            ("a queen does not jump", "8/P6k/8/8/8/8/8/K7 w - - 0 1", "a7a8n/h7g6/a8b6", "a7a8q a7a8n h7g6 a8b6"),
            ("a queen would be stalemate", "8/k1P5/2K5/8/8/8/8/8 w - - 0 1", "c7c8r/a7a6", "c7c8q c7c8r a7a6"),
            ("both moves at once", "8/k1P5/2K5/8/8/8/8/8 w - - 0 1", "c7c8r a7a6/c8b8", "c7c8r a7a6 c8b8"),
            ("nothing tells", "7k/P7/8/8/8/8/8/K7 w - - 0 1", "a7a8r/h8g7/a8a7/g7f6", "a7a8q h8g7 a8a7 g7f6"),
            (
                "the moves after it would be others with a queen",
                "1rb3nr/Rppk1p1p/4p1pQ/8/8/2p1BPPP/1P2P2R/4KBN1 b - - 3 13",
                "c3b2/a7b7/b2b1n/b7b8",
                "c3b2 a7b7 b2b1q b7b8",
            ),
        ):
            with self.subTest(name):
                table, app = self.table_and_app(fen=fen)
                words = [word for moves in pictures.split("/") for word in app.play(moves)]
                for uci in pictures.replace("/", " ").split():
                    app.make(uci)
                    app.wait(1)
                self.assertEqual(words + app.new_words(), said.split())
                self.assert_caught_up(table, app)

    def test_the_line_as_text(self):
        start = chess.Board()
        self.assertEqual(str(line_of(start, "e2e4 e7e5")), "e2e4 e7e5")
        self.assertEqual(str(line_of(start, "e2e4", "")), "e2e4 or nothing")
        self.assertEqual(str(line_of(start, "a2a3", "b2b3", "c2c3", "d2d3")), "a2a3 or b2b3 or c2c3 or ...")
        self.assertEqual(str(Line()), "")

    def test_the_new_piece_goes_back_and_forth(self):
        """The hand looks at the phone for what a pawn has become, not at a later move over the same squares."""
        for piece in "qr":
            with self.subTest(piece=piece):
                table, app = self.table_and_app(fen="7k/1P6/8/8/8/8/6K1/8 w - - 0 1")
                app.play(f"b7b8{piece} h8h7 b8b7 h7h8 b7b8 h8h7", pause=3)
                self.assertEqual(app.make_all(most=20), [f"b7b8{piece}", "h8h7"])
                self.assert_caught_up(table, app)


class TestTheHandWhileTheAppIsAhead(AheadTestCase):
    """Slips, pieces in the hand, and moves that come too early."""

    def test_a_wrong_square(self):
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app("e2e4", corners=corners)
                app.play("e7e5")
                app.play("g1f3")
                app.new_words()
                self.assertEqual(app.make("e7e6"), [Pieces.OWN_MOVE])
                app.wait(1)
                self.assertEqual(app.put(after("e2e4 e7e5")), Pieces.APP_MOVE)
                self.assertEqual(app.make_all(), ["g1f3"])
                self.assertEqual(app.new_words(), ["g1f3"])
                self.assert_caught_up(table, app)

    def test_a_wrong_first_move_that_is_taken_back(self):
        """The pieces stand in the starting position again, but this is no new game."""
        table, app = self.table_and_app()
        self.assertEqual(app.play("e2e4"), ["e2e4"])
        self.assertEqual(app.play("e7e5"), [])
        self.assertEqual(app.make("e2e3"), [Pieces.OWN_MOVE])
        app.wait(3)
        self.assertEqual([set(squares(words)) for words in app.new_words()], [set(squares("e3 e4"))])
        self.assertIs(app.put(chess.STARTING_BOARD_FEN), Pieces.TAKEBACK)
        app.wait(1)
        self.assertEqual(app.new_words(), ["e2e4"])
        self.assertEqual(app.make_all(), ["e2e4", "e7e5"])
        self.assert_caught_up(table, app)

    def test_a_new_game_ends_the_old_one(self):
        table, app = self.table_and_app("e2e4 e7e5")
        app.play("g1f3")
        app.play("b8c6")
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)
        self.assertFalse(table.reader.wanted)
        app = Mirror(table)
        self.assertEqual(app.play("d2d4"), ["d2d4"])

    def test_the_rook_castles_first(self):
        table, app = self.table_and_app(fen=CASTLING)
        self.assertEqual(app.play("e1g1"), ["e1g1"])
        self.assertEqual(app.play("a7a6"), [])
        self.assertEqual(app.make("h1f1"), [Pieces.OWN_MOVE])
        self.assertIs(app.put(after("e1g1", CASTLING)), Pieces.APP_MOVE)
        self.assertEqual(app.make_all(), ["a7a6"])
        self.assert_caught_up(table, app)

    def test_the_answer_is_made_before_the_move(self):
        """The player knows the app's move and answers first. The app's move is said again."""
        table, app = self.table_and_app("e2e4")
        self.assertEqual(app.play("e7e5"), ["e7e5"])
        self.assertIs(app.put("rnbqkbnr/pppppppp/8/8/4P3/5N2/PPPP1PPP/RNBQKB1R"), Pieces.OTHER)
        app.wait(1)
        self.assertEqual(app.new_words(), ["e7e5"])
        app.game.push_uci("g1f3")
        self.assertIs(app.put(after("e2e4 e7e5 g1f3")), Pieces.OWN_MOVE)
        app.wait(1)
        self.assertEqual(app.new_words(), [])
        self.assert_caught_up(table, app)
        self.assertEqual([move.uci() for move in table.board.move_stack], ["e2e4", "e7e5", "g1f3"])

    def test_the_app_goes_on_while_a_piece_is_in_the_hand(self):
        table, app = self.table_and_app("e2e4")
        app.play("e7e5")
        in_hand = table.reader.pieces.copy()
        in_hand.remove_piece_at(chess.E7)
        self.assertIs(app.put(in_hand.board_fen()), Pieces.NOTHING)
        self.assertEqual(app.play("g1f3") + app.play("b8c6"), [])
        self.assertIs(app.put(after("e2e4 e7e5")), Pieces.APP_MOVE)
        app.wait(1)
        self.assertEqual(app.new_words(), ["g1f3"])
        self.assertEqual(app.make_all(), ["g1f3", "b8c6"])
        self.assert_caught_up(table, app)

    def test_the_app_goes_on_before_it_has_seen_the_last_move(self):
        """Its lamps are about the pieces before that move then, and still the next one is said at once."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app("e2e4", corners=corners)
                app.play("e7e5")
                app.play("g1f3")
                self.assertEqual(app.make_all(), ["e7e5", "g1f3"])
                app.new_words()
                self.assertEqual(app.play("b8c6"), ["b8c6"])
                seen = table.reader.pieces
                self.assertEqual(table.make("b8c6"), [Pieces.APP_MOVE])
                for move, words in (("f1c4", ["f1c4"]), ("g8f6", []), ("d2d3", [])):
                    app.game.push_uci(move)
                    table.now += 0.2
                    lamps = chess.scan_forward(changed_squares(app.game, seen))
                    app.hear([table.light(names_of(lamps))])
                    self.assertEqual(app.new_words(), words)
                app.look()
                self.assertEqual(app.make_all(), ["f1c4", "g8f6", "d2d3"])
                self.assert_caught_up(table, app)

    def test_a_move_that_is_not_understood_before_the_other_one_is_made(self):
        """The reader is wrong about whose turn it is. Once the first move is made it has only one left to look at."""
        for corners in (False, True):
            with self.subTest(corners=corners):
                table, app = self.table_and_app(fen="4k3/p6p/8/5n2/4P3/8/P7/2R1K3 w - - 0 1", corners=corners)
                app.play("a2a3 a7a6")
                self.assertEqual(app.make_all(), ["a2a3", "a7a6"])
                app.new_words()
                self.assertEqual(app.play("c1d1"), ["c1d1"])
                app.game.turn = chess.WHITE
                self.assertEqual(app.play("e4f5"), [])
                self.assertEqual(app.make("c1d1"), [Pieces.APP_MOVE])
                app.wait(0.5)
                self.assertEqual(app.new_words(), ["e4f5"])
                self.assertEqual(app.make_all(), ["e4f5"])
                self.assert_caught_up(table, app)

    def test_all_pieces_are_put_where_the_app_has_them(self):
        """Not move by move. Once they are at rest, the board has caught up."""
        table, app = self.table_and_app("e2e4")
        for uci in ("e7e5", "g1f3", "b8c6"):
            app.play(uci)
        app.new_words()
        self.assertIs(app.put(app.game.board_fen()), Pieces.OTHER)
        app.wait(1)
        self.assertEqual(app.new_words(), [])
        self.assert_caught_up(table, app)
        self.assertEqual([move.uci() for move in table.board.move_stack], ["e2e4", "e7e5", "g1f3", "b8c6"])

    def test_own_moves_that_the_app_takes_over_late(self):
        """Until then their squares are lit. That is no move of the app, and nobody wants them back."""
        for pause in (False, True):  # some apps are dark for a moment before the answer
            for corners in (False, True):
                with self.subTest(pause=pause, corners=corners):
                    table, app = self.table_and_app(corners=corners)
                    for own, answer in (
                        ("e2e4", "d7d5"),
                        ("e4d5", "d8d5"),
                        ("g1f3", "c8g4"),
                        ("f1e2", "b8c6"),
                        ("e1g1", "e8c8"),
                        ("f3g5", "g4e2"),
                        ("d1e2", "d5g5"),
                    ):
                        self.assertEqual(app.make(own), [Pieces.OWN_MOVE])
                        app.wait(1.2)
                        self.assertEqual(app.new_words(), [])
                        app.game.push_uci(own)
                        if pause:
                            app.look()
                            app.wait(0.2)
                        self.assertEqual(app.play(answer), [answer])
                        self.assertEqual(app.make(answer)[0], Pieces.APP_MOVE)
                        self.assertEqual(app.new_words(), [])
                        self.assert_caught_up(table, app)

    def test_a_piece_that_is_touched_after_a_slow_move(self):
        """The first lamp of a lifted pawn and the last one of the app's move are not the two halves of a move."""
        for hold in (0.3, 1.6, 2.5):
            for pause in (0.1, 0.6, 1.4):
                with self.subTest(hold=hold, pause=pause):
                    table, app = self.table_and_app("e2e4 e7e5 g1f3 b8c6")
                    app.late = 0.1
                    self.assertEqual(app.play("f3e5"), ["f3e5"])
                    self.assertIs(app.put("r1bqkbnr/pppp1ppp/2n5/8/4P3/5N2/PPPP1PPP/RNBQKB1R"), Pieces.NOTHING)
                    self.assertIs(app.put("r1bqkbnr/pppp1ppp/2n5/8/4P3/8/PPPP1PPP/RNBQKB1R"), Pieces.NOTHING)
                    app.wait(hold)
                    self.assertIs(app.put(app.game.board_fen()), Pieces.APP_MOVE)
                    app.wait(pause)
                    table.lift("f7")
                    table.now += 0.2
                    lamp_of_the_pawn = names_of([chess.F7])
                    self.assertIs(table.put(app.game.board_fen()), Pieces.NOTHING)
                    app.hear([table.light(lamp_of_the_pawn)])
                    app.wait(0.2)
                    app.look()
                    app.wait(3)
                    self.assertEqual(app.new_words(), [])


class TestWhoseTurnItIs(AheadTestCase):
    """What the clock says after the app's move."""

    def test_the_player_moves_on_the_board(self):
        table, app = self.table_and_app("e2e4")
        self.assertFalse(table.reader.your_move)
        app.play("e7e5")
        self.assertFalse(table.reader.your_move)  # first the app's move has to stand on the board
        app.make("e7e5")
        self.assertTrue(table.reader.your_move)
        app.play("g1f3")  # this time on the phone
        app.make("g1f3")
        self.assertFalse(table.reader.your_move)
        app.play("b8c6")
        app.play("f1c4")
        app.make("b8c6")
        self.assertFalse(table.reader.your_move)
        app.make_all()
        self.assertFalse(table.reader.your_move)

    def test_all_moves_are_made_on_the_phone(self):
        table, app = self.table_and_app()
        app.play("e2e4")
        app.make("e2e4")
        self.assertTrue(table.reader.your_move)  # the app plays White, as far as one can tell
        app.play("e7e5")
        app.make("e7e5")
        self.assertFalse(table.reader.your_move)
        self.assertIs(table.put(chess.STARTING_BOARD_FEN), Pieces.NEW_GAME)
        self.assertFalse(table.reader.your_move)

    def test_a_slip_does_not_change_sides(self):
        table, app = self.table_and_app("e2e4")
        app.play("e7e5")
        self.assertEqual(app.make("e7e6"), [Pieces.OWN_MOVE])
        self.assertFalse(table.reader.your_move)
        self.assertEqual(table.reader.passed_over.uci(), "e7e5")
        self.assertIs(app.put(after("e2e4 e7e5")), Pieces.APP_MOVE)
        self.assertTrue(table.reader.your_move)


class TestAppsThatOnlyLightTheLatestMove(unittest.TestCase):
    """They do not show the moves before it, whether they stand on the board or not."""

    def test_the_app_goes_on_alone(self):
        table = Table()
        table.make("e2e4")
        self.assertEqual(table.light("e7 e5").move.uci(), "e7e5")
        table.wait(1)
        self.assertIsNone(table.light("g1 f3"))
        self.assertEqual(table.wait(5), [])
        table.light("b8 c6")
        for uci in ("e7e5", "g1f3", "b8c6"):
            self.assertEqual(table.reader.announced.uci(), uci)
            self.assertEqual(table.make(uci), [Pieces.APP_MOVE])
            table.wait(0.2)
        self.assertEqual(table.wait(5), [])

    def test_a_wrong_square_and_back(self):
        """The lamps have gone off by themselves. The right move is still the app's."""
        table = Table()
        table.make("g1f3")
        self.assertEqual(table.light("g8 f6", brief=True).move.uci(), "g8f6")
        self.assertEqual(table.make("g8h6"), [Pieces.OWN_MOVE])
        self.assertEqual(table.wait(1), [])
        self.assertIs(table.put(after("g1f3")), Pieces.TAKEBACK)
        self.assertEqual([reading.move.uci() for reading in table.wait(1)], ["g8f6"])
        self.assertEqual(table.make("g8f6"), [Pieces.APP_MOVE])


class TestWholeGames(AheadTestCase):
    """An app plays on while a hand makes the moves that were said, not always at once and not always rightly."""

    def play(self, seed: int, corners: bool, most: int, fen: str = "") -> None:
        """One game with 60 moves. The app is ahead by so many moves at most."""
        chance = random.Random(seed)
        table, app = self.table_and_app(fen=fen, corners=corners)
        waited = 0
        while len(app.game.move_stack) < 60 and not app.game.is_game_over():
            if len(app.game.move_stack) - len(table.board.move_stack) < most:
                app.game.push(chance.choice(list(app.game.legal_moves)))
                app.look()
                app.wait(chance.uniform(0.1, 1.5))
            else:
                waited += 1
                self.assertLess(waited, 20, "the next move is not said")
                app.wait(1)
            if table.reader.announced is None or chance.random() < 0.4:
                continue
            if chance.random() < 0.1:
                self.slip(table, app, chance)
            move = app.announced()
            assert move is not None
            app.make(move.uci())
            waited = 0
        app.make_all()
        self.assert_caught_up(table, app)

    def slip(self, table: Table, app: Mirror, chance: random.Random) -> None:
        """The piece goes to a wrong square and comes back. Then the reader says the right move again."""
        right = table.reader.announced
        assert right is not None
        before = table.reader.pieces.board_fen()
        wrong = [
            move
            for move in table.board.legal_moves
            if move.from_square == right.from_square and move.to_square != right.to_square
        ]
        if wrong:
            app.make(chance.choice(wrong).uci())
            app.wait(chance.uniform(0.1, 1.5))
            app.put(before)
            app.wait(1)
            self.assertEqual(table.reader.announced, right)

    def test_games(self):
        for corners, most in ((False, 5), (True, 2)):
            for seed in range(8):
                with self.subTest(seed=seed, corners=corners):
                    self.play(seed, corners, most)

    def test_games_with_many_promotions(self):
        """And with pieces that go to and fro."""
        for corners in (False, True):
            for most in (1, 2):
                for seed in range(4):
                    with self.subTest(seed=seed, corners=corners, most=most):
                        self.play(seed, corners, most, "r3k2r/PP4PP/8/8/8/8/pp4pp/R3K2R w KQkq - 0 1")


if __name__ == "__main__":
    unittest.main()
