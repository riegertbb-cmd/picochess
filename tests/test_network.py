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

"""Tests of the page for the network and of the helper that changes the Wi-Fi as root.

No test touches the network of this computer: nmcli is played by ``Manager`` below. What the real NetworkManager
answers was looked up in a virtual computer with made-up access points; the words in ``ANSWERS`` come from there.
"""

import asyncio
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import tornado.testing
import tornado.web

import server
from appliance import common, network, proxy, system, wifi
from appliance.common import Config

ROOT = Path(__file__).resolve().parents[1]
HOME, GUESTS, CABLE = "uuid-home", "uuid-guests", "uuid-cable"
SECRET = "sehr geheim \\1"
ANSWERS = {
    "password": (4, "Error: Connection activation failed: Secrets were required, but not provided\n"),
    "not_found": (4, "Error: Connection activation failed: The Wi-Fi network could not be found\n"),
    "no_address": (4, "Error: Connection activation failed: IP configuration could not be reserved (no available address, timeout, etc.)\n"),
    "timeout": (3, "Error: Timeout expired (90 seconds)\n"),
    "failed": (4, "Error: Connection activation failed: Unknown error\n"),
}


def digits(name: str) -> str:
    return name.encode().hex()


class Manager:
    """A small NetworkManager: saved connections, one Wi-Fi device, and networks that refuse for a reason."""

    def __init__(self, folder: Path):
        self.saved = {HOME: "Heimnetz", GUESTS: "Gäste: \\offen", CABLE: None}
        self.active = HOME
        self.trouble: dict[str, str] = {}  # why a network cannot be joined
        self.near = ["Heimnetz"]
        self.calls: list[tuple[str, ...]] = []
        self.folder = folder
        self.has_wifi = True

    def files(self) -> dict[str, str]:
        found = {}
        for path in self.folder.rglob("*.nmconnection"):
            text = path.read_text(encoding="utf-8")
            uuids = re.findall(r"^uuid=(.+)$", text, re.MULTILINE)
            numbers = re.findall(r"^ssid=([\d;]+)$", text, re.MULTILINE)
            found[uuids[0]] = bytes(int(part) for part in numbers[0].split(";")[:-1]).decode()
        return found

    def __call__(self, *arguments: str, wait: int = 20) -> subprocess.CompletedProcess:
        self.calls.append(arguments)
        code, text = 0, ""
        words = [word for word in arguments if not word.startswith("-")]
        if "DEVICE,TYPE,STATE,CON-UUID" in arguments:
            text = "eth0:ethernet:unavailable:\nlo:loopback:unmanaged:\n"
            if self.has_wifi:
                text += f"wlan0:wifi:{'connected' if self.active else 'disconnected'}:{self.active}\n"
        elif arguments[-2:] == ("connection", "show"):
            text = "".join(f"{key}:{'802-3-ethernet' if name is None else wifi.WIFI_TYPE}\n" for key, name in self.saved.items())
        elif "802-11-wireless.ssid" in arguments:
            text = f"{self.saved.get(arguments[-1], '')}\n"
        elif words[:2] == ["connection", "load"] or words == ["connection", "reload"]:
            self.saved = {key: name for key, name in self.saved.items() if key.startswith("uuid-")} | self.files()
        elif words[:2] == ["connection", "up"]:
            name = self.saved[words[3]]
            if name in self.trouble:
                self.active = ""
                code, text = ANSWERS[self.trouble[name]]
            else:
                self.active = words[3]
        elif words[:2] == ["connection", "delete"]:
            del self.saved[words[3]]
            self.active = "" if self.active == words[3] else self.active
        elif "SSID" in arguments:
            text = "".join(name.replace("\\", "\\\\").replace(":", "\\:") + "\n" for name in self.near)
        return subprocess.CompletedProcess(arguments, code, "" if code else text, text if code else "")


class HelperTest(unittest.TestCase):
    """appliance/wifi.py, which runs as root."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.manager = Manager(self.folder)
        for name, value in (
            ("nmcli", self.manager), ("ON_TRIAL", self.folder / "run"), ("KEPT", self.folder / "etc"),
            ("finish_first", lambda: None), ("LOCK", self.folder / "lock"), ("RASPI_CONFIG", "/nowhere"), ("RFKILL", "/nowhere"),
        ):
            patcher = patch.object(wifi, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def ask(self, action: str, **request) -> str:
        return wifi.handle(json.dumps({"action": action, **request}))["error"]

    def join(self, name: str = "Neu", password: str = SECRET, security: str = "wpa", **more) -> str:
        return self.ask("connect", ssid=digits(name), security=security, password=password, **more)

    def kept(self) -> list[Path]:
        return list((self.folder / "etc").glob("*"))

    def assert_nothing_on_trial(self):
        self.assertEqual([], list((self.folder / "run").glob("*")))

    def test_a_new_network_is_kept_when_it_works(self):
        self.assertEqual("", self.join())
        self.assertEqual("Neu", self.manager.saved[self.manager.active])
        self.assert_nothing_on_trial()
        (path,) = self.kept()
        self.assertEqual(0o600, path.stat().st_mode & 0o777)
        self.assertIn("autoconnect=true", path.read_text(encoding="utf-8"))
        self.assertIn(HOME, self.manager.saved)

    def test_a_failure_brings_the_old_network_back_and_leaves_nothing(self):
        for reason in ANSWERS:
            with self.subTest(reason=reason):
                self.manager.trouble = {"Neu": reason}
                self.assertEqual(reason, self.join())
                self.assertEqual(HOME, self.manager.active)
                self.assertEqual([], self.kept())
                self.assert_nothing_on_trial()
                self.assertEqual({HOME, GUESTS, CABLE}, set(self.manager.saved))

    def test_a_network_that_is_heard_but_not_found_has_refused(self):
        self.manager.trouble = {"Neu": "not_found"}
        self.manager.near.append("Neu")
        self.assertEqual("rejected", self.join())

    def test_a_wrong_new_password_does_not_harm_the_present_one(self):
        self.manager.trouble = {"Heimnetz": "password"}
        self.assertEqual("password", self.join("Heimnetz"))
        self.assertIn(HOME, self.manager.saved)

    def test_a_new_password_that_works_replaces_the_old_one(self):
        self.assertEqual("", self.join("Heimnetz"))
        self.assertNotIn(HOME, self.manager.saved)
        self.assertEqual(["Heimnetz"], [name for name in self.manager.saved.values() if name == "Heimnetz"])

    def test_networks_without_an_answer_stay(self):
        """nmcli can be too slow just when the names are compared; that is no reason to forget every network."""
        for own in (True, False):
            with self.subTest(own_name_is_known=own):
                self.manager.saved = {HOME: "Heimnetz", GUESTS: "Gäste", CABLE: None}

                def slow(*arguments, wait=20):
                    if "802-11-wireless.ssid" in arguments and (not own or arguments[-1].startswith("uuid-")):
                        return subprocess.CompletedProcess(arguments, 3, "", "timeout")
                    return self.manager(*arguments, wait=wait)

                with patch.object(wifi, "nmcli", slow):
                    self.assertEqual("", self.join())
                self.assertLess({HOME, GUESTS, CABLE}, set(self.manager.saved))

    def test_the_trial_starts_by_hand_only(self):
        """When everything dies halfway, NetworkManager has to go back to the old network by itself."""
        seen = []
        write = wifi.write_profile
        with patch.object(wifi, "write_profile", lambda path, text: (seen.append((path.parent.name, text)), write(path, text))):
            self.join()
        self.assertEqual(["run", "etc"], [folder for folder, _ in seen])
        self.assertIn("autoconnect=false", seen[0][1])

    def test_what_a_killed_program_left_behind_goes(self):
        (self.folder / "run").mkdir(exist_ok=True)
        left, other = self.folder / "run" / "picochess-1.nmconnection", self.folder / "run" / "netplan-1.nmconnection"
        for path in (left, other):
            path.write_text(wifi.profile("1", b"Alt", "open", "", False, keep=False), encoding="utf-8")
        wifi.sweep()
        self.assertFalse(left.exists())
        self.assertTrue(other.exists())
        self.assertIn(("connection", "reload"), self.manager.calls)
        for folder in ("run", "etc"):
            (self.folder / folder).mkdir(exist_ok=True)
            (self.folder / folder / ".picochess-x").write_text(SECRET, encoding="utf-8")
        wifi.sweep()
        self.assertEqual([other], [path for path in self.folder.rglob("*") if path.is_file()])

    def test_told_to_end(self):
        """PicoChess is started anew. A trial goes at once, a network that works already is saved first."""
        script = """if 1:
            import sys, time, os, signal
            sys.path.insert(0, sys.argv[1])
            from pathlib import Path
            from appliance import wifi
            folder, moment = Path(sys.argv[2]), sys.argv[3]
            wifi.ON_TRIAL, wifi.KEPT, wifi.LOCK = folder / "run", folder / "etc", folder / "lock"
            def nmcli(*arguments, wait=20):
                text = "wlan0:wifi:connected:uuid-home" if "device" in arguments else ""
                if arguments[1] == moment:
                    os.kill(os.getpid(), signal.SIGTERM)
                    os.kill(os.getpid(), signal.SIGTERM)
                    time.sleep(0.01)
                with open(folder / "calls", "a") as calls:
                    print(*arguments[:2], file=calls)
                return wifi.subprocess.CompletedProcess(arguments, 0, text, "")
            wifi.nmcli = nmcli
            wifi.main()
        """
        request = json.dumps({"action": "connect", "ssid": digits("Neu"), "security": "wpa", "password": SECRET})
        for moment, code, kept in (("up", 1, 0), ("reload", 0, 1)):
            with self.subTest(moment=moment), tempfile.TemporaryDirectory() as folder:
                result = subprocess.run(
                    [sys.executable, "-c", script, str(ROOT), folder, moment], input=request, capture_output=True, text=True, check=False
                )
                self.assertEqual((code, ""), (result.returncode, result.stderr))
                self.assertEqual([], list(Path(folder, "run").iterdir()))
                self.assertEqual(kept, len(list(Path(folder).glob("etc/*"))))
                self.assertIn("connection reload", Path(folder, "calls").read_text(encoding="utf-8"))

    def test_a_surprise_tells_no_details(self):
        with patch.dict(wifi.ACTIONS, {"scan": lambda request: {}[SECRET]}), patch("sys.stderr", io.StringIO()) as said:
            self.assertEqual("failed", self.ask("scan"))
        self.assertEqual("KeyError\n", said.getvalue())

    def test_no_password_gets_into_the_list_of_processes(self):
        self.join()
        self.assertNotIn("geheim", repr(self.manager.calls))

    def test_no_name_or_password_adds_a_line(self):
        for name, password in (("x\npsk=y", SECRET), ("[wifi]", "a=b;c#d[e]"), ("\\n", "12345678 ")):
            text = wifi.profile("u", name.encode(), "wpa", password, True, True)
            self.assertEqual(1, len(re.findall("^psk=", text, re.MULTILINE)))
            self.assertEqual(5, len(re.findall(r"^\[", text, re.MULTILINE)))
        self.assertIn("psk=\\sa\\\\b\\s\n", wifi.profile("u", b"n", "wpa", " a\\b ", False, True))
        self.assertIn("id=WLAN\n", wifi.profile("u", b"\xff\x00", "open", "", False, True))
        self.assertNotIn("security", wifi.profile("u", b"n", "open", "", False, True))
        self.assertIn("key-mgmt=sae\n", wifi.profile("u", b"n", "sae", SECRET, False, True))

    def test_what_makes_no_sense_changes_nothing(self):
        for reason, request in (
            ("name", {"name": ""}), ("name", {"name": "x" * 33}), ("security", {"security": "wep"}), ("security", {"security": ["wpa"]}),
            ("password_form", {"password": "short"}), ("password_form", {"password": "x" * 64}), ("password_form", {"password": None}),
            ("password_form", {"password": "12345678\n[x]"}), ("password_form", {"password": "\ud800" * 8}),
        ):
            with self.subTest(request=request):
                self.assertEqual(reason, self.join(**request))
        self.assertEqual("name", self.ask("connect", ssid="4", security="open"))
        self.assertEqual([], self.manager.calls)
        self.assertEqual("", self.join(password="0aF1" * 16))  # a key instead of a password

    def test_garbage(self):
        for text in ("", "[]", "{}", "null", '{"action": "format"}', '{"action": ["scan"]}', "[" * 5000, "{" + " " * 5000):
            self.assertEqual({"error": "request"}, wifi.handle(text))

    def test_saved_networks(self):
        self.assertEqual("", self.ask("saved", uuid=GUESTS))
        self.assertEqual(GUESTS, self.manager.active)
        self.manager.trouble = {"Heimnetz": "password"}
        self.assertEqual("password", self.ask("saved", uuid=HOME))
        self.assertEqual(GUESTS, self.manager.active)
        for other in (CABLE, "--help", "nobody", None, 5):
            self.assertEqual("unknown", self.ask("saved", uuid=other))
            self.assertEqual("unknown", self.ask("forget", uuid=other))

    def test_forgetting(self):
        self.assertEqual("", self.ask("forget", uuid=GUESTS))
        self.assertEqual("in_use", self.ask("forget", uuid=HOME))
        self.assertEqual("in_use", self.ask("forget", uuid=HOME, in_use="yes"))
        self.assertIn(HOME, self.manager.saved)
        self.assertEqual("", self.ask("forget", uuid=HOME, in_use=True))
        self.assertEqual({CABLE}, set(self.manager.saved))

    def test_switching_on(self):
        with patch.object(wifi, "countries", lambda: ["DE"]):
            self.assertEqual("country", self.ask("on", country="XX"))
            self.assertEqual("country", self.ask("on", country="DE; reboot"))
            self.assertEqual("", self.ask("on", country="DE"))
        self.assertEqual("", self.ask("on"))
        self.assertIn(("radio", "wifi", "on"), self.manager.calls)

    def test_one_change_at_a_time(self):
        import fcntl

        with open(self.folder / "lock", "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual("busy", self.join())

    def test_a_computer_without_wifi(self):
        self.manager.has_wifi = False
        self.assertEqual("no_device", self.join())
        self.assertEqual("no_device", self.ask("scan"))

    def test_it_runs_alone(self):
        """As sudo starts it: isolated, from another folder, without the rest of PicoChess."""
        command = [sys.executable, "-I", str(ROOT / "appliance/wifi.py")]
        result = subprocess.run(command, input='{"action": "?"}', capture_output=True, text=True, cwd="/", check=True)
        self.assertEqual({"error": "request"}, json.loads(result.stdout))

    def test_the_right_is_for_this_command_only(self):
        self.assertIn(common.WIFI, common.COMMANDS)
        self.assertEqual(f"/{system.LIBRARY}/appliance/wifi.py", common.WIFI[2])
        self.assertIn(
            "pi ALL=(root) NOPASSWD: /usr/bin/python3 -I /usr/local/lib/picochess-appliance/appliance/wifi.py\n",
            system.sudoers_text("pi"),
        )


class ReadingTest(unittest.TestCase):
    """What nmcli prints, in the words of the page."""

    def test_fields(self):
        for line, fields in (("a:b", ["a", "b"]), ("::", ["", "", ""]), ("a\\:b\\\\:c", ["a:b\\", "c"]), ("a\\", ["a"])):
            self.assertEqual(fields, wifi.split_fields(line))

    def test_the_device_in_use_comes_first(self):
        listing = "p2p-dev-wlan0:wifi-p2p:disconnected:\nwlan0:wifi:disconnected:\nwlan1:wifi:connected:u\nwlan2:wifi:unmanaged:\n"
        self.assertEqual(("wlan1", "connected", "u"), wifi.find_device(listing))
        self.assertEqual(("", "", ""), wifi.find_device("wlan2:wifi:unmanaged:\n"))

    def test_security(self):
        for security, flags, kind in (
            ("WPA2", "(none) pair_ccmp group_ccmp psk", "wpa"), ("WPA2 WPA3", "(none) pair_ccmp group_ccmp psk sae", "wpa"),
            ("WPA3", "(none) pair_ccmp group_ccmp sae", "sae"), ("WPA2 802.1X", "(none) pair_ccmp group_ccmp 802.1X", "enterprise"),
            ("", "(none) (none)", "open"), ("WEP", "(none) (none)", "old"), ("OWE", "(none) pair_ccmp group_ccmp owe", "owe"),
            ("OWE-TM", "(none) owe_transition_mode", "open"),
        ):
            with self.subTest(security=security):
                self.assertEqual(kind, network.security_of(security, flags))

    def test_each_network_once_the_one_in_use_first(self):
        psk = "(none):pair_ccmp psk"
        listing = "\n".join([
            f" :{digits('Fern')}:Fern:90:WPA2:{psk}", f"*:{digits('Haus')}:Haus:40:WPA2:{psk}",
            f" :{digits('Haus')}:Haus:70:WPA2:{psk}", f" :::55:WPA2:{psk}", f" :0000::55:WPA2:{psk}", "broken",
        ])
        found = network.networks_in_reach(listing)
        self.assertEqual([("Haus", 70, True), ("Fern", 90, False)], [(entry["name"], entry["signal"], entry["active"]) for entry in found])


class PageTest(tornado.testing.AsyncHTTPTestCase):
    """The page as the web server offers it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.allowed, self.foreign = True, False
        self.helper = AsyncMock(return_value="")
        self.reach = AsyncMock(side_effect=lambda host: "" if host == "github.com" else "silent")
        for target, name, value in (
            (common, "CONFIG_FILE", self.folder / "appliance.conf"), (common, "STATE_DIR", self.folder / "state"),
            (wifi, "NMCLI", sys.executable), (network, "ask_helper", self.helper), (network, "ask_nmcli", self.answer),
            (network, "can_reach", self.reach), (proxy, "FILE", self.folder / "proxy.env"),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        Config(repo=str(self.folder)).save()
        super().setUp()

    async def answer(self, *arguments: str) -> str:
        if "DEVICE,TYPE,STATE,CON-UUID" in arguments:
            return f"eth0:ethernet:connected:{CABLE}\nwlan0:wifi:connected:{HOME}\n"
        if arguments[-1] == "radio":
            return "enabled\n"
        if "IP4.ADDRESS,IP4.GATEWAY,IP4.DNS" in arguments:
            own = "IP4.ADDRESS[1]:192.168.1.5/24\nIP4.ADDRESS[2]:192.168.1.6/24\n"
            if arguments[-1] == "eth0":
                own = "IP4.ADDRESS[1]:192.168.1.7/24\n"
            return own + "IP4.GATEWAY:192.168.1.1\nIP4.DNS[1]:192.168.1.1\nIP4.DNS[2]:9.9.9.9\n"
        if "UUID,TYPE" in arguments:
            return f"{HOME}:802-11-wireless\n{GUESTS}:802-11-wireless\n{CABLE}:802-3-ethernet\n"
        if "802-11-wireless.ssid" in arguments:
            return {HOME: "Heimnetz\n", GUESTS: "Gäste\n"}[arguments[-1]]
        self.assertEqual("no", arguments[-1])  # looking around is the work of the helper
        return f"*:{digits('Heimnetz')}:Heimnetz:80:WPA2:(none):psk\n :{digits('Neu')}:Neu:30:WPA2:(none):psk\n"

    def refuse(self, _handler) -> bool:
        return not self.allowed

    def get_app(self):
        def allowed(handler, _realm):
            refused = self.refuse(handler)
            if refused:
                handler.set_status(401)
            return not refused

        pages = network.handlers(tornado.web.RequestHandler, {}, allowed, lambda request: self.foreign, lambda: "de")
        return tornado.web.Application(pages)

    def post(self, request) -> tuple[int, dict]:
        answer = self.fetch("/network/action", method="POST", body=request if isinstance(request, bytes) else json.dumps(request))
        return answer.code, json.loads(answer.body or b"{}")

    def status(self) -> dict:
        return json.loads(self.fetch("/network/status").body)

    def test_the_state(self):
        state = self.status()
        self.assertEqual(("192.168.1.5", "192.168.1.7", True, True), (state["address"], state["cable_address"], state["connected"], state["may_change"]))
        self.assertEqual([("Heimnetz", HOME), ("Neu", "")], [(entry["name"], entry["uuid"]) for entry in state["networks"]])
        self.assertEqual(["Gäste"], [entry["name"] for entry in state["saved"]])

    def test_a_password_goes_to_the_helper_only(self):
        request = {"action": "connect", "ssid": digits("Neu"), "security": "wpa", "password": SECRET, "more": 1}
        with self.assertLogs(level="DEBUG") as log:
            self.assertEqual((200, {"error": ""}), self.post(request))
            state = self.status()
        del request["more"]
        self.helper.assert_awaited_once_with(request)
        self.assertEqual({"action": "connect", "name": "Neu", "error": ""}, state["result"])
        self.assertNotIn("geheim", json.dumps(state) + "".join(log.output))

    def test_the_addresses_and_the_internet(self):
        state = self.status()
        self.assertEqual({}, state["internet"])  # nobody waits for it
        self.assertEqual("192.168.1.1", state["gateway"])
        self.assertEqual(["192.168.1.1", "9.9.9.9"], state["dns"])
        self.assertTrue(state["host"])
        self.assertEqual({"updates": "", "lichess": "silent"}, self.status()["internet"])
        self.status()
        self.assertEqual(2, self.reach.await_count)  # once a minute is enough

    def test_another_network_makes_the_internet_unknown(self):
        self.status()
        self.assertTrue(self.status()["internet"])
        self.post({"action": "saved", "uuid": GUESTS})
        self.assertEqual({}, self.status()["internet"])

    def test_the_proxy(self):
        self.assertEqual({}, self.status()["proxy"])
        with patch.dict(proxy.os.environ):
            wish = {"action": "proxy", "host": "proxy.test", "port": "8080", "user": "anna", "password": SECRET}
            with self.assertLogs(level="DEBUG") as log:
                self.assertEqual((200, {"error": ""}), self.post(wish))
                state = self.status()
            self.assertEqual({"host": "proxy.test", "port": 8080, "user": "anna", "has_password": True, "exceptions": ""}, state["proxy"])
            for text in (json.dumps(state), "\n".join(log.output)):
                self.assertNotIn(SECRET, text)
                self.assertNotIn(proxy.encoded(SECRET), text)
            self.assertEqual((400, {"error": "proxy_host"}), self.post({**wish, "host": "http://proxy.test"}))
            self.assertIn("proxy.test", proxy.os.environ["https_proxy"])
            self.post({"action": "proxy"})
            self.assertEqual({}, self.status()["proxy"])
        self.helper.assert_not_awaited()  # root has nothing to do with it
        self.allowed = False
        self.assertEqual(401, self.fetch("/network/action", method="POST", body=json.dumps(wish)).code)

    def test_a_computer_without_networkmanager(self):
        with patch.object(network, "ask_nmcli", AsyncMock(return_value="")), patch.object(network, "own_address", lambda: "10.0.0.2"):
            state = self.status()
        self.assertFalse(state["manager"])
        self.assertEqual(("10.0.0.2", "", [], []), (state["address"], state["gateway"], state["dns"], state["networks"]))

    def test_strangers_are_refused(self):
        self.foreign = True
        self.assertEqual(403, self.post({"action": "scan"})[0])
        self.foreign, self.allowed = False, False
        self.assertEqual(401, self.post({"action": "scan"})[0])
        self.assertEqual([401, 401], [self.fetch(page).code for page in ("/network", "/network/status")])
        self.helper.assert_not_awaited()

    def test_a_password_is_not_checked_every_few_seconds(self):
        asked = []

        def look(login: str) -> int:
            return self.fetch("/network/status", headers={"Authorization": login}).code

        with patch.object(self, "refuse", lambda handler: asked.append(handler.request.headers["Authorization"]) or not self.allowed):
            self.assertEqual([200, 200, 200], [look("Basic right"), look(""), look("Basic right")])
            self.assertEqual(["Basic right", ""], asked)
            self.allowed = False
            self.assertEqual([200, 401, 401], [look("Basic right"), look("Basic wrong"), look("Basic wrong")])
            self.assertEqual(401, self.fetch("/network", headers={"Authorization": "Basic right"}).code)
            with patch.object(network, "time", Mock(monotonic=lambda: time.monotonic() + network.SIGNED_IN_SECONDS)):
                self.assertEqual(401, look("Basic right"))

    def test_what_cannot_be(self):
        for request in (b"", b"[]", b"{", {"action": "format"}, {"action": "scan", "x": "y" * 5000}):
            self.assertEqual((400, {"error": "request"}), self.post(request))
        common.write_file(common.STATE_DIR / "status.json", '{"state": "switching"}')
        self.assertEqual((409, {"error": "update"}), self.post({"action": "scan"}))
        common.CONFIG_FILE.unlink()
        self.assertEqual((400, {"error": "request"}), self.post({"action": "scan"}))
        self.assertFalse(self.status()["may_change"])
        self.helper.assert_not_awaited()

    def test_others_cannot_take_the_network_away(self):
        request = {"action": "forget", "uuid": HOME, "in_use": True}
        self.post(request)
        self.helper.assert_awaited_with(request)
        self.status()
        with patch.object(network, "LOCAL", ()):
            self.post(request)
        self.helper.assert_awaited_with({"action": "forget", "uuid": HOME})

    def test_a_tap_does_not_wait_for_the_search(self):
        events: list[str] = []

        async def helper(request):
            events.append(request["action"])
            await asyncio.sleep(0.05)
            events.append(f"{request['action']} done")
            return "password" if request["action"] == "saved" else ""

        with patch.object(network, "ask_helper", helper):
            self.assertEqual(200, self.post({"action": "scan"})[0])
            self.assertEqual(409, self.post({"action": "scan"})[0])
            self.assertEqual(200, self.post({"action": "saved", "uuid": GUESTS})[0])
            self.assertEqual(409, self.post({"action": "forget", "uuid": GUESTS})[0])
            for _ in range(100):
                state = self.status()
                if not state["work"]:
                    break
                time.sleep(0.01)
        self.assertEqual(["scan", "scan done", "saved", "saved done"], events)
        self.assertEqual({"action": "saved", "name": "", "error": "password"}, state["result"])

    def test_the_page_knows_every_reason(self):
        page = self.fetch("/network").body.decode()
        sources = (ROOT / "appliance/wifi.py").read_text(encoding="utf-8")
        reasons = set(re.findall(r'WifiError\("(\w+)"\)', sources)) | set(re.findall(r'(?:return|problem =|"error":|else) "(\w+)"', sources))
        reasons |= set(ANSWERS) | set(re.findall(r'return "(refused|failed|busy|update|request)"', (ROOT / "appliance/network.py").read_text(encoding="utf-8")))
        reasons |= set(re.findall(r'SettingError\("(\w+)"\)', (ROOT / "appliance/proxy.py").read_text(encoding="utf-8")))
        self.assertLess({"rejected", "proxy_host", "refused", "in_use", "country"}, reasons)
        known = page[page.index("var PROBLEMS"):page.index("var KINDS")]
        for reason in reasons:
            self.assertRegex(known, rf"\b{reason}: t\(", reason)


class HooksTest(unittest.TestCase):
    """The places in the original program. One that is missing got lost in a merge."""

    def test_the_old_page_for_guests_is_closed_on_an_appliance(self):
        with patch.object(common, "installed", return_value=True):
            self.assertFalse(server._allow_onboard_without_auth())
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn('self.redirect("/network")', source)
        self.assertIn("theme=self.theme, appliance=appliance.installed())", source)

    def test_the_old_commands_are_closed_on_an_appliance(self):
        shared: dict = {}
        app = tornado.web.Application([
            (r"/onboard/wifi", server.WifiSetupHandler, {"shared": shared}),
            (r"/settings/action/(.*)", server.SettingsActionHandler, {"shared": shared}),
        ])

        class Case(tornado.testing.AsyncHTTPTestCase):
            def get_app(self):
                return app

            def runTest(self):
                for page in ("/onboard/wifi", "/settings/action/wifi-hotspot"):
                    self.assertEqual(403, self.fetch(page, method="POST", body='{"ssid": "x", "password": "12345678"}').code)

        with patch.object(common, "installed", return_value=True), patch.object(server.subprocess, "run") as run:
            result = unittest.TestResult()
            Case().run(result)
        self.assertEqual([], result.failures + result.errors)
        run.assert_not_called()
        page = (ROOT / "web/picoweb/templates/settings.html").read_text(encoding="utf-8")
        self.assertIn("<div{% if appliance %} hidden{% end %}>\n        <p class=\"help-row\">Enter the phone hotspot", page)

    def test_the_menu_leads_to_the_page(self):
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        self.assertRegex(page, r"label:'📡 Network and System',\s+value:'network'")
        self.assertIn("item.value === 'appboard' || item.value === 'network'", page)


if __name__ == "__main__":
    unittest.main()
