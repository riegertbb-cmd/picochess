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

"""Tests of the board view: the comparison of positions, the picture and the script."""

import itertools
import json
import math
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from string import Formatter

import chess

from boardview import Change, hand_moves, picture, plan
from boardview.texts import TEXTS
from trainer.umwandeln import handgriffe

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "web" / "picoweb" / "static" / "js" / "boardview.js"
STYLE = ROOT / "web" / "picoweb" / "static" / "css" / "boardview.css"
PIECES = ROOT / "web" / "picoweb" / "static" / "css" / "chessground" / "images" / "pieces"


def board(placement: str) -> chess.BaseBoard:
    return chess.BaseBoard(placement)


def pieces(**squares: str) -> chess.BaseBoard:
    result = chess.BaseBoard.empty()
    for square, symbol in squares.items():
        result.set_piece_at(chess.parse_square(square), chess.Piece.from_symbol(symbol))
    return result


def carry_out(test: unittest.TestCase, current: chess.BaseBoard, changes) -> chess.BaseBoard:
    """Do the changes as a player would: never put a piece onto a taken square."""
    result = current.copy()
    aside = []
    for change in changes:
        if change.source is not None and change.kind != "put":
            test.assertEqual(change.piece, result.remove_piece_at(change.source))
        if change.kind == "aside":
            aside.append((change.piece, change.source))
        if change.target is not None:
            test.assertIsNone(result.piece_at(change.target), f"{change} onto a piece")
            if change.kind == "put" and change.source is not None:
                aside.remove((change.piece, change.source))
            result.set_piece_at(change.target, change.piece)
    test.assertEqual([], aside)
    return result


def scramble(source: random.Random, start: chess.BaseBoard) -> chess.BaseBoard:
    """Mess up a position the way a hand or a child might."""
    result = start.copy()
    for _ in range(source.randint(1, 10)):
        taken = [square for square in chess.SQUARES if result.piece_at(square)]
        what = source.choice(("move", "swap", "remove", "put"))
        if what == "put" or not taken:
            square = source.choice(chess.SQUARES)
            result.set_piece_at(square, chess.Piece(source.choice(chess.PIECE_TYPES), source.choice(chess.COLORS)))
        elif what == "remove":
            result.remove_piece_at(source.choice(taken))
        else:
            first, second = source.choice(taken), source.choice(chess.SQUARES)
            moved = result.remove_piece_at(first)
            other = result.remove_piece_at(second)
            result.set_piece_at(second, moved)
            if other and what == "swap":
                result.set_piece_at(first, other)
    return result


class PlanTest(unittest.TestCase):
    def test_right_pieces_need_nothing(self):
        start = chess.BaseBoard()
        self.assertEqual((), plan(start, start))

    def test_one_piece_on_a_wrong_square_is_moved(self):
        changes = plan(pieces(a1="R"), pieces(h1="R"))
        self.assertEqual((Change("move", chess.Piece.from_symbol("R"), chess.A1, chess.H1),), changes)

    def test_missing_and_surplus_pieces(self):
        self.assertEqual(["put"], [change.kind for change in plan(pieces(), pieces(a1="R"))])
        self.assertEqual(["remove"], [change.kind for change in plan(pieces(a1="R"), pieces())])
        wrong_colour = plan(pieces(a1="r"), pieces(a1="R"))
        self.assertEqual(["remove", "put"], [change.kind for change in wrong_colour])
        self.assertEqual(2, hand_moves(wrong_colour))

    def test_swapped_pieces_wait_aside_and_count_once_each(self):
        changes = plan(pieces(a1="R", h1="r"), pieces(a1="r", h1="R"))
        self.assertEqual(["aside", "move", "put"], [change.kind for change in changes])
        self.assertEqual(2, hand_moves(changes))

    def test_a_chain_is_emptied_from_its_end(self):
        changes = plan(pieces(a1="R", b1="N"), pieces(b1="R", c1="N"))
        self.assertEqual([chess.B1, chess.A1], [change.source for change in changes])
        self.assertEqual(2, hand_moves(changes))

    def test_the_shortest_ways_are_chosen(self):
        changes = plan(pieces(a1="R", h8="R"), pieces(a2="R", h7="R"))
        self.assertEqual({(chess.A1, chess.A2), (chess.H8, chess.H7)}, {(c.source, c.target) for c in changes})

    def test_ways_are_as_short_as_any_pairing(self):
        source = random.Random(3)
        for _ in range(300):
            squares = source.sample(chess.SQUARES, source.randint(1, 5) + source.randint(1, 5))
            split = source.randint(1, len(squares) - 1)
            here, there = squares[:split], squares[split:]
            current, target = chess.BaseBoard.empty(), chess.BaseBoard.empty()
            for square in here:
                current.set_piece_at(square, chess.Piece(chess.PAWN, chess.WHITE))
            for square in there:
                target.set_piece_at(square, chess.Piece(chess.PAWN, chess.WHITE))
            moved = [change for change in plan(current, target) if change.source is not None and change.target is not None]

            def length(a, b):
                return math.hypot(
                    chess.square_file(a) - chess.square_file(b), chess.square_rank(a) - chess.square_rank(b)
                )

            count = min(len(here), len(there))
            best = min(
                sum(map(length, chosen, goals))
                for chosen in itertools.combinations(here, count)
                for goals in itertools.permutations(there, count)
            )
            self.assertEqual(count, len(moved))
            self.assertAlmostEqual(best, sum(length(c.source, c.target) for c in moved), delta=0.01)

    def test_any_two_positions(self):
        """Crowded boards with every piece: rings of several pieces, chains and pieces from outside."""
        source = random.Random(11)
        rings = 0
        for _ in range(500):
            current, target = chess.BaseBoard.empty(), chess.BaseBoard.empty()
            kinds = source.sample(range(1, 7), source.randint(1, 3))
            for position in (current, target):
                for square in source.sample(chess.SQUARES, source.randint(0, 40)):
                    position.set_piece_at(square, chess.Piece(source.choice(kinds), source.choice(chess.COLORS)))
            changes = plan(current, target)
            self.assertEqual(target, carry_out(self, current, changes))
            self.assertEqual(handgriffe(current, target), hand_moves(changes))
            rings += sum(1 for change in changes if change.kind == "aside")
        self.assertGreater(rings, 20)  # the rings must really come up

    def test_random_positions_can_be_followed_and_need_no_more_than_counted(self):
        source = random.Random(7)
        for number in range(3000):
            start = chess.Board()
            for _ in range(source.randint(0, 40)):
                moves = list(start.legal_moves)
                if not moves:
                    break
                start.push(source.choice(moves))
            target = chess.BaseBoard(start.board_fen())
            if number % 5 == 0:
                target = chess.BaseBoard.empty() if number % 10 else scramble(source, chess.BaseBoard.empty())
            current = scramble(source, target)
            changes = plan(current, target)
            self.assertEqual(target, carry_out(self, current, changes))
            self.assertEqual(handgriffe(current, target), hand_moves(changes))

    def test_a_full_board_of_pieces_is_compared_quickly(self):
        current = board("PPPPPPPP/PPPPPPPP/PPPPPPPP/PPPPPPPP/8/8/8/8")
        target = board("8/8/8/8/PPPPPPPP/PPPPPPPP/PPPPPPPP/PPPPPPPP")
        self.assertEqual(32, hand_moves(plan(current, target)))


class PictureTest(unittest.TestCase):
    def test_a_move(self):
        shown = picture(pieces(a1="R"), pieces(h1="R"))
        self.assertEqual(
            [{"square": "a1", "kind": "from", "piece": "R"}, {"square": "h1", "kind": "to", "piece": "R"}],
            shown["marks"],
        )
        self.assertEqual([["a1", "h1"]], shown["arrows"])
        self.assertEqual("Turm (weiß): von a1 nach h1", shown["say"])
        self.assertEqual(1, shown["count"])

    def test_how_many_more(self):
        self.assertEqual(
            "Bauer (schwarz): auf a7 stellen, danach noch 1 Handgriff", picture(pieces(), pieces(a7="p", b7="p"))["say"]
        )
        self.assertTrue(picture(pieces(), chess.BaseBoard())["say"].endswith("danach noch 31 Handgriffe"))

    def test_without_a_target_only_the_lamps(self):
        shown = picture(pieces(a1="R"), lamps=[chess.H1, chess.A1, chess.H1])
        self.assertEqual([{"square": "a1", "kind": "lamp"}, {"square": "h1", "kind": "lamp"}], shown["marks"])
        self.assertEqual(([], "", 0), (shown["arrows"], shown["say"], shown["count"]))

    def test_right_pieces_give_nothing_to_do(self):
        shown = picture(chess.BaseBoard(), chess.BaseBoard())
        self.assertEqual(([], [], 0, ""), (shown["marks"], shown["arrows"], shown["count"], shown["say"]))

    def test_swapped_pieces_keep_both_arrows(self):
        shown = picture(pieces(a1="R", h1="r"), pieces(a1="r", h1="R"), language="en")
        self.assertEqual(2, len(shown["arrows"]))
        self.assertEqual({("a1", "aside"), ("h1", "from"), ("a1", "to"), ("h1", "to")},
                         {(mark["square"], mark["kind"]) for mark in shown["marks"]})
        self.assertEqual("Rook (white) on a1: set aside for a moment, then one more", shown["say"])

    def test_unknown_language(self):
        self.assertEqual("Rook (white): put on a1", picture(pieces(), pieces(a1="R"), language="xx")["say"])


class WordsTest(unittest.TestCase):
    def test_every_language_has_every_word_with_the_same_places(self):
        def places(text):
            return {name for _, name, _, _ in Formatter().parse(text) if name}

        for language in ("en", "de", "nl", "fr", "es", "it"):
            self.assertEqual(set(TEXTS["en"]), set(TEXTS[language]), language)
            for key, text in TEXTS[language].items():
                self.assertTrue(text.strip(), key)
                self.assertEqual(places(TEXTS["en"][key]), places(text), f"{language} {key}")


class PageTest(unittest.TestCase):
    def test_the_script(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        swapped = pieces(a1="R", h1="r")
        rows = board("8/8/8/8/8/8/8/PPPPPPPP")
        pictures = {
            "move": picture(pieces(a1="R"), pieces(h1="R")),
            "other": picture(pieces(a1="R", c3="n"), pieces(h1="R")),
            "right": picture(pieces(a1="R"), pieces(a1="R")),
            "lamps": picture(pieces(a1="R"), lamps=[chess.A1, chess.H1]),
            "both": picture(pieces(a1="R"), pieces(h1="R"), lamps=[chess.A1, chess.H1]),
            "swap": picture(swapped, pieces(a1="r", h1="R")),
            "many": picture(rows, board("PPPPPPPP/8/8/8/8/8/8/8")),
            "flipped": picture(pieces(h1="R"), pieces(h8="R"), flipped=True),
            "lit": picture(pieces(a1="R"), lamps=[chess.H1], stay=True),
            "unlit": picture(pieces(a1="R"), stay=True),
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pictures.json"
            path.write_text(json.dumps(pictures), encoding="utf-8")
            done = subprocess.run(
                [node, str(ROOT / "tests" / "boardview_test.js"), str(SCRIPT), str(path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual("ok", done.stdout.strip(), done.stderr)

    def test_every_piece_set_has_the_pictures_that_are_named(self):
        for name in ("merida", "cburnett", "chessnut", "fantasy"):
            for colour, symbol in itertools.product("wb", "PRNBQK"):
                self.assertTrue((PIECES / name / f"{colour}{symbol}.svg").is_file(), f"{name} {colour}{symbol}")

    def test_the_style_has_the_marks_and_stays_cheap_to_draw(self):
        style = STYLE.read_text(encoding="utf-8")
        script = SCRIPT.read_text(encoding="utf-8")
        for kind in ("remove", "aside", "from", "to", "put"):
            self.assertIn(f".bv-{kind} .bv-frame", style)
            self.assertIn(f"{kind}: 1", script)
        self.assertIn("steps(1, end)", style)
        self.assertIn("prefers-reduced-motion", style)
        for dear in ("blur", "shadow", "gradient", "http:", "https:"):
            self.assertNotIn(dear, style.split("*/", 1)[1])


if __name__ == "__main__":
    unittest.main()
