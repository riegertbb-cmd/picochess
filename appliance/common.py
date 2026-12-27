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

"""What the kiosk, the updater and the web server share. Standard library only.

A copy of this package that only root can change is installed under
/usr/local/lib/picochess-appliance. The kiosk and the updater run from there, the
web server uses the copy in the PicoChess folder.
"""

import configparser
import http.client
import json
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Optional

CONFIG_FILE = Path("/etc/picochess-appliance.conf")
STATE_DIR = Path("/var/lib/picochess-appliance")
SERVICE = "picochess.service"
KIOSK_UNIT = "picochess-kiosk.service"
CHECK_UNIT = "picochess-appliance-check.service"
UPDATE_UNIT = "picochess-appliance-update.service"
SYSTEM_UPDATE_UNIT = "picochess-appliance-system-update.service"

# The only commands the user of PicoChess may run as root, exactly as written here.
SHUTDOWN = ("/usr/sbin/shutdown", "-h", "now")
REBOOT = ("/usr/sbin/reboot",)
START_CHECK = ("/usr/bin/systemctl", "start", "--no-block", CHECK_UNIT)
START_UPDATE = ("/usr/bin/systemctl", "start", "--no-block", UPDATE_UNIT)
START_SYSTEM_UPDATE = ("/usr/bin/systemctl", "start", "--no-block", SYSTEM_UPDATE_UNIT)
# Says nothing about what it is to do: that comes on its standard input and is checked there, see wifi.py.
WIFI = ("/usr/bin/python3", "-I", "/usr/local/lib/picochess-appliance/appliance/wifi.py")
COMMANDS = (SHUTDOWN, REBOOT, START_CHECK, START_UPDATE, START_SYSTEM_UPDATE, WIFI)

# how the display of this computer reaches PicoChess, see is_here()
LOCAL = ("127.0.0.1", "::1")
LOCAL_NAMES = ("127.0.0.1", "localhost", "[::1]")

# states of the updater in which it is at work
BUSY = ("checking", "preparing", "switching")


@dataclass
class Config:
    """The settings in /etc/picochess-appliance.conf."""

    user: str = "pi"
    repo: str = "/opt/picochess"
    url: str = ""
    branch: str = "master"
    display: str = "on"
    rotate: str = "auto"
    zoom: str = "1"
    cursor: str = "auto"
    sound: str = "keep"
    fan: str = "off"
    quiet: str = "off"

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Config":
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(path or CONFIG_FILE, encoding="utf-8")
        section = parser["appliance"] if parser.has_section("appliance") else {}
        known = {key: str(section[key]).strip() for key in cls.__dataclass_fields__ if key in section}
        return cls(**known)

    def save(self, path: Optional[Path] = None) -> None:
        lines = ["# Settings of the PicoChess appliance, see docs/appliance.md", "[appliance]"]
        lines += [f"{key} = {getattr(self, key)}" for key in self.__dataclass_fields__]
        write_file(path or CONFIG_FILE, "\n".join(lines) + "\n")


def is_here(request: Any) -> bool:
    """Return whether a request comes from the display of this computer, where nobody has to sign in.

    A web site can let its name lead to 127.0.0.1 and then send requests from a browser on this
    computer (DNS rebinding). The browser names that site as the host, so the host counts as well.
    """
    return request.remote_ip in LOCAL and request.host_name in LOCAL_NAMES


def installed() -> bool:
    """Return whether PicoChess runs as an appliance on this computer."""
    return CONFIG_FILE.is_file()


def write_file(path: Path, text: str, mode: int = 0o644) -> None:
    """Replace a file in one step, so that nobody ever sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(name, mode)
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


@contextmanager
def only_one(wait: bool = True) -> Iterator[bool]:
    """Let only one program at a time change the system. Yields whether it is our turn; when waiting, it always is."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    import fcntl  # not at the top: PicoChess imports this module on Windows too, which has none

    with open(STATE_DIR / "lock", "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not wait:
                yield False
                return
            print("Waiting for the updates to finish ...", flush=True)
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield True


def read_status() -> dict[str, Any]:
    """Return what the updater last wrote about itself."""
    try:
        status = json.loads((STATE_DIR / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        status = {}
    return status if isinstance(status, dict) else {}


def wanted_packages(text: str, config: Config) -> list[str]:
    """Return the Debian packages of packages.txt that this appliance needs."""
    names, wanted = [], True
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line == "[display]":
            wanted = config.display == "on"
        elif line and wanted:
            names.append(line)
    return names


def ini_setting(repo: str | Path, key: str, default: str = "") -> str:
    """Return a setting of picochess.ini; the last line that sets it counts."""
    value = default
    try:
        lines = (Path(repo) / "picochess.ini").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return default
    for line in lines:
        name, separator, setting = line.partition("=")
        if separator and name.strip() == key:
            value = setting.split("#", 1)[0].strip()
    return value


def web_look(setting: Optional[str]) -> str:
    """Return the look of the web pages for the setting ``web-look``; "Ivory and Black" is the default."""
    return "classic" if setting == "classic" else "ivory"


def web_ports(repo: str) -> list[int]:
    """Return the ports on which PicoChess may answer; without the right for port 80 it takes 8080."""
    value = ini_setting(repo, "web-server", "80")
    port = int(value) if value.isdecimal() and 0 < int(value) < 65536 else 80
    return [80, 8080] if port == 80 else [port]


def page_seen_file(user_id: int) -> Path:
    """Return the file whose time says when the window on the display last asked for our own page."""
    return Path(f"/run/user/{user_id}/picochess-kiosk/seen")


def fetch(port: int, path: str, timeout: float = 5) -> Optional[tuple[int, bytes]]:
    """Return status and content of a page of this computer, None when nobody answers."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()
