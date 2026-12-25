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

"""The list of third-party components, its page and the notes beside the engines."""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import tornado.testing
import tornado.web

import licenses
from licenses import engine_notes
from server import LicensesPageHandler, LicenseTextHandler

ROOT = Path(__file__).resolve().parents[1]


class ComponentsTest(unittest.TestCase):
    def test_entries_are_complete(self):
        entries = licenses.components()
        self.assertEqual(len(entries), len({entry["id"] for entry in entries}))
        files = [name for entry in entries for name in entry.get("engine_files", ())]
        self.assertEqual(len(files), len(set(files)))
        for entry in entries:
            with self.subTest(entry["id"]):
                self.assertIn(entry["section"], licenses.SECTIONS)
                self.assertIn(entry["status"], licenses.STATUS)
                self.assertTrue(entry["name"])
                for key in ("version", "author", "license", "source"):
                    self.assertIsInstance(entry[key], str)
                for language in licenses.LANGUAGES:
                    if "note" in entry:
                        self.assertTrue(entry["note"][language])
                for name in entry.get("texts", ()):
                    self.assertIn(name, licenses.text_names())
                if entry["status"] == "clear":
                    self.assertTrue(entry["license"], "on record needs a licence")

    def test_every_python_requirement_is_listed_with_its_version(self):
        listed = {e["name"].lower(): e["version"] for e in licenses.components() if e["section"] == "python"}
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
            match = re.match(r"([A-Za-z0-9_.-]+)==([^;\s]+)", line)
            if match:
                with self.subTest(match[1]):
                    self.assertEqual(match[2], listed.get(match[1].lower()))

    def test_every_voice_is_listed(self):
        listed = {e["name"] for e in licenses.components() if e["section"] == "voices"}
        voices = ROOT / "talker" / "voices"
        for folder in voices.glob("*/*"):
            if folder.is_dir():
                name = f"{folder.parent.name}: {folder.name}"
                with self.subTest(name):
                    self.assertTrue(any(entry.startswith(name) for entry in listed))

    def test_third_party_md_is_up_to_date(self):
        written = (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
        self.assertEqual(licenses.markdown(), written, "run: python3 -m licenses")


class EngineNotesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engines = Path(folder.name) / "engines"

    def make(self, name: str, mode: int = 0o755) -> Path:
        path = self.engines / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
        path.chmod(mode)
        return path

    def test_notes_and_texts_are_put_beside_the_engines(self):
        for name in ("aarch64/a-stockf", "aarch64/NNUE/StockfishNN", "aarch64/own-engine", "lc0_weights/maia-1100.pb.gz"):
            self.make(name)
        self.make("aarch64/engines.ini")
        self.make("aarch64/a-stockf.uci")
        (self.engines / "aarch64/classic").symlink_to("a-stockf")
        (self.engines / "script_engines/sunfish").mkdir(parents=True)
        engine_notes.write_notes(self.engines)
        note = (self.engines / "aarch64/a-stockf.source.txt").read_text()
        self.assertIn("official-stockfish", note)
        self.assertIn("COPYING.GPL-3.0.txt", note)
        self.assertIn("GNU GENERAL PUBLIC LICENSE", (self.engines / "aarch64/COPYING.GPL-3.0.txt").read_text())
        self.assertTrue((self.engines / "aarch64/NNUE/StockfishNN.source.txt").is_file())
        self.assertIn("unclear", (self.engines / "aarch64/own-engine.source.txt").read_text())
        self.assertIn("maia-1100.pb.gz", (self.engines / "lc0_weights/SOURCES.txt").read_text())
        self.assertTrue((self.engines / "script_engines/sunfish.source.txt").is_file())
        notes = sorted(p.name for p in (self.engines / "aarch64").glob("*.source.txt"))
        self.assertEqual(["a-stockf.source.txt", "own-engine.source.txt"], notes)

        before = sorted(str(p) for p in self.engines.rglob("*"))
        engine_notes.write_notes(self.engines)  # a second run adds nothing
        self.assertEqual(before, sorted(str(p) for p in self.engines.rglob("*")))

    def test_linked_folders_are_left_alone(self):
        live = self.engines.parent / "live"
        live.mkdir()
        (live / "maia-1100.pb.gz").write_text("x")
        self.engines.mkdir()
        (self.engines / "lc0_weights").symlink_to(live, target_is_directory=True)
        engine_notes.write_notes(self.engines)
        self.assertEqual(["maia-1100.pb.gz"], [p.name for p in live.iterdir()])

    def test_runs_as_the_script_the_installers_call(self):
        self.make("aarch64/a-stockf")
        result = subprocess.run(
            [sys.executable, str(ROOT / "licenses" / "engine_notes.py"), str(self.engines)],
            cwd=os.sep, capture_output=True, text=True, check=False,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((self.engines / "aarch64/a-stockf.source.txt").is_file())


class LicensesPageTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        return tornado.web.Application(
            [(r"/licenses", LicensesPageHandler), (r"/licenses/text/([A-Za-z0-9._-]+)", LicenseTextHandler)]
        )

    def test_page_in_both_languages_without_a_way_outside(self):
        for language, title in (("de", "Lizenzen und Quellen"), ("en", "Licences and sources")):
            with self.subTest(language):
                body = self.fetch(f"/licenses?lang={language}").body.decode()
                self.assertIn(f"<h1>{title}</h1>", body)
                self.assertIn(licenses.notice(language).split(":")[0], body)
                # the display of the appliance may open no other address
                self.assertEqual([], re.findall(r'(?:href|src)="(?:https?:)?//[^"]*"', body))

    def test_licence_texts(self):
        response = self.fetch("/licenses/text/GPL-3.0")
        self.assertEqual(200, response.code)
        self.assertIn("text/plain", response.headers["Content-Type"])
        self.assertIn(b"GNU GENERAL PUBLIC LICENSE", response.body)
        for name in licenses.text_names():
            self.assertEqual(200, self.fetch(f"/licenses/text/{name}").code, name)
        for bad in ("nothing", "..", "..%2F__init__.py", "../__init__.py"):
            self.assertEqual(404, self.fetch(f"/licenses/text/{bad}").code, bad)


if __name__ == "__main__":
    unittest.main()
