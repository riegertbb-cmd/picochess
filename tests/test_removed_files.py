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

"""Files of others that must not come back with a merge, and the source that belongs to dgtpicom."""

import hashlib
import unittest
from pathlib import Path

import licenses

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web/picoweb"


class RemovedFilesTest(unittest.TestCase):
    def test_photos_and_protocol_of_dgt_stay_removed(self):
        self.assertEqual(["favicon.ico"], sorted(path.name for path in (WEB / "static/img").iterdir()))
        self.assertEqual([], list((ROOT / "manual").glob("*.pdf")))
        for name in ("css/clock-photo.css", "js/clock-photo.js"):
            self.assertFalse((WEB / "static" / name).exists(), name)

    def test_documents_without_a_licence_stay_removed(self):
        """The short manual has one of our own (manual/), the other is the same text as the .md beside it."""
        self.assertFalse((WEB / "static/manual/ShortManual.pdf").exists())
        self.assertFalse((ROOT / "docs/picochess_move_cycle.pdf").exists())
        self.assertTrue((ROOT / "docs/picochess_move_cycle.md").is_file())

    def test_no_page_asks_for_the_photos(self):
        for path in [ROOT / "server.py", *(WEB / "templates").glob("*.html"), *(WEB / "static").glob("[cj]s/*.[cj]s*")]:
            text = path.read_text(encoding="utf-8", errors="replace")
            for word in ("dgt3000-original", "dgt3000-limited", "clock-photo", "/clock?artwork"):
                with self.subTest(file=path.name, word=word):
                    self.assertNotIn(word, text)


class DgtpicomSourceTest(unittest.TestCase):
    """The licence asks for the source of exactly the programs that are passed on."""

    SOURCE = ROOT / "etc/dgtpicom-source"

    def test_the_source_is_complete(self):
        for name in ("COPYING.txt", "Makefile", "dgtpicom.c", "dgtpicom.h", "dgtpicom_dgt3000.h"):
            self.assertTrue((self.SOURCE / name).is_file(), name)

    def test_the_programs_are_those_the_source_was_compared_with(self):
        note = (self.SOURCE / "SOURCE.md").read_text(encoding="utf-8")
        programs = sorted((ROOT / "etc").glob("*/dgtpicom*"))
        programs = [path for path in programs if path.parent != self.SOURCE]
        self.assertEqual(2, len(programs))
        for path in programs:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertIn(f"{digest}  {path.relative_to(ROOT).as_posix()}", note)

    def test_the_list_of_licences_names_it(self):
        entry = next(entry for entry in licenses.components() if entry["id"] == "dgtpicom")
        self.assertIn("etc/dgtpicom-source", entry["source"])
        self.assertEqual("GPL-3.0-or-later", entry["license"])


if __name__ == "__main__":
    unittest.main()
