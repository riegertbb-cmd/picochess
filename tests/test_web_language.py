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

"""The page follows a change of the language and shows PicoChess' own words of the game in it."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from web.menu_translate import SUPPORTED_LANGUAGES, get_menu_catalog

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")


class ShownWordsTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_own_words_are_translated_and_names_of_people_are_not(self):
        functions = "".join(
            re.search(r"^function %s\(.*?^}\n" % name, APP, re.M | re.S).group(0)
            for name in ("headerWord", "shownName")
        )
        names = [
            "Player",
            "Player A",
            "Bobby Player",
            "Mephisto (L1 5s move) (100%)",
            "Fruit (full speed)",
            "Anna 5s move",
            None,
        ]
        script = "var window = {_picoCurrentSettings: {menu_catalog: %s}};\n%s\n" % (
            json.dumps(get_menu_catalog("de")),
            functions,
        )
        script += "console.log(JSON.stringify(%s.map(shownName)));" % json.dumps(names)
        shown = json.loads(subprocess.run(["node", "-e", script], capture_output=True, check=True, text=True).stdout)
        self.assertEqual(
            shown,
            [
                "Spieler",
                "Spieler A",
                "Bobby Player",
                "Mephisto (L1 5s/Zug) (100%)",
                "Fruit (volle Geschwindigkeit)",
                "Anna 5s move",
                "",
            ],
        )

    def test_every_language_has_every_word(self):
        keys = set(re.findall(r"headerWord\('(\w+)'", APP))
        self.assertIn("player", keys)
        for language in SUPPORTED_LANGUAGES:
            catalog = get_menu_catalog(language)
            self.assertLessEqual({"header." + key for key in keys}, set(catalog), language)


class HooksTest(unittest.TestCase):
    """When one of these fails after a merge from upstream, put the hook back."""

    def test_a_new_language_reaches_the_page(self):
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        ivory = (ROOT / "web/picoweb/static/js/ivory.js").read_text(encoding="utf-8")
        self.assertIn("new CustomEvent('picolanguage')", APP)
        self.assertIn("addEventListener('picolanguage'", page)
        self.assertIn("new CustomEvent('picowords')", page)
        self.assertIn("addEventListener('picowords'", ivory)


if __name__ == "__main__":
    unittest.main()
