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


"""Tests of the PicoChess appliance: updates, system files, kiosk, web pages and the installer.

Nothing here changes the computer: the updater works on Git repositories in a temporary
folder, and every command that would need root is a stub that writes down its call.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import tornado.testing
import tornado.web

from appliance import boot, common, kiosk, system, update, web
from appliance.common import Config
from appliance.update import Updater
from web import words as page_words

ROOT = Path(__file__).resolve().parents[1]
USER = os.environ.get("USER") or "root"


def git(folder: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false"]
    result = subprocess.run(["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True)
    return result.stdout.strip()


class ApplianceTestCase(unittest.TestCase):
    """Gives each test its own folder for everything the appliance keeps on the computer."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name, value in (
            ("CONFIG_FILE", self.folder / "appliance.conf"),
            ("STATE_DIR", self.folder / "state"),
        ):
            patcher = patch.object(common, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, name: str, text: str) -> Path:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class UpdaterTest(ApplianceTestCase):
    """The updater with real Git repositories. PicoChess is a small program here, systemd a stub."""

    def setUp(self):
        super().setUp()
        self.fork = self.folder / "fork"
        self.fork.mkdir()
        git(self.fork, "init", "-q", "-b", "master")
        for name, text in {
            "picochess.py": "print('picochess')\n",
            "requirements.txt": "chess\n",
            "etc/picochess.service": "[Service]\n",
            "appliance/packages.txt": "git\n",
            ".gitignore": "picochess.ini\nengines/\nvenv/\nvenv.*/\n",
            "settings.txt": "original\n",
        }.items():
            path = self.fork / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.old = self.publish("first version")
        self.repo = self.folder / "picochess"
        subprocess.run(["git", "clone", "-q", str(self.fork), str(self.repo)], check=True)
        self.write("picochess/picochess.ini", "language = de\n")
        self.write("picochess/engines/rom.zip", "a ROM\n")
        python = self.write("picochess/venv/bin/python", f'#!/bin/sh\necho "$@" >> {self.folder}/python.log\nexec python3 "$@"\n')
        python.chmod(0o755)
        self.updater = update.Updater(Config(user="nobody-here", repo=str(self.repo), url=str(self.fork)))
        self.services: list[str] = []
        self.refreshed: list[str] = []
        self.game = False
        self.silent = None  # seconds since the page on the display was heard, None without one
        entry = types.SimpleNamespace(pw_dir=str(self.folder / "home"), pw_uid=os.getuid(), pw_gid=os.getgid(), pw_name=USER)
        for target, name, value in (
            (self.updater, "service", self.services.append),
            (self.updater, "apply_system_files", lambda release: self.refreshed.append(release.name)),
            (self.updater, "wait_until_healthy", Mock()),
            (self.updater, "wait_for_display", Mock()),
            (self.updater, "restart_kiosk", Mock()),
            (self.updater, "install_packages", Mock()),
            (update, "picochess_status", lambda repo: {"game": self.game, "page_silent": self.silent}),
            (update.pwd, "getpwnam", lambda name: entry),
            (update.os, "geteuid", lambda: 1000),  # do not change the user, there is only one here
            (update, "FREE_SPACE", 0),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def publish(self, title: str, **files: str) -> str:
        for name, text in files.items():
            (self.fork / name.replace("__", ".")).write_text(text, encoding="utf-8")
        git(self.fork, "add", "-A")
        git(self.fork, "commit", "-q", "--allow-empty", "-m", title)
        return git(self.fork, "rev-parse", "HEAD")

    def run_update(self) -> dict:
        with self.updater.alone():
            self.updater.update_pico()
        return common.read_status()["result"]

    def installed(self) -> str:
        return git(self.repo, "rev-parse", "HEAD")

    def test_check_tells_what_is_new_and_changes_nothing(self):
        new = self.publish("Lichess: clock corrected", settings__txt="new\n")
        with patch.object(self.updater, "check_system"), self.updater.alone():
            self.updater.check()
        status = common.read_status()
        self.assertEqual(new, status["available"]["sha"])
        self.assertEqual(["Lichess: clock corrected"], status["available"]["changes"])
        self.assertEqual(self.old, status["current"]["sha"])
        self.assertEqual("idle", status["state"])
        self.assertEqual(self.old, self.installed())
        self.assertEqual([], self.services)

    def test_a_merge_is_described_by_the_title_of_its_pull_request(self):
        git(self.fork, "checkout", "-q", "-b", "topic")
        self.publish("a detail nobody needs")
        git(self.fork, "checkout", "-q", "master")
        git(self.fork, "merge", "-q", "--no-ff", "topic", "-m", "Merge pull request #9 from x/topic", "-m", "Kiosk mode")
        with patch.object(self.updater, "check_system"), self.updater.alone():
            self.updater.check()
        self.assertEqual(["Kiosk mode"], common.read_status()["available"]["changes"])

    def test_a_quiet_check_without_internet_says_nothing(self):
        self.updater.config.url = str(self.folder / "nowhere")
        with patch.object(self.updater, "check_system"), self.updater.alone():
            self.updater.check(quiet=True)
            self.assertNotIn("result", common.read_status())
            self.updater.check()
        self.assertEqual("offline", common.read_status()["result"]["code"])
        self.assertEqual("idle", common.read_status()["state"])

    def test_update_keeps_own_files_and_saves_local_changes(self):
        new = self.publish("new", settings__txt="new\n", added__txt="from the fork\n")
        self.write("picochess/settings.txt", "changed here\n")
        self.write("picochess/added.txt", "own file of the same name\n")
        self.write("picochess/own.txt", "own file\n")
        result = self.run_update()
        self.assertEqual(("updated", True), (result["code"], result["ok"]))
        self.assertEqual(new, self.installed())
        self.assertEqual(["stop", "start"], self.services)
        self.assertEqual([new], self.refreshed)
        self.assertEqual("language = de\n", (self.repo / "picochess.ini").read_text())
        self.assertEqual("a ROM\n", (self.repo / "engines/rom.zip").read_text())
        self.assertEqual("own file\n", (self.repo / "own.txt").read_text())
        backup = Path(result["backup"])
        self.assertEqual("changed here\n", (backup / "settings.txt").read_text())
        self.assertEqual("own file of the same name\n", (backup / "added.txt").read_text())
        self.assertIsNone(common.read_status()["available"])
        self.assertFalse(self.updater.journal.exists())

    def test_nothing_is_stopped_when_there_is_nothing_new(self):
        self.assertEqual("current", self.run_update()["code"])
        self.assertEqual([], self.services)

    def test_no_update_during_a_game(self):
        self.publish("new")
        self.game = True
        self.assertEqual("game", self.run_update()["code"])
        self.assertEqual(self.old, self.installed())

    def test_a_game_that_begins_during_the_preparation_is_not_interrupted(self):
        self.publish("new")

        def begin_game(*_):
            self.game = True

        with patch.object(self.updater, "try_out", begin_game):
            self.assertEqual("game", self.run_update()["code"])
        self.assertEqual((self.old, []), (self.installed(), self.services))

    def test_a_version_that_cannot_be_loaded_is_never_put_into_place(self):
        bad = self.publish("bad", picochess__py="import not_there\n")
        result = self.run_update()
        self.assertEqual(("test", False), (result["code"], result["ok"]))
        self.assertIn("not_there", result["detail"])
        self.assertEqual((self.old, []), (self.installed(), self.services))
        self.assertFalse(self.updater.stage.exists())
        self.assertEqual(bad, common.read_status()["refused"])

    def test_a_version_that_does_not_start_is_taken_back(self):
        bad = self.publish("bad", settings__txt="new\n", requirements__txt="chess\nmore\n")
        self.write("picochess/settings.txt", "changed here\n")
        self.updater.wait_until_healthy.side_effect = update.UpdateError("start")
        real = self.updater.run

        def without_pip(command, **options):
            return "" if "pip" in command else real(command, **options)

        with patch.object(self.updater, "run", without_pip):
            result = self.run_update()
        self.assertEqual(("start", False), (result["code"], result["ok"]))
        self.assertEqual(self.old, self.installed())
        self.assertEqual("changed here\n", (self.repo / "settings.txt").read_text())
        self.assertEqual(["stop", "start", "stop", "start"], self.services)
        self.assertTrue((self.repo / "venv/bin/python").exists())
        self.assertFalse((self.repo / "venv.old").exists())
        self.assertEqual(bad, common.read_status()["refused"])

    def test_a_power_cut_during_a_search_does_not_end_all_later_ones(self):
        with patch.object(self.updater, "check_system"), self.updater.alone():
            self.updater.check()
            locks = [self.updater.mirror / name for name in ("shallow.lock", "refs/heads/master.lock")]
            locks.append(self.repo / ".git/refs/remotes/origin/master.lock")
            for lock in locks:
                lock.touch()
            new = self.publish("new")
            self.updater.check()
            self.assertEqual("offline", common.read_status()["result"]["code"])  # so it would go on for ever
            self.updater.tell(state="checking")
            self.updater.recover(running=False)
            self.updater.check()
        self.assertEqual([], [lock for lock in locks if lock.exists()])
        self.assertEqual("checked", common.read_status()["result"]["code"])
        self.assertEqual(new, common.read_status()["available"]["sha"])

    def test_the_lock_of_somebody_who_works_in_the_folder_stays(self):
        lock = self.write("picochess/.git/index.lock", "")
        with self.updater.alone():
            self.updater.recover(running=True)  # as before every run, nothing was interrupted
        self.assertTrue(lock.exists())

    def test_git_waits_for_the_disk(self):
        self.assertEqual("all", self.updater.git("config", "core.fsync"))

    def test_the_system_files_of_the_old_version_come_back_as_well(self):
        second = self.publish("second")
        self.run_update()
        self.publish("third")
        self.updater.wait_until_healthy.side_effect = update.UpdateError("start")
        self.run_update()
        self.assertEqual(second, self.installed())
        self.assertEqual(second, self.refreshed[-1])

    def test_a_power_cut_in_the_middle_is_repaired_at_the_next_start(self):
        self.publish("new", settings__txt="new\n")
        self.write("picochess/settings.txt", "changed here\n")

        class PowerCut(BaseException):
            pass

        with patch.object(self.updater, "apply_system_files", Mock(side_effect=PowerCut)):
            with self.assertRaises(PowerCut), self.updater.alone():
                self.updater.update_pico()
        self.assertNotEqual(self.old, self.installed())
        self.assertEqual("switching", common.read_status()["state"])
        self.write("picochess/.git/index.lock", "")
        self.write("picochess/venv.new/file", "")
        self.write("picochess/.update-stage/file", "")
        self.services.clear()
        with self.updater.alone():
            self.updater.recover(running=False)
        self.assertEqual(self.old, self.installed())
        self.assertEqual("changed here\n", (self.repo / "settings.txt").read_text())
        self.assertFalse(self.updater.new_venv.exists() or self.updater.stage.exists())
        self.assertEqual([], self.services)  # systemd starts PicoChess afterwards
        self.assertEqual("interrupted", common.read_status()["result"]["code"])
        self.assertEqual("idle", common.read_status()["state"])

    def power_cut_while_git_writes(self, left_behind: dict) -> None:
        """Cut the power in the middle of the exchange, leave what Git leaves then, and start anew."""
        self.publish("new", settings__txt="new\n")
        self.write("picochess/settings.txt", "changed here\n")

        class PowerCut(BaseException):
            pass

        with patch.object(self.updater, "apply_system_files", Mock(side_effect=PowerCut)):
            with self.assertRaises(PowerCut), self.updater.alone():
                self.updater.update_pico()
        self.assertNotEqual(self.old, self.installed())
        for name, content in left_behind.items():
            self.write(f"picochess/.git/{name}", content)
        with self.updater.alone():
            self.updater.recover(running=False)
        self.assertEqual(self.old, self.installed())
        self.assertEqual("changed here\n", (self.repo / "settings.txt").read_text())
        self.assertEqual("M settings.txt", git(self.repo, "status", "--short"))
        self.assertEqual("language = de\n", (self.repo / "picochess.ini").read_text())
        self.assertEqual("a ROM\n", (self.repo / "engines/rom.zip").read_text())

    def test_the_locks_of_a_git_that_was_cut_off_do_not_keep_the_old_version_away(self):
        self.power_cut_while_git_writes({"index.lock": "", "HEAD.lock": "", "refs/heads/master.lock": ""})

    def test_an_index_that_was_cut_off_does_not_keep_the_old_version_away(self):
        self.power_cut_while_git_writes({"index": "DIRC"})

    def full_card(self, full: list):
        """Let Git and the exchange of Python fail while ``full`` is not empty, as on a card without room."""
        real = self.updater.run

        def run(command, **options):
            words = [str(word) for word in command]
            if full and ("reset" in words or words[0] == "cp"):
                raise update.UpdateError("git", "No space left on device")
            return real(command, **options)

        return patch.object(self.updater, "run", run)

    def fail_on_a_full_card(self, full: list) -> str:
        new = self.publish("new", settings__txt="new\n", added__txt="new\n")
        self.write("picochess/settings.txt", "changed here\n")

        def start() -> None:
            full.append(1)
            self.fail_to_start()

        self.updater.wait_until_healthy.side_effect = start
        result = self.run_update()
        self.assertEqual(("start", "halfway"), (result["code"], result["way_back"]))
        self.assertEqual(new, self.installed())  # half a way back
        self.assertEqual("start", self.services[-1])
        return new

    @staticmethod
    def fail_to_start():
        raise update.UpdateError("start")

    def test_a_way_back_without_room_is_tried_again_at_the_next_start(self):
        full: list = []
        with self.full_card(full):
            self.fail_on_a_full_card(full)
            self.services.clear()
            with self.updater.alone():
                self.updater.recover(running=True)  # after the updater, and with every search
            self.assertEqual([], self.services)  # PicoChess is not stopped for it
            full.clear()
            self.assertTrue(self.updater.journal.exists())
            with self.updater.alone():
                self.updater.recover(running=False, again=True)
        self.assertEqual(self.old, self.installed())
        self.assertEqual("changed here\n", (self.repo / "settings.txt").read_text())
        self.assertFalse((self.repo / "added.txt").exists())
        self.assertFalse(self.updater.journal.exists())
        self.assertEqual([], self.services)

    def test_the_way_back_makes_room_first(self):
        new = self.publish("new", requirements__txt="chess\nmore\n")
        for folder in (".update-stage", "venv.new", "venv.old/bin"):
            self.write(f"picochess/{folder}/file", "")
        self.write(f"state/releases/{new}/file", "")
        common.write_file(self.updater.journal, json.dumps({"old": self.old, "new": new, "backup": ""}))

        def look(commit):
            self.assertEqual(self.old, commit)
            left = [path for path in (self.updater.stage, self.updater.new_venv, self.updater.old_venv) if path.exists()]
            self.assertEqual([], left)
            self.assertFalse((self.updater.releases / new).exists())
            self.assertTrue((self.updater.venv / "bin/file").exists())  # the old one is back

        with patch.object(self.updater, "reset_after_a_break", Mock(side_effect=look)) as reset:
            self.assertTrue(self.updater.take_back(restart=False))
        reset.assert_called_once()

    def test_the_way_back_is_given_up_in_the_end(self):
        full: list = []
        with self.full_card(full), self.updater.alone():
            pass
        with self.full_card(full):
            self.fail_on_a_full_card(full)
            for _ in range(update.WAYS_BACK - 1):
                self.assertTrue(self.updater.journal.exists())
                self.assertEqual("halfway", common.read_status()["result"]["way_back"])
                with self.updater.alone():
                    self.updater.recover(running=False, again=True)
        self.assertFalse(self.updater.journal.exists())
        self.assertEqual("given up", common.read_status()["result"]["way_back"])

    def test_a_failed_way_back_is_noted_without_any_room(self):
        """Not even root can write a new file: PicoChess must not be stopped again with every search."""
        full: list = []
        real = common.write_file

        def write_file(*arguments, **options):
            if full:
                raise OSError(28, "No space left on device")
            real(*arguments, **options)

        with self.full_card(full), patch.object(common, "write_file", write_file):
            self.publish("new", settings__txt="new\n")
            self.updater.wait_until_healthy.side_effect = lambda: (full.append(1), self.fail_to_start())
            with self.updater.alone(), self.assertRaises(OSError):
                self.updater.update_pico()  # main() reports it
            self.assertEqual(1, json.loads(self.updater.journal.read_text())["failed"])
            self.services.clear()
            for _ in range(3):
                with self.updater.alone():
                    try:
                        self.updater.recover(running=True)
                    except OSError:  # the state cannot be written either
                        pass
            self.assertNotIn("stop", self.services)
            full.clear()
            with self.updater.alone():
                self.updater.recover(running=False, again=True)
        self.assertEqual(self.old, self.installed())
        self.assertFalse(self.updater.journal.exists())

    def test_a_journal_that_cannot_be_read_does_not_keep_updates_away(self):
        new = self.publish("new")
        self.updater.state_dir.mkdir(parents=True, exist_ok=True)
        for content in ("", '{"old": "', "[]", "{}", '"text"', "\udcff"):
            with self.subTest(content):
                self.updater.journal.write_bytes(content.encode("utf-8", "surrogateescape"))
                with self.updater.alone():
                    self.updater.recover(running=True)
                self.assertFalse(self.updater.journal.exists())
        self.assertEqual("updated", self.run_update()["code"])
        self.assertEqual(new, self.installed())

    def test_a_version_installed_by_hand_is_not_replaced_later(self):
        full: list = []
        with self.full_card(full):
            self.fail_on_a_full_card(full)
        git(self.repo, "checkout", "-q", "-f", "master")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "by hand")
        by_hand = self.installed()
        with self.updater.alone():
            self.updater.recover(running=False, again=True)
        self.assertEqual(by_hand, self.installed())
        self.assertFalse(self.updater.journal.exists())

    def test_no_update_on_top_of_half_a_version(self):
        full: list = []
        with self.full_card(full):
            self.fail_on_a_full_card(full)
            self.services.clear()
            result = self.run_update()
            self.assertEqual(("halfway", "halfway"), (result["code"], result["way_back"]))
        self.assertEqual([], self.services)
        self.assertTrue(self.updater.journal.exists())
        # Started again with room, it begins with the way back, except during a game.
        self.updater.wait_until_healthy.side_effect = None
        for game, code in ((True, "game"), (False, "updated")):
            with (
                patch.object(update.Config, "load", return_value=self.updater.config),
                patch.object(update, "Updater", return_value=self.updater),
                patch.object(update, "game_running", return_value=game),
            ):
                self.assertEqual(0, update.main(["pico"]))
            self.assertEqual(code, common.read_status()["result"]["code"])
            self.assertEqual(game, self.updater.journal.exists())

    def test_files_of_a_version_that_was_cut_off_do_not_stay(self):
        """Git writes the files first and its index at the end."""
        self.publish("new", added__txt="new\n", **{"own__txt": "from the fork\n"})
        self.write("picochess/own.txt", "own file of the same name\n")
        self.write("picochess/mine.txt", "own file\n")

        class PowerCut(BaseException):
            pass

        def cut_off(*_):
            self.write("picochess/added.txt", "half")
            self.write("picochess/own.txt", "from the fork\n")
            raise PowerCut

        with patch.object(self.updater, "switch", cut_off), self.assertRaises(PowerCut), self.updater.alone():
            self.updater.update_pico()
        with self.updater.alone():
            self.updater.recover(running=False, again=True)
        self.assertFalse((self.repo / "added.txt").exists())
        self.assertEqual("own file of the same name\n", (self.repo / "own.txt").read_text())
        self.assertEqual("own file\n", (self.repo / "mine.txt").read_text())

    def test_an_updater_that_was_killed_is_cleaned_up_without_a_restart_of_the_computer(self):
        self.publish("new")

        class Killed(BaseException):
            pass

        with patch.object(self.updater, "wait_until_healthy", Mock(side_effect=Killed)):
            with self.assertRaises(Killed), self.updater.alone():
                self.updater.update_pico()
        self.services.clear()
        with patch.object(update.Config, "load", return_value=self.updater.config), patch.object(
            update, "Updater", return_value=self.updater
        ):
            self.assertEqual(0, update.main(["tidy"]))
        self.assertEqual(self.old, self.installed())
        self.assertEqual("start", self.services[-1])
        self.assertEqual(("idle", "interrupted"), (common.read_status()["state"], common.read_status()["result"]["code"]))

    def test_tidying_up_leaves_a_working_updater_alone(self):
        common.write_file(common.STATE_DIR / "status.json", json.dumps({"state": "switching"}))
        with self.updater.alone(), patch.object(update.Config, "load", return_value=self.updater.config):
            self.assertEqual(0, update.main(["tidy"]))
        self.assertEqual("switching", common.read_status()["state"])

    def test_recover_leaves_a_sound_system_alone(self):
        with self.updater.alone():
            self.updater.recover(running=True)
        self.assertEqual(({}, []), (common.read_status(), self.services))

    def test_the_new_version_has_to_get_onto_the_display(self):
        self.publish("new")
        self.silent = 5.0
        self.updater.wait_for_display.side_effect = update.UpdateError("display")
        self.assertEqual("display", self.run_update()["code"])
        self.assertEqual(self.old, self.installed())
        self.assertEqual(2, self.updater.restart_kiosk.call_count)  # with the new version, and with the old one

    def test_an_update_from_the_phone_does_not_wait_for_a_display(self):
        self.publish("new")
        self.assertEqual("updated", self.run_update()["code"])
        self.updater.wait_for_display.assert_not_called()

    def test_the_display_is_noticed(self):
        updater = update.Updater(self.updater.config)
        seen = self.write("seen", "")
        with patch.object(common, "page_seen_file", return_value=seen), patch.object(update, "DISPLAY_WITHIN", 0.05):
            os.utime(seen, (1, 1))
            with self.assertRaises(update.UpdateError):
                updater.wait_for_display()
            os.utime(seen, (time.time() + 60, time.time() + 60))
            updater.wait_for_display()

    def test_a_full_card_does_not_speak_against_the_new_version(self):
        self.publish("new")
        with patch.object(self.updater, "save_local_changes", Mock(side_effect=update.UpdateError("space"))):
            self.assertEqual("space", self.run_update()["code"])
        self.assertNotIn("refused", common.read_status())

    def test_files_with_umlauts_are_saved_too(self):
        self.publish("one more", Größe__txt="fork\n")
        self.run_update()
        self.write("picochess/Größe.txt", "changed here\n")
        self.publish("another", settings__txt="new\n")
        result = self.run_update()
        self.assertEqual("changed here\n", (Path(result["backup"]) / "Größe.txt").read_text())

    def test_the_installed_version_has_to_be_a_hash(self):
        with patch.object(self.updater, "git", return_value="../../evil"), self.assertRaises(update.UpdateError):
            self.updater.installed()

    def test_a_changed_or_other_branch_is_not_overwritten(self):
        self.publish("new")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "own work")
        self.assertEqual("diverged", self.run_update()["code"])
        git(self.repo, "checkout", "-q", "-b", "topic")
        self.assertEqual("branch", self.run_update()["code"])
        self.assertEqual([], self.services)

    def test_new_python_packages_go_into_a_copy(self):
        self.publish("new", requirements__txt="chess\nmore\n")
        commands = []
        real = self.updater.run

        def record(command, **options):
            commands.append([str(word) for word in command])
            if "pip" in commands[-1]:
                self.write("picochess/venv.new/bin/tool", f"#!{self.repo}/venv.new/bin/python\nimport pip\n")
                return ""
            return real(command, **options)

        with patch.object(self.updater, "run", record):
            self.assertEqual("updated", self.run_update()["code"])
        pip = next(command for command in commands if "pip" in command)
        self.assertEqual(str(self.repo / "venv.new/bin/python"), pip[0])
        self.assertEqual(f"#!{self.repo}/venv/bin/python\nimport pip\n", (self.repo / "venv/bin/tool").read_text())
        self.assertIn(str(self.updater.releases), pip[-1])

    def test_root_takes_its_files_from_its_own_mirror(self):
        new = self.publish("new")
        self.write("picochess/etc/picochess.service", "changed by the user\n")
        with self.updater.alone():
            self.updater.fetch()
            release = self.updater.export(new)
        self.assertEqual("[Service]\n", (release / "etc/picochess.service").read_text())
        self.assertFalse((release / "picochess.py").exists())

    def test_the_operating_system_never_loses_a_package(self):
        commands = []

        def record(command, **_):
            commands.append(" ".join(str(word) for word in command))
            return "Inst libssl3 [3.5.1] (3.5.2 Debian-Security:13/stable-security)\nInst nano [8] (9 Debian:13)\n"

        with patch.object(self.updater, "run", record), self.updater.alone():
            self.updater.update_system()
        upgrade = next(command for command in commands if command.endswith("upgrade") and "-s" not in command.split())
        self.assertIn("--with-new-pkgs upgrade", upgrade)
        self.assertFalse(any(re.search(r"dist-upgrade|full-upgrade| (auto)?remove", command) for command in commands))
        repair = next(command for command in commands if "--fix-broken" in command)
        self.assertIn("--no-remove", repair)
        self.assertEqual("systemctl reboot", commands[-1])
        self.assertEqual(["stop"], self.services)
        self.assertEqual(2, common.read_status()["result"]["count"])

    def test_the_kinds_of_system_updates_are_counted(self):
        plan = "Inst libssl3 [3.5.1] (3.5.2 Debian-Security:13/stable-security)\nInst nano [8] (9 Debian:13)\nConf nano\n"
        with patch.object(self.updater, "run", return_value=plan), self.updater.alone():
            self.updater.check_system()
        found = common.read_status()["system"]
        self.assertEqual((2, 1, ["libssl3", "nano"]), (found["count"], found["security"], found["names"]))

    def test_no_system_update_during_a_game(self):
        self.game = True
        with patch.object(self.updater, "run") as run, self.updater.alone():
            self.updater.update_system()
        run.assert_not_called()
        self.assertEqual("game", common.read_status()["result"]["code"])

    def test_python_gets_its_rights_back_after_a_system_update(self):
        calls = []
        marker = self.updater.state_dir / "system-update"
        common.write_file(marker, json.dumps({"/usr/bin/python3.13": "cap_net_bind_service=ep"}))
        with patch.object(self.updater, "run", lambda command, **_: calls.append(list(command))):
            self.updater.after_system_update(marker)
        self.assertEqual([["setcap", "cap_net_bind_service=ep", "/usr/bin/python3.13"]], calls)
        self.assertFalse(marker.exists())

    def test_python_loses_its_rights_when_the_service_has_them(self):
        unit = "[Service]\nAmbientCapabilities=CAP_NET_BIND_SERVICE\n"
        for text, settings, expected in (
            (unit, "", [["setcap", "-r", "/usr/bin/python3.13"]]),
            ("[Service]\n", "", []),  # of a version before 4.4.2
            (unit, "dgtpi = True\n", []),
        ):
            calls = []
            (self.folder / "units").mkdir(exist_ok=True)
            (self.folder / "units/picochess.service").write_text(text)
            (self.updater.repo / "picochess.ini").write_text(settings)
            rights = {"/usr/bin/python3.13": "cap_net_bind_service=ep"}
            with self.subTest(text=text, settings=settings), patch.object(update, "UNITS", self.folder / "units"):
                with patch.object(self.updater, "python_rights", return_value=rights), patch.object(
                    self.updater, "run", lambda command, **_: calls.append(list(command))
                ):
                    self.updater.drop_python_rights()
                self.assertEqual(expected, calls)

    def test_a_new_version_that_ends_again_and_again_is_given_up_early(self):
        updater = update.Updater(self.updater.config)
        with patch.object(update, "service_state", return_value=update.GIVE_UP_AFTER):
            before = time.monotonic()
            with self.assertRaises(update.UpdateError):
                updater.wait_until_healthy()
        self.assertLess(time.monotonic() - before, 5)


class SystemFilesLogTest(unittest.TestCase):
    def test_what_the_new_system_files_report_is_kept_in_the_log(self):
        updater = Updater.__new__(Updater)
        updater.run = Mock(return_value="Source notes of the engines were not written: no space\n")
        with self.assertLogs("picochess-appliance", "INFO") as logs:
            updater.apply_system_files(Path("/nowhere"))
        self.assertIn("no space", logs.output[0])


class SystemTest(ApplianceTestCase):
    """What the appliance writes into the system, here into a folder."""

    def setUp(self):
        super().setUp()
        self.root = self.folder / "root"
        (self.root / system.UNITS).mkdir(parents=True)
        self.write("root/" + system.UNITS + "/picochess.service", "old\n")
        self.calls: list[tuple] = []
        self.real_run = subprocess.run

        def systemctl(*arguments, check=True):
            self.calls.append(arguments)
            return {"get-default": "graphical.target", "is-enabled": "enabled"}.get(arguments[0], "")

        user = types.SimpleNamespace(pw_dir="/home/tester", pw_uid=1234, pw_gid=1234, pw_name="tester")
        for target, name, value in (
            (system, "ROOT", self.root),
            (system, "systemctl", systemctl),
            (system.os, "chown", Mock()),
            (system.pwd, "getpwnam", lambda name: user),
            (Updater, "installed", lambda updater: "a" * 40),
            (system.subprocess, "run", Mock(return_value=Mock(returncode=0, stdout="", stderr=""))),
            (boot, "FOLDERS", (self.folder / "boot",)),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def install(self, *words: str) -> None:
        options = {"user": "tester", "repo": "/opt/picochess", "url": "https://example.org/x", **system.read_options(words)}
        system.install(ROOT, options, ["labwc", "chromium"])

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def test_only_six_fixed_commands_are_allowed(self):
        self.install()
        rules = [line for line in self.read(system.SUDOERS).splitlines() if not line.startswith("#")]
        self.assertEqual(
            [
                "tester ALL=(root) NOPASSWD: /usr/sbin/shutdown -h now",
                'tester ALL=(root) NOPASSWD: /usr/sbin/reboot ""',
                "tester ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block picochess-appliance-check.service",
                "tester ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block picochess-appliance-update.service",
                "tester ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block picochess-appliance-system-update.service",
                "tester ALL=(root) NOPASSWD: /usr/bin/python3 -I /usr/local/lib/picochess-appliance/appliance/wifi.py",
            ],
            rules,
        )
        self.assertEqual(0o440, (self.root / system.SUDOERS).stat().st_mode & 0o777)

    def test_root_runs_nothing_from_the_picochess_folder(self):
        self.install()
        for path in (self.root / system.UNITS).glob("picochess-*.service"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(unit=path.name):
                if path.name in (system.APP_BOARD_SETUP, *system.APP_BOARD_UNITS):  # they run as the user
                    self.assertIn("\nUser=tester\n", text)
                    for command in re.findall(r"^Exec\w+=\W*\+.*", text, flags=re.MULTILINE):  # but not this
                        self.assertNotIn("/opt/picochess", command)
                    continue
                self.assertIsNone(re.search(r"@\w+@", text))
                self.assertIn("WorkingDirectory=/\n", text)
                self.assertIn(f"PYTHONPATH=/{system.LIBRARY}\n", text)
                self.assertNotIn("/opt/picochess", re.sub("^Documentation=.*$", "", text, flags=re.MULTILINE))
        kept = common.STATE_DIR / "releases" / ("a" * 40)
        self.assertEqual(set(update.SYSTEM_PATHS), {path.name for path in kept.iterdir()})
        library = self.root / system.LIBRARY / "appliance"
        self.assertEqual((ROOT / "appliance/update.py").read_text(), (library / "update.py").read_text())

    def test_the_boot_updater_of_the_original_program_goes_and_comes_back(self):
        """It runs scripts from the PicoChess folder as root, and the appliance has an updater of its own."""
        unit = self.root / system.UNITS / system.BOOT_UPDATER
        script = self.root / system.BOOT_UPDATER_SCRIPT
        flag = self.root / "home/tester/run_picochess_update.flag"
        for refresh in (self.install, lambda: system.refresh(ROOT, Config.load())):  # install-picochess.sh may come between
            for path in (unit, script, flag):
                self.write(str(path.relative_to(self.folder)), "old\n")
            self.calls.clear()
            refresh()
            self.assertEqual([], [path.name for path in (unit, script, flag) if path.exists()])
            self.assertIn(("disable", system.BOOT_UPDATER), self.calls)
        self.calls.clear()
        system.refresh(ROOT, Config.load())  # nothing there any more
        self.assertNotIn(("disable", system.BOOT_UPDATER), self.calls)
        self.calls.clear()
        system.remove()
        self.assertEqual((ROOT / "etc" / system.BOOT_UPDATER).read_text(), unit.read_text())
        self.assertEqual((ROOT / "etc" / script.name).read_text(), script.read_text())
        self.assertEqual(0o755, script.stat().st_mode & 0o777)
        self.assertLess(self.calls.index(("enable", system.BOOT_UPDATER)), self.calls.index(("daemon-reload",)))

    def test_the_games_database_is_not_served_by_root(self):
        self.write("root/opt/picochess/gamesdb/games.si4", "")
        self.install()
        self.assertIn("\nDynamicUser=yes\n", self.read(f"{system.UNITS}/gamesdb.service"))
        folder = str(self.root / "opt/picochess/gamesdb")
        command = ["runuser", "-u", "tester", "--", "chmod", "-R", "a+rX", folder]
        self.assertIn(command, [call.args[0] for call in system.subprocess.run.call_args_list])

    def test_the_bluetooth_scripts_run_from_where_only_root_can_change_them(self):
        """Until PicoChess 4.4.2 the rules for sudo named the scripts in the PicoChess folder."""
        folder = (self.root / system.SUDOERS).parent
        self.install()
        self.assertEqual(["picochess-appliance"], [path.name for path in folder.iterdir()])  # nothing new by itself
        for rule, script in system.BLUETOOTH_SCRIPTS.items():
            (folder / rule).write_text(f"tester ALL=NOPASSWD: /opt/picochess/{script}\n")
        system.refresh(ROOT, Config.load())
        for rule, script in system.BLUETOOTH_SCRIPTS.items():
            self.assertEqual(f"tester ALL=NOPASSWD: /usr/local/libexec/picochess/{script}\n", (folder / rule).read_text())
            copy = self.root / system.HELPERS / script
            self.assertEqual((ROOT / script).read_text(), copy.read_text())
            self.assertEqual(0o755, copy.stat().st_mode & 0o777)
            self.assertIn(f"/{system.HELPERS}/{script}", (ROOT / "server.py").read_text())

    def test_the_bluetooth_helper_of_root_makes_the_other_one_needless(self):
        self.write("root/opt/picochess/venv/lib/python3.13/site-packages/bluepy/bluepy-helper", "")
        config = Config(user="tester", repo="/opt/picochess")
        system.allow_bluetooth_helper(config)
        system.subprocess.run.assert_called_once()
        self.write(f"root/{system.HELPERS}/bluepy-helper", "")
        system.allow_bluetooth_helper(config)
        system.subprocess.run.assert_called_once()

    def test_the_engines_get_their_source_notes_as_the_user_of_picochess(self):
        self.install()
        ran = [c.args[0] for c in system.subprocess.run.call_args_list]
        self.assertEqual([], [command for command in ran if "runuser" in command])  # nothing to run yet
        self.write("root/opt/picochess/licenses/engine_notes.py", "")
        system.subprocess.run.reset_mock()
        system.refresh(ROOT, Config.load())
        ran = [c.args[0] for c in system.subprocess.run.call_args_list]
        repo = self.root / "opt/picochess"
        self.assertIn(
            ["runuser", "-u", "tester", "--", "/usr/bin/python3", "-I", str(repo / "licenses/engine_notes.py"),
             str(repo / "engines")], ran
        )

    def test_source_notes_that_fail_do_not_stop_an_update(self):
        self.write("root/opt/picochess/licenses/engine_notes.py", "")
        system.subprocess.run.return_value = Mock(returncode=1, stdout="", stderr="no space")
        with patch("builtins.print") as printed:
            system.note_engine_sources(Config(user="tester", repo="/opt/picochess"))
        self.assertIn("no space", printed.call_args.args[0])

    def test_the_kiosk_is_switched_on_and_off(self):
        self.install()
        self.assertIn(("enable", system.KIOSK_UNIT), self.calls)
        self.assertIn(("disable", "getty@tty1.service"), self.calls)
        self.assertTrue((self.root / system.PAM).exists())
        self.calls.clear()
        self.install("display=off")
        self.assertIn(("disable", system.KIOSK_UNIT), self.calls)
        self.assertIn(("enable", "getty@tty1.service"), self.calls)
        self.assertFalse((self.root / system.POLICY).exists())

    def test_an_option_that_is_not_named_stays(self):
        self.install("fan=steps", "rotate=270")
        self.install("zoom=1.2")
        config = Config.load()
        self.assertEqual(("steps", "270", "1.2", "tester"), (config.fan, config.rotate, config.zoom, config.user))

    def test_picochess_always_comes_back_and_waits_for_the_sound(self):
        self.install()
        text = self.read(system.DROP_IN)
        self.assertIn("Restart=always", text)
        self.assertIn("After=user@1234.service", text)
        self.assertIn("User=tester", self.read(system.UNITS + "/picochess.service"))
        system.subprocess.run.assert_any_call(["loginctl", "enable-linger", "tester"], check=False)

    def test_the_bluetooth_service_for_chess_apps_comes_with_an_update(self):
        start = ("start", "--no-block", system.APP_BOARD_SETUP)
        stop = ("stop", *system.APP_BOARD_UNITS)
        self.install()
        self.assertIn("\nSocketUser=tester\n", self.read(f"{system.UNITS}/picochess-appboard.socket"))
        self.assertLess(self.calls.index(stop), self.calls.index(("daemon-reload",)))
        self.assertLess(self.calls.index(("daemon-reload",)), self.calls.index(start))
        setup = self.read(f"{system.UNITS}/{system.APP_BOARD_SETUP}")
        self.assertIn("\nExecStart=/bin/sh /opt/picochess/appboard/environment.sh\n", setup)
        self.assertIn("\nExecStartPost=+/usr/bin/systemctl enable --now picochess-appboard.socket\n", setup)
        search = self.read(f"{system.UNITS}/picochess-appliance-autocheck.service")
        self.assertIn(f"\nWants={system.APP_BOARD_SETUP}\n", search)
        self.calls.clear()
        self.install()
        self.assertNotIn(stop, self.calls)  # nothing new
        self.assertIn(start, self.calls)  # but other packages may be needed

    def test_the_user_may_read_the_lever_of_the_clock_and_boards_with_a_cable(self):
        commands = [["usermod", "-aG", group, "tester"] for group in ("gpio", "dialout", "video")]
        for members, wanted in ((["pi"], True), (["pi", "tester"], False), (None, False)):
            found = Mock(side_effect=KeyError) if members is None else Mock(return_value=Mock(gr_mem=members))
            system.subprocess.run.reset_mock()
            with self.subTest(members=members), patch.object(system.grp, "getgrnam", found):
                self.install()
                for command in commands:
                    call = unittest.mock.call(command, check=False)
                    self.assertEqual(wanted, call in system.subprocess.run.mock_calls)

    def test_the_radio_is_switched_on_for_boards_that_need_it(self):
        repo = self.root / "repo"
        repo.mkdir()
        rfkill = repo / "rfkill"
        rfkill.write_text(f"#!/bin/sh\necho $* > {repo}/radio\n")
        rfkill.chmod(0o755)
        words = [line for line in system.DROP_IN_TEXT.splitlines() if line.startswith("ExecStartPre=")]
        self.assertEqual(1, len(words))
        prefix, command = words[0][:len("ExecStartPre=+-")], words[0][len("ExecStartPre=+-"):]
        self.assertEqual("ExecStartPre=+-", prefix)
        cases = {
            "board-type = chessnut": True, "  board-type=chesslink": True, "board-type = ichessone": True,
            "board-type = dgt": False, "#board-type = chessnut": False, "board-type = certabo\nx = chessnut": False,
        }
        for text, wanted in cases.items():
            (repo / "picochess.ini").write_text(f"a = b\n{text}\n")
            (repo / "radio").unlink(missing_ok=True)
            with self.subTest(text=text):
                environment = {**os.environ, "PATH": f"{repo}:{os.environ['PATH']}"}
                run = self.real_run(shlex.split(command.replace("@REPO@", str(repo))), env=environment, check=False)
                self.assertEqual(0, run.returncode)
                self.assertEqual(wanted, (repo / "radio").exists())

    def test_remove_brings_everything_back(self):
        self.write("boot/config.txt", "arm_boost=1\n")
        self.write("boot/cmdline.txt", "console=serial0,115200 console=tty1 root=X rootwait\n")
        self.install("fan=switch", "quiet=on", "sound=wm8960")
        self.assertEqual(["chromium", "labwc"], system.remove())
        left = {str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file()}
        self.assertFalse([name for name in left if "appliance" in name or "kiosk" in name], left)
        self.assertFalse(common.CONFIG_FILE.exists())
        self.assertFalse(common.STATE_DIR.exists())
        self.assertEqual("arm_boost=1\n", (self.folder / "boot/config.txt").read_text())
        self.assertEqual(
            "console=serial0,115200 console=tty1 root=X rootwait\n", (self.folder / "boot/cmdline.txt").read_text()
        )
        self.assertIn(("set-default", "graphical.target"), self.calls)

    def test_the_control_of_the_fan_comes_and_goes(self):
        self.write("boot/config.txt", "arm_boost=1\n")
        with patch.object(boot, "translate_overlay", lambda path: self.write(f"boot/overlays/{path.name}", "x")):
            self.install("fan=pwm", "sound=wm8960")
        settings = (self.folder / "boot/config.txt").read_text()
        self.assertIn("gpio=12=op,dh\ndtoverlay=picochess-fan\n", settings)
        self.assertTrue((self.root / system.LIBRARY / "appliance/picochess-fan.dts").is_file())
        system.remove()
        self.assertEqual("arm_boost=1\n", (self.folder / "boot/config.txt").read_text())
        self.assertFalse((self.folder / "boot/overlays/picochess-fan.dtbo").exists())

    def test_a_unit_that_a_later_version_gives_up_disappears(self):
        self.write("root/" + system.UNITS + "/picochess-appliance-old.service", "[Unit]\n")
        self.install()
        self.assertFalse((self.root / system.UNITS / "picochess-appliance-old.service").exists())

    def test_wrong_options_are_refused(self):
        for word in ("fan=loud", "zoom=9", "zoom=big", "colour=red", "rotate"):
            with self.subTest(word=word), self.assertRaises(SystemExit):
                system.read_options([word])

    def test_ini_settings_change_in_place(self):
        path = self.write("picochess.ini", "# board-type = dgt\nboard-type = noeboard\nlanguage=en\n")
        system.set_ini(str(self.folder), "tester", {"board-type": "dgt", "language": "de", "voice": "x"})
        self.assertEqual("# board-type = dgt\nboard-type = dgt\nlanguage = de\nvoice = x\n", path.read_text())

    def test_the_browser_shows_nothing_but_picochess(self):
        self.install()
        policy = json.loads(self.read(system.POLICY))
        self.assertIn("*", policy["URLBlocklist"])
        self.assertIn("chrome://*", policy["URLBlocklist"])
        self.assertEqual(["127.0.0.1"], policy["URLAllowlist"])


class BootTest(ApplianceTestCase):
    def setUp(self):
        super().setUp()
        self.text = "dtparam=audio=on\n[cm4]\notg_mode=1\n"
        self.write("boot/config.txt", self.text)
        self.write("boot/cmdline.txt", "console=serial0,115200 console=tty1 root=X rootwait\n")
        self.write("boot/overlays/pwm-gpio-fan.dtbo", "")
        patcher = patch.object(boot, "FOLDERS", (self.folder / "boot",))
        patcher.start()
        self.addCleanup(patcher.stop)

    def apply(self, **options: str) -> tuple[str, str]:
        boot.apply(Config(**options))
        return (self.folder / "boot/config.txt").read_text(), (self.folder / "boot/cmdline.txt").read_text()

    def test_the_fan_gets_its_pin_and_the_serial_port_gives_it_up(self):
        settings, line = self.apply(fan="steps")
        self.assertTrue(settings.startswith(self.text))
        self.assertIn("[all]\nenable_uart=0\ndtoverlay=pwm-gpio-fan,fan_gpio=14\n", settings)
        self.assertEqual("console=tty1 root=X rootwait\n", line)
        settings, _ = self.apply(fan="switch")
        self.assertIn("dtoverlay=gpio-fan,gpiopin=14,temp=60000\n", settings)
        self.assertNotIn("pwm-gpio-fan", settings)

    @unittest.skipUnless(shutil.which("dtc"), "needs the device tree compiler")
    def test_a_fan_with_four_wires(self):
        overlay = self.folder / "boot/overlays/picochess-fan.dtbo"
        boot.refresh_fan(Config(fan="pwm"))
        self.assertEqual(b"\xd0\x0d\xfe\xed", overlay.read_bytes()[:4])
        written = overlay.stat().st_ino
        boot.refresh_fan(Config(fan="pwm"))
        self.assertEqual(written, overlay.stat().st_ino)  # the same again is not written
        settings, line = self.apply(fan="pwm")
        self.assertTrue(settings.startswith(self.text))
        self.assertIn("[all]\ngpio=12=op,dh\ndtoverlay=picochess-fan\n", settings)
        self.assertNotIn("enable_uart", settings)
        self.assertEqual("console=serial0,115200 console=tty1 root=X rootwait\n", line)  # the serial port stays
        boot.refresh_fan(Config())
        self.assertFalse(overlay.exists())
        self.assertEqual(["pwm-gpio-fan"], [path.stem for path in overlay.parent.iterdir()])

    def test_every_temperature_asks_for_one_level_of_the_fan(self):
        text = (ROOT / "appliance/picochess-fan.dts").read_text(encoding="utf-8")
        levels = re.findall(r"cooling-device = <&picochess_fan (\d) (\d)>", text)
        self.assertEqual([("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")], levels)

    def test_from_the_old_fan_to_the_new_one(self):
        self.write("boot/overlays/picochess-fan.dtbo", "")
        never = self.apply(fan="pwm")
        self.assertNotIn("serial0", self.apply(fan="steps")[1])
        self.assertEqual(never, self.apply(fan="pwm"))

    def test_without_its_control_the_fan_runs_at_full_speed(self):
        for error in (FileNotFoundError("dtc"), subprocess.CalledProcessError(1, "dtc")):
            with patch.object(boot.subprocess, "run", side_effect=error), patch("builtins.print") as said:
                boot.refresh_fan(Config(fan="pwm"))
            said.assert_called_once()
        messages = boot.apply(Config(fan="pwm", sound="wm8960"))
        self.assertIn("full speed", messages[0])
        settings = (self.folder / "boot/config.txt").read_text()
        self.assertIn("gpio=12=op,dh\n", settings)
        self.assertNotIn("picochess-fan", settings)

    def test_an_update_that_fails_keeps_the_control_of_the_fan(self):
        overlay = self.write("boot/overlays/picochess-fan.dtbo", "old")
        with patch.object(boot.subprocess, "run", side_effect=FileNotFoundError("dtc")), patch("builtins.print"):
            boot.refresh_fan(Config(fan="pwm"))
        self.assertEqual("old", overlay.read_text())

    def test_the_jack_shares_its_clock_with_the_fan(self):
        self.write("boot/overlays/picochess-fan.dtbo", "")
        self.assertIn("headphone jack", boot.apply(Config(fan="pwm"))[0])
        self.assertNotIn("headphone jack", " ".join(boot.apply(Config(fan="pwm", sound="wm8960"))))

    def test_an_older_firmware_without_the_overlay_switches_the_fan(self):
        (self.folder / "boot/overlays/pwm-gpio-fan.dtbo").unlink()
        self.assertIn("dtoverlay=gpio-fan", self.apply(fan="steps")[0])

    def test_twice_is_like_once_and_off_is_like_never(self):
        before = self.apply()
        self.assertFalse((self.folder / "boot/config.txt.before-picochess-appliance").exists())
        once = self.apply(fan="steps", quiet="on", sound="wm8960")
        self.assertEqual(once, self.apply(fan="steps", quiet="on", sound="wm8960"))
        self.assertIn("dtoverlay=wm8960-soundcard\n", once[0])
        self.assertIn("console=tty3", once[1])
        self.assertEqual(before, self.apply())
        self.assertEqual(self.text, (self.folder / "boot/config.txt.before-picochess-appliance").read_text())

    def test_words_that_others_add_later_stay(self):
        self.apply(quiet="on")
        path = self.folder / "boot/cmdline.txt"
        path.write_text(path.read_text().strip() + " cfg80211.ieee80211_regdom=DE\n")
        self.assertIn("cfg80211.ieee80211_regdom=DE", self.apply()[1])

    def test_a_cut_block_is_left_alone(self):
        text = f"a=1\n{boot.BEGIN}\nb=2\n"
        self.assertEqual(text, boot.config_text(text, ["c=3"]))


class KioskTest(ApplianceTestCase):
    def test_the_built_in_display_goes_first(self):
        for name, state in (("card0-HDMI-A-1", "connected"), ("card1-DSI-1", "connected"), ("card1-Writeback-1", "unknown")):
            self.write(f"drm/{name}/status", state + "\n")
        self.assertEqual("DSI-1", kiosk.connected_output(self.folder / "drm"))
        self.write("drm/card1-DSI-1/status", "disconnected\n")
        self.assertEqual("HDMI-A-1", kiosk.connected_output(self.folder / "drm"))
        self.write("drm/card0-HDMI-A-1/status", "disconnected\n")
        self.assertEqual("", kiosk.connected_output(self.folder / "drm"))

    def test_an_upright_built_in_display_is_turned(self):
        upright = [{"width": 720, "height": 1280, "current": True}]
        self.assertEqual("90", kiosk.rotation(Config(), upright, "DSI-1"))
        self.assertEqual("0", kiosk.rotation(Config(), upright, "HDMI-A-1"))
        self.assertEqual("270", kiosk.rotation(Config(rotate="270"), upright, "DSI-1"))
        self.assertEqual("0", kiosk.rotation(Config(), [{"width": 800, "height": 480}], "DSI-1"))

    def make_kiosk(self) -> kiosk.Kiosk:
        made = kiosk.Kiosk(Config(repo=str(self.folder)))
        self.addCleanup(made.server.server_close)
        made.browser = Mock(poll=Mock(return_value=None))
        return made

    def test_the_own_page_goes_on_when_picochess_answers(self):
        made = self.make_kiosk()
        with patch.object(kiosk, "service_pid", return_value=77), patch.object(made, "ask_picochess") as ask:
            ask.return_value = (0, {})
            self.assertEqual("", made.state()["url"])
            ask.return_value = (80, {})
            self.assertEqual("http://127.0.0.1/", made.state()["url"])
            self.assertEqual(77, made.shown_pid)
            ask.return_value = (8080, {})
            self.assertEqual("http://127.0.0.1:8080/", made.state()["url"])

    def test_the_own_page_has_the_look_of_picochess(self):
        made = self.make_kiosk()
        for setting, root in (
            ("", '<html lang="en" class="ivory">'),
            ("language = de\nweb-look = classic\n", '<html lang="de">'),
            ("language = de\nweb-look = ivory\n", '<html lang="de" class="ivory">'),
        ):
            (self.folder / "picochess.ini").write_text(setting, encoding="utf-8")
            handler = Mock(spec=kiosk.Handler, kiosk=made, path="/")
            kiosk.Handler.do_GET(handler)
            self.assertIn(root, handler.answer.call_args.args[1].decode())

    def test_the_result_of_an_update_is_shown_once(self):
        made = self.make_kiosk()
        common.write_file(
            common.STATE_DIR / "status.json",
            json.dumps({"state": "idle", "result": {"kind": "pico", "code": "updated", "time": int(time.time())}}),
        )
        with patch.object(kiosk, "service_pid", return_value=77), patch.object(made, "ask_picochess", return_value=(80, {})):
            self.assertEqual("http://127.0.0.1/update", made.state()["url"])
            self.assertEqual("http://127.0.0.1/", made.state()["url"])

    def test_the_own_page_stays_during_the_change_of_versions(self):
        made = self.make_kiosk()
        common.write_file(common.STATE_DIR / "status.json", json.dumps({"state": "switching", "kind": "pico"}))
        with patch.object(kiosk, "service_pid", return_value=77), patch.object(made, "ask_picochess", return_value=(80, {})):
            self.assertEqual("", made.state()["url"])

    def test_the_window_is_opened_anew_when_its_page_is_gone(self):
        made = self.make_kiosk()
        made.shown_pid = os.getpid()
        with patch.object(made, "ask_picochess") as ask:
            ask.return_value = (80, {"page_silent": 3.0})
            self.assertEqual("", made.look())
            made.shown_since -= kiosk.PAGE_GONE + 1
            made.last_look -= kiosk.SILENT_FOR
            self.assertEqual("", made.look())
            made.last_look -= kiosk.SILENT_FOR
            ask.return_value = (80, {"page_silent": kiosk.PAGE_GONE + 1})
            self.assertIn("gone", made.look())
            made.last_look -= kiosk.SILENT_FOR
            ask.return_value = (80, {})  # an older version of PicoChess does not say it
            self.assertEqual("", made.look())
            made.last_look -= kiosk.SILENT_FOR
            made.last_answer -= kiosk.SILENT_FOR
            ask.return_value = (0, {})
            self.assertIn("does not answer", made.look())
        made.shown_pid = 2**22 + 1  # no process can have this number
        self.assertIn("ended", made.look())

    def test_only_the_own_page_switches_the_computer_off(self):
        made = self.make_kiosk()
        thread = kiosk.threading.Thread(target=made.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(made.server.shutdown)
        port = made.server.server_address[1]

        def post(origin: str, path: str = "/shutdown") -> int:
            connection = common.http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            self.addCleanup(connection.close)
            connection.request("POST", path, headers={"Origin": origin, "Content-Length": "0"})
            return connection.getresponse().status

        self.write("picochess.ini", "language = de\n")
        connection = common.http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/")
        self.assertIn('<html lang="de" class="ivory">', connection.getresponse().read().decode())
        with patch.object(kiosk.subprocess, "run", return_value=Mock(returncode=0)) as run:
            self.assertEqual(403, post("http://127.0.0.1"))
            self.assertEqual(404, post(made.own_url, "/format"))
            run.assert_not_called()
            self.assertEqual(200, post(made.own_url))
            self.assertEqual(["sudo", "-n", "/usr/sbin/shutdown", "-h", "now"], run.call_args.args[0])


class GameRunningTest(unittest.TestCase):
    """Nobody is told of updates while somebody plays."""

    def ask(self, *, started=False, moves=(), declared=False, over=False, lichess=False, app=False, ending="*") -> bool:
        game = Mock(move_stack=list(moves), is_game_over=Mock(return_value=over))
        shared = {"system_info": {"appboard": {"enabled": app}}}
        main = types.SimpleNamespace(state=Mock(game_started=started, game_declared=declared, game=game), shared=shared)
        with patch("lichess.host.lichess_online", return_value=lichess), patch("pgn.ModeInfo.get_game_ending", return_value=ending):
            return web.game_running(main)

    def test_games(self):
        self.assertFalse(self.ask())
        self.assertTrue(self.ask(started=True))
        self.assertTrue(self.ask(moves=["e2e4"]))
        self.assertTrue(self.ask(lichess=True))
        self.assertTrue(self.ask(app=True))

    def test_a_finished_game_is_no_game(self):
        self.assertFalse(self.ask(started=True, moves=["e2e4"], declared=True))
        self.assertFalse(self.ask(started=True, moves=["e2e4"], over=True))
        self.assertFalse(self.ask(started=True, moves=["e2e4"], ending="1-0"))

    def test_a_question_that_fails_counts_as_a_game(self):
        self.assertTrue(web.play_goes_on({"game_running": Mock(side_effect=RuntimeError)}))
        self.assertFalse(web.play_goes_on({}))
        self.assertFalse(web.play_goes_on(None))


class WebTest(ApplianceTestCase, tornado.testing.AsyncHTTPTestCase):
    """The pages, as server.py puts them into its application."""

    def setUp(self):
        ApplianceTestCase.setUp(self)
        self.shared = {"game_running": lambda: self.game}
        self.game = False
        self.allowed = True
        self.foreign = False
        Config(repo=str(self.folder)).save()
        self.write("picochess.ini", "language = de\n")
        self.commands = AsyncMock(return_value=True)
        patcher = patch.object(web, "run_as_root", self.commands)
        patcher.start()
        self.addCleanup(patcher.stop)
        tornado.testing.AsyncHTTPTestCase.setUp(self)

    def tearDown(self):
        tornado.testing.AsyncHTTPTestCase.tearDown(self)

    def get_app(self):
        class Page(tornado.web.RequestHandler):
            def get(self):
                self.write("<html><body><p>x</p></body></html>")

        class Data(tornado.web.RequestHandler):
            def get(self):
                self.write("a word" if self.get_argument("word", "") else {"a": 1})

        def allowed(handler, _realm):
            if not self.allowed:
                handler.set_status(401)
            return self.allowed

        pages = web.handlers(tornado.web.RequestHandler, self.shared, allowed, lambda request: self.foreign)
        return tornado.web.Application([(r"/", Page), (r"/data", Data), *pages], transforms=[web.ApplianceTransform])

    def post(self, action: str) -> int:
        return self.fetch("/update/action", method="POST", body=f"action={action}").code

    def status(self, query: str = "") -> dict:
        return json.loads(self.fetch("/update/status" + query).body)

    def test_the_buttons_start_the_fixed_units(self):
        for action, command in (
            ("check", common.START_CHECK), ("pico", common.START_UPDATE), ("system", common.START_SYSTEM_UPDATE)
        ):
            self.assertEqual(200, self.post(action))
            self.commands.assert_awaited_with(command)
            self.assertIn(command, common.COMMANDS)

    def test_nothing_is_installed_during_a_game(self):
        self.game = True
        self.assertEqual((409, 409), (self.post("pico"), self.post("system")))
        self.commands.assert_not_awaited()

    def test_strangers_are_refused(self):
        self.foreign = True
        self.assertEqual(403, self.post("system"))
        self.foreign, self.allowed = False, False
        self.assertEqual(401, self.post("system"))
        self.commands.assert_not_awaited()

    def test_unknown_actions_and_computers_without_the_appliance(self):
        self.assertEqual(400, self.post("format"))
        common.CONFIG_FILE.unlink()
        self.assertEqual(400, self.post("pico"))
        self.commands.assert_not_awaited()

    def test_updates_are_announced_when_nobody_plays(self):
        self.assertEqual("", self.status()["notice"])
        common.write_file(
            common.STATE_DIR / "status.json",
            json.dumps({"state": "idle", "available": {"sha": "abc"}, "system": {"id": "xyz", "count": 2}}),
        )
        self.assertEqual("abc+xyz", self.status()["notice"])
        self.game = True
        self.assertEqual("", self.status()["notice"])

    def test_a_version_that_did_not_work_is_not_announced_again(self):
        common.write_file(
            common.STATE_DIR / "status.json", json.dumps({"state": "idle", "available": {"sha": "abc"}, "refused": "abc"})
        )
        self.assertEqual("", self.status()["notice"])

    def test_the_page_on_the_display_is_heard(self):
        self.assertIsNone(self.status()["page_silent"])
        self.status("?kiosk=1")
        self.assertLess(self.status()["page_silent"], 5)

    def test_every_page_gets_the_script_and_nothing_else_does(self):
        page = self.fetch("/").body.decode()
        self.assertEqual(1, page.count('src="/update/appliance.js"'))
        self.assertIn("&quot;kiosk&quot;: true", page)
        self.assertTrue(page.endswith("</script></body></html>"))
        self.assertEqual({"a": 1}, json.loads(self.fetch("/data").body))
        self.assertEqual(b"a word", self.fetch("/data?word=1").body)  # Tornado calls this text/html
        self.assertEqual(200, self.fetch("/update/appliance.js").code)
        common.CONFIG_FILE.unlink()
        self.assertNotIn("appliance.js", self.fetch("/").body.decode())

    def test_the_look_of_the_pages(self):
        ini = self.folder / "picochess.ini"
        for look in ("classic", "ivory"):
            with self.subTest(look), patch.object(web, "repository", return_value=str(self.folder)):
                ini.write_text(f"web-look = {look}\n", encoding="utf-8")
                self.shared["web-look"] = look
                self.assertIn(f"&quot;look&quot;: &quot;{look}&quot;", self.fetch("/").body.decode())
                page = self.fetch("/update").body.decode()
                head = page[: page.index("</head>")]
                self.assertEqual(look == "ivory", "/static/css/ivory-pages.css?v=" in head[head.rindex("</style>"):])
                self.assertEqual(look == "ivory", '<a href="/">Board</a>' in page)

    def test_the_update_page_knows_every_reason_and_step(self):
        page = self.fetch("/update").body.decode()
        source = (ROOT / "appliance/update.py").read_text(encoding="utf-8")
        reasons = set(re.findall(r'UpdateError\("(\w+)"', source)) | set(re.findall(r'code="(\w+)"', source))
        reasons |= {"interrupted", "refused", "game", "halfway"}
        known = page[page.index("var PROBLEMS"):page.index("var SAFE")]
        for reason in reasons - {"git"}:
            self.assertRegex(known, rf"\b{reason}: t\(", reason)
        steps = set(re.findall(r'step="(\w+)"', source))
        known = page[page.index("var STEPS"):page.index("var PROBLEMS")]
        for step in steps:
            self.assertRegex(known, rf"\b{step}: t\(", step)


class KeyboardTest(unittest.TestCase):
    """The keyboard on the display has a layout for every language of PicoChess."""

    def test_every_language_has_all_letters(self):
        script = (Path(__file__).resolve().parents[1] / "appliance/appliance.js").read_text(encoding="utf-8")
        block = re.search(r"var LETTERS = \{(.*?)\};", script, re.S).group(1)
        layouts = {name: "".join(re.findall(r"'([^']*)'", rows)) for name, rows in re.findall(r"(\w\w): \[(.*?)\]", block)}
        self.assertEqual(set(layouts), set(page_words.LANGUAGES))
        for name, letters in layouts.items():
            self.assertLessEqual(set("abcdefghijklmnopqrstuvwxyz"), set(letters), name)
            self.assertEqual(len(letters), len(set(letters)), name)
        self.assertLessEqual(set("éèêëàâîïôùûç"), set(layouts["fr"]))


class HooksTest(unittest.TestCase):
    """The places in the original program where the appliance comes in. One that is missing got lost in a merge."""

    def assert_in_file(self, name: str, *texts: str) -> None:
        source = (ROOT / name).read_text(encoding="utf-8")
        for text in texts:
            self.assertIn(text, source, f"{name} has lost a hook of the appliance")

    def test_hooks(self):
        self.assert_in_file(
            "server.py",
            "appliance_handlers(ServerRequestHandler, shared, _require_auth_if_remote, _request_from_another_site)",
            "transforms=[ApplianceTransform, ",
            "appliance=appliance.installed()",
            'elif action == "sys_update" and appliance.installed():',
        )
        self.assert_in_file("picochess.py", 'shared["game_running"] = functools.partial(appliance_game_running, my_main)')
        self.assert_in_file(
            "server.py", 'elif action == "sys_update_engines" and appliance.installed():'
        )
        self.assert_in_file(
            "mainloop.py",
            "if not event.tag and appliance.installed():",
            "if appliance.installed():  # fork: that way moves the engines away and fetches the package with ROMs",
        )
        self.assert_in_file(
            "dgt/menu.py",
            "if not appliance.installed():  # fork: an appliance updates without a restart of the computer",
        )
        self.assert_in_file(
            "utilities.py",
            "if not reason and appliance.installed():",
            "if appliance.installed():  # fork: this way moves the engines away and fetches the package with ROMs",
        )
        self.assert_in_file(
            "web/picoweb/templates/clock.html",
            "window.picoWebConfig.appliance = ",
            "if (action === 'sys_update'   && window.picoWebConfig.appliance)",
            "menuKey('system.restart_picochess')",
        )

    def test_the_old_way_of_updating_does_nothing_on_an_appliance(self):
        import utilities

        with patch.object(common, "installed", return_value=True), patch.object(utilities, "Path") as path:
            utilities.update_pico_v4()
        path.home.assert_not_called()

    def test_the_engines_of_an_appliance_are_not_moved_away_and_replaced(self):
        """The engine update of the original program fetches the large package, which contains ROMs."""
        import utilities

        for appliance_here, moved in ((True, False), (False, True)):
            with self.subTest(appliance=appliance_here), patch.object(common, "installed", return_value=appliance_here):
                with patch.object(utilities.platform, "system", return_value="Linux"), patch.object(
                    utilities.subprocess, "run",
                    return_value=Mock(stdout="large\n")
                ) as run, patch.object(utilities, "update_pico_v4") as flag_for_the_next_start:
                    utilities.update_pico_engines()
                self.assertEqual(moved, run.called)
                self.assertEqual(moved, flag_for_the_next_start.called)


class InstallerTest(unittest.TestCase):
    """install-appliance.sh with stubs for everything that would touch the computer."""

    MODEL = "Raspberry Pi 4 Model B Rev 1.5\0"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.calls = self.folder / "calls"
        self.calls.write_text("")
        self.bin = self.folder / "bin"
        self.bin.mkdir()
        for name, text in {
            "id": 'echo 0',
            "getent": '[ "$2" = tester ] && echo "tester:x:1000:1000::/home/tester:/bin/sh"',
            "dpkg": '[ "$1" = --print-architecture ] && echo "${TEST_ARCHITECTURE:-arm64}"',
            "df": 'echo Avail; echo "${TEST_FREE:-20000}"',
            "sleep": "",
            **{name: 'exit 1' for name in ("apt-get", "systemctl", "visudo", "sh", "apt", "loginctl")},
            "sudo": 'exit "${TEST_SUDO:-1}"',
            "curl": 'exit "${TEST_CURL:-0}"',
        }.items():
            path = self.bin / name
            path.write_text(f'#!/bin/bash\necho "{name} $*" >> "{self.calls}"\n{text}\n')
            path.chmod(0o755)
        (self.folder / "model").write_text(self.MODEL)
        (self.folder / "os-release").write_text('ID=debian\nVERSION_ID="13"\n')

    def run_script(self, *words: str, **environment: str) -> subprocess.CompletedProcess:
        script = (ROOT / "install-appliance.sh").read_text(encoding="utf-8")
        script = script.replace("/run/picochess-appliance-apt.conf", str(self.folder / "apt.conf"))
        copy = self.folder / "install-appliance.sh"
        copy.write_text(script, encoding="utf-8")
        return subprocess.run(
            ["/bin/bash", str(copy), *words],
            env={
                "PATH": f"{self.bin}:{os.environ['PATH']}", "LANG": "C.UTF-8", "SUDO_USER": "tester",
                "PICOCHESS_REPO_DIR": str(self.folder / "picochess"), "PICOCHESS_INSTALL_LOG": str(self.folder / "log"),
                "PICOCHESS_MODEL_FILE": str(self.folder / "model"), "PICOCHESS_OS_RELEASE": str(self.folder / "os-release"),
                **environment,
            },
            capture_output=True, text=True, check=False, timeout=60,
        )

    def test_help_needs_nothing(self):
        result = self.run_script("--help", SUDO_USER="")
        self.assertEqual(0, result.returncode)
        for option in ("board", "port", "clock", "engines", "language", "voice", *system.OPTIONS):
            if option not in ("branch", "url", "cursor"):
                self.assertRegex(result.stdout, rf"(?m)^  {option}=", option)
        self.assertEqual("", self.calls.read_text())

    def test_wrong_words_change_nothing(self):
        for word in ("fan=loud", "zoom=9", "foo", "board=wood", "voice=thorsten", "rotate=45", "port=ttyUSB0", "port=/dev/x;y"):
            with self.subTest(word=word):
                self.assertEqual(2, self.run_script(word).returncode)
        self.assertNotIn("apt", self.calls.read_text())

    def test_the_options_are_those_of_the_program(self):
        for name, values in system.OPTIONS.items():
            for value in values or ():
                result = self.run_script("check", f"{name}={value}")
                self.assertEqual(0, result.returncode, f"{name}={value}: {result.stdout}{result.stderr}")

    def test_the_fan_with_four_wires_is_for_the_raspberry_pi_4(self):
        for model, fits in (("Raspberry Pi 4 Model B Rev 1.5", True), ("Raspberry Pi 5 Model B Rev 1.0", False)):
            (self.folder / "model").write_text(model)
            for fan in ("pwm", "steps"):
                result = self.run_script("check", f"fan={fan}")
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertEqual(fan == "pwm" and not fits, "fan=pwm is made for" in result.stdout, (model, fan))

    def test_check_only_looks(self):
        result = self.run_script("check", "language=de")
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Alles passt.", result.stdout)
        self.assertNotRegex(self.calls.read_text(), r"(?m)^(apt|apt-get|systemctl|sh) ")

    def test_what_does_not_fit_is_said_in_words(self):
        cases = (
            ({"TEST_ARCHITECTURE": "armhf"}, "64-bit"),
            ({"TEST_FREE": "900"}, "free space"),
            ({"TEST_CURL": "6"}, "connection to the internet"),
            ({"SUDO_USER": "root"}, "normal user"),
        )
        for environment, words in cases:
            with self.subTest(words=words):
                result = self.run_script("check", **environment)
                self.assertEqual(1, result.returncode)
                self.assertIn(words, result.stdout + result.stderr)
        (self.folder / "os-release").write_text('ID=debian\nVERSION_ID="12"\n')
        self.assertIn("13 (Trixie)", self.run_script("check").stdout)

    def test_a_citrine_needs_its_port(self):
        result = self.run_script("check", "board=citrine")
        self.assertEqual(1, result.returncode)
        self.assertIn("port=", result.stdout + result.stderr)
        self.assertEqual(0, self.run_script("check", "board=citrine", "port=/dev/serial/by-id/usb-1:0").returncode)
        ini = self.folder / "picochess/picochess.ini"
        ini.parent.mkdir()
        ini.write_text("dgt-port = /dev/ttyUSB1\n")
        self.assertEqual(0, self.run_script("check", "board=citrine").returncode)
        self.assertEqual(1, self.run_script("check", "board=citrine", "port=").returncode)

    def test_board_and_port_go_into_the_settings(self):
        script = (ROOT / "install-appliance.sh").read_text(encoding="utf-8")
        part = script[script.index("ini=()"):script.index('case "$CLOCK" in dgtpi) ini')]
        for words, wanted in (
            ('BOARD=citrine PORT=/dev/ttyUSB0 PORT_NAMED=yes', "board-type=citrine dgt-port=/dev/ttyUSB0"),
            ('BOARD=citrine PORT=/dev/ttyUSB0 PORT_NAMED=', "board-type=citrine"),
            ('BOARD= PORT= PORT_NAMED=yes', "dgt-port="),
            ('BOARD=dgt PORT= PORT_NAMED= HAD=dgt', "board-type=dgt"),
            ('BOARD=dgt PORT= PORT_NAMED= HAD=citrine', "board-type=dgt dgt-port="),
        ):
            with self.subTest(words=words):
                had = 'REPO_DIR=.; echo "board-type = ${HAD:-dgt}" > picochess.ini'
                result = subprocess.run(["/bin/bash", "-c", f'{words}\n{had}\n{part}\necho "${{ini[*]}}"'], cwd=self.folder,
                                        capture_output=True, text=True, check=True, timeout=30)
                self.assertEqual(wanted, result.stdout.strip())

    def test_a_failure_names_the_step_and_the_log(self):
        result = self.run_script("language=de")
        self.assertEqual(1, result.returncode)
        self.assertIn("ABGEBROCHEN bei: PicoChess installieren", result.stdout)
        self.assertIn(str(self.folder / "log"), result.stdout)
        self.assertIn("ABGEBROCHEN", (self.folder / "log").read_text())

    def test_the_package_with_roms_is_not_offered(self):
        result = self.run_script("engines=large")
        self.assertEqual(2, result.returncode)
        self.assertIn("ROMs", result.stderr)
        self.assertNotIn("large", self.run_script("--help").stdout)

    def test_a_user_who_may_do_everything_hears_that_the_narrow_rights_are_no_limit(self):
        script = (ROOT / "install-appliance.sh").read_text(encoding="utf-8")
        part = script[script.index("# The narrow rights of the kiosk"):script.index('say "FERTIG.')]
        for answer, told in (("0", True), ("1", False)):
            with self.subTest(sudo=answer):
                result = subprocess.run(
                    ["/bin/bash", "-c", f'as_user() {{ "$@"; }}\nsay() {{ printf "%s\\n" "$2"; }}\nINSTALL_USER=tester\n{part}'],
                    env={"PATH": f"{self.bin}:{os.environ['PATH']}", "TEST_SUDO": answer},
                    capture_output=True, text=True, check=False, timeout=30,
                )
                self.assertEqual(told, "tester may do everything" in result.stdout, result.stdout + result.stderr)
        self.assertIn("sudo -k -n true", self.calls.read_text())  # -k: the password just typed does not count

    def engines(self, broken_part: str, present: tuple = ()) -> tuple[int, set]:
        """Run the part of the script that fetches the engines, with a stand-in for install-engines.sh."""
        script = (ROOT / "install-appliance.sh").read_text(encoding="utf-8")
        start, end = script.index('ENGINES_DIR="$REPO_DIR'), script.index("# Has a download that broke off")
        functions = script[start:end]
        start, end = script.index("# install-engines.sh takes every folder"), script.index("if [ -f \"$INCOMING/unfinished\" ]")
        functions += script[start:end]
        repo = self.folder / "picochess"
        for name in present:
            (repo / "engines" / name).mkdir(parents=True, exist_ok=True)
            (repo / "engines" / name / "own").write_text("mine")
        (repo / "engines" / "lc0_weights").mkdir(parents=True, exist_ok=True)  # empty, from a broken download
        stand_in = repo / "install-engines.sh"
        stand_in.write_text(
            'for part in $(uname -m) lc0_weights script_engines; do\n'
            '  [ -d "$REPO_DIR/engines/$part" ] && continue\n'
            '  mkdir -p "$REPO_DIR/engines/$part"\n'
            f'  [ "$part" = "{broken_part}" ] && exit 1\n'
            '  echo new > "$REPO_DIR/engines/$part/file"\ndone\n'
        )
        (self.bin / "sh").unlink()
        result = subprocess.run(
            ["/bin/bash", "-c", f'as_user() {{ "$@"; }}\nREPO_DIR="{repo}" ENGINES=small\n{functions}\nfetch_engines'],
            env={"PATH": f"{self.bin}:{os.environ['PATH']}"}, capture_output=True, text=True, check=False, timeout=30,
        )
        (self.bin / "sh").write_text("#!/bin/bash\nexit 1\n")
        complete = {path.name for path in (repo / "engines").iterdir() if path.is_dir() and any(path.iterdir())}
        return result.returncode, complete - {".update-backups"}

    def test_a_broken_download_leaves_no_half_engines(self):
        machine = os.uname().machine
        self.assertEqual((1, {machine}), self.engines("lc0_weights"))
        self.assertEqual((0, {machine, "lc0_weights", "script_engines"}), self.engines("nothing"))

    def test_present_engines_stay(self):
        machine = os.uname().machine
        self.engines("nothing", present=(machine,))
        self.assertEqual("mine", (self.folder / "picochess/engines" / machine / "own").read_text())
        self.assertFalse((self.folder / "picochess/engines" / machine / "file").exists())


if __name__ == "__main__":
    unittest.main()
