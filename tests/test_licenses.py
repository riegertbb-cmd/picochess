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

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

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
        twice = {name for name in files if files.count(name) > 1}
        self.assertEqual({"a-stockf"}, twice)  # only its checksum tells which of the two it is
        for entry in entries:
            for name in twice & set(entry.get("engine_files", ())):
                self.assertTrue(entry["sha256"][name], entry["id"])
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

    def test_the_copyright_notices_are_filled_in(self):
        for name in licenses.text_names():
            if name.startswith(("MIT", "BSD")) and name != "MIT-0":
                with self.subTest(name):
                    content = (licenses.TEXTS / f"{name}.txt").read_text(encoding="utf-8")
                    self.assertNotRegex(content, r"<(year|owner|copyright holders)>")
                    self.assertIn("opyright", content)

    def test_every_licence_text_has_the_licence_and_not_only_names(self):
        for name in licenses.text_names():
            if not name.startswith("NOTICE"):
                with self.subTest(name):
                    content = (licenses.TEXTS / f"{name}.txt").read_text(encoding="utf-8")
                    self.assertGreater(len(content), 800)
                    self.assertRegex(content, r"(?i)warrant|as is")

    def test_every_licence_that_is_on_record_has_its_text(self):
        for entry in licenses.components():
            # Debian brings the texts of its packages itself
            if entry["section"] != "system" and entry["status"] in ("clear", "likely") and entry["license"] != "public domain":
                if entry["license"]:
                    with self.subTest(entry["id"]):
                        self.assertTrue(entry.get("texts"))

    def test_checksums_belong_to_engine_files(self):
        for entry in licenses.components():
            for name, sums in entry.get("sha256", {}).items():
                with self.subTest(name):
                    self.assertIn(name, entry["engine_files"])
                    for value in sums:
                        self.assertRegex(value, r"^[0-9a-f]{64}$")
        recorded = {name for e in licenses.components() for name in e.get("sha256", {})}
        for name in ("a-stockf", "NNUE/StockfishNN", "lc0v0321", "maia-1500.pb.gz", "792013-192x15.txt", "c-patricia"):
            self.assertIn(name, recorded)

    def test_every_python_requirement_is_listed_with_its_version(self):
        # "2.3.5, 2.5.5": Windows with a new Python needs another version
        listed = {
            e["name"].lower(): e["version"].split(", ") for e in licenses.components() if e["section"] == "python"
        }
        for file in ("requirements.txt", "appboard/requirements.txt"):
            for line in (ROOT / file).read_text(encoding="utf-8").splitlines():
                match = re.match(r"([A-Za-z0-9_.-]+)==([^;\s]+)", line)
                if match:
                    with self.subTest(file=file, package=match[1]):
                        self.assertIn(match[2], listed.get(match[1].lower(), []))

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

    def survey(self, *names: str) -> None:
        """Take the small files of these tests for the surveyed ones."""
        entries = licenses.components()
        for entry in entries:
            for name in entry.get("engine_files", ()):
                if name in names:
                    entry.setdefault("sha256", {})[name] = [hashlib.sha256(b"x").hexdigest()]
        patcher = patch.object(engine_notes, "components", lambda: entries)
        patcher.start()
        self.addCleanup(patcher.stop)

    def read(self, name: str) -> str:
        return (self.engines / name).read_text(encoding="utf-8")

    def test_an_engine_that_was_replaced_is_not_called_by_the_old_name(self):
        engine = self.make("aarch64/a-stockf")
        engine.write_text("something of my own")
        engine_notes.write_notes(self.engines)
        note = self.read("aarch64/a-stockf.source.txt")
        self.assertIn("This is not the surveyed file", note)
        self.assertNotIn("Licence / Lizenz", note)
        self.assertFalse((self.engines / "aarch64/COPYING.GPL-3.0.txt").exists())

    def test_a_pc_has_checksums_of_its_own(self):
        self.make("x86_64/a-stockf")
        engine_notes.write_notes(self.engines)
        self.assertIn("This is not the surveyed file", self.read("x86_64/a-stockf.source.txt"))
        for entry in licenses.components():
            # everything that is built for a machine was recorded for both
            for name, sums in entry.get("sha256", {}).items():
                if entry["section"] in ("engines", "large") and not name.endswith(".nnue"):
                    only_one = name in ("extra/fics", "b-lc0") or (entry["id"], name) == ("stockfish19", "a-stockf")
                    self.assertEqual(1 if only_one else 2, len(sums), name)

    def test_the_same_name_can_be_another_engine(self):
        """The small package for a PC calls Stockfish 19 what is Stockfish 16 everywhere else."""
        for entry in ("stockfish16", "stockfish19"):
            entries = licenses.components()
            for one in entries:
                if "a-stockf" in one.get("engine_files", ()):
                    content = b"x" if one["id"] == entry else b"another"
                    one["sha256"]["a-stockf"] = [hashlib.sha256(content).hexdigest()]
            self.make("x86_64/a-stockf")
            with patch.object(engine_notes, "components", lambda entries=entries: entries):
                engine_notes.write_notes(self.engines)
            self.assertIn(f"Marke sf_{entry[-2:]}", self.read("x86_64/a-stockf.source.txt"))

    def test_the_default_net_and_a_net_of_the_owner(self):
        self.make("lc0_weights/792013-192x15.txt", 0o644)
        self.make("lc0_weights/mine.pb.gz", 0o644)
        self.make("lc0_weights/readme.txt", 0o644)
        self.survey("792013-192x15.txt")
        engine_notes.write_notes(self.engines)
        notes = self.read("lc0_weights/SOURCES.txt")
        self.assertIn("== 792013-192x15.txt ==", notes)
        self.assertIn("792013-192x15 is the default", notes)
        self.assertIn("mine.pb.gz\n\nHerkunft und Lizenz sind nicht erfasst", notes)
        self.assertNotIn("readme.txt", notes)

    def test_the_engines_stay_as_they_are(self):
        engine = self.make("aarch64/a-stockf", 0o750)
        before = engine.read_bytes(), engine.stat().st_mode, engine.stat().st_mtime_ns
        engine_notes.write_notes(self.engines)
        self.assertEqual(before, (engine.read_bytes(), engine.stat().st_mode, engine.stat().st_mtime_ns))

    def test_a_file_that_cannot_be_read_does_not_stop_the_others(self):
        for name in ("aarch64/a-stockf", "aarch64/lc0v0321", "lc0_weights/maia-1100.pb.gz"):
            self.make(name)
        self.survey("a-stockf", "lc0v0321", "maia-1100.pb.gz")
        original = engine_notes.checksum

        def checksum(path):
            if path.name == "a-stockf":
                raise PermissionError(13, "Permission denied")
            return original(path)

        with patch.object(engine_notes, "checksum", checksum), patch("builtins.print") as printed:
            self.assertEqual(1, engine_notes.main([str(self.engines)]))
        self.assertIn("a-stockf: Permission denied", printed.call_args.args[0])
        self.assertIn("was not compared", self.read("aarch64/a-stockf.source.txt"))
        self.assertIn("LeelaChessZero", self.read("aarch64/lc0v0321.source.txt"))
        self.assertIn("maia-1100", self.read("lc0_weights/SOURCES.txt"))

    def test_only_changed_files_are_read_again(self):
        engine = self.make("aarch64/a-stockf")
        self.make("aarch64/lc0v0321")
        self.survey("a-stockf", "lc0v0321")
        with patch.object(engine_notes, "checksum", wraps=engine_notes.checksum) as read:
            engine_notes.write_notes(self.engines)
            self.assertEqual(2, read.call_count)
            read.reset_mock()
            engine_notes.write_notes(self.engines)
            self.assertEqual(0, read.call_count)
            times = engine.stat().st_atime_ns, engine.stat().st_mtime_ns
            time.sleep(0.05)  # the time of the last change is coarse on some file systems
            engine.write_text("y")  # the same size, and the old time of the content put back
            os.utime(engine, ns=times)
            engine_notes.write_notes(self.engines)
            self.assertEqual([engine], [call.args[0] for call in read.call_args_list])
        self.assertIn("not the surveyed file", self.read("aarch64/a-stockf.source.txt"))
        (self.engines / engine_notes.CACHE).write_text("damaged")
        self.assertEqual([], engine_notes.write_notes(self.engines))

    def test_a_damaged_list_is_reported_and_nothing_breaks(self):
        self.make("aarch64/a-stockf")
        with patch.object(engine_notes, "components", side_effect=json.JSONDecodeError("broken", "", 0)):
            self.assertEqual(1, engine_notes.main([str(self.engines)]))

    def test_notes_and_texts_are_put_beside_the_engines(self):
        for name in ("aarch64/a-stockf", "aarch64/NNUE/StockfishNN", "aarch64/own-engine", "lc0_weights/maia-1100.pb.gz"):
            self.make(name)
        self.make("aarch64/engines.ini")
        self.survey("a-stockf", "NNUE/StockfishNN", "maia-1100.pb.gz")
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

    def test_a_damaged_list_leaves_a_way_back(self):
        with patch.object(licenses, "components", side_effect=json.JSONDecodeError("broken", "", 0)):
            response = self.fetch("/licenses?lang=en")
        self.assertEqual(200, response.code)
        self.assertIn(b'href="/"', response.body)
        self.assertIn(b"cannot be read", response.body)

    def test_the_warning_colour_can_be_read_on_white(self):
        style = (ROOT / "web/picoweb/templates/licenses_style.html").read_text(encoding="utf-8")
        light = re.search(r'--warn: {{ "(#[0-9a-f]{6})" if theme == "light"', style)[1]
        channel = [int(light[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channel]
        luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
        self.assertGreaterEqual(1.05 / (luminance + 0.05), 4.5)

    def test_licence_texts(self):
        response = self.fetch("/licenses/text/GPL-3.0?lang=de")
        self.assertEqual(200, response.code)
        # a page, not a bare text: the display has no back button, and only pages get the one of the appliance
        self.assertIn("text/html", response.headers["Content-Type"])
        body = response.body.decode()
        self.assertIn("GNU GENERAL PUBLIC LICENSE", body)
        self.assertIn('href="/licenses?lang=de"', body)
        self.assertIn('href="/"', body)
        self.assertIn("</body>", body)
        self.assertIn("Copyright (c) 2024 Adam Kulju", self.fetch("/licenses/text/MIT-Patricia").body.decode())
        self.assertIn("&lt;", self.fetch("/licenses/text/GPL-3.0").body.decode())  # the text is masked
        for name in licenses.text_names():
            self.assertEqual(200, self.fetch(f"/licenses/text/{name}").code, name)
        for bad in ("nothing", "..", "..%2F__init__.py", "../__init__.py"):
            self.assertEqual(404, self.fetch(f"/licenses/text/{bad}").code, bad)


if __name__ == "__main__":
    unittest.main()
