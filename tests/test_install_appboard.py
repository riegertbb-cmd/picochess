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


"""The installer of the Bluetooth service, with stand-ins for every command that changes the system.

A copy of the script runs in a directory of its own. The stand-ins only write down
what they were asked to do.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
UNITS = ("picochess-appboard.socket", "picochess-appboard.service")

STAND_INS = {
    "id": 'echo "$FAKE_UID"',
    "logname": '[ -n "$FAKE_LOGNAME" ] && echo "$FAKE_LOGNAME"',
    "sleep": "exit 0",
    "systemctl": 'echo "systemctl $*" >> "$CALLS"',
    "sudo": 'echo "sudo $*" >> "$CALLS"\ncase "$*" in *"$FAKE_FAILURE"*) exit 1 ;; esac',
    "rfkill": 'echo "rfkill $*" >> "$CALLS"\n[ "$1" = list ] && echo "        Soft blocked: $FAKE_BLOCKED" || true',
}


class TestInstaller(unittest.TestCase):
    """What install-appboard.sh does to a computer."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.repo, self.system, self.calls_file = root / "chess", root / "system", root / "calls"
        for path in ("install-appboard.sh", "appboard/requirements.txt", *(f"etc/{unit}" for unit in UNITS)):
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO_ROOT / path, self.repo / path)
        self.units = self.system / "etc/systemd/system"
        self.units.mkdir(parents=True)
        (self.units / "picochess.service").write_text("[Service]\nUser=player\nGroup=player\n")
        self.adapter = self.system / "sys/class/bluetooth/hci0"
        self.adapter.mkdir(parents=True)
        commands = root / "bin"
        commands.mkdir()
        for name, does in STAND_INS.items():
            (commands / name).write_text(f"#!/bin/sh\n{does}\n")
            (commands / name).chmod(0o755)
        self.env = {
            "PATH": f"{commands}:{os.environ['PATH']}",
            "CALLS": str(self.calls_file),
            "APPBOARD_SYSTEM_ROOT": str(self.system),
            "SUDO_USER": "somebody",
            "FAKE_UID": "0",
            "FAKE_LOGNAME": "",
            "FAKE_FAILURE": "pip --version",  # no environment yet
            "FAKE_BLOCKED": "no",
        }

    def install(self, *arguments: str, **env: str) -> subprocess.CompletedProcess:
        """Run the copy of the script."""
        self.calls_file.write_text("")
        return subprocess.run(
            ["sh", str(self.repo / "install-appboard.sh"), *arguments],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
        )

    def calls(self) -> list[str]:
        """Return what the script has asked for, with short paths."""
        return self.calls_file.read_text().replace(str(self.repo), "REPO").splitlines()

    def test_install(self):
        done = self.install()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        python = "sudo -u player REPO/appboard/venv/bin/python"
        self.assertEqual(
            self.calls(),
            [
                f"{python} -m pip --version",
                "sudo -u player python3 -m venv --clear REPO/appboard/venv",
                f"{python} -m pip install --quiet --disable-pip-version-check --upgrade -r REPO/appboard/requirements.txt",
                "systemctl stop picochess-appboard.socket picochess-appboard.service",
                "systemctl daemon-reload",
                "systemctl reset-failed picochess-appboard.socket picochess-appboard.service",
                "systemctl enable picochess-appboard.socket",
                "systemctl start picochess-appboard.socket",
                "rfkill list bluetooth",
                f"{python} -m appboard.tryout --check",
            ],
        )

    def test_units_fit_the_user_and_the_place(self):
        self.assertEqual(self.install().returncode, 0)
        socket_unit, service = ((self.units / unit).read_text().splitlines() for unit in UNITS)
        self.assertIn("SocketUser=player", socket_unit)
        self.assertIn("User=player", service)
        self.assertIn(f"WorkingDirectory={self.repo}", service)
        self.assertIn(
            f"ExecStart={self.repo}/appboard/venv/bin/python -m appboard.helper --idle 30",
            service,
        )
        for unit in UNITS:
            original = (REPO_ROOT / "etc" / unit).read_text().splitlines()
            self.assertEqual(len(original), len((self.units / unit).read_text().splitlines()))
            self.assertEqual((self.units / unit).stat().st_mode & 0o777, 0o644)

    def test_renewing_keeps_the_environment(self):
        done = self.install(FAKE_FAILURE="nothing")
        self.assertEqual(done.returncode, 0)
        self.assertFalse([call for call in self.calls() if "-m venv" in call])
        self.assertTrue([call for call in self.calls() if "pip install" in call])

    def test_the_user_of_the_service(self):
        (self.units / "picochess.service").unlink()
        self.assertEqual(self.install().returncode, 0)
        self.assertIn("User=somebody", (self.units / UNITS[1]).read_text())
        self.assertEqual(self.install(SUDO_USER="root", FAKE_LOGNAME="other").returncode, 0)
        self.assertIn("User=other", (self.units / UNITS[1]).read_text())

    def test_without_a_user_nothing_is_done(self):
        (self.units / "picochess.service").unlink()
        done = self.install(SUDO_USER="root")
        self.assertEqual(done.returncode, 1)
        self.assertIn("which user", done.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse((self.units / UNITS[0]).exists())

    def test_packages_that_can_not_be_installed(self):
        done = self.install(FAKE_FAILURE="pip install")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((self.units / UNITS[0]).exists())
        self.assertFalse([call for call in self.calls() if call.startswith("systemctl")])

    def test_a_check_that_fails(self):
        done = self.install(FAKE_FAILURE="tryout --check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("could not be shown", done.stderr)
        self.assertTrue((self.units / UNITS[0]).exists())

    def test_bluetooth_that_is_blocked(self):
        done = self.install(FAKE_BLOCKED="yes")
        self.assertEqual(done.returncode, 0)
        self.assertIn("rfkill unblock bluetooth", self.calls())

    def test_a_computer_without_an_adapter(self):
        self.adapter.rmdir()
        done = self.install()
        self.assertIn("no Bluetooth adapter", done.stderr)

    def test_remove(self):
        self.install()
        environment = self.repo / "appboard/venv/bin"
        environment.mkdir(parents=True)
        done = self.install("remove")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual([path.name for path in self.units.iterdir()], ["picochess.service"])
        self.assertFalse((self.repo / "appboard/venv").exists())
        self.assertTrue((self.repo / "appboard/requirements.txt").exists())
        self.assertEqual(
            self.calls(),
            [
                "systemctl stop picochess-appboard.socket picochess-appboard.service",
                "systemctl disable picochess-appboard.socket",
                "systemctl daemon-reload",
            ],
        )

    def test_only_as_root(self):
        done = self.install(FAKE_UID="1000")
        self.assertEqual(done.returncode, 1)
        self.assertIn("as root", done.stderr)
        self.assertEqual(self.calls(), [])

    def test_help_and_wrong_options(self):
        for option in ("-h", "--help"):
            done = self.install(option, FAKE_UID="1000")
            self.assertEqual(done.returncode, 0)
            self.assertIn("Usage:", done.stdout)
        done = self.install("uninstall")
        self.assertEqual(done.returncode, 2)
        self.assertIn("Usage:", done.stderr)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
