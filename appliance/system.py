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

"""Put the appliance into the system and take it out again. Runs as root.

``install-appliance.sh`` calls ``install`` and ``remove``. An update of PicoChess calls
``refresh``, always from a copy of the new version that only root can change. Whatever
a later version needs in the system has to be done by ``refresh``, or the update from
the display leaves it out.
"""

import argparse
import contextlib
import grp
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional, Sequence

from appliance import boot, common
from appliance.common import KIOSK_UNIT, Config
from appliance.update import SYSTEM_PATHS, UpdateError, Updater

ROOT = Path("/")
LIBRARY = "usr/local/lib/picochess-appliance"
UNITS = "etc/systemd/system"
SUDOERS = "etc/sudoers.d/picochess-appliance"
# What the original program lets its user run as root: the rule, and the script that it names. Root runs a copy.
HELPERS = "usr/local/libexec/picochess"
BLUETOOTH_SCRIPTS = {
    "picochess-bluetooth-fix": "Fix_bluetooth.sh",
    "picochess-dgt-bt-reconnect": "reconnect-dgt-bt.sh",
}
# The updater of the original program, which an appliance does not have
BOOT_UPDATER = "picochess-update.service"
BOOT_UPDATER_SCRIPT = "usr/local/bin/run-picochess-if-flagged.sh"
POLICY = "etc/chromium/policies/managed/picochess-appliance.json"
PAM = "etc/pam.d/picochess-kiosk"
DROP_IN = f"{UNITS}/picochess.service.d/picochess-appliance.conf"
SOUND_UNIT = "picochess-appliance-sound.service"
ALWAYS = ("picochess-appliance-recover.service", "picochess-appliance-autocheck.timer")
APP_BOARD_UNITS = ("picochess-appboard.socket", "picochess-appboard.service")
APP_BOARD_SETUP = "picochess-appliance-appboard.service"
OPTIONS = {
    "display": ("on", "off"),
    "rotate": ("auto", "0", "90", "180", "270"),
    "zoom": None,
    "cursor": ("auto", "show", "hide"),
    "sound": ("keep", "wm8960"),
    "fan": ("off", "steps", "switch", "pwm"),
    "quiet": ("off", "on"),
    "branch": None,
    "url": None,
}

PAM_TEXT = """\
# The session of the PicoChess kiosk. It has no password prompt: systemd opens it.
account required pam_unix.so
session required pam_unix.so
session optional pam_env.so
session required pam_systemd.so
"""

DROP_IN_TEXT = """\
# PicoChess is all there is on the display: when it ends, it starts again.
[Unit]
StartLimitIntervalSec=0
# The sound of PicoChess goes through PipeWire, which runs with the user's own services.
Wants=user@@UID@.service
After=user@@UID@.service

[Service]
Restart=always
RestartSec=3
# Some boards speak Bluetooth, and Raspberry Pi OS may start with the radio switched off. The settings are only
# searched for the name of such a board here.
ExecStartPre=+-/bin/sh -c 'if grep -Eq "^ *board-type *= *(chessnut|chesslink|ichessone)" @REPO@/picochess.ini; \
then rfkill unblock bluetooth; fi'
"""

# Chromium shows PicoChess and nothing else: no other address, no files, no tools.
POLICY_SETTINGS: dict[str, Any] = {
    "URLBlocklist": ["*", "chrome://*"],
    "URLAllowlist": ["127.0.0.1"],
    "DeveloperToolsAvailability": 2,
    "AllowFileSelectionDialogs": False,
    "DownloadRestrictions": 3,
    "PrintingEnabled": False,
    "ExtensionInstallBlocklist": ["*"],
    "IncognitoModeAvailability": 1,
    "BrowserGuestModeEnabled": False,
    "BrowserAddPersonEnabled": False,
    "BrowserSignin": 0,
    "SyncDisabled": True,
    "PasswordManagerEnabled": False,
    "AutofillAddressEnabled": False,
    "AutofillCreditCardEnabled": False,
    "TranslateEnabled": False,
    "SearchSuggestEnabled": False,
    "DefaultNotificationsSetting": 2,
    "DefaultBrowserSettingEnabled": False,
    "BackgroundModeEnabled": False,
    "MetricsReportingEnabled": False,
}


# A WM8960 sound card starts with its outputs switched off. The levels are those of Waveshare.
SOUND_CARD = "wm8960soundcard"
SOUND_SWITCHES = ("Left Output Mixer PCM Playback Switch", "Right Output Mixer PCM Playback Switch")
SOUND_LEVELS = {
    "Playback Volume": "255,255",
    "Speaker Playback Volume": "109,109",
    "Headphone Playback Volume": "109,109",
    "Speaker DC Volume": "4",
    "Speaker AC Volume": "4",
}


def systemctl(*arguments: str, check: bool = True) -> str:
    result = subprocess.run(["systemctl", *arguments], capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise RuntimeError(f"systemctl {' '.join(arguments)}: {result.stderr.strip()}")
    return result.stdout.strip()


def fill_in(text: str, config: Config) -> str:
    user_id = str(pwd.getpwnam(config.user).pw_uid)
    for name, value in (("@USER@", config.user), ("@UID@", user_id), ("@REPO@", config.repo), ("@LIB@", f"/{LIBRARY}")):
        text = text.replace(name, value)
    return text


def sudoers_text(user: str) -> str:
    """Return the commands the user of PicoChess may run as root: these, with these arguments only."""
    lines = ["# What PicoChess may do from its display; written by install-appliance.sh"]
    for command in common.COMMANDS:
        line = " ".join(command) if len(command) > 1 else f'{command[0]} ""'
        lines.append(f"{user} ALL=(root) NOPASSWD: {line}")
    return "\n".join(lines) + "\n"


def copy_for_root(source: Path, target: Path, names: Sequence[str]) -> None:
    """Copy files and folders to where only root can change them."""
    target.mkdir(parents=True)
    for name in names:
        if (source / name).is_dir():
            shutil.copytree(source / name, target / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copyfile(source / name, target / name)
    for path in [target, *target.rglob("*")]:
        os.chown(path, os.geteuid(), os.getegid())
        path.chmod(0o755 if path.is_dir() else 0o644)


def install_library(source: Path) -> None:
    """Put the programs where only root can change them."""
    target = ROOT / LIBRARY
    fresh = target.with_name(f"{target.name}.new")
    shutil.rmtree(fresh, ignore_errors=True)
    copy_for_root(source, fresh, ["appliance"])
    stale = target.with_name(f"{target.name}.old")
    shutil.rmtree(stale, ignore_errors=True)
    if target.exists():
        target.rename(stale)
    fresh.rename(target)
    shutil.rmtree(stale, ignore_errors=True)


def install_sudoers(config: Config) -> None:
    write_rules(ROOT / SUDOERS, sudoers_text(config.user))


def write_rules(path: Path, text: str) -> None:
    """Write a file of rules for sudo, but only when sudo can read it."""
    draft = path.with_name(f".{path.name}.draft")  # sudo ignores names with a dot
    common.write_file(draft, text, 0o440)
    check = subprocess.run(["visudo", "-cf", str(draft)], capture_output=True, text=True, check=False)
    if check.returncode != 0:
        draft.unlink()
        raise RuntimeError(f"visudo refuses the rules: {check.stdout}{check.stderr}")
    draft.rename(path)


def install_upstream_units(source: Path, config: Config) -> None:
    """Refresh the units of PicoChess itself, as install-picochess.sh does."""
    if not (ROOT / UNITS / "picochess.service").is_file():
        return
    account = pwd.getpwnam(config.user)
    lines = []
    for line in (source / "etc/picochess.service").read_text(encoding="utf-8").splitlines():
        if line.startswith('Environment="XAUTHORITY='):
            line = f'Environment="XAUTHORITY={account.pw_dir}/.Xauthority"'
        elif line.startswith('Environment="XDG_RUNTIME_DIR='):
            line = f'Environment="XDG_RUNTIME_DIR=/run/user/{account.pw_uid}"'
        elif line.startswith(("User=", "Group=")):
            line = f"{line.partition('=')[0]}={config.user}"
        lines.append(line)
    common.write_file(ROOT / UNITS / "picochess.service", "\n".join(lines) + "\n")
    name = "gamesdb.service"
    common.write_file(ROOT / UNITS / name, (source / "etc" / name).read_text(encoding="utf-8"))
    # it runs as a user of its own, which has to be able to read a database that the player has put there
    games = ROOT / config.repo.lstrip("/") / "gamesdb"
    if games.is_dir():
        subprocess.run(["runuser", "-u", config.user, "--", "chmod", "-R", "a+rX", str(games)], check=False, cwd="/")


def remove_boot_updater(config: Config) -> None:
    """Take out the updater of the original program, which runs scripts from the PicoChess folder as root.

    The unit has to go: picochess.service wants it, so a disabled one would still be started.
    """
    unit = ROOT / UNITS / BOOT_UPDATER
    if unit.exists():
        systemctl("disable", BOOT_UPDATER, check=False)
        unit.unlink()
    (ROOT / BOOT_UPDATER_SCRIPT).unlink(missing_ok=True)
    # an update that was asked for before must not wait for the day on which the appliance is removed
    with contextlib.suppress(OSError):
        (ROOT / pwd.getpwnam(config.user).pw_dir.lstrip("/") / "run_picochess_update.flag").unlink()


def restore_boot_updater(source: Path) -> None:
    """Without the appliance PicoChess needs the updater of the original program again."""
    if not (ROOT / UNITS / "picochess.service").is_file():
        return
    common.write_file(ROOT / UNITS / BOOT_UPDATER, (source / "etc" / BOOT_UPDATER).read_text(encoding="utf-8"))
    script = ROOT / BOOT_UPDATER_SCRIPT
    common.write_file(script, (source / "etc" / script.name).read_text(encoding="utf-8"), 0o755)
    systemctl("enable", BOOT_UPDATER, check=False)


def install_bluetooth_scripts(source: Path, config: Config) -> None:
    """Refresh the copies that root runs, as enable-bluetooth-fix.sh and enable-dgt-bt-reconnect.sh do.

    Before PicoChess 4.4.2 the rules named the scripts in the PicoChess folder, which the user can change.
    """
    for rule, script in BLUETOOTH_SCRIPTS.items():
        rules = (ROOT / SUDOERS).with_name(rule)
        # an updater from before 4.4.2 does not bring the scripts along; the next update does
        if not rules.is_file() or not (source / script).is_file():
            continue
        text = (source / script).read_text(encoding="utf-8")
        common.write_file(ROOT / HELPERS / script, text, 0o755)
        write_rules(rules, f"{config.user} ALL=NOPASSWD: /{HELPERS}/{script}\n")


def allow_bluetooth_helper(config: Config) -> None:
    """Give the Bluetooth helper its rights again; a new Python environment has lost them."""
    if (ROOT / HELPERS / "bluepy-helper").exists():
        return  # install-bluepy-helper.sh has made one that only root can change
    for helper in (ROOT / config.repo.lstrip("/")).glob("venv/lib/python3*/site-packages/bluepy/bluepy-helper"):
        subprocess.run(["setcap", "cap_net_raw,cap_net_admin+eip", str(helper)], check=False)


def install_app_board(source: Path, config: Config) -> None:
    """Refresh the units of the Bluetooth service for chess apps, as install-appboard.sh does."""
    changed = False
    for name in APP_BOARD_UNITS:
        text = (source / "etc" / name).read_text(encoding="utf-8").replace("/opt/picochess", config.repo)
        text = re.sub("^(User|SocketUser)=.*", lambda line: f"{line[1]}={config.user}", text, flags=re.MULTILINE)
        path = ROOT / UNITS / name
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            common.write_file(path, text)
            changed = True
    if changed:
        systemctl("stop", *APP_BOARD_UNITS, check=False)  # APP_BOARD_SETUP opens the new ones


def allow_devices(user: str) -> None:
    """Let PicoChess read the lever of the chess clock at the GPIO pins (docs/chessclock.md), and boards with a
    cable, and ask the firmware whether there is enough voltage (health.py). The first user of Raspberry Pi OS may do
    so from the start."""
    for group in ("gpio", "dialout", "video"):
        try:
            members = grp.getgrnam(group).gr_mem
        except KeyError:
            continue  # not a Raspberry Pi OS
        if user not in members:
            subprocess.run(["usermod", "-aG", group, user], check=False)


def note_engine_sources(config: Config) -> None:
    """Put the source and licence notes beside the engines; an update brings no installer that would do it.

    The program is the one in the PicoChess folder, run as its user, never as root. A failure only costs the notes.
    """
    repo = ROOT / config.repo.lstrip("/")
    script = repo / "licenses" / "engine_notes.py"
    if not script.is_file():  # an older version, as after taking back an update
        return
    command = ["runuser", "-u", config.user, "--", "/usr/bin/python3", "-I", str(script), str(repo / "engines")]
    try:
        result = subprocess.run(command, cwd="/", capture_output=True, text=True, check=False, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Source notes of the engines were not written: {error}")
        return
    if result.returncode != 0:
        print(f"Source notes of the engines were not written: {result.stderr.strip()[-500:]}")


def refresh(source: Path, config: Config) -> None:
    """Bring everything the appliance has in the system up to the version in ``source``."""
    install_library(source)
    units = ROOT / UNITS
    names = {path.name for path in (source / "appliance/units").iterdir()}
    for path in (source / "appliance/units").iterdir():
        common.write_file(units / path.name, fill_in(path.read_text(encoding="utf-8"), config))
    for path in units.glob("picochess-appliance-*"):  # units that this version no longer has
        if path.name not in names and path.is_file():
            systemctl("disable", path.name, check=False)
            path.unlink()
    install_upstream_units(source, config)
    remove_boot_updater(config)
    install_app_board(source, config)
    common.write_file(ROOT / DROP_IN, fill_in(DROP_IN_TEXT, config))
    if config.display == "on":
        common.write_file(ROOT / PAM, PAM_TEXT)
        common.write_file(ROOT / POLICY, json.dumps(POLICY_SETTINGS, indent=2) + "\n")
    else:
        (ROOT / PAM).unlink(missing_ok=True)
        (ROOT / POLICY).unlink(missing_ok=True)
    install_sudoers(config)
    install_bluetooth_scripts(source, config)
    allow_bluetooth_helper(config)
    allow_devices(config.user)
    note_engine_sources(config)
    boot.refresh_fan(config)
    systemctl("daemon-reload")
    systemctl("enable", *ALWAYS)
    set_linger(config.user, True)
    for unit, wanted in ((KIOSK_UNIT, config.display == "on"), (SOUND_UNIT, config.sound == "wm8960")):
        systemctl("enable" if wanted else "disable", unit)
    systemctl("start", "--no-block", APP_BOARD_SETUP, check=False)


def lingers(user: str) -> bool:
    return (ROOT / "var/lib/systemd/linger" / user).exists()


def set_linger(user: str, wanted: bool) -> None:
    """Let the user's own services run although nobody has logged in; without them there is no sound."""
    if lingers(user) != wanted:
        subprocess.run(["loginctl", "enable-linger" if wanted else "disable-linger", user], check=False)


def before_file() -> Path:
    return common.STATE_DIR / "before.json"


def remember_before(new_packages: Sequence[str], user: str) -> None:
    """Note how the system was, once, so that ``remove`` can bring that back."""
    before: dict[str, Any] = {}
    if before_file().is_file():
        before = json.loads(before_file().read_text(encoding="utf-8"))
    else:
        manager = ROOT / UNITS / "display-manager.service"
        before = {
            "display_manager": os.path.basename(os.readlink(manager)) if manager.is_symlink() else "",
            "default_target": systemctl("get-default"),
            "getty": systemctl("is-enabled", "getty@tty1.service", check=False) == "enabled",
            "linger": lingers(user),
            "packages": [],
        }
    before["packages"] = sorted({*before["packages"], *new_packages})
    common.write_file(before_file(), json.dumps(before, indent=1))


def keep_release(source: Path, config: Config) -> None:
    """Keep the system files of the version that is now installed, for the way back from the next update."""
    try:
        target = common.STATE_DIR / "releases" / Updater(config).installed()
    except UpdateError as exc:
        print(f"Cannot tell which version is installed: {exc}")
        return
    shutil.rmtree(target, ignore_errors=True)
    copy_for_root(source, target, SYSTEM_PATHS)


def install(source: Path, options: dict[str, str], new_packages: Sequence[str]) -> None:
    """Make this computer an appliance."""
    config = Config.load()
    for name, value in options.items():
        setattr(config, name, value)
    remember_before(new_packages, config.user)
    config.save()
    refresh(source, config)
    keep_release(source, config)
    before = json.loads(before_file().read_text(encoding="utf-8"))
    if config.display == "on":
        if before["display_manager"]:
            systemctl("disable", before["display_manager"])  # a desktop would be a way out of the kiosk
            systemctl("set-default", "multi-user.target")
        systemctl("disable", "getty@tty1.service", check=False)
    else:
        restore_display(before)
    for message in boot.apply(config):
        print(message)


def restore_display(before: dict[str, Any]) -> None:
    """Give the display back to what used it before the kiosk."""
    if before.get("display_manager"):
        systemctl("enable", before["display_manager"], check=False)
    if before.get("default_target"):
        systemctl("set-default", before["default_target"], check=False)
    if before.get("getty", True):
        systemctl("enable", "getty@tty1.service", check=False)


def set_up_sound() -> None:
    """Switch the outputs of a WM8960 sound card on, and set its levels the first time."""
    for _ in range(20):
        if (Path("/proc/asound") / SOUND_CARD).exists():
            break
        time.sleep(1)
    else:
        print("No WM8960 sound card found.")
        return
    marker = common.STATE_DIR / "sound-levels"
    settings = {name: "on" for name in SOUND_SWITCHES} | ({} if marker.exists() else SOUND_LEVELS)
    for name, value in settings.items():
        subprocess.run(["amixer", "-q", "-c", SOUND_CARD, "cset", f"name={name}", value], check=False)
    subprocess.run(["alsactl", "store", SOUND_CARD], check=False)
    common.write_file(marker, "")


def set_ini(repo: str, user: str, settings: dict[str, str]) -> None:
    """Change settings in picochess.ini; everything else stays as it is."""
    path = Path(repo) / "picochess.ini"
    lines = path.read_text(encoding="utf-8").splitlines()
    for key, value in settings.items():
        places = [i for i, line in enumerate(lines) if "=" in line and line.partition("=")[0].strip() == key]
        for place in places:
            lines[place] = f"{key} = {value}"
        if not places:
            lines.append(f"{key} = {value}")
    account = pwd.getpwnam(user)
    mode = path.stat().st_mode & 0o777
    common.write_file(path, "\n".join(lines) + "\n", mode)
    os.chown(path, account.pw_uid, account.pw_gid)


def remove() -> list[str]:
    """Bring the system back to how it was. Returns the packages that the appliance had installed."""
    before: dict[str, Any] = {}
    if before_file().is_file():
        before = json.loads(before_file().read_text(encoding="utf-8"))
    user = Config.load().user
    for message in boot.apply(Config()):  # the defaults: no fan, the usual start
        print(message)
    boot.refresh_fan(Config())  # only now, when config.txt does not ask for it any more
    for unit in (KIOSK_UNIT, SOUND_UNIT, *ALWAYS):
        systemctl("disable", "--now", unit, check=False)
    for path in (ROOT / UNITS).glob("picochess-appliance-*.service"):
        systemctl("stop", path.name, check=False)  # one that waits for its turn would find nothing any more
    for path in [ROOT / UNITS / KIOSK_UNIT, *(ROOT / UNITS).glob("picochess-appliance-*")]:
        path.unlink(missing_ok=True)
    for name in (DROP_IN, PAM, POLICY, SUDOERS):
        (ROOT / name).unlink(missing_ok=True)
    shutil.rmtree(ROOT / LIBRARY, ignore_errors=True)
    common.CONFIG_FILE.unlink(missing_ok=True)
    restore_boot_updater(Path(__file__).resolve().parents[1])
    systemctl("daemon-reload")
    restore_display(before)
    set_linger(user, bool(before.get("linger", True)))
    shutil.rmtree(common.STATE_DIR, ignore_errors=True)
    return list(before.get("packages", []))


def read_options(words: Sequence[str]) -> dict[str, str]:
    """Read ``name=value`` words from the command line."""
    options = {}
    for word in words:
        name, separator, value = word.partition("=")
        if not separator or name not in OPTIONS:
            raise SystemExit(f"Unknown option: {word}")
        allowed = OPTIONS[name]
        if allowed and value not in allowed:
            raise SystemExit(f"{name} can be: {', '.join(allowed)}")
        if name == "zoom":
            try:
                if not 0.5 <= float(value) <= 3:
                    raise ValueError
            except ValueError:
                raise SystemExit("zoom is a number between 0.5 and 3") from None
        options[name] = value
    return options


def main(arguments: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="appliance.system")
    commands = parser.add_subparsers(dest="command", required=True)
    install_command = commands.add_parser("install")
    install_command.add_argument("--source", type=Path, required=True)
    install_command.add_argument("--user", required=True)
    install_command.add_argument("--url", required=True)
    install_command.add_argument("--new-packages", default="")
    install_command.add_argument("options", nargs="*")
    refresh_command = commands.add_parser("refresh")
    refresh_command.add_argument("source", type=Path)
    commands.add_parser("remove")
    commands.add_parser("sound")
    ini_command = commands.add_parser("ini")
    ini_command.add_argument("repo")
    ini_command.add_argument("user")
    ini_command.add_argument("settings", nargs="*")
    packages_command = commands.add_parser("packages")
    packages_command.add_argument("source", type=Path)
    packages_command.add_argument("options", nargs="*")
    options_command = commands.add_parser("options")
    options_command.add_argument("options", nargs="*")
    parsed = parser.parse_args(arguments)
    if parsed.command == "options":  # only find out whether they are right, before anything is changed
        read_options(parsed.options)
    elif parsed.command == "install":
        options = {"user": parsed.user, "repo": str(parsed.source), "url": parsed.url, **read_options(parsed.options)}
        with common.only_one():
            install(parsed.source, options, parsed.new_packages.split())
    elif parsed.command == "refresh":
        refresh(parsed.source, Config.load())
    elif parsed.command == "sound":
        set_up_sound()
    elif parsed.command == "ini":
        set_ini(parsed.repo, parsed.user, dict(word.split("=", 1) for word in parsed.settings))
    elif parsed.command == "packages":
        config = Config.load()
        for name, value in read_options(parsed.options).items():
            setattr(config, name, value)
        print(*common.wanted_packages((parsed.source / "appliance/packages.txt").read_text(encoding="utf-8"), config))
    else:
        with common.only_one():
            print("packages:", " ".join(remove()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
