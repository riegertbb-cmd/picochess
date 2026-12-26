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

"""The page ``/network``: which network the computer is in, and joining another Wi-Fi.

Reading needs no rights: NetworkManager tells everybody. Changes go to ``appliance/wifi.py``, the only part that runs as
root. A password goes there and nowhere else: not into an answer, the log or the state that is kept here.
"""

import asyncio
import hashlib
import json
import logging
import os
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional

from appliance import common, proxy, wifi

logger = logging.getLogger(__name__)

PAGE = Path(__file__).parent / "network.html"
LOCAL = ("127.0.0.1", "::1")
MAX_BODY = 4096
PARTS = ("action", "ssid", "security", "password", "hidden", "uuid", "in_use", "country", "host", "port", "user", "exceptions")
FRESH_SECONDS = 2.0  # several open pages share one look at the network
READ_SECONDS = 15
SIGNED_IN_SECONDS = 60.0  # checking a password holds up PicoChess, and an open page asks every few seconds
ADDRESS_PARTS = ("IP4.ADDRESS", "IP4.GATEWAY", "IP4.DNS")
RESULT_SECONDS = 600  # how long the page tells how the last change ended
SERVICES = {"updates": "github.com", "lichess": "lichess.org"}  # what PicoChess needs the internet for
CHECK_EVERY = 60.0
CHECK_WITHIN = 6.0
COUNTRY = Path("/sys/module/cfg80211/parameters/ieee80211_regdom")


async def ask_nmcli(*arguments: str) -> str:
    """Return the answer of nmcli to a question that everybody may ask; nothing when it has none."""
    try:
        process = await asyncio.create_subprocess_exec(
            wifi.NMCLI, *arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"LC_ALL": "C.UTF-8", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"},
        )
    except OSError:
        return ""
    try:
        answer, _ = await asyncio.wait_for(process.communicate(), READ_SECONDS)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        return ""
    return answer.decode("utf-8", "replace") if process.returncode == 0 else ""


async def ask_helper(request: dict[str, Any]) -> str:
    """Let appliance/wifi.py change something. Returns what went wrong, or nothing."""
    try:
        process = await asyncio.create_subprocess_exec(
            "sudo", "-n", *common.WIFI, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        answer, problem = await process.communicate(json.dumps(request).encode())
    except OSError as exc:
        logger.error("cannot start the Wi-Fi helper: %s", exc)
        return "refused"
    if process.returncode != 0:
        logger.error("Wi-Fi helper: %s", problem.decode(errors="replace").strip())
        return "refused"
    try:
        return str(json.loads(answer)["error"])
    except (ValueError, KeyError, TypeError):
        return "failed"


def security_of(security: str, flags: str) -> str:
    """Return which way of joining a network needs, in the words of appliance/wifi.py, or one that it cannot do."""
    words = set(flags.split())
    if "psk" in words:
        return "wpa"
    if "sae" in words:
        return "sae"
    if "802.1X" in words or "802.1X" in security:
        return "enterprise"
    if words & {"owe", "owe_transition_mode"} or "OWE" in security:
        return "owe" if "owe" in words else "open"
    return "open" if security in ("", "--") else "old"  # WEP


def networks_in_reach(listing: str) -> list[dict[str, Any]]:
    """Return the networks of ``nmcli device wifi list``, each once with its strongest sender, the strongest first."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for line in listing.splitlines():
        fields = wifi.split_fields(line)
        if len(fields) != 7 or not fields[1].strip("0"):  # a hidden network has no name, or one of zeros
            continue
        in_use, digits, name, signal, security, wpa, rsn = fields
        kind = security_of(security, f"{wpa} {rsn}")
        other = found.get((digits, kind), {"signal": 0, "active": False})
        found[(digits, kind)] = {
            "ssid": digits, "name": name, "signal": max(int(signal) if signal.isdecimal() else 0, other["signal"]),
            "security": kind, "active": in_use == "*" or other["active"],
        }
    return sorted(found.values(), key=lambda network: (-network["active"], -network["signal"], network["name"]))


def own_address() -> str:
    """Return the address with which this computer goes out, without NetworkManager. Nothing is sent for it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # an address for examples, which belongs to nobody
            return str(probe.getsockname()[0])
        except OSError:
            return ""


async def can_reach(host: str) -> str:
    """Return why a service cannot be reached, or nothing. A connection that comes about is enough, nothing is sent."""
    try:
        await asyncio.wait_for(proxy.reach(host, 443), CHECK_WITHIN)
    except proxy.ProxyError as exc:
        return exc.code
    except (OSError, asyncio.TimeoutError):
        return "silent"
    return ""


class Internet:
    """Whether the services that PicoChess uses can be reached; looked for only while somebody looks at the page."""

    def __init__(self) -> None:
        self.reached: dict[str, str] = {}
        self._checked_at = -CHECK_EVERY
        self._task: Optional[asyncio.Task] = None

    def look(self) -> dict[str, str]:
        """Return what is known, for each service why it cannot be reached or nothing, and look again in the background when that is old."""
        idle = self._task is None or self._task.done()
        if idle and time.monotonic() - self._checked_at >= CHECK_EVERY:
            self._task = asyncio.get_running_loop().create_task(self._check())
        return self.reached

    def forget(self) -> None:
        """The network has changed."""
        if self._task is not None:
            self._task.cancel()
        self.reached, self._checked_at = {}, -CHECK_EVERY

    async def _check(self) -> None:
        # one after the other: without a network a name lookup can hold one of the few worker threads for long
        reached = {service: await can_reach(host) for service, host in SERVICES.items()}
        self.reached, self._checked_at = reached, time.monotonic()


class Network:
    """What the page shows, and the one change that may be under way."""

    def __init__(self) -> None:
        self.internet = Internet()
        self.work = ""  # the action under way
        self.name = ""  # the network it is about
        self.result: dict[str, Any] = {}
        self._result_at = 0.0
        self._task: Optional[asyncio.Task] = None
        self._state: dict[str, Any] = {}
        self._read_at = -FRESH_SECONDS
        self._reading = asyncio.Lock()

    async def state(self) -> dict[str, Any]:
        async with self._reading:
            if time.monotonic() - self._read_at >= FRESH_SECONDS:
                self._state = await self._read()
                self._read_at = time.monotonic()
        if time.monotonic() - self._result_at > RESULT_SECONDS:
            self.result = {}
        return {**self._state, "work": self.work, "work_name": self.name, "result": self.result}

    async def _read(self) -> dict[str, Any]:
        devices = await ask_nmcli("-t", "-f", "DEVICE,TYPE,STATE,CON-UUID", "device")
        device, state, connection = wifi.find_device(devices)
        if not state.startswith("connected"):
            connection = ""
        rows = [fields for fields in map(wifi.split_fields, devices.splitlines()) if len(fields) == 4]
        cable = next((row[0] for row in rows if row[1] == "ethernet" and row[2].startswith("connected")), "")
        answer: dict[str, Any] = {
            "manager": bool(devices), "device": device, "connected": bool(connection), "cable": bool(cable),
            "on": True, "networks": [], "saved": [], "address": "", "cable_address": "", "gateway": "", "dns": [],
            "host": socket.gethostname(),
        }
        if cable:
            details = await self._addresses(cable)
            answer.update({**details, "cable_address": details["address"], "address": ""})
        if not devices:
            answer["address"] = own_address()
        if not device:
            return answer
        answer["on"] = (await ask_nmcli("-t", "-f", "WIFI", "radio")).strip() != "disabled"
        if connection:
            details = await self._addresses(device)
            answer.update(details if not cable else {"address": details["address"]})  # a cable goes first
        listing = await ask_nmcli(
            "-t", "-f", "IN-USE,SSID-HEX,SSID,SIGNAL,SECURITY,WPA-FLAGS,RSN-FLAGS",
            "device", "wifi", "list", "ifname", device, "--rescan", "no",
        )
        networks, saved = networks_in_reach(listing), await self._saved(connection)
        for network in networks:
            known = [entry for entry in saved if entry["name"] == network["name"]]
            known.sort(key=lambda entry: not entry["active"])
            network["uuid"] = known[0]["uuid"] if known else ""
        reach = {network["name"] for network in networks}
        answer["networks"] = networks
        answer["saved"] = [entry for entry in saved if entry["name"] not in reach]
        return answer

    @staticmethod
    async def _addresses(device: str) -> dict[str, Any]:
        """Return the address of a device, its router and who looks up names for it."""
        listing = await ask_nmcli("-t", "-e", "no", "-f", "IP4.ADDRESS,IP4.GATEWAY,IP4.DNS", "device", "show", device)
        pairs = [line.partition(":")[::2] for line in listing.splitlines()]
        found = {part: [value for key, value in pairs if key.startswith(part) and value] for part in ADDRESS_PARTS}
        address, gateway, names = (found[part] for part in ADDRESS_PARTS)
        return {"address": address[0].split("/")[0] if address else "", "gateway": (gateway or [""])[0], "dns": names}

    @staticmethod
    async def _saved(running: str) -> list[dict[str, Any]]:
        rows = map(wifi.split_fields, (await ask_nmcli("-t", "-f", "UUID,TYPE", "connection", "show")).splitlines())
        saved = []
        for fields in rows:
            if len(fields) == 2 and fields[1] == wifi.WIFI_TYPE:
                setting = f"{wifi.WIFI_TYPE}.ssid"
                name = await ask_nmcli("-e", "no", "-g", setting, "connection", "show", "uuid", fields[0])
                saved.append({"uuid": fields[0], "name": name.rstrip("\n"), "active": fields[0] == running})
        return sorted(saved, key=lambda entry: entry["name"].lower())

    def start(self, request: dict[str, Any], name: str) -> bool:
        """Begin a change; the page asks how it went. Returns False while another one is under way."""
        if self.work and (self.work != "scan" or request["action"] == "scan"):
            return False  # but nobody has to wait with a tap until the search is over
        self.work, self.name, self.result = str(request["action"]), name, {}
        self._task = asyncio.get_running_loop().create_task(self._change(request, self._task))
        return True

    async def _change(self, request: dict[str, Any], before: Optional[asyncio.Task]) -> None:
        if before is not None:
            await asyncio.wait([before])
        error = "failed"
        try:
            error = await ask_helper(request)
        finally:
            self._read_at = -FRESH_SECONDS
            if request["action"] != "scan":
                self.internet.forget()
            if self._task is asyncio.current_task():
                self.result = {"action": self.work, "name": self.name, "error": error}
                self._result_at = time.monotonic()
                self.work = self.name = ""


def read_request(body: bytes) -> Optional[dict[str, Any]]:
    """Return the wish of the page with the parts that appliance/wifi.py and proxy.py know, which check them themselves."""
    try:
        request = json.loads(body) if len(body) <= MAX_BODY else None
    except (ValueError, RecursionError):
        return None
    if not isinstance(request, dict) or request.get("action") not in (*wifi.ACTIONS, "proxy"):
        return None
    return {key: request[key] for key in PARTS if key in request}


def may_change() -> bool:
    """Return whether this computer is an appliance, whose installation has put the helper into place."""
    return common.installed() and os.path.exists(wifi.NMCLI)


def country_known() -> bool:
    """Return whether the system knows whose rules for radio hold; 00 stands for the whole world."""
    try:
        return COUNTRY.read_text(encoding="utf-8").strip() not in ("", "00")
    except OSError:
        return False


def remembering(allowed: Callable) -> Callable[[Any, str], bool]:
    """Return ``allowed`` for what an open page asks every few seconds: a password that was right counts for a while."""
    salt = os.urandom(32)
    signed_in: dict[bytes, float] = {}  # until when; hashes of the logins that were right, not the logins themselves

    def may_look(handler: Any, realm: str) -> bool:
        login = handler.request.headers.get("Authorization", "")
        who = hashlib.blake2b(f"{handler.request.remote_ip} {login}".encode(), key=salt).digest()
        for known in [known for known, until in signed_in.items() if until <= time.monotonic()]:
            del signed_in[known]
        if login and who in signed_in:
            return True
        if not allowed(handler, realm):
            return False
        if login:  # the display needs none
            signed_in[who] = time.monotonic() + SIGNED_IN_SECONDS
        return True

    return may_look


def handlers(base: Any, shared: Optional[dict], allowed: Callable, foreign: Callable, language: Callable[[], str]) -> list[tuple]:
    """Return the pages. ``allowed`` asks others for a password, ``foreign`` finds other sites."""
    network = Network()
    may_look = remembering(allowed)

    class NetworkPageHandler(base):
        def get(self):
            if allowed(self, "Settings"):
                self.render(
                    str(PAGE),
                    theme=(shared or {}).get("theme", "dark"),
                    look=common.web_look((shared or {}).get("web-look")),
                    language=language(),
                )

    class NetworkStatusHandler(base):
        async def get(self):
            if not may_look(self, "Settings"):
                return
            self.set_header("Cache-Control", "no-store")
            here = self.request.remote_ip in LOCAL
            state = await network.state()
            countries = [] if state["on"] or country_known() else wifi.countries()
            self.write(
                {**state, "may_change": may_change(), "here": here, "countries": countries, "internet": network.internet.look(),
                 "proxy": proxy.describe(proxy.load())}
            )

    class NetworkActionHandler(base):
        async def post(self):
            if foreign(self.request):
                self.set_status(403)
                return
            if not allowed(self, "Settings"):
                return
            error = await self.begin()
            if error:
                self.set_status(409 if error in ("busy", "update") else 400)
            self.write({"error": error})

        async def begin(self) -> str:
            request = read_request(self.request.body)
            if request is None or not may_change():
                return "request"
            if common.read_status().get("state") in ("preparing", "switching"):
                return "update"
            if request["action"] == "proxy":
                return await self.set_proxy(request)
            if self.request.remote_ip not in LOCAL:
                request.pop("in_use", None)  # it would cut off whoever asks, and maybe leave no way back
            return "" if network.start(request, name_of(request)) else "busy"

        @staticmethod
        async def set_proxy(request: dict[str, Any]) -> str:
            try:
                await asyncio.to_thread(proxy.change, request)  # waits for the disk
            except proxy.SettingError as exc:
                return str(exc)
            except OSError as exc:
                logger.error("cannot save the proxy: %s", type(exc).__name__)
                return "failed"
            network.internet.forget()
            return ""

    return [
        (r"/network", NetworkPageHandler),
        (r"/network/status", NetworkStatusHandler),
        (r"/network/action", NetworkActionHandler),
    ]


def name_of(request: dict[str, Any]) -> str:
    """Return the network that a wish is about, for people to read; a saved one is shown by the page itself."""
    try:
        return bytes.fromhex(str(request.get("ssid", ""))).decode("utf-8", "replace")
    except ValueError:
        return ""
