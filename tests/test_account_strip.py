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

"""The main page says who has signed in, and a refused choice stays in sight: account-strip.js and what belongs to it."""

import re
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dgt.api import Message
from server import CHANNEL_REMOTE_AUTH_ACTIONS, PLAYER_SETS, WebDisplay
from web.account_texts import ACCOUNT_TEXTS
from web.menu_translate import ENGLISH, SUPPORTED_LANGUAGES

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "web/picoweb/static/js/account-strip.js").read_text(encoding="utf-8")
IVORY = (ROOT / "web/picoweb/static/js/ivory.js").read_text(encoding="utf-8")
PAGE = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script(self):
        scripts = [ROOT / "tests/account_strip_test.js", ROOT / "web/picoweb/static/js/account-strip.js", ROOT / "accounts/login.js"]
        run = subprocess.run(["node", *map(str, scripts)], capture_output=True, text=True, timeout=60)
        self.assertEqual((0, ""), (run.returncode, run.stderr))

    def test_every_language_has_every_word_and_none_is_left_over(self):
        self.assertEqual(set(SUPPORTED_LANGUAGES), set(ACCOUNT_TEXTS))
        for language, texts in ACCOUNT_TEXTS.items():
            self.assertEqual(set(ACCOUNT_TEXTS["en"]), set(texts), language)
            self.assertTrue(all(text.strip() for text in texts.values()), language)
        used = set(re.findall(r"'((?:account|play)\.\w+)'", SCRIPT))
        self.assertEqual(set(), used - set(ENGLISH))
        self.assertEqual(set(ACCOUNT_TEXTS["en"]), {word for word in used if word.startswith("account.")})

    def test_what_is_made_up_after_signing_in_is_a_setting_that_needs_an_administrator(self):
        again = set(re.findall(r"'(\w+)'", re.search(r"var AGAIN = \[(.*?)\];", SCRIPT, re.S)[1]))
        self.assertTrue(again)
        self.assertEqual(set(), again - set(CHANNEL_REMOTE_AUTH_ACTIONS))
        self.assertFalse({action for action in again if action.startswith("sys_")})

    def test_the_page_and_the_server_mean_the_same_settings_of_the_voice(self):
        self.assertEqual(PLAYER_SETS, set(re.findall(r"'(\w+)'", re.search(r"var VOICE = \[(.*?)\];", SCRIPT)[1])))
        self.assertEqual(set(), PLAYER_SETS - CHANNEL_REMOTE_AUTH_ACTIONS)

    def test_the_menu_waits_for_the_answer_before_it_closes(self):
        for hook in (
            "window.PicoAccount.refuse(body, answer.headers.get('X-PicoChess-Login'));",
            "if (refused === true || mine !== openings",
            "window.PicoAccount.opened();",
            "window.PicoAccount.setWords(menuCatalog);",
            "node.parentElement.closest('[data-plain]')) continue;",
            "closeBtn.addEventListener('click', closeNow);",
            "if (refused) window.PicoGame.engineChosen(true);",
            "/static/js/account-strip.js",
            "/static/css/account-strip.css",
        ):
            self.assertIn(hook, PAGE)
        self.assertIn("window.PicoAccount.openAt(part.account);", IVORY)


class EngineTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_page_hears_that_an_engine_did_not_start(self):
        display = SimpleNamespace(shared={"system_info": {"engine_name": "Before"}, "game_info": {}})
        with patch("server.EventHandler.write_to_clients") as write:
            await WebDisplay.task(display, Message.ENGINE_FAIL())
        message = write.call_args.args[0]
        self.assertEqual("SystemInfo", message["event"])
        self.assertEqual(("Before", False), (message["msg"]["engine_name"], message["msg"]["engine_ready"]))


if __name__ == "__main__":
    unittest.main()
