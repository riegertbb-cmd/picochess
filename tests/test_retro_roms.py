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

"""ROMs of historic chess computers are not installed, not lost, and missed with a message."""

import asyncio
import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import keep_roms
from dgt.api import Message
from dgt.display import DgtDisplay
from dgt.translate import DgtTranslate
from mainloop import MainLoop
from uci.engine import UciEngine, UciShell
from uci.engine_provider import EngineProvider

ROOT = Path(__file__).resolve().parent.parent


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def write(self, path: str, text: str = "x", mode: int = 0o644) -> Path:
        target = self.tmp / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        target.chmod(mode)
        return target


# Like MAME without ROMs: it complains, then stays for as long as it is not killed
MISSING = """echo 'mm5.bin NOT FOUND (tried in mm5)' >&2
echo 'Fatal error: Required files are missing, the machine cannot be run.' >&2
sleep 60"""
# Like MAME with all it needs, which also warns about files it can do without
WORKING = """echo 'optional.bin NOT FOUND (tried in mm5)' >&2
while read line; do
    case "$line" in
        uci) echo 'id name Old Computer'; echo uciok ;;
        isready) echo readyok ;;
        quit) exit 0 ;;
    esac
done"""


@unittest.skipUnless(hasattr(os, "killpg") and shutil.which("bash"), "needs a POSIX system")
class MameStartTest(Folder, unittest.IsolatedAsyncioTestCase):
    async def start(self, body: str) -> UciEngine:
        script = self.write("engines/x86_64/mame/mm5", f"#!/bin/bash\n{body}\n", 0o755)
        engine = UciEngine(str(script), UciShell(), "", asyncio.get_running_loop())
        await asyncio.wait_for(engine.open_engine(), 10)
        return engine

    async def test_missing_roms_end_the_start(self):
        engine = await self.start(MISSING)
        self.assertFalse(engine.loaded_ok())
        self.assertTrue(engine.missing_roms)

    async def test_a_working_computer_starts(self):
        engine = await self.start(WORKING)
        try:
            self.assertTrue(engine.loaded_ok())
            self.assertFalse(engine.missing_roms)
        finally:
            await asyncio.wait_for(engine.quit(), 10)

    async def test_another_failure_is_not_blamed_on_roms(self):
        engine = await self.start("echo 'error while loading shared libraries' >&2; exit 127")
        self.assertFalse(engine.loaded_ok())
        self.assertFalse(engine.missing_roms)


class StartWithoutRomsTest(unittest.IsolatedAsyncioTestCase):
    """The saved retro computer has no ROMs when PicoChess starts."""

    async def replace(self, installed, working):
        def engine(file="", **_):
            fake = SimpleNamespace(file=file, open_engine=AsyncMock(), quit=AsyncMock())
            fake.loaded_ok = lambda: file in working
            return fake

        main = SimpleNamespace(
            engine=engine("/e/mame/mm5"),
            state=SimpleNamespace(engine_file="/e/mame/mm5", artwork_in_use=True, dgtmenu=MagicMock()),
            args=SimpleNamespace(engine_level="Level 3"),
            calc_engine_mame_par=lambda: "",
            loop=asyncio.get_running_loop(),
        )
        with patch("mainloop.UciEngine", side_effect=engine), patch("mainloop.asyncio.sleep", AsyncMock()), patch(
            "mainloop.DisplayMsg.show", AsyncMock()
        ) as show, patch("mainloop.local_default_engine_path", lambda: Path("/e/a-stockf")), patch.object(
            EngineProvider, "installed_engines", [{"file": file} for file in installed]
        ):
            await MainLoop._start_without_missing_roms(main, UciShell())
        self.assertTrue(show.await_args_list[0].args[0].missing_roms)
        return main

    async def test_the_default_engine_takes_over(self):
        main = await self.replace(["/e/other", "/e/mame/mm4", "/e/a-stockf"], {"/e/other", "/e/a-stockf"})
        self.assertEqual("/e/a-stockf", main.engine.file)
        self.assertEqual("/e/a-stockf", main.state.engine_file)
        self.assertIsNone(main.args.engine_level)
        self.assertTrue(main._engine_stands_in)
        self.assertFalse(main.state.artwork_in_use)
        main.state.dgtmenu.set_state_current_engine.assert_called_once_with("/e/a-stockf")

    async def test_the_next_engine_and_no_retro_computer(self):
        main = await self.replace(["/e/mame/mm4", "/e/a-stockf", "/e/other"], {"/e/mame/mm4", "/e/other"})
        self.assertEqual("/e/other", main.engine.file)

    async def test_without_any_engine_the_start_fails_as_before(self):
        main = await self.replace(["/e/a-stockf"], set())
        self.assertFalse(main.engine.loaded_ok())
        self.assertEqual("/e/mame/mm5", main.state.engine_file)


class LevelTextTest(unittest.IsolatedAsyncioTestCase):
    async def test_an_engine_without_level_sends_nothing_to_the_clock(self):
        display = SimpleNamespace(dgtmenu=MagicMock())
        display.dgtmenu.get_engine_restart.return_value = False
        with patch("dgt.display.DispatchDgt.fire", AsyncMock()) as fire:
            await DgtDisplay._process_message(
                display, Message.LEVEL(level_text=None, level_name="", do_speak=False)
            )
        fire.assert_not_awaited()


class KeepRomsTest(Folder):
    def test_a_copy_that_breaks_off_leaves_nothing_under_the_name(self):
        self.write("old/mm5.zip", "the good one")
        (self.tmp / "new").mkdir()

        def half(source, target):
            Path(target).write_text("the g")
            raise OSError("disk full")

        with patch("keep_roms.shutil.copy2", half), self.assertRaises(OSError):
            keep_roms.keep(self.tmp / "old", self.tmp / "new")
        self.assertEqual([], list((self.tmp / "new").iterdir()))
        keep_roms.keep(self.tmp / "old", self.tmp / "new")
        self.assertEqual("the good one", (self.tmp / "new/mm5.zip").read_text())

    def test_what_is_left_of_a_power_cut_is_not_taken_along(self):
        self.write(f"old/{keep_roms.PART}abc", "half")
        self.write("old/sensor/cart.zip")
        keep_roms.keep(self.tmp / "old", self.tmp / "new")
        self.assertEqual(["sensor"], [entry.name for entry in (self.tmp / "new").iterdir()])

    def test_a_relative_link_stays_the_same_link(self):
        (self.tmp / "a/b").mkdir(parents=True)
        (self.tmp / "a/b/roms").symlink_to("../../not-plugged-in")
        (self.tmp / "c/d/roms").mkdir(parents=True)
        keep_roms.keep(self.tmp / "a/b/roms", self.tmp / "c/d/roms")
        self.assertEqual("../../not-plugged-in", os.readlink(self.tmp / "c/d/roms"))

    @staticmethod
    def can_open(path: Path) -> bool:
        try:
            with open(path, "rb"):
                return True
        except PermissionError:
            return False

    def test_an_unreadable_file_is_a_failure(self):
        locked = self.write("old/mm5.zip", mode=0o000)
        # the installer gives Python on a DGT Pi the right to read any file
        if os.access(locked, os.R_OK) or self.can_open(locked):
            self.skipTest("this Python may read every file")
        done = subprocess.run(
            [sys.executable, str(ROOT / "keep_roms.py"), str(self.tmp / "old"), str(self.tmp / "new")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(1, done.returncode)


class ClockTextTest(unittest.TestCase):
    def test_every_clock_gets_a_text_that_fits(self):
        for language in ("en", "de", "nl", "fr", "es", "it"):
            translate = DgtTranslate("some", 0, language, "test")
            text = translate.text("Y10_missing_roms")
            self.assertLessEqual(len(text.large_text), 11, language)
            self.assertLessEqual(len(text.medium_text), 8, language)
            self.assertLessEqual(len(text.small_text), 6, language)
            self.assertIn("ROM", text.web_text)
        german = DgtTranslate("some", 0, "de", "test").text("Y10_missing_roms")
        self.assertEqual("ROMs fehlen", german.large_text.strip())

    def test_the_message_says_nothing_unless_it_is_told(self):
        self.assertFalse(getattr(Message.ENGINE_FAIL(), "missing_roms", False))
        self.assertTrue(Message.ENGINE_FAIL(missing_roms=True).missing_roms)


@unittest.skipUnless(shutil.which("bash") and shutil.which("tar"), "needs bash and tar")
class ScriptTest(Folder):
    """The shell scripts, with a download that is made here."""

    def run_script(self, *command: str, **env: str) -> str:
        environment = {
            **os.environ,
            "HOME": str(self.tmp / "home"),
            # the scripts refuse to work for root
            "SUDO_USER": "nobody" if os.getuid() == 0 else "",
            "REPO_DIR": str(self.tmp / "repo"),
            "PATH": f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}",
            **env,
        }
        done = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        return done.stdout

    def downloads(self):
        """A curl that hands out a MAME package with ROMs, and small packages for the rest."""
        self.write("package/mess")
        self.write("package/roms/mm5.zip", "a ROM")
        self.write("package/roms/sensor/cart.zip", "a ROM")
        self.write("package/hash/sensor.xml")
        self.write("package/plugins/roms/keep.lua")
        with tarfile.open(self.tmp / "package.tar.gz", "w:gz") as archive:
            archive.add(self.tmp / "package", arcname=".")
        self.write("bin/uname", "#!/bin/sh\necho x86_64\n", 0o755)
        # the script refuses the large package on an older system, so the tests bring the libraries of a new one
        library = self.write("libstdc++.so.6", "GLIBCXX_3.4.30 GLIBCXX_3.4.32")
        self.write("bin/getconf", "#!/bin/sh\necho glibc 2.41\n", 0o755)
        self.write("bin/ldconfig", f'#!/bin/sh\necho "libstdc++.so.6 (libc6,x86-64) => {library}"\n', 0o755)
        self.write("bin/curl", f'#!/bin/sh\ncp "{self.tmp}/package.tar.gz" "$3"\n', 0o755)
        (self.tmp / "repo").mkdir()
        (self.tmp / "home").mkdir()

    def installer(self) -> Path:
        """The script that installs the engines, with the checksum of the package that is made here."""
        checksum = hashlib.sha256((self.tmp / "package.tar.gz").read_bytes()).hexdigest()
        script, count = re.subn(
            r'(_SHA256=)"[0-9a-f]{64}"', rf'\1"{checksum}"', (ROOT / "install-engines.sh").read_text(encoding="utf-8")
        )
        self.assertGreater(count, 10)
        return self.write("install-engines.sh", script)

    def test_the_large_package_is_installed_without_its_roms(self):
        self.downloads()
        self.run_script("sh", str(self.installer()), "large")
        emulation = self.tmp / "repo/engines/mame_emulation"
        self.assertTrue((emulation / "mess").is_file())
        self.assertTrue((emulation / "hash/sensor.xml").is_file())
        self.assertTrue((emulation / "plugins/roms/keep.lua").is_file())
        self.assertTrue((emulation / "roms").is_dir())
        self.assertEqual([], list((emulation / "roms").iterdir()))

    def backup(self) -> Path:
        return self.tmp / "home/pico_backups/current/engines_backup/mame_emulation/roms"

    def move(self):
        self.run_script("bash", str(ROOT / "move-engines-to-backup.sh"))

    def restore(self) -> str:
        return self.run_script("sh", str(ROOT / "restore-engines-from-backup.sh"), "roms")

    def test_a_reinstall_keeps_the_roms_of_the_computer(self):
        self.downloads()
        roms = self.tmp / "repo/engines/mame_emulation/roms"
        self.write("repo/engines/mame_emulation/roms/mm5.zip", "mine")
        self.write("repo/engines/mame_emulation/roms/sensor/cart.zip", "mine too")
        self.move()
        # the clock menu and a reinstall by hand run only this afterwards
        shutil.copy(ROOT / "restore-engines-from-backup.sh", self.tmp / "repo")
        shutil.copy(ROOT / "keep_roms.py", self.tmp / "repo")
        self.run_script("sh", str(self.installer()), "large")
        self.assertEqual("mine", (roms / "mm5.zip").read_text())
        self.assertEqual("mine too", (roms / "sensor/cart.zip").read_text())

    def test_a_second_move_does_not_drop_roms_that_only_the_backup_has(self):
        self.downloads()
        self.write("repo/engines/mame_emulation/roms/first.zip", "first")
        self.write("repo/engines/mame_emulation/roms/both.zip", "older")
        self.move()
        # for example an installation that broke off, then ROMs added by hand
        self.write("repo/engines/mame_emulation/roms/both.zip", "newer")
        self.move()
        self.assertEqual("first", (self.backup() / "first.zip").read_text())
        self.assertEqual("newer", (self.backup() / "both.zip").read_text())

    def test_restore_replaces_no_rom_and_keeps_a_link(self):
        self.downloads()
        collection = self.tmp / "collection"
        self.write("collection/mm4.zip", "in my collection")
        (self.tmp / "repo/engines/mame_emulation").mkdir(parents=True)
        (self.tmp / "repo/engines/mame_emulation/roms").symlink_to(collection)
        self.move()
        self.run_script("sh", str(self.installer()), "large")
        self.restore()
        roms = self.tmp / "repo/engines/mame_emulation/roms"
        self.assertTrue(roms.is_symlink())
        self.assertEqual("in my collection", (roms / "mm4.zip").read_text())

        (roms.parent / "roms").unlink()
        self.write("repo/engines/mame_emulation/roms/mm4.zip", "added since")
        self.restore()
        self.assertEqual("added since", roms.joinpath("mm4.zip").read_text())

    def test_restoring_mame_keeps_the_roms_added_since(self):
        self.downloads()
        self.write("repo/engines/mame_emulation/roms/first.zip", "first")
        self.write("repo/engines/mame_emulation/mess", "old")
        self.move()
        self.write("repo/engines/mame_emulation/roms/later.zip", "later")
        self.run_script("sh", str(ROOT / "restore-engines-from-backup.sh"), "mame")
        emulation = self.tmp / "repo/engines/mame_emulation"
        self.assertEqual("old", (emulation / "mess").read_text())
        self.assertEqual(["first.zip", "later.zip"], sorted(p.name for p in (emulation / "roms").iterdir()))

    def test_a_failed_copy_of_the_roms_leaves_the_engines_in_place(self):
        self.downloads()
        self.write("repo/engines/mame_emulation/roms/first.zip", "first")
        self.move()
        # the ROM folder is now a link to a disk that is not plugged in
        self.write("repo/engines/x86_64/a-stockf", "engine")
        (self.tmp / "repo/engines/mame_emulation").mkdir(parents=True)
        (self.tmp / "repo/engines/mame_emulation/roms").symlink_to(self.tmp / "not-plugged-in")
        with self.assertRaises(AssertionError):
            self.move()
        self.assertTrue((self.tmp / "repo/engines/x86_64/a-stockf").is_file())
        self.assertTrue((self.tmp / "repo/engines/mame_emulation/roms").is_symlink())
        self.assertEqual("first", (self.backup() / "first.zip").read_text())

    def test_restoring_mame_keeps_the_newer_rom(self):
        self.downloads()
        self.write("repo/engines/mame_emulation/roms/mm5.zip", "broken")
        self.move()
        self.write("repo/engines/mame_emulation/roms/mm5.zip", "replaced since")
        self.run_script("sh", str(ROOT / "restore-engines-from-backup.sh"), "mame")
        engines = self.tmp / "repo/engines"
        self.assertEqual("replaced since", (engines / "mame_emulation/roms/mm5.zip").read_text())
        self.assertEqual(["mame_emulation"], [entry.name for entry in engines.iterdir()])

    def test_restoring_mame_after_a_power_cut_takes_the_folder_set_aside(self):
        self.downloads()
        self.write("repo/engines/mame_emulation/roms/first.zip", "first")
        self.move()
        self.write("repo/engines/.mame_emulation.old/roms/later.zip", "later")
        self.run_script("sh", str(ROOT / "restore-engines-from-backup.sh"), "mame")
        roms = self.tmp / "repo/engines/mame_emulation/roms"
        self.assertEqual(["first.zip", "later.zip"], sorted(p.name for p in roms.iterdir()))

    def test_restore_without_a_backup_is_no_fault(self):
        self.downloads()
        self.assertIn("No ROMs", self.restore())

    def test_the_main_installer_restores_after_it_reinstalls(self):
        text = (ROOT / "install-picochess.sh").read_text()
        install = text.index('echo "Installing engines variant: $ENGINE_VARIANT"')
        self.assertIn("restore-engines-from-backup.sh roms", text[install:][:500])


if __name__ == "__main__":
    unittest.main()
