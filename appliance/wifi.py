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

"""Look for Wi-Fi networks, join and forget them. Runs as root, started by the user of PicoChess with sudo.

The command (``common.WIFI``) has no arguments. What is wanted comes as one JSON object on the standard input, so
that no password gets into the list of processes or the log of sudo; the answer is one JSON object on the standard
output. Nothing that comes in is passed on unless it was checked here: whoever takes over PicoChess can
change the Wi-Fi with this program, and nothing else. It uses the standard library only and no other file of
PicoChess, because Python runs it in isolated mode (``-I``).

A new network has to prove itself before anything old goes: its profile is first kept in ``/run``, where a restart
forgets it, and starts only by hand. When joining fails, the network from before is joined again. When this program or
the power dies halfway, NetworkManager finds nothing but the old profiles and joins the old network by itself.
Being told to end (PicoChess is started anew) takes the trial away at once; when the new network works already, it is
saved first.
"""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional, Sequence

NMCLI = "/usr/bin/nmcli"
RASPI_CONFIG = "/usr/bin/raspi-config"
RFKILL = "/usr/sbin/rfkill"
COUNTRIES = Path("/usr/share/zoneinfo/iso3166.tab")
ON_TRIAL = Path("/run/NetworkManager/system-connections")
KEPT = Path("/etc/NetworkManager/system-connections")
UNFINISHED = ".picochess-"  # a file that has not got its name yet; NetworkManager skips the dot
LOCK = Path("/run/picochess-wifi.lock")
MAX_REQUEST = 4096
JOIN_SECONDS = 90  # NetworkManager itself gives up after 25 seconds without the network and 45 without an address
BACK_SECONDS = 40
SECURITY = {"open": "", "owe": "owe", "wpa": "wpa-psk", "sae": "sae"}
WIFI_TYPE = "802-11-wireless"


class WifiError(Exception):
    """A request that cannot be done. The text is a word that the page knows (network.html)."""


def nmcli(*arguments: str, wait: int = 20) -> subprocess.CompletedProcess:
    """Run nmcli. Its own time limit comes first, so that it can say what went wrong."""
    command = [NMCLI, "--wait", str(wait), *arguments]
    environment = {"LC_ALL": "C.UTF-8", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}
    try:
        return subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
            env=environment, cwd="/", check=False, timeout=wait + 10,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 3, "", "timeout")
    except OSError as exc:
        raise WifiError("missing") from exc


def split_fields(line: str) -> list[str]:
    """Split a line of ``nmcli -t``, which writes a backslash before a colon or backslash within a value."""
    fields, signs = [""], iter(line)
    for sign in signs:
        if sign == ":":
            fields.append("")
        else:
            fields[-1] += next(signs, "") if sign == "\\" else sign
    return fields


def find_device(listing: str) -> tuple[str, str, str]:
    """Return name, state and running connection of the Wi-Fi device; the one in use when there are several.

    ``listing`` is the answer to ``nmcli -t -f DEVICE,TYPE,STATE,CON-UUID device``.
    """
    devices = [fields for fields in map(split_fields, listing.splitlines()) if len(fields) == 4 and fields[1] == "wifi"]
    devices = [fields for fields in devices if fields[2] != "unmanaged"]
    devices.sort(key=lambda fields: not fields[2].startswith("connected"))
    return (devices[0][0], devices[0][2], devices[0][3]) if devices else ("", "", "")


def device() -> tuple[str, str]:
    """Return the Wi-Fi device and the connection that runs on it."""
    name, state, connection = find_device(nmcli("-t", "-f", "DEVICE,TYPE,STATE,CON-UUID", "device").stdout)
    if not name:
        raise WifiError("no_device")
    return name, connection if state.startswith("connected") else ""


def saved_networks() -> dict[str, str]:
    """Return the names of the saved Wi-Fi networks by the UUID of their connection; an empty one is not known."""
    networks = {}
    for line in nmcli("-t", "-f", "UUID,TYPE", "connection", "show").stdout.splitlines():
        fields = split_fields(line)
        if len(fields) == 2 and fields[1] == WIFI_TYPE:
            answer = nmcli("-e", "no", "-g", f"{WIFI_TYPE}.ssid", "connection", "show", "uuid", fields[0])
            networks[fields[0]] = answer.stdout.rstrip("\n") if answer.returncode == 0 else ""
    return networks


def saved_network(wanted: Any) -> str:
    """Return the UUID when it is one of a saved Wi-Fi network; cables and VPNs are none of our business."""
    if not isinstance(wanted, str) or wanted not in saved_networks():
        raise WifiError("unknown")
    return wanted


def read_ssid(value: Any) -> bytes:
    """Return the name of a network, which is any 1 to 32 bytes and comes as hexadecimal digits."""
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{2}){1,32}", value):
        raise WifiError("name")
    return bytes.fromhex(value)


def check_password(password: Any, security: str) -> str:
    if security in ("open", "owe"):
        return ""
    if not isinstance(password, str) or any(ord(sign) < 32 or ord(sign) == 127 for sign in password):
        raise WifiError("password_form")
    try:
        length = len(password.encode("utf-8"))
    except UnicodeEncodeError:  # half of a character
        raise WifiError("password_form") from None
    if not 8 <= length <= 63 and not (security == "wpa" and re.fullmatch(r"[0-9A-Fa-f]{64}", password)):
        raise WifiError("password_form")
    return password


def profile(connection: str, ssid: bytes, security: str, password: str, hidden: bool, keep: bool) -> str:
    """Return the file that describes a network to NetworkManager (nm-settings-keyfile(5)).

    The name goes in as numbers, and the label holds nothing but letters, digits and a few signs, so that no
    name of a network can add a line to the file.
    """
    label = "".join(sign for sign in ssid.decode("utf-8", "replace") if sign.isalnum() or sign in " -_.").strip()
    lines = [
        "# written by PicoChess (appliance/wifi.py)",
        "[connection]",
        f"id={label or 'WLAN'}",
        f"uuid={connection}",
        "type=wifi",
        f"autoconnect={'true' if keep else 'false'}",
        "",
        "[wifi]",
        "mode=infrastructure",
        f"ssid={''.join(f'{byte};' for byte in ssid)}",
    ]
    if hidden:
        lines.append("hidden=true")
    if SECURITY[security]:
        lines += ["", "[wifi-security]", f"key-mgmt={SECURITY[security]}"]
    if password:
        lines.append("psk=" + password.replace("\\", "\\\\").replace(" ", "\\s"))
    return "\n".join([*lines, "", "[ipv4]", "method=auto", "", "[ipv6]", "method=auto", ""])


def write_profile(path: Path, text: str) -> None:
    """Write a file that only root can read, and force it to the disk before it gets its name."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=UNFINISHED)  # mode 600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def sweep() -> None:
    """Take away what a program left behind that was killed: trials, which the page would show as saved networks,
    and files that did not get their name, which hold a password."""
    for folder in (ON_TRIAL, KEPT):
        for unfinished in folder.glob(f"{UNFINISHED}*"):
            unfinished.unlink(missing_ok=True)
    left = list(ON_TRIAL.glob("picochess-*.nmconnection"))
    for trial in left:
        trial.unlink(missing_ok=True)
    if left:
        nmcli("connection", "reload")


def reason(result: subprocess.CompletedProcess) -> str:
    """Return why joining failed, from what nmcli says about it."""
    text = (result.stdout + result.stderr).lower()
    if "secrets were required" in text or "password for" in text or "passwd-file" in text:
        return "password"
    if "could not be found" in text or "no suitable device" in text:
        return "not_found"
    if "ip configuration could not be reserved" in text or "dhcp" in text:
        return "no_address"
    return "timeout" if result.returncode == 3 else "failed"


def join(connection: str, name: str, before: str) -> None:
    """Start a connection. When that fails, start the one from before again and say why."""
    result = nmcli("connection", "up", "uuid", connection, "ifname", name, wait=JOIN_SECONDS)
    if result.returncode == 0:
        return
    problem = reason(result)
    if problem == "not_found" and is_near(connection, name):
        problem = "rejected"  # routers with WPA3 do not say more, and NetworkManager then thinks they are not there
    if before and before != connection:
        nmcli("connection", "up", "uuid", before, "ifname", name, wait=BACK_SECONDS)
    raise WifiError(problem)


def is_near(connection: str, name: str) -> bool:
    """Return whether the network of a connection was heard lately."""
    wanted = nmcli("-e", "no", "-g", f"{WIFI_TYPE}.ssid", "connection", "show", "uuid", connection).stdout.rstrip("\n")
    heard = nmcli("-t", "-f", "SSID", "device", "wifi", "list", "ifname", name, "--rescan", "no").stdout
    return bool(wanted) and wanted in ["".join(split_fields(line)[:1]) for line in heard.splitlines()]


def connect(request: dict[str, Any]) -> None:
    """Join a network that is new here, or a known one with a new password."""
    ssid = read_ssid(request.get("ssid"))
    security = request.get("security")
    if not isinstance(security, str) or security not in SECURITY:
        raise WifiError("security")
    password = check_password(request.get("password"), security)
    hidden = request.get("hidden") is True
    name, before = device()
    connection = str(uuid.uuid4())
    file_name = f"picochess-{connection}.nmconnection"
    trial, kept = ON_TRIAL / file_name, KEPT / file_name
    try:
        write_profile(trial, profile(connection, ssid, security, password, hidden, keep=False))
        if nmcli("connection", "load", str(trial)).returncode != 0:
            raise WifiError("failed")
        join(connection, name, before)
        finish_first()
        write_profile(kept, profile(connection, ssid, security, password, hidden, keep=True))
        nmcli("connection", "load", str(kept))
    finally:
        finish_first()
        trial.unlink(missing_ok=True)
        nmcli("connection", "reload")
    networks = saved_networks()
    own_name = networks.get(connection, "")
    for other, other_name in networks.items():  # what was saved for this network before is out of date
        if own_name and other != connection and other_name == own_name:
            nmcli("connection", "delete", "uuid", other)


def connect_saved(request: dict[str, Any]) -> None:
    connection = saved_network(request.get("uuid"))
    name, before = device()
    if connection != before:
        join(connection, name, before)


def forget(request: dict[str, Any]) -> None:
    """Delete a saved network with its password. The one in use goes only when that is said."""
    connection = saved_network(request.get("uuid"))
    if request.get("in_use") is not True and connection == device()[1]:
        raise WifiError("in_use")
    if nmcli("connection", "delete", "uuid", connection).returncode != 0 or connection in saved_networks():
        raise WifiError("failed")


def countries() -> list[str]:
    try:
        lines = COUNTRIES.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line[:2] for line in lines if re.match(r"[A-Z]{2}\s", line)]


def switch_on(request: dict[str, Any]) -> None:
    """Switch the Wi-Fi on. A Raspberry Pi keeps it off until it knows whose rules for radio hold."""
    country = request.get("country")
    if country is not None and country not in countries():
        raise WifiError("country")
    if country and os.access(RASPI_CONFIG, os.X_OK):
        subprocess.run(
            [RASPI_CONFIG, "nonint", "do_wifi_country", country],
            stdin=subprocess.DEVNULL, capture_output=True, cwd="/", check=False, timeout=60,
        )
    if os.access(RFKILL, os.X_OK):
        subprocess.run([RFKILL, "unblock", "wifi"], stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=20)
    if nmcli("radio", "wifi", "on").returncode != 0:
        raise WifiError("failed")


def scan(_request: dict[str, Any]) -> None:
    """Look around anew; everybody may read afterwards what was found."""
    nmcli("-t", "-f", "BSSID", "device", "wifi", "list", "ifname", device()[0], "--rescan", "yes", wait=20)


ACTIONS = {"scan": scan, "connect": connect, "saved": connect_saved, "forget": forget, "on": switch_on}


def finish_first() -> None:
    """Do not end any more when told to: the rest takes a moment only."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)


def stop(*_: Any) -> None:
    """End in an orderly way, so that every ``finally`` gets its turn. A second signal must not disturb it."""
    finish_first()
    raise SystemExit(1)


def handle(text: str) -> dict[str, str]:
    """Do what is asked for. Returns what went wrong, or nothing."""
    try:
        request = json.loads(text) if len(text) <= MAX_REQUEST else None
    except (ValueError, RecursionError):
        request = None
    action: Optional[Any] = ACTIONS.get(str(request.get("action"))) if isinstance(request, dict) else None
    if action is None:
        return {"error": "request"}
    import fcntl  # not at the top: PicoChess imports this module on Windows too, which has none

    with open(LOCK, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"error": "busy"}
        try:
            sweep()
            action(request)
        except WifiError as exc:
            return {"error": str(exc)}
        except Exception as exc:  # whatever it is: no details, they could hold the request
            print(type(exc).__name__, file=sys.stderr)
            return {"error": "failed"}
    return {"error": ""}


def main(_arguments: Optional[Sequence[str]] = None) -> int:
    signal.signal(signal.SIGTERM, stop)
    data = sys.stdin.buffer.read(MAX_REQUEST + 1)
    print(json.dumps(handle(data.decode("utf-8", "replace"))))
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main())
