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
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from dgt.api import Message
from dgt.translate import DgtTranslate
from uci.engine import UciEngine, UciShell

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
        self.write("bin/curl", f'#!/bin/sh\ncp "{self.tmp}/package.tar.gz" "$3"\n', 0o755)
        (self.tmp / "repo").mkdir()
        (self.tmp / "home").mkdir()

    def test_the_large_package_is_installed_without_its_roms(self):
        self.downloads()
        self.run_script("sh", str(ROOT / "install-engines.sh"), "large")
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
        self.run_script("sh", str(ROOT / "install-engines.sh"), "large")
        self.assertEqual([], list(roms.iterdir()))
        self.restore()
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
        self.run_script("sh", str(ROOT / "install-engines.sh"), "large")
        self.restore()
        roms = self.tmp / "repo/engines/mame_emulation/roms"
        self.assertTrue(roms.is_symlink())
        self.assertEqual("in my collection", (roms / "mm4.zip").read_text())

        (roms.parent / "roms").unlink()
        self.write("repo/engines/mame_emulation/roms/mm4.zip", "added since")
        self.restore()
        self.assertEqual("added since", roms.joinpath("mm4.zip").read_text())

    def test_restore_without_a_backup_is_no_fault(self):
        self.downloads()
        self.assertIn("No ROMs", self.restore())

    def test_the_main_installer_restores_after_it_reinstalls(self):
        text = (ROOT / "install-picochess.sh").read_text()
        install = text.index('echo "Installing engines variant: $ENGINE_VARIANT"')
        self.assertIn("restore-engines-from-backup.sh roms", text[install:][:500])


if __name__ == "__main__":
    unittest.main()
