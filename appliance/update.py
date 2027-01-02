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

"""Look for updates of PicoChess and of the operating system, and install them.

Runs as root from systemd, always from the copy under /usr/local/lib that only root
can change. Rules that keep this safe:

- Root runs nothing that the user of PicoChess can change. Files that root needs come
  from a mirror of the fork that belongs to root. Everything inside the PicoChess
  folder (Git, pip, the test of the new version) runs as that user.
- PicoChess goes on running until the new version is downloaded, its Python packages are
  installed beside the old ones and a first test has passed.
- A version that does not start, or does not get onto the display, is taken back. So is
  one that was interrupted, for example by a power cut, at the next start of the computer.
- Files that Git does not know (picochess.ini, engines, ROMs, saved games) are not touched.
"""

import argparse
import hashlib
import json
import logging
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

from appliance import common, proxy
from appliance.common import Config

logger = logging.getLogger("picochess-appliance")

# What root takes from a version of PicoChess, see appliance/system.py
SYSTEM_PATHS = ("appliance", "etc", "requirements.txt", "Fix_bluetooth.sh", "reconnect-dgt-bt.sh")
UNITS = Path("/etc/systemd/system")
# Not needed to find out whether a new version starts, and large
UNTESTED_PATHS = (":!talker", ":!manual", ":!tests", ":!docs", ":!web/picoweb/static")
FREE_SPACE = 1_000_000_000
# So often the way back to the old version is tried, at every start of the computer, before it is given up.
WAYS_BACK = 5
START_WITHIN = 240.0  # seconds until a new version has to answer; a Pi with a retro engine is slow
STEADY_FOR = 15.0  # and has to go on running for this time
GIVE_UP_AFTER = 3  # times that systemd had to start it again
DISPLAY_WITHIN = 180.0  # seconds until the kiosk of the new version has its page on the display
MAX_CHANGES = 12

# apt never removes a package here and never asks a question
APT = (
    "apt-get", "-y", "-o", "DPkg::Lock::Timeout=300", "-o", "Dpkg::Options::=--force-confdef",
    "-o", "Dpkg::Options::=--force-confold",
)
APT_UPGRADE = ("--with-new-pkgs", "upgrade")

# By itself Git does not wait until every file is on the disk. After a power cut some would be empty then.
GIT = ("git", "-c", "core.fsync=all")


class UpdateError(Exception):
    """An update that cannot go on. The code is a reason the page has words for."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class Updater:
    """One run of the updater."""

    def __init__(self, config: Config):
        self.config = config
        self.repo = Path(config.repo)
        self.state_dir = common.STATE_DIR
        self.mirror = self.state_dir / "mirror.git"
        self.releases = self.state_dir / "releases"
        self.journal = self.state_dir / "journal.json"
        self.given_up = False  # the old version did not come back, and it is not tried any more
        self.stage = self.repo / ".update-stage"
        self.venv = self.repo / "venv"
        self.new_venv = self.repo / "venv.new"
        self.old_venv = self.repo / "venv.old"
        self.status: dict[str, Any] = common.read_status()
        self.proxy: dict[str, str] = {}

    # -- running commands ----------------------------------------------------------------

    def run(self, command: Sequence[Any], *, code: str, as_user: bool = False, timeout: float = 1800, **kwargs) -> str:
        """Run a command and return what it prints; UpdateError with the code when it fails."""
        command = [str(part) for part in command]
        logger.info("%s%s", "user: " if as_user else "", " ".join(command))
        options: dict[str, Any] = {
            "cwd": "/",
            "env": {"PATH": os.environ.get("PATH") or os.defpath, "LC_ALL": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0",
                    "DEBIAN_FRONTEND": "noninteractive", "HOME": os.path.expanduser("~")},
        }
        for name in ("https_proxy", "http_proxy", "no_proxy", "GIT_SSL_CAINFO"):
            if name in os.environ:
                options["env"][name] = os.environ[name]
        options["env"].update(self.proxy)
        if as_user:
            entry = pwd.getpwnam(self.config.user)
            options["cwd"] = str(self.repo)
            options["env"]["HOME"] = entry.pw_dir
            if os.geteuid() == 0:
                groups = os.getgrouplist(entry.pw_name, entry.pw_gid)
                options.update(user=entry.pw_uid, group=entry.pw_gid, extra_groups=groups, umask=0o022)
        options.update(kwargs)
        try:
            result = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                errors="replace", timeout=timeout, **options
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise UpdateError(code, str(exc)) from exc
        if result.returncode != 0:
            output = proxy.hide(result.stderr.strip() or result.stdout.strip(), self.proxy)[-1500:]
            logger.warning("exit code %d: %s", result.returncode, output)
            raise UpdateError(code, output.splitlines()[-1][:300] if output else f"exit code {result.returncode}")
        return result.stdout

    def git(self, *arguments: Any, code: str = "git", **kwargs) -> str:
        """Run Git in the PicoChess folder, as its user."""
        return self.run([*GIT, "-C", self.repo, *arguments], code=code, as_user=True, **kwargs).strip()

    def mirror_git(self, *arguments: Any, code: str = "git", **kwargs) -> str:
        """Run Git in the mirror that belongs to root."""
        return self.run([*GIT, "--git-dir", self.mirror, *arguments], code=code, **kwargs).strip()

    def use_proxy(self) -> None:
        """Take over the proxy of the page /network. The file belongs to the user, so it is read as the user.

        A file that cannot be read is no reason to do without updates.
        """
        path = self.repo / proxy.FILE.name
        try:
            if path.is_file():
                text = self.run(["head", "-c", str(proxy.MAX_FILE), "--", path], code="internal", as_user=True, timeout=30)
                self.proxy = proxy.parse(text)
        except (OSError, UpdateError) as exc:
            logger.warning("cannot read the proxy: %s", exc)

    # -- telling how things stand ----------------------------------------------------------

    def tell(self, **changes: Any) -> None:
        self.status.update(changes)
        common.write_file(self.state_dir / "status.json", json.dumps(self.status, ensure_ascii=False, indent=1))

    def finish(self, kind: str, code: str, ok: bool, detail: str = "", **more: Any) -> None:
        logger.info("%s: %s %s", kind, code, detail)
        result = {"kind": kind, "code": code, "ok": ok, "detail": detail, "time": int(time.time()), **more}
        if kind == "pico" and not ok:  # the page says that the old version goes on running, unless it is not complete
            result["way_back"] = "halfway" if self.journal.exists() else "given up" if self.given_up else ""
        self.tell(state="idle", step="", result=result)

    @contextmanager
    def alone(self) -> Iterator[None]:
        """Let only one updater work at a time; a second one waits."""
        with common.only_one():
            self.status = common.read_status()
            yield

    # -- looking for updates ----------------------------------------------------------------

    def installed(self) -> str:
        """Return the installed version. Root uses the answer as the name of a folder, so it has to be a hash."""
        commit = self.git("rev-parse", "HEAD")
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
            raise UpdateError("git", commit[:80])
        return commit

    def describe(self, commit: str) -> dict[str, str]:
        sha, date = self.git("show", "-s", "--format=%H%n%cs", commit).splitlines()[:2]
        return {"sha": sha, "date": date}

    def changes(self, old: str, new: str) -> list[str]:
        """Return one line for each merge between two versions; a merge names its pull request in the text."""
        log = self.git("log", "--first-parent", "--format=%s%x1f%b%x1e", f"{old}..{new}")
        titles = []
        for entry in log.split("\x1e"):
            subject, _, body = entry.strip().partition("\x1f")
            if subject.startswith("Merge pull request") and body.strip():
                subject = body.strip().splitlines()[0]
            if subject:
                titles.append(subject[:160])
        return titles[:MAX_CHANGES]

    def fetch(self) -> str:
        """Get the newest version of the fork into the mirror and into the PicoChess folder."""
        if self.git("rev-parse", "--abbrev-ref", "HEAD") != self.config.branch:
            raise UpdateError("branch")
        if not self.mirror.is_dir():
            unfinished = self.state_dir / ".mirror.git"
            shutil.rmtree(unfinished, ignore_errors=True)
            self.run([*GIT, "init", "-q", "--bare", unfinished], code="git")
            os.sync()  # what has the final name is complete, also after a power cut
            unfinished.rename(self.mirror)
        ref = f"refs/heads/{self.config.branch}"
        self.mirror_git(
            "fetch", "-q", "--depth=1", "--no-tags", self.config.url, f"+{ref}:{ref}", code="offline", timeout=1800
        )
        target = self.mirror_git("rev-parse", ref)
        self.git(
            "fetch", "-q", "--no-tags", self.config.url, f"+{ref}:refs/remotes/origin/{self.config.branch}",
            code="offline", timeout=1800,
        )
        self.git("cat-file", "-e", f"{target}^{{commit}}", code="offline")
        return target

    def check_pico(self) -> tuple[str, str]:
        """Find out whether the fork has a newer version. Returns the installed one and the newest one."""
        target = self.fetch()
        current = self.installed()
        if current == target:
            self.tell(current=self.describe(current), available=None)
            return current, target
        try:
            self.git("merge-base", "--is-ancestor", current, target)
        except UpdateError as exc:
            self.tell(current=self.describe(current), available=None)
            raise UpdateError("diverged") from exc
        self.tell(
            current=self.describe(current),
            available={**self.describe(target), "changes": self.changes(current, target)},
        )
        return current, target

    def check_system(self) -> None:
        """Find out whether the operating system has updates."""
        self.run([*APT, "-qq", "-o", "APT::Update::Error-Mode=any", "update"], code="offline")
        plan = self.run(["apt-get", "-s", *APT_UPGRADE], code="system")
        packages = re.findall(r"^Inst (\S+) (.*)$", plan, re.MULTILINE)
        if not packages:
            self.tell(system=None)
            return
        self.tell(
            system={
                "count": len(packages),
                "security": sum("security" in details.lower() for _, details in packages),
                "names": sorted(name for name, _ in packages)[:MAX_CHANGES],
                "id": hashlib.sha256(plan.encode()).hexdigest()[:12],
            }
        )

    def check(self, quiet: bool = False) -> None:
        """Look for both kinds of updates. A quiet check, by the timer, keeps its troubles to itself."""
        self.tell(state="checking", step="")
        problems = []
        for look in (self.check_pico, self.check_system):
            try:
                look()
            except UpdateError as exc:
                problems.append(exc)
        if not problems:
            self.tell(checked=int(time.time()))
        if quiet:
            for problem in problems:
                logger.info("check: %s", problem)
            self.tell(state="idle", step="")
        elif problems:
            self.finish("check", problems[0].code, False, problems[0].detail)
        else:
            self.finish("check", "checked", True)

    # -- PicoChess ----------------------------------------------------------------------------

    def export(self, commit: str) -> Path:
        """Put the files that root needs from a version into a folder that belongs to root."""
        target = self.releases / commit
        if target.is_dir():
            return target
        unfinished = self.releases / f".{commit}"
        shutil.rmtree(unfinished, ignore_errors=True)
        unfinished.mkdir(parents=True)
        archive = self.state_dir / "export.tar"
        there = self.mirror_git("ls-tree", "--name-only", commit, "--", *SYSTEM_PATHS).split("\n")
        paths = [path for path in there if path]  # an older version has fewer
        self.mirror_git("archive", "-o", archive, commit, "--", *paths)
        self.run(["tar", "-x", "--no-same-owner", "-f", archive, "-C", unfinished], code="git")
        archive.unlink()
        os.sync()  # what has the final name is complete, also after a power cut
        unfinished.rename(target)
        return target

    def install_packages(self, release: Path) -> None:
        """Install what a new version needs from Debian; nothing happens when it is all there."""
        text = (release / "appliance" / "packages.txt").read_text(encoding="utf-8")
        missing = [name for name in common.wanted_packages(text, self.config) if not package_installed(name)]
        if missing:
            self.run([*APT, "-qq", "update"], code="offline")
            self.run([*APT, "--no-install-recommends", "install", *missing], code="packages", timeout=3600)

    def prepare_python(self, release: Path) -> Path:
        """Return the Python of the new version. New packages are installed into a copy of the present ones."""
        self.remove_as_user(self.new_venv)
        wanted = (release / "requirements.txt").read_text(encoding="utf-8")
        if wanted == (self.repo / "requirements.txt").read_text(encoding="utf-8", errors="replace"):
            return self.venv / "bin" / "python"
        self.run(["cp", "-a", self.venv, self.new_venv], code="space", as_user=True)
        python = self.new_venv / "bin" / "python"
        self.run(
            [python, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", release / "requirements.txt"],
            code="python", as_user=True, timeout=3600,
        )
        # The programs that pip has just written name the folder in their first line, and it gets another name.
        self.run(
            ["find", self.new_venv / "bin", "-maxdepth", "1", "-type", "f", "-exec",
             "sed", "-i", f"1s#^\\#!{self.new_venv}/#\\#!{self.venv}/#", "{}", "+"], code="python", as_user=True,
        )
        return python

    def try_out(self, commit: str, python: Path) -> None:
        """Load the new version once beside the running one."""
        self.remove_as_user(self.stage)
        self.run(["mkdir", self.stage], code="space", as_user=True)
        archive = self.stage / "export.tar"
        self.git("archive", "-o", archive, commit, "--", ".", *UNTESTED_PATHS)
        self.run(["tar", "-x", "-f", archive, "-C", self.stage], code="space", as_user=True)
        self.run([python, "-c", "import picochess"], code="test", as_user=True, cwd=self.stage, timeout=300)
        self.remove_as_user(self.stage)

    def remove_as_user(self, path: Path) -> None:
        self.run(["rm", "-rf", path], code="space", as_user=True)

    def save_local_changes(self, old: str, new: str) -> str:
        """Keep a copy of files that the new version would overwrite. Returns the folder, if there is one."""
        changed = self.git("diff", "-z", "--name-only", "--no-renames", "HEAD").split("\0")
        added = self.git("diff", "-z", "--name-only", "--no-renames", "--diff-filter=A", old, new).split("\0")
        files = [name for name in changed + added if name and (self.repo / name).is_file()]
        if not files:
            return ""
        folder = Path(pwd.getpwnam(self.config.user).pw_dir) / "pico_backups" / f"update-{time.strftime('%Y%m%d-%H%M%S')}"
        self.run(["mkdir", "-p", folder], code="space", as_user=True)
        self.run(["cp", "-a", "--parents", "--", *files, folder], code="space", as_user=True)
        return str(folder)

    def switch(self, commit: str, new_python: bool, release: Path) -> None:
        """Put a prepared version into place."""
        if new_python:
            self.run(["mv", "-T", self.venv, self.old_venv], code="space", as_user=True)
            self.run(["mv", "-T", self.new_venv, self.venv], code="space", as_user=True)
        self.git("reset", "-q", "--hard", commit)
        self.apply_system_files(release)

    def apply_system_files(self, release: Path) -> None:
        """Let a version put its own files into the system, with its own program."""
        said = self.run(
            [sys.executable, "-B", "-m", "appliance.system", "refresh", release], code="system_files", cwd=release
        ).strip()
        if said:  # a step that failed without stopping the update says so only here
            logger.info("%s", said[-2000:])

    def service(self, action: str) -> None:
        self.run(["systemctl", action, common.SERVICE], code="start", timeout=120)

    def wait_until_healthy(self) -> None:
        """Return when PicoChess answers and goes on running; UpdateError when it does not."""
        deadline = time.monotonic() + START_WITHIN
        steady_since, steady_pid = 0.0, 0
        while time.monotonic() < deadline:
            if service_state("NRestarts") >= GIVE_UP_AFTER:
                break  # it ends again and again
            pid = service_pid()
            page = next(filter(None, (common.fetch(port, "/") for port in common.web_ports(self.config.repo))), None)
            if pid and page and page[0] == 200 and b"picochess" in page[1].lower():
                if pid != steady_pid:
                    steady_since, steady_pid = time.monotonic(), pid
                elif time.monotonic() - steady_since >= STEADY_FOR:
                    return
            else:
                steady_pid = 0
            time.sleep(1)
        raise UpdateError("start")

    def restart_kiosk(self) -> None:
        """Let the display go on with the installed version of the kiosk."""
        if self.config.display == "on":
            self.run(["systemctl", "try-restart", common.KIOSK_UNIT], code="display", timeout=120)

    def wait_for_display(self) -> None:
        """Return when the kiosk, just started again, has its page on the display."""
        seen = common.page_seen_file(pwd.getpwnam(self.config.user).pw_uid)
        begin, deadline = time.time(), time.monotonic() + DISPLAY_WITHIN
        while time.monotonic() < deadline:
            try:
                if seen.stat().st_mtime > begin:
                    return
            except OSError:
                pass
            time.sleep(1)
        raise UpdateError("display")

    def refuse_during_game(self) -> None:
        """Do not stop PicoChess while somebody plays."""
        if game_running(self.config.repo):
            raise UpdateError("game")

    def update_pico(self) -> None:
        """Install the newest version of PicoChess."""
        old = new = ""
        try:
            self.refuse_during_game()
            self.tell(state="preparing", kind="pico", step="fetch", result=None)
            if self.journal.exists():  # the version from before the last update is not complete yet
                raise UpdateError("space" if shutil.disk_usage(self.repo).free < FREE_SPACE else "halfway")
            old, new = self.check_pico()
            if old == new:
                self.finish("pico", "current", True)
                return
            if shutil.disk_usage(self.repo).free < FREE_SPACE:
                raise UpdateError("space")
            self.remove_as_user(self.old_venv)  # left over when the power failed right after an update
            release = self.export(new)
            self.tell(step="packages")
            self.install_packages(release)
            self.tell(step="python")
            python = self.prepare_python(release)
            self.tell(step="test")
            self.try_out(new, python)
            self.refuse_during_game()  # one may have begun meanwhile; nothing has changed yet
        except UpdateError as exc:
            for leftover in (self.stage, self.new_venv):
                self.attempt(self.remove_as_user, leftover)
            if exc.code == "test":
                self.tell(refused=new)
            self.finish("pico", exc.code, False, exc.detail)
            return

        silent = picochess_status(self.config.repo).get("page_silent")
        on_display = self.config.display == "on" and silent is not None and silent < 90
        self.tell(state="switching", step="switch")
        try:
            backup = self.save_local_changes(old, new)
            journal = {"old": old, "new": new, "backup": backup, "failed": 0}
            common.write_file(self.journal, json.dumps(journal))
            os.sync()
            self.service("stop")
            self.switch(new, python != self.venv / "bin" / "python", release)
            self.tell(step="start")
            self.service("start")
            self.wait_until_healthy()
            if on_display:  # somebody looks at it, and may have no other way to PicoChess
                self.restart_kiosk()
                self.wait_for_display()
            else:
                self.attempt(self.restart_kiosk)
        except Exception as exc:  # whatever it was, the old version has to come back
            logger.exception("the new version does not work, going back")
            self.attempt(lambda: self.tell(step="back"))  # with a full card even this fails
            problem = exc if isinstance(exc, UpdateError) else UpdateError("internal", str(exc))
            self.take_back(restart=True)
            if problem.code != "space":
                self.tell(refused=new)  # do not go on praising it
            self.finish("pico", problem.code, False, problem.detail)
            return
        self.journal.unlink()
        self.attempt(self.remove_as_user, self.old_venv)
        for release in self.releases.iterdir():
            if release.name not in (old, new):
                shutil.rmtree(release, ignore_errors=True)
        self.tell(current=self.describe(new), available=None)
        self.finish("pico", "updated", True, old=old, new=new, backup=backup)

    def take_back(self, restart: bool, again: bool = True) -> bool:
        """Bring back the version from before an update that did not work or was interrupted.

        Returns whether there was something to do. When the old version does not come back, because the
        card is full for example, the journal stays and the next start of the computer tries it again, a
        few times. In between nobody does (``again``), PicoChess would only be stopped for it time after time.
        """
        try:
            journal = json.loads(self.journal.read_text(encoding="utf-8"))
            if not (isinstance(journal, dict) and journal.get("old") and journal.get("new")):
                raise ValueError("no versions in it")
        except OSError:
            return False
        except ValueError as exc:  # it leads nowhere, and no update would ever be installed while it is there
            logger.error("the journal of the last update cannot be read: %s", exc)
            self.journal.unlink()
            return False
        if journal.get("failed") and not (again and self.still_halfway(journal)):
            return False
        if restart:
            self.attempt(self.service, "stop")
        # What takes no room comes first, and makes some for the rest.
        for leftover in (self.stage, self.new_venv):
            if leftover.is_dir():
                self.attempt(self.remove_as_user, leftover)
        if journal["new"] != journal["old"]:
            shutil.rmtree(self.releases / journal["new"], ignore_errors=True)
        done = True
        if self.old_venv.is_dir():
            self.attempt(self.remove_as_user, self.venv)
            done &= self.attempt(self.run, ["mv", "-T", self.old_venv, self.venv], code="space", as_user=True)
        done &= self.attempt(self.reset_after_a_break, journal["old"])
        if done:  # with the index of the old version these are files that nobody would ever remove
            self.attempt(self.remove_what_was_new, journal["old"], journal["new"])
        if journal.get("backup"):
            done &= self.attempt(self.run, ["cp", "-a", f"{journal['backup']}/.", self.repo], code="space", as_user=True)
        release = self.releases / journal["old"]
        if release.is_dir():
            done &= self.attempt(self.apply_system_files, release)
        os.sync()
        if done:
            self.journal.unlink()
        elif journal.get("failed", 0) + 1 >= WAYS_BACK:
            logger.error("the old version does not come back, giving up")
            self.given_up = True
            self.journal.unlink()
        else:
            logger.error("the old version is not complete; the next start of the computer tries it again")
            self.attempt(self.note_failure, journal)
        if restart:
            self.attempt(self.service, "start")
            self.attempt(self.restart_kiosk)
        return True

    def note_failure(self, journal: dict[str, Any]) -> None:
        """Count a way back that failed. On a full card only the digit that is there can be written over."""
        before = journal.get("failed")
        journal["failed"] = (before or 0) + 1
        if before is None:  # from an updater that did not count
            common.write_file(self.journal, json.dumps(journal))
            return
        mark = b'"failed": '
        with open(self.journal, "r+b") as stream:
            stream.seek(stream.read().index(mark) + len(mark))
            stream.write(b"%d" % journal["failed"])  # one digit, WAYS_BACK is less than ten
            stream.flush()
            os.fsync(stream.fileno())

    def still_halfway(self, journal: dict[str, Any]) -> bool:
        """Return whether a way back that failed is still to be done: somebody may have installed a version by hand."""
        try:
            if self.installed() in (journal["old"], journal["new"]):
                return True
        except UpdateError:  # Git is damaged, which the way back repairs
            return True
        logger.info("another version is installed now, the interrupted update is forgotten")
        self.journal.unlink()
        return False

    def remove_what_was_new(self, old: str, new: str) -> None:
        """Remove the files that only the version brought that was taken back.

        Git forgets them when it was cut off after it had written them and before it wrote its index.
        Files of the same names that were there before are in the backup, which is copied back afterwards.
        """
        added = self.git("diff", "-z", "--name-only", "--no-renames", "--diff-filter=A", old, new).split("\0")
        files = [name for name in added if name and os.path.lexists(self.repo / name)]
        while files:
            self.run(["rm", "-f", "--", *files[:500]], code="git", as_user=True)
            del files[:500]

    def reset_after_a_break(self, commit: str) -> None:
        """Put the files of a version back, also when Git itself was cut off in the middle of its work.

        The Git that was writing then has left its locks behind, which keep every later one from
        working, and it can have left an index that no Git reads any more.
        """
        folder = self.repo / ".git"
        locks = [folder / "index.lock", folder / "HEAD.lock", folder / "refs" / "heads" / f"{self.config.branch}.lock"]
        self.attempt(self.run, ["rm", "-f", "--", *locks], code="git", as_user=True)
        try:
            self.git("ls-files")
        except UpdateError:  # the index cannot be read; the reset writes a new one
            self.attempt(self.run, ["rm", "-f", "--", folder / "index"], code="git", as_user=True)
        self.git("reset", "-q", "--hard", commit)

    @staticmethod
    def attempt(step: Any, *arguments: Any, **options: Any) -> bool:
        """Do one step of the way back; the next ones are worth trying even when it fails. Returns whether it worked."""
        try:
            step(*arguments, **options)
        except (UpdateError, OSError) as exc:
            logger.error("on the way back: %s", exc)
            return False
        return True

    # -- operating system ---------------------------------------------------------------------

    def update_system(self) -> None:
        """Install the updates of the operating system and start the computer anew."""
        try:
            self.refuse_during_game()
            self.tell(state="preparing", kind="system", step="fetch", result=None)
            self.run(["dpkg", "--configure", "-a"], code="system")  # finish what an earlier one has left
            self.run([*APT, "-qq", "--no-remove", "--fix-broken", "install"], code="system", timeout=3600)
            self.check_system()
            if not self.status.get("system"):
                self.finish("system", "current", True)
                return
            self.run([*APT, "-qq", "--download-only", *APT_UPGRADE], code="offline", timeout=3600)
            self.refuse_during_game()
        except UpdateError as exc:
            self.finish("system", exc.code, False, exc.detail)
            return
        self.tell(state="switching", step="system")
        marker = self.state_dir / "system-update"
        common.write_file(marker, json.dumps(self.python_rights()))
        self.attempt(self.service, "stop")  # nobody can begin a game that the restart would end
        try:
            self.run([*APT, "-qq", *APT_UPGRADE], code="system", timeout=3 * 3600)
        except UpdateError as exc:
            self.after_system_update(marker)
            self.attempt(self.service, "start")
            self.finish("system", exc.code, False, exc.detail)
            return
        self.after_system_update(marker)
        self.finish("system", "updated", True, count=self.status["system"]["count"])
        self.tell(system=None)
        os.sync()
        try:
            self.run(["systemctl", "reboot"], code="system")
        except UpdateError:
            self.attempt(self.service, "start")
            raise

    def python_rights(self) -> dict[str, str]:
        """Return the rights that install-picochess.sh has given to Python, for port 80 above all.

        PicoChess runs with the Python of the system, and a new package of that takes them away.
        """
        python = os.path.realpath(self.venv / "bin" / "python")
        if not python.startswith("/usr/"):  # only what belongs to the system
            return {}
        try:
            words = self.run(["getcap", python], code="internal").split()
        except UpdateError:
            return {}
        return {python: " ".join(words[1:])} if len(words) > 1 else {}

    def drop_python_rights(self) -> None:
        """Take the rights from the Python of the system; since PicoChess 4.4.2 the service has them instead.

        Only at the start of the computer: until then an update could still be taken back to a version
        whose service needs them. The clock of a DGT Pi may need them as well.
        """
        try:
            unit = (UNITS / common.SERVICE).read_text(encoding="utf-8")
        except OSError:
            return
        if "\nAmbientCapabilities=" not in unit or common.ini_setting(self.repo, "dgtpi").lower() == "true":
            return
        for python in self.python_rights():
            self.run(["setcap", "-r", python], code="internal")

    def after_system_update(self, marker: Path) -> None:
        """Give Python its rights back, and note that the system is no longer being changed."""
        try:
            rights = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rights = {}
        for python, words in rights.items():
            self.attempt(self.run, ["setcap", words, python], code="internal")
        marker.unlink(missing_ok=True)

    # -- start of the computer ------------------------------------------------------------------

    def remove_git_locks(self, everywhere: bool) -> None:
        """Remove the locks of a Git that was cut off. They would make every later search and update fail.

        The mirror is used by one updater at a time only. In the PicoChess folder somebody may be
        working with Git, but not at the start of the computer, nor when an updater has just ended.
        """
        find = ["-name", "*.lock", "-type", "f", "-delete"]  # Git allows no branch with such a name
        if self.mirror.is_dir():
            self.attempt(self.run, ["find", self.mirror, *find], code="git")
        if everywhere:
            self.attempt(self.run, ["find", self.repo / ".git", *find], code="git", as_user=True)

    def recover(self, running: bool, again: bool = False) -> None:
        """Clean up what an interrupted update left behind.

        ``again``: also try a way back once more that has failed before.

        At the start of the computer systemd starts PicoChess afterwards. With ``running`` an
        updater has ended in the middle of its work, and PicoChess has to be started from here.
        """
        marker = self.state_dir / "system-update"
        left = marker.exists() or self.status.get("state") in common.BUSY
        self.remove_git_locks(everywhere=left or not running)
        if marker.exists():
            self.attempt(self.run, ["dpkg", "--configure", "-a"], code="system", timeout=1800)
            self.after_system_update(marker)
            self.finish("system", "interrupted", False)
        if self.take_back(restart=running, again=again):
            self.finish("pico", "interrupted", False)
        elif self.status.get("state") in common.BUSY:
            self.tell(state="idle", step="")
        halfway = self.journal.exists()  # the old Python may still be needed
        for leftover in (self.stage, self.new_venv, *([self.old_venv] if self.venv.is_dir() and not halfway else [])):
            if leftover.is_dir():
                self.attempt(self.remove_as_user, leftover)
        if not running:
            self.attempt(self.drop_python_rights)
        if left and running:
            self.attempt(self.service, "start")


def package_installed(name: str) -> bool:
    """Return whether a Debian package is installed."""
    result = subprocess.run(
        ["dpkg-query", "-W", "-f=${db:Status-Status}", name], capture_output=True, text=True, check=False
    )
    return result.returncode == 0 and result.stdout.strip() == "installed"


def service_state(name: str) -> int:
    """Return a number that systemd knows about the PicoChess service."""
    result = subprocess.run(
        ["systemctl", "show", "-P", name, common.SERVICE], capture_output=True, text=True, check=False
    )
    return int(result.stdout.strip() or 0)


def service_pid() -> int:
    """Return the process of the running PicoChess service, or 0."""
    active = subprocess.run(["systemctl", "is-active", "-q", common.SERVICE], check=False).returncode == 0
    return service_state("MainPID") if active else 0


def picochess_status(repo: str) -> dict[str, Any]:
    """Ask PicoChess how things stand, more than once when it is busy; nothing when it does not answer."""
    for _ in range(3):
        for port in common.web_ports(repo):
            answer: Optional[tuple[int, bytes]] = common.fetch(port, "/update/status", 10)
            if answer and answer[0] == 200:
                try:
                    return dict(json.loads(answer[1]))
                except (TypeError, ValueError):  # a version from before the appliance
                    return {}
        if not service_pid():
            break
        time.sleep(1)
    return {}


def game_running(repo: str) -> bool:
    """Return whether somebody plays; when PicoChess does not answer, nobody does."""
    return bool(picochess_status(repo).get("game"))


def main(arguments: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="appliance.update", description="Updates of the PicoChess appliance")
    parser.add_argument("action", choices=("check", "autocheck", "pico", "system", "recover", "tidy"))
    action = parser.parse_args(arguments).action
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    updater = Updater(Config.load())
    if action == "tidy":  # an updater has ended; the next one does this too, before it begins
        with common.only_one(wait=False) as our_turn:
            if our_turn:
                updater.status = common.read_status()
                updater.recover(running=True)
        return 0
    with updater.alone():
        try:
            # A new installation has to begin with a complete version, but nobody is interrupted for it.
            again = action == "recover" or (action == "pico" and not game_running(updater.config.repo))
            updater.recover(running=action != "recover", again=again)
            if action != "recover":
                updater.use_proxy()
            if action in ("check", "autocheck"):
                updater.check(quiet=action == "autocheck")
            elif action == "recover":
                pass
            elif action == "system":
                updater.update_system()
            else:
                updater.update_pico()
        except Exception as exc:
            logger.exception("the updater failed")
            updater.finish(action, "internal", False, str(exc)[:300])
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
