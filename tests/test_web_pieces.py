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

"""The piece sets and boards of the web page: only free ones, complete and named everywhere."""

import ast
import asyncio
import importlib.util
import json
import re
import unittest
from pathlib import Path
from unittest.mock import DEFAULT, MagicMock, patch
from xml.etree import ElementTree

from server import WEB_BOARD_THEMES, WEB_PIECE_SETS, ChessBoardHandler

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "web/picoweb/static"
CHESSGROUND = STATIC / "css/chessground"
PIECES = CHESSGROUND / "images/pieces"
FILES = {colour + piece + ".svg" for colour in "wb" for piece in "PNBRQK"}


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def shown(shared: dict, look: str = "") -> dict:
    """What the main page is drawn with for these settings."""
    handler = ChessBoardHandler.__new__(ChessBoardHandler)
    handler.theme, handler.pieces, handler.board = "dark", "merida", "natural_wood"
    handler.shared, handler.theme_resolver = shared, None
    with patch.multiple(
        ChessBoardHandler,
        set_header=DEFAULT,
        get_query_argument=MagicMock(return_value=look),
        render=DEFAULT,
        _get_web_audio_backend_setting=MagicMock(return_value=False),
        _get_web_speech_setting=MagicMock(return_value=True),
    ) as mocks:
        asyncio.run(handler.get())
    return dict(mocks["render"].call_args.kwargs)


class PieceSetsTest(unittest.TestCase):
    def test_the_folders_are_exactly_the_sets_and_each_is_complete(self):
        # also fails when a merge from upstream brings back a set that is not free
        self.assertEqual(set(WEB_PIECE_SETS), {folder.name for folder in PIECES.iterdir()})
        for name in WEB_PIECE_SETS:
            self.assertEqual(FILES, {file.name for file in (PIECES / name).iterdir()}, name)
            for file in (PIECES / name).iterdir():
                ElementTree.parse(file)

    def test_every_style_sheet_draws_every_set(self):
        for path in (STATIC / "css/base.css", STATIC / "css/custom.css", CHESSGROUND / "theme.css"):
            used = re.findall(r"pieces/(\w+)/(\w\w\.svg)", path.read_text(encoding="utf-8"))
            self.assertEqual({(name, file) for name in WEB_PIECE_SETS for file in FILES}, set(used), path.name)

    def test_the_pages_offer_the_same_sets(self):
        wanted = sorted(WEB_PIECE_SETS)
        app = re.search(r"var pieceSets = (\[[^\]]*\]);", read("web/picoweb/static/js/app.js")).group(1)
        self.assertEqual(wanted, sorted(ast.literal_eval(app)))
        clock = read("web/picoweb/templates/clock.html")
        lists = re.findall(r"\[(?:'[a-z]+',){%d}'[a-z]+'\]" % (len(wanted) - 1), clock)
        self.assertEqual(2, len(lists))
        for listed in lists:
            self.assertEqual(wanted, sorted(ast.literal_eval(listed)))
        entries = re.findall(r"\['\w+',\s+'(%s)'\]" % "|".join(wanted), clock)
        self.assertEqual(wanted, sorted(entries))
        settings = read("web/picoweb/templates/settings.html")
        listed = re.search(r'normalized === "pieces"\) \{\s*return (\[[^\]]*\]);', settings).group(1)
        self.assertEqual(wanted, sorted(ast.literal_eval(listed)))

    def test_a_set_that_is_gone_shows_merida(self):
        for saved in ("alpha", "Cburnett", ""):
            self.assertEqual("merida", shown({"pieces": saved})["pieces"], saved)
        self.assertEqual("fantasy", shown({"pieces": "fantasy"})["pieces"])

    def test_the_pictures_of_the_removed_sets_stay_removed(self):
        self.assertFalse((ROOT / "docs/piecesets.pdf").exists())

    def test_every_set_is_in_the_list_of_licences(self):
        components = json.loads(read("licenses/components.json"))["components"]
        clear = {entry["id"] for entry in components if entry["status"] == "clear"}
        self.assertLessEqual(set(WEB_PIECE_SETS), clear)


class BoardsTest(unittest.TestCase):
    def test_the_boards_are_the_ones_the_program_draws(self):
        spec = importlib.util.spec_from_file_location("make_boards", ROOT / "build/make_boards.py")
        make_boards = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(make_boards)
        drawn = make_boards.boards()
        folder = CHESSGROUND / "images/board"
        self.assertEqual({f"{name}.svg" for name in drawn}, {file.name for file in folder.iterdir()})
        for name, text in drawn.items():
            self.assertEqual(text, (folder / f"{name}.svg").read_text(encoding="utf-8"), name)
            ElementTree.fromstring(text.encode())
        # a1 is dark: the bottom left square of the picture
        self.assertIn((0, 700), make_boards.squares(dark=True))
        # the letters on the board have a rim in the colour of the square, on every board
        style = read("web/picoweb/static/css/ivory.css")
        for name, picture in drawn.items():
            rule = r"\n\.iv-coordinates" if name == "ivory" else rf"#xboardsection\.{name}[,)][^{{]*"
            colours = re.search(rule + r" *\{ --iv-light-square: (#\w+); --iv-dark-square: (#\w+);", style)
            self.assertIsNotNone(colours, name)
            if name != "metal":  # its squares shine, the rim has the colour in the middle
                for colour in colours.groups():
                    self.assertIn(colour, picture, name)

    def test_an_unknown_board_shows_natural_wood(self):
        for saved in ("darkwood", "natural-wood", ""):
            self.assertEqual("natural_wood", shown({"web-board-theme": saved})["board"], saved)
        for name in WEB_BOARD_THEMES:
            self.assertEqual(name, shown({"web-board-theme": name})["board"])

    def test_the_boards_offered_have_a_style_sheet_and_are_named_everywhere(self):
        for name in WEB_BOARD_THEMES:
            self.assertTrue((CHESSGROUND / f"theme_{name}.css").is_file(), name)
        settings = read("web/picoweb/templates/settings.html")
        listed = re.search(r'normalized === "web-board-theme"\) \{\s*return (\[[^\]]*\]);', settings).group(1)
        self.assertEqual(sorted(WEB_BOARD_THEMES), sorted(ast.literal_eval(listed)))

    def test_every_board_picture_of_a_style_sheet_is_there(self):
        for sheet in CHESSGROUND.glob("theme_*.css"):
            for picture in re.findall(r"url\('?(images/board/[\w.]+)'?\)", sheet.read_text(encoding="utf-8")):
                self.assertTrue((CHESSGROUND / picture).is_file(), f"{sheet.name}: {picture}")


if __name__ == "__main__":
    unittest.main()
