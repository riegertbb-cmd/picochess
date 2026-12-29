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

"""Every language of the menu has every text of the sub pages.

A new sentence on a sub page, in the trainer or in a lesson needs its row in web/words. When a test here
fails, it names the sentence.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import accounts.texts
import appboard.texts
import chessclock.presets
import licenses
from server import _render_manual_markdown
from trainer import texte
from web import words
from web.menu_translate import SUPPORTED_LANGUAGES

ROOT = Path(__file__).resolve().parents[1]
CODE_IN_BRACES = re.compile(r"\{[^{}]*\}")

# The pages whose scripts hold German and English; the script reads them as the browser does.
PAGES = [
    "appliance/network.html",
    "appliance/update.html",
    "appliance/waiting.html",
    "appliance/appliance.js",
    "accounts/login.js",
    "web/picoweb/static/js/accounts.js",
    "web/picoweb/static/js/trainer.js",
    "clockview/chessclock.html",
    "web/picoweb/templates/appboard.html",
]
# Words that are the same everywhere: codes, names of languages and of pieces of a keyboard
NOT_TRANSLATED = {"de", "en", "DE", "GB", "de-DE", "en-GB", "info.date", " h "}


def english_of_the_pages() -> list:
    """Return the English texts of the objects ``{de: ..., en: ...}`` and of the calls ``t(de, en)``."""
    found = []
    for name in PAGES:
        source = (ROOT / name).read_text(encoding="utf-8")
        for match in re.finditer(r"\bt\(\s*'((?:[^'\\]|\\.)*)',\s*'((?:[^'\\]|\\.)*)'\s*\)", source):
            found.append((name, match.group(2).encode("latin-1", "backslashreplace").decode("unicode_escape")))
    return found


class CompleteTest(unittest.TestCase):
    def setUp(self):
        self.english = {row["en"] for row in words.rows()}
        self.german = {row["de"] for row in words.rows()}

    def missing(self, found, known):
        return sorted({"%s: %s" % (where, text) for where, text in found if text and text not in known})

    def test_every_offered_language_has_every_row(self):
        self.assertEqual(set(words.LANGUAGES), set(SUPPORTED_LANGUAGES))
        for row in words.rows():
            for language in words.LANGUAGES:
                self.assertIn(language, row, row["en"])
                if row["de"] and language not in ("fr", "es"):  # "ago" stands in front there
                    self.assertTrue(row[language], "%s: %s" % (language, row["en"]))
                self.assertEqual(
                    sorted(CODE_IN_BRACES.findall(row[language])),
                    sorted(CODE_IN_BRACES.findall(row["en"])),
                    "%s: %s" % (language, row["en"]),
                )

    def test_the_texts_of_the_scripts(self):
        self.assertEqual(self.missing(english_of_the_pages(), self.english | NOT_TRANSLATED), [])

    def test_the_texts_of_the_program(self):
        found = [("accounts", english) for english, _ in accounts.texts.REASONS.values()]
        found += [("appboard", english) for english, _ in appboard.texts.REASONS.values()]
        found += [("appboard", english) for english in appboard.texts.PAGE_MESSAGES_DE]
        found += [("appboard", appboard.texts.NO_HELPER_YET[0])]
        found += [("licenses", english) for _, english in licenses.PAGE.values()]
        found += [("licenses", english) for _, english in licenses.STATUS.values()]
        found += [("licenses", english) for _, english in licenses.SECTIONS.values()]
        found += [("licenses", c["note"]["en"]) for c in licenses.components() if "note" in c]
        found += [("licenses", licenses.notice("en"))]
        self.assertEqual(self.missing(found, self.english), [])

    def test_the_sentences_of_the_trainer(self):
        def strings(value):
            if isinstance(value, str):
                yield value
            else:
                for item in value.values() if isinstance(value, dict) else value:
                    yield from strings(item)

        names = ("GRUND_SAETZE", "HINWEIS_SAETZE", "BRETT_SAETZE", "FARBEN", "MIT_FIGUR", "SAETZE")
        names += ("NICHT_GEFRAGT", "ABSAGEN")
        found = [(name, text) for name in names for text in strings(getattr(texte, name))]
        self.assertEqual(self.missing(found, self.german), [])

    def test_no_german_is_left_in_what_the_trainer_fills_in(self):
        said = [texte.sage("weiter_folge", farbe=farbe) for farbe in texte.FARBEN.values()]
        for number in (1, 3):
            moves = texte.anzahl(number, "Zug", "Zügen")
            said.append(texte.sage("geloest_zuege", zuege=moves))
            said.append(texte.sage("umweg", zuege=texte.anzahl(number + 1, "Zug", "Zügen"), zuege_min=moves))
            said.append(texte.sage("noch", zuege=texte.anzahl(number, "weiteren Zug", "weitere Züge")))
        for squares in ("Es fehlt noch 1 Feld", "Es fehlen noch 3 Felder"):
            said.append(texte.sage("fehlen", felder=squares))
        for language in words.LANGUAGES[1:]:
            for text in said:
                shown = words.from_german(text, language)
                self.assertIsNone(re.search(r"Zug|Züg|Feld|Weiß|Schwarz", shown), shown)
        self.assertEqual(words.from_german(said[0], "fr"), "Bravo ! Maintenant, les Blancs jouent.")

    def test_what_can_go_wrong_with_a_player(self):
        source = (ROOT / "trainer/spieler.py").read_text(encoding="utf-8")
        source += (ROOT / "trainer/host.py").read_text(encoding="utf-8")
        found = re.findall(r'SpielerFehler\([^,()]+, f?"([^"]+)"\)', source)
        self.assertGreater(len(found), 12)
        found += ["Ein Name ist ein Text.", "Ein Name hat 1 bis 20 Zeichen."]
        found.append("Ein Name besteht aus einzelnen sichtbaren Zeichen.")
        for text in found:
            text = re.sub(r"\{(?!fehler)[^{}]*\}", "7", text)
            self.assertIsNotNone(words.find(text, "it", "de"), text)

    def test_the_lessons_that_come_with_picochess(self):
        def texts(value, key=""):
            if isinstance(value, dict):
                for name, item in value.items():
                    yield from texts(item, name)
            elif isinstance(value, list):
                for item in value:
                    yield from texts(item, key)
            elif key in ("titel", "standard", "kinder", "aufgabe", "erklaerung", "text"):
                yield value

        found = [
            (path.name, text)
            for path in sorted((ROOT / "lektionen").glob("*.json"))
            for text in texts(json.loads(path.read_text(encoding="utf-8")))
        ]
        self.assertEqual(self.missing(found, self.german), [])

    def test_the_clock_settings(self):
        for table in (chessclock.presets.GROUP_NAMES, chessclock.presets.METHOD_NAMES, chessclock.presets._WORDS):
            self.assertEqual(set(table), set(words.LANGUAGES))
            for language, entries in table.items():
                self.assertEqual(set(entries), set(table["en"]), language)


class ManualTest(unittest.TestCase):
    def test_every_language_has_the_manual_with_every_heading(self):
        def headings(name: str) -> list:
            text = (words.FOLDER.parents[1] / "manual" / f"user-manual-{name}.md").read_text(encoding="utf-8")
            return [line.split()[0] for line in text.splitlines() if line.startswith("#")]

        english = headings("en-GB")
        for language in words.LANGUAGES:
            if language != "en":
                self.assertEqual(headings(language), english, language)


class ShortManualTest(unittest.TestCase):
    def test_every_language_names_the_same_squares(self):
        def text(name: str) -> str:
            return (words.FOLDER.parents[1] / "manual" / f"short-manual-{name}.md").read_text(encoding="utf-8")

        def facts(name: str) -> tuple:
            lines = text(name).splitlines()
            return [line.split()[0] for line in lines if line.startswith("#")], re.findall(r"\b[a-h][1-8]\b", text(name))

        for language in words.LANGUAGES:
            self.assertEqual(facts(language), facts("en"), language)

    def test_no_stars_are_left_on_the_page(self):
        for language in words.LANGUAGES:
            markdown = (words.FOLDER.parents[1] / "manual" / f"short-manual-{language}.md").read_text(encoding="utf-8")
            self.assertNotIn("**", _render_manual_markdown(markdown), language)


class LookUpTest(unittest.TestCase):
    def test_parts_that_are_filled_in(self):
        self.assertEqual(words.say("x", "Too many wrong attempts. Please wait 7 seconds.", "fr").count("7"), 1)
        self.assertEqual(words.say("nichts", "no such sentence", "es"), "no such sentence")
        self.assertEqual(words.say("Ja", "Yes", "xx"), "Yes")
        # a number stands for a number only
        self.assertIsNone(words.find("Setze matt in zwei Zügen", "es", "de"))

    def test_the_data_of_the_trainer_keeps_codes_and_names(self):
        data = {"grund": "unbekannt", "spieler": {"name": "Weiß"}, "text": "Weiß"}
        shown = words.tree(data, "fr")
        self.assertEqual((shown["grund"], shown["spieler"]["name"]), ("unbekannt", "Weiß"))
        self.assertNotEqual(shown["text"], "Weiß")
        self.assertEqual(words.tree({"text": ""}, "en"), {"text": ""})

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_browser_finds_the_same(self):
        asked = ["Too many wrong attempts. Please wait 7 seconds.", "Cancel", "no such sentence", "Show legal moves"]
        asked += ["Done in 3 moves. But it can be done in 1 move.", "{n} of {all}", "3 of 5", "one of them"]
        program = "var window = {}, document = {currentScript: null};\n" + words.script("it")
        program += "console.log(JSON.stringify(%s.map(window.picoWords.tr)));" % json.dumps(asked)
        done = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(done.stdout), [words.find(text, "it") or text for text in asked])


if __name__ == "__main__":
    unittest.main()
