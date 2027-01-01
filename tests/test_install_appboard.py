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
from unittest.mock import patch

from packaging.requirements import Requirement

from appliance import system
from appliance.common import Config

REPO_ROOT = Path(__file__).resolve().parents[1]
UNITS = ("picochess-appboard.socket", "picochess-appboard.service")

STAND_INS = {
    "id": 'echo "$FAKE_UID"',
    "logname": '[ -n "$FAKE_LOGNAME" ] && echo "$FAKE_LOGNAME"',
    "systemctl": 'echo "systemctl $*" >> "$CALLS"',
    "sudo": 'echo "sudo $*" >> "$CALLS"\ncase "$*" in *"$FAKE_FAILURE"*) exit 1 ;; esac',
}


class TestRequirements(unittest.TestCase):
    def test_every_supported_python_gets_one_version_of_each_package(self):
        # pyee 16 needs Python 3.12, and Raspberry Pi OS Bookworm has 3.11
        lines = (REPO_ROOT / "appboard/requirements.txt").read_text(encoding="utf-8").splitlines()
        wanted = [Requirement(line) for line in lines if line and not line.startswith("#")]
        for version, pyee in (("3.11", "==13.0.1"), ("3.12", "==16.1.2"), ("3.13", "==16.1.2")):
            with self.subTest(version):
                chosen = [(one.name, str(one.specifier)) for one in wanted
                          if one.marker is None or one.marker.evaluate({"python_version": version})]
                self.assertEqual(len({one.name for one in wanted}), len(chosen))
                self.assertIn(("pyee", pyee), chosen)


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
            "FAKE_FAILURE": "nothing",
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
        self.assertEqual(
            self.calls(),
            [
                "sudo -u player sh REPO/appboard/environment.sh",
                "systemctl stop picochess-appboard.socket picochess-appboard.service",
                "systemctl daemon-reload",
                "systemctl reset-failed picochess-appboard.socket picochess-appboard.service",
                "systemctl enable picochess-appboard.socket",
                "systemctl start picochess-appboard.socket",
                "sudo -u player REPO/appboard/venv/bin/python -m appboard.tryout --check",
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
        # with all rights ("+"), and a computer without this command does without it ("-")
        self.assertIn("ExecStartPre=-+/usr/sbin/rfkill unblock bluetooth", service)
        self.assertIn("DeviceAllow=/dev/rfkill rw", service)  # without it PrivateDevices stops the line above
        for unit in UNITS:
            original = (REPO_ROOT / "etc" / unit).read_text().splitlines()
            self.assertEqual(len(original), len((self.units / unit).read_text().splitlines()))
            self.assertEqual((self.units / unit).stat().st_mode & 0o777, 0o644)

    def test_an_appliance_installs_the_same_units(self):
        """It does that with a program of its own, see install_app_board() in appliance/system.py."""
        self.assertEqual(self.install().returncode, 0)
        with tempfile.TemporaryDirectory() as other, patch.object(system, "ROOT", Path(other)), patch.object(
            system, "systemctl"
        ):
            system.install_app_board(REPO_ROOT, Config(user="player", repo=str(self.repo)))
            for unit in UNITS:
                self.assertEqual((self.units / unit).read_text(), (Path(other) / system.UNITS / unit).read_text())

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
        done = self.install(FAKE_FAILURE="environment.sh")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((self.units / UNITS[0]).exists())
        self.assertFalse([call for call in self.calls() if call.startswith("systemctl")])

    def test_a_check_that_fails(self):
        done = self.install(FAKE_FAILURE="tryout --check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("could not be shown", done.stderr)
        self.assertTrue((self.units / UNITS[0]).exists())

    def test_a_computer_without_an_adapter(self):
        self.adapter.rmdir()
        done = self.install()
        self.assertIn("no Bluetooth adapter", done.stderr)

    def test_remove(self):
        self.install()
        for name in ("venv", "venv.new", "venv.old"):  # the last two are left when the power fails
            (self.repo / "appboard" / name / "bin").mkdir(parents=True)
        done = self.install("remove")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual([path.name for path in self.units.iterdir()], ["picochess.service"])
        self.assertEqual([path.name for path in (self.repo / "appboard").iterdir()], ["requirements.txt"])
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


class TestEnvironment(unittest.TestCase):
    """What appboard/environment.sh does, with a stand-in for Python and its packages."""

    # makes an environment, and says that everything works unless the test wants something else
    PYTHON = """#!/bin/sh
        echo "$(basename "$(dirname "$(dirname "$0")")"): $*" >> "$CALLS"
        case "$*" in
            "$FAKE_FAILURE"*) exit 1 ;;
            "-m venv "*) mkdir -p "$3/bin" && cp "$0" "$3/bin/python" ;;
        esac
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.folder, self.calls_file = root / "appboard", root / "calls"
        self.wanted, self.installed = self.folder / "requirements.txt", self.folder / "venv/installed.txt"
        self.folder.mkdir()
        shutil.copy(REPO_ROOT / "appboard/environment.sh", self.folder)
        self.wanted.write_text("bumble==1\n")
        python = root / "system/bin/python3"
        python.parent.mkdir(parents=True)
        python.write_text(self.PYTHON)
        python.chmod(0o755)
        self.env = {"PATH": f"{python.parent}:{os.environ['PATH']}", "CALLS": str(self.calls_file)}

    def make(self, failure: str = "nothing") -> tuple[int, list[str]]:
        """Run the script from another folder. Returns its exit code and what it asked Python for."""
        self.calls_file.write_text("")
        done = subprocess.run(
            ["sh", str(self.folder / "environment.sh")], cwd="/", env={**self.env, "FAKE_FAILURE": failure}, check=False
        )
        self.assertFalse((self.folder / "venv.old").exists())
        return done.returncode, self.calls_file.read_text().splitlines()

    NEW = [
        "system: -m venv venv.new",
        "venv.new: -m pip install --quiet --disable-pip-version-check -r requirements.txt",
    ]
    LOOK = "venv: -c import bumble.device"

    def test_it_is_made_once(self):
        self.assertEqual(self.make(), (0, self.NEW))
        self.assertEqual(self.make(), (0, [self.LOOK]))
        self.assertEqual({path.name for path in self.folder.iterdir()}, {"environment.sh", "requirements.txt", "venv"})

    def test_other_packages_need_a_new_one(self):
        self.make()
        self.wanted.write_text("bumble==2\n")
        self.assertEqual(self.make(), (0, self.NEW))
        self.assertEqual(self.installed.read_text(), "bumble==2\n")

    def test_one_that_does_not_work_is_replaced(self):
        """A new Python of the system, for example, does not find the packages of the old one."""
        self.make()
        self.assertEqual(self.make(failure="-c import"), (0, [self.LOOK, *self.NEW]))

    def test_without_internet_the_old_one_stays(self):
        self.make()
        self.wanted.write_text("bumble==2\n")
        self.assertEqual(self.make(failure="-m pip"), (1, self.NEW))
        self.assertEqual(self.installed.read_text(), "bumble==1\n")
        self.assertEqual(self.make(), (0, self.NEW))  # what is left of the attempt does no harm


if __name__ == "__main__":
    unittest.main()
