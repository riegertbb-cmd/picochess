# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""The main page while Lichess is on: its script, its words, and the lines in the original files."""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

from lichess import screen, web
from lichess.page_texts import LANGUAGES, REASONS
from lichess.session import SEEK_PRESETS
from lichess.view_texts import LICHESS_TEXTS, ON_BOTH_PAGES, VIEW
from web.menu_translate import get_menu_catalog

ROOT = Path(__file__).resolve().parent.parent


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


SCRIPT = read("web/picoweb/static/js/lichess-view.js")
STYLE = read("web/picoweb/static/css/lichess-view.css")
PAGE = read("web/picoweb/templates/clock.html")
IVORY = read("web/picoweb/static/js/ivory.js")


class EngineGameTest(unittest.TestCase):
    """The page asks before Lichess ends a game against the engine."""

    def test_when_a_game_would_be_lost(self):
        playing = {"interaction_mode": "normal", "game_started": True, "game_over": False}
        for change, expected in (
            ({}, True),
            ({"interaction_mode": "training"}, True),
            ({"interaction_mode": "kibitz"}, False),
            ({"game_started": False}, False),
            ({"game_over": True}, False),
        ):
            self.assertEqual(expected, web.engine_game({"system_info": playing | change}), change)
        self.assertFalse(web.engine_game({"system_info": playing | {"lichess": {"enabled": True}}}))
        self.assertFalse(web.engine_game(None))


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script(self):
        scripts = ROOT / "web/picoweb/static/js"
        ran = subprocess.run(
            ["node", ROOT / "tests/lichess_view_test.js", scripts / "lichess-view.js", scripts / "game-keys.js"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual((0, ""), (ran.returncode, ran.stderr))

    def test_every_word_is_there_and_none_is_left_over(self):
        for key, words in VIEW.items():
            self.assertEqual(len(LANGUAGES), len(words), key)
            self.assertTrue(all(words), key)
            self.assertEqual(1, len({frozenset(re.findall(r"{\w+}", word)) for word in words}), key)
        everything = SCRIPT + IVORY + PAGE + read("web/picoweb/static/js/game-keys.js")
        used = set(re.findall(r"'([a-z_]+)'", SCRIPT)) | set(re.findall(r"lv\.([a-z_]+)", everything))
        self.assertEqual(set(), set(VIEW) - used - set(ON_BOTH_PAGES))
        named = set(re.findall(r"\bt\('([a-z_]+)'", SCRIPT)) | (set(re.findall(r"lv\.([a-z_]+)", everything)) - {"reason"})
        named -= {"st_"}  # goes on with how the game has ended
        self.assertEqual(set(), {"lv." + key for key in named} - set(LICHESS_TEXTS["en"]))
        for key in re.findall(r"\bt\('((?:play|game|common)\.\w+)'", SCRIPT):
            self.assertIn(key, get_menu_catalog("de"))

    def test_the_catalog_has_the_words_and_the_reasons(self):
        for index, language in enumerate(LANGUAGES):
            catalog = get_menu_catalog(language)
            self.assertEqual(VIEW["search"][index], catalog["lv.search"])
            for reason in REASONS:
                self.assertIn("lv.reason." + reason, catalog)

    def test_the_times_are_those_that_lichess_allows(self):
        found = re.search(r"PRESETS = \[(.*?)\]", SCRIPT).group(1)
        self.assertEqual([label for label, _minutes, _increment in SEEK_PRESETS], re.findall(r"'([\d+]+)'", found))

    def test_page_and_program_know_the_same_questions_and_commands(self):
        for name in (screen.LOST, screen.WAITING, screen.BACK, screen.MOVING):
            self.assertIn(f"'{name}'", SCRIPT)
        for action in ("play_screen", "stay_screen", "play_board", "board_wait", "board_ask", "board_anew"):
            self.assertIn(f"'{action}'", SCRIPT)
            self.assertIn(f'"{action}"', read("lichess/screen.py") + read("lichess/host.py"))

    def test_what_is_hidden_exists(self):
        for name in set(re.findall(r"#((?:ovl|iv-tile)-\w+)", STYLE)):
            self.assertTrue(f'id="{name}"' in PAGE or f"'{name}'" in PAGE + IVORY, name)
            self.assertIn(f'[data-opens="{name}"]', STYLE)
        for name in ("row-tabs", "row-movelist", "boardButtons", "clockSwitchSidesBtn", "clockMenuBackBtn", "clockEvalBtn", "clockHintBtn"):
            self.assertIn(f'id="{name}"', PAGE)


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge from
    upstream, put it back; do not change this test."""

    def test_the_page(self):
        for text in (
            'id="lichessOffBtn"',
            "/static/css/lichess-view.css",
            "/static/js/lichess-view.js",
            "window.PicoLichess.setWords(menuCatalog)",
            "var ends = (window.PicoLichess.runs() ||",  # before the computer is switched off
            "(window.PicoLichess.runs() ? window.PicoAsk({",  # before another board is chosen
        ):
            self.assertTrue(text in PAGE, text)
        self.assertLess(PAGE.index("/static/js/lichess-view.js"), PAGE.index("/static/js/game-keys.js"))

    def test_moves_on_the_board_of_the_page(self):
        app = read("web/picoweb/static/js/app.js")
        self.assertIn("if (window.PicoLichess.blocksMove(movingColor)) { return false; }", app)
        dropped = app[app.index("var onSnapEnd = "): app.index("async function promotionDialog")]
        asks = dropped.index("await window.PicoLichess.confirmMove(move)")
        self.assertIn("before !== currentPosition || !canSubmitWebBoardMove(movingColor)", dropped[asks:])
        self.assertLess(asks, dropped.index("action: 'move'"))
        self.assertIn("window.PicoLichess.checkMove();", dropped[dropped.index("action: 'move'"):])


if __name__ == "__main__":
    unittest.main()
