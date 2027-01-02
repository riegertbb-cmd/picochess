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

"""The look "Ivory and Black": words, files, and what it needs from the original page.

It presses the buttons of clock.html and listens to functions of app.js. When a
merge from upstream renames one of them, a test here names it.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from string import Formatter
from unittest.mock import patch

from tornado.template import Loader
from tornado.testing import AsyncHTTPTestCase
from tornado.web import Application, RequestHandler

from accounts.web import Guard
from dgt.util import ClockSide
from lichess.web import handlers as lichess_handlers
from pgn import ModeInfo
from server import (
    WEB_LOOKS,
    AppBoardPageHandler,
    LicensesPageHandler,
    LicenseTextHandler,
    SettingsSaveHandler,
    WebVr,
    _web_look,
)
from tests.test_web_pieces import read, shown
from web.ivory_texts import IVORY_TEXTS
from web.menu_translate import ENGLISH, SUPPORTED_LANGUAGES, get_menu_catalog

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "web/picoweb/templates"
SCRIPT = read("web/picoweb/static/js/ivory.js")
STYLE = read("web/picoweb/static/css/ivory.css")
BASE = read("web/picoweb/static/css/ivory-base.css")
#: The style sheets of the other pages lie over those pages as they are.
SHEETS = {name: read(f"web/picoweb/static/css/{name}.css") for name in ("ivory", "ivory-pages", "ivory-clock")}
PAGE = read("web/picoweb/templates/clock.html")
APP = read("web/picoweb/static/js/app.js") + read("web/picoweb/static/js/page-sound.js") + read("web/picoweb/static/js/account-strip.js")
HINTS = read("web/picoweb/static/js/board-hints.js") + read("web/picoweb/static/js/game-keys.js")
HINTS += read("web/picoweb/static/js/clock-dial.js")
LICHESS, SCREEN_PLAY = read("web/picoweb/static/js/lichess-view.js"), read("web/picoweb/static/js/screen-play.js")
MENU = SCRIPT[SCRIPT.index("var MENU = ["):].split("\n    ];")[0]
MENU_WORDS = set(re.findall(r": '([a-z_.]+)'", MENU)) | set(re.findall(r"\['([a-z_]+)'", MENU))


def draw(look: str) -> str:
    """The main page as the browser gets it."""
    names = re.findall(r"\{(?:\{|% raw) *([a-z_]+) *[%}]\}", PAGE)
    names += re.findall(r"\{[{%][^}]*\bif ([a-z_]+)\b", PAGE)
    context = dict.fromkeys(names, "")
    context.update(theme="light", board="ivory", pieces="merida", look=look)
    return Loader(str(TEMPLATES)).load("clock.html").generate(**context).decode()


class Ids(HTMLParser):
    def __init__(self, page: str):
        super().__init__()
        self.found: set[str] = set()
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.found.update(value for name, value in attrs if name == "id" and value)


class WordsTest(unittest.TestCase):
    def test_every_language_has_every_word_with_the_same_places(self):
        self.assertEqual(set(SUPPORTED_LANGUAGES), set(IVORY_TEXTS))
        for language, texts in IVORY_TEXTS.items():
            self.assertEqual(set(IVORY_TEXTS["en"]), set(texts), language)
            for key, text in texts.items():
                self.assertTrue(text.strip(), f"{language} {key}")
                places = {name for _, name, _, _ in Formatter().parse(text) if name}
                wanted = {name for _, name, _, _ in Formatter().parse(IVORY_TEXTS["en"][key]) if name}
                self.assertEqual(wanted, places, f"{language} {key}")

    def test_the_page_gets_them_with_the_words_of_the_menu(self):
        self.assertEqual("Zug zurück", get_menu_catalog("de")["ivory.takeback"])
        self.assertEqual("Elfenbein und Schwarz", get_menu_catalog("de")["display.look_ivory"])
        self.assertEqual("Lizenzen", get_menu_catalog("de")["system.licenses"])

    def test_every_word_that_the_script_uses_exists_and_none_is_left_over(self):
        block = re.search(r"var ENGLISH = \{(.*?)\};", SCRIPT, re.S).group(1)
        used = set(re.findall(r": '([a-z_]+)'", block))
        used |= set(re.findall(r": '([a-z]+)'", re.search(r"var PIECES = \{(.*?)\};", SCRIPT).group(1)))
        for call in re.findall(r"(?:\bt|setText|key|changeKey|clock|tile)\((.*)", SCRIPT):
            used |= set(re.findall(r"'([a-z_.]+)'", call))
        used |= set(re.findall(r"\.dataset\.iv = '([a-z_]+)'", SCRIPT)) | MENU_WORDS
        ivory = {key.removeprefix("ivory.") for key in IVORY_TEXTS["en"] if key.startswith("ivory.")}
        self.assertEqual(set(), ivory - used, "words that nothing shows")
        named = set(re.findall(r"\bt\('([a-z_.]+)'", SCRIPT)) | set(re.findall(r"\.dataset\.iv = '([a-z_]+)'", SCRIPT))
        named |= {words for words in re.findall(r"key\(\w+, '\w+', '\w+', '([\w.]+)'", SCRIPT)}
        named |= {word for word in re.findall(r"changeKey\(part\.\w+, '\w+', '(\w+)'\)", SCRIPT)}
        named |= set(re.findall(r": '([a-z_]+)'", block)) | MENU_WORDS
        for word in named - {"lichess"}:  # a name, tile() writes it as it is
            self.assertTrue(f"ivory.{word}" in ENGLISH or word in ENGLISH, word)

    def test_the_menu_has_every_tile_once(self):
        # what is missing in the list MENU keeps its old place on a display and cannot be reached at the side
        tiles = {name for name in Ids(PAGE).found if name in re.findall(r'class="pico-tile" id="([\w-]+)"', PAGE)}
        tiles |= set(re.findall(r"\btile\('([\w-]+)'", SCRIPT))
        listed = re.findall(r"'((?:ovl|iv-tile)-\w+)'", MENU)
        self.assertEqual(sorted(tiles), sorted(listed))
        # the manual is listed for the menu at the side only; on a display it is a key above the tiles
        self.assertIn("#overlay-tiles #iv-tile-manual { display: none; }", STYLE)
        self.assertEqual(16, len(listed) - 1, "four rows of four")

    def test_every_drawing_exists(self):
        drawings = set(re.findall(r"^        (\w+): '[Mm]", SCRIPT, re.M))
        used = set(re.findall(r"key\(\w+, '\w+', '(\w+)'", SCRIPT))
        used |= set(re.findall(r"changeKey\(part\.\w+, '(\w+)'", SCRIPT)) | set(re.findall(r"icon\('(\w+)'\)", SCRIPT))
        used |= set(re.findall(r"'ovl-\w+': '(\w+)'", SCRIPT)) | set(re.findall(r"tile\('[\w-]+', '(\w+)'", SCRIPT))
        self.assertGreater(len(used), 20)
        self.assertEqual(set(), used - drawings)


class HooksTest(unittest.TestCase):
    """What the look needs from the files of the original program."""

    def test_every_element_exists(self):
        ids = Ids(PAGE).found
        wanted = set(re.findall(r"(?:byId|pressing)\('([\w-]+)'\)", SCRIPT))
        wanted |= set(re.findall(r"'(ovl-\w+)':", SCRIPT))
        self.assertGreater(len(wanted), 30)
        wanted -= set(re.findall(r"\btile\('([\w-]+)'", SCRIPT))  # made by the script itself
        self.assertEqual(set(), wanted - ids)
        for name in ("board-eval-wrapper", "pico-overlay-panel", "pico-overlay-content", "dgt-clock-menu-active"):
            self.assertTrue(name in PAGE + APP, name)

    def test_every_function_of_the_page_exists(self):
        # A declared function or variable of app.js is a property of the window, "let" and "const" are not.
        used = set(re.findall(r"window\.(\w+)", SCRIPT)) | set(re.findall(r"after\('(\w+)'", SCRIPT))
        used -= {"location", "dispatchEvent", "matchMedia", "Chess"}  # of the browser and of chess960.min.js
        for name in used:
            declared = rf"(?m)^(?:var|function) (?:\w+, )*{name}\b|window\.{name} ="
            self.assertTrue(re.search(declared, APP + PAGE + HINTS + LICHESS + SCREEN_PLAY), name)

    def test_the_words_that_are_translated_are_those_of_the_page(self):
        block = re.search(r"var ENGLISH = \{(.*?)\};", SCRIPT, re.S).group(1)
        library = "\n".join(
            path.read_text("utf-8", "replace") for path in (ROOT / "web/picoweb/static/js").glob("*ata*ables*.js")
        )
        everything = PAGE + APP + read("server.py") + library
        for word in re.findall(r"'([^']+)': '", block):
            self.assertTrue(word in everything, word)

    def test_the_marks_of_the_original_buttons(self):
        for mark in ("fa-random", "fa-stop", "fa-pause", "sync-attention", "is-muted", "footer-disconnected"):
            self.assertTrue(mark in SCRIPT, mark)
            self.assertTrue(mark in PAGE + APP, mark)
        self.assertIn('"take_back"', read("server.py"))
        for mark in ("ctime-white", "ctime-black"):
            self.assertTrue(mark in SCRIPT, mark)
            self.assertEqual(4, read("server.py").count(mark), mark)  # two places, two sides of the clock
        self.assertTrue("dgtClockStatusEl.html('connecting…')" in APP, "how app.js says that the connection is lost")
        self.assertTrue("=== 'connecting…'" in SCRIPT, "connecting…")
        self.assertIn("pending_engine_move", read("server.py"))

    def test_the_board_asks_the_window_whether_it_was_moved(self):
        library = read("web/picoweb/static/js/chessground.min.js")
        self.assertTrue(re.search(r'n\(window,"scroll",l', library), "chessground listens in another way now")
        self.assertTrue("window.dispatchEvent(new Event('scroll'))" in SCRIPT, "scroll")

    def test_all_three_pages_of_the_fork_can_be_reached(self):
        for address in ("/chessclock", "/lichess", "/appboard"):
            self.assertTrue(re.search(rf"tile\([^)]*'{address}'\)", SCRIPT), address)
            self.assertTrue(f'"{address}"' in read("server.py") + read("clockview/web.py") + read("lichess/web.py"), f'"{address}"')


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script(self):
        scripts = ROOT / "web/picoweb/static/js"
        run = subprocess.run(
            ["node", str(ROOT / "tests/ivory_page_test.js"), str(scripts / "ivory.js"), str(scripts / "chess960.min.js")],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_the_time_says_whose_it_is_whichever_side_the_clock_has(self):
        class Board:
            is_pi = False

        clock = WebVr(shared={}, dgtboard=Board(), loop=None)
        self.addCleanup(ModeInfo.set_clock_side, ModeInfo.get_clock_side())
        for side in ("left", "right"):
            ModeInfo.set_clock_side(side)
            for clock.side_running in (ClockSide.NONE, ClockSide.LEFT, ClockSide.RIGHT):
                with patch("server.EventHandler.write_to_clients") as send:
                    clock._display_time(60, 540)  # White has one minute, Black nine
                text = send.call_args.args[0]["msg"]
                self.assertRegex(text, r'<span class="[^"]*\bctime-white">0:01\.00<')
                self.assertRegex(text, r'<span class="[^"]*\bctime-black">0:09\.00<')
                self.assertEqual(side == "left", text.index("ctime-white") < text.index("ctime-black"))

    def test_the_classic_page_loads_nothing_of_it(self):
        page = draw("classic")
        self.assertFalse("js/ivory.js?" in page or "css/ivory.css?" in page)

    def test_the_look_comes_after_the_style_sheets_and_before_the_page_draws(self):
        page = draw("ivory")
        head = page[: page.index("</head>")]
        self.assertGreater(head.index("css/ivory.css?"), head.rindex("<style>"))
        self.assertLess(page.index("js/ivory.js?"), page.index("js/app.js"))

    def test_the_setting(self):
        self.assertEqual(("ivory", "classic"), WEB_LOOKS)
        for setting in ({}, {"web-look": ""}, {"web-look": "old"}):
            self.assertEqual("ivory", shown(setting)["look"], setting)
        self.assertEqual("classic", shown({"web-look": "classic"})["look"])
        self.assertEqual("classic", shown({"web-look": "ivory"}, look="classic")["look"], "an old browser")
        self.assertEqual(
            ("ivory", "light"), tuple(shown({"web-look": "ivory", "theme": "dark"})[k] for k in ("look", "theme"))
        )
        self.assertEqual("dark", json.loads(shown({"web-look": "ivory", "theme": "dark"})["theme_setting_json"]))
        self.assertEqual("dark", shown({"web-look": "classic", "theme": "dark"})["theme"])
        self.assertIn('return ["ivory", "classic"];', read("web/picoweb/templates/settings.html"))
        for example in ROOT.glob("picochess.ini.example*"):
            self.assertIn("#web-look = ivory", example.read_text(encoding="utf-8"), example.name)

    def test_the_board_comes_with_the_look_that_nobody_has_chosen(self):
        start = read("picochess.py")
        chosen = start.index('if not args.web_look and args.web_board_theme == "natural_wood":')
        self.assertLess(chosen, start.index('shared["web-board-theme"] = args.web_board_theme'))
        # and whoever chooses a board has chosen the look as well, or natural wood would be gone after the next start
        save = PAGE[PAGE.index("{key:'web-board-theme',value:stored,enabled:true}"):]
        self.assertIn("{key:'web-look',value:'{{ saved_look }}',enabled:true}", save[:200])

    def test_an_old_browser_goes_to_the_classic_look(self):
        self.assertIn("'/?look=classic'", draw("ivory"))
        self.assertNotIn("look=classic", draw("classic"))


class OtherPagesTest(AsyncHTTPTestCase):
    """Lichess, board for apps and licences. The clock and the updates have their tests with their pages."""

    def get_app(self):
        self.shared = {}
        guard = Guard(self.shared, lambda request: False, lambda header: False)
        values = {"theme": "dark", "shared": self.shared}
        return Application(
            [
                *lichess_handlers(RequestHandler, self.shared, guard, lambda request: False, _web_look, "dark"),
                ("/appboard", AppBoardPageHandler, values),
                ("/licenses", LicensesPageHandler, values),
                ("/licenses/text/(.*)", LicenseTextHandler, values),
                ("/settings/save", SettingsSaveHandler, {"shared": self.shared}),
            ]
        )

    def test_only_the_chosen_look_adds_its_style_sheet(self):
        for address in ("/lichess", "/appboard", "/licenses", "/licenses/text/GPL-3.0"):
            with self.subTest(address):
                self.shared["web-look"] = "classic"
                self.assertNotIn(b"ivory-", self.fetch(address).body)
                for look in (None, "", "ivory", "old"):
                    self.shared["web-look"] = look
                    page = self.fetch(address).body.decode()
                    head = page[: page.index("</head>")]
                    # it has the last word
                    self.assertIn("/static/css/ivory-pages.css?v=", head[head.rindex("</style>"):])

    def test_a_look_that_is_switched_off_in_the_settings_ends_at_once(self):
        # The file is read by the kiosk and the keyboard, so the pages may not wait for the next start.
        with tempfile.TemporaryDirectory() as folder, patch("server._require_auth_if_remote", return_value=True):
            ini = Path(folder) / "picochess.ini"
            ini.write_text("web-look = classic\n", encoding="utf-8")
            self.shared["web-look"] = "classic"
            with patch("server._load_ini_entries", side_effect=lambda: (ini, [ini.read_text(encoding="utf-8")], [], {})):
                for entries, look in (
                    ([], "classic"),
                    ([{"key": "web-look", "value": "classic", "enabled": False}], ""),
                    ([{"key": "web-look", "value": "classic", "enabled": True}], "classic"),
                ):
                    answer = self.fetch("/settings/save", method="POST", body=json.dumps({"entries": entries}))
                    self.assertEqual((200, look), (answer.code, self.shared["web-look"]))

    def test_the_black_half_of_a_page_exists(self):
        self.assertIn(".iv-black-side", SHEETS["ivory-pages"])
        for name in ("lichess", "appboard"):
            self.assertEqual(1, read(f"web/picoweb/templates/{name}.html").count('<section class="iv-black-side">'))


class StyleTest(unittest.TestCase):
    def test_the_font_is_delivered_with_its_licence(self):
        files = set(re.findall(r"url\('\.\./(fonts/atkinson/[^']+)'\)", BASE))
        self.assertEqual(3, len(files))
        for file in files:
            self.assertEqual(b"wOF2", (ROOT / "web/picoweb/static" / file).read_bytes()[:4])
        self.assertTrue(
            "SIL OPEN FONT LICENSE" in read("licenses/texts/OFL-Atkinson.txt").upper(), "SIL OPEN FONT LICENSE"
        )
        self.assertTrue("atkinson" in read("licenses/components.json"), "atkinson")

    def test_nothing_comes_from_the_internet_and_nothing_is_dear_to_draw(self):
        for text in (SCRIPT, BASE, *SHEETS.values()):
            self.assertNotIn("http", re.sub(r"http://www\.w3\.org/2000/svg", "", text))
        for name, style in SHEETS.items():
            self.assertNotRegex(style, r"(?:blur|drop-shadow|gradient)\(", name)

    def test_all_take_font_and_colours_from_one_place(self):
        for name, style in SHEETS.items():
            rules = re.sub(r"/\*.*?\*/", "", style, flags=re.S).strip()
            self.assertTrue(rules.startswith("@import url('ivory-base.css?v="), name)  # later it would be ignored
            self.assertEqual(1, rules.count("@import"), name)
            used = set(re.findall(r"var\((--iv-[a-z0-9-]+)", rules)) - set(re.findall(r"(--iv-[a-z0-9-]+):", rules))
            self.assertLessEqual(used, set(re.findall(r"(--iv-[a-z0-9-]+):", BASE)), name)
        versions = {re.search(r"ivory-base\.css\?v=(\d+)", style)[1] for style in SHEETS.values()}
        self.assertEqual(1, len(versions))

    def test_the_strip_can_be_seen_in_both_views(self):
        self.assertNotRegex(STYLE, r"\.iv-say \{[^}]*display: none")

    def test_the_braces_match(self):
        for style in (BASE, *SHEETS.values()):
            self.assertEqual(style.count("{"), style.count("}"))


if __name__ == "__main__":
    unittest.main()
