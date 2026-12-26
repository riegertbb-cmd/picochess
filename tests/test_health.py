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

"""How the computer is doing (appliance/health.py): values from made-up files of the kernel, and what follows from them."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import tornado.testing
import tornado.web

from appliance import common, health, network, web

ROOT = Path(__file__).resolve().parent.parent
GIGABYTE = 10 ** 9
ROOM = {"total": 32 * GIGABYTE, "free": 20 * GIGABYTE}


class Files(unittest.TestCase):
    """A computer made of files."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name in ("SYS", "PROC"):
            patcher = patch.object(health, name, self.folder / name)
            patcher.start()
            self.addCleanup(patcher.stop)

    def put(self, name: str, text: str) -> None:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class ValuesTest(Files):
    def test_a_computer_that_tells_nothing(self):
        report = health.Health().report("")
        for key, nothing in (
            ("temperature", None), ("clock", {}), ("load", None), ("memory", {}), ("fan", {}), ("uptime", None), ("now", []),
        ):
            self.assertEqual(nothing, report[key], key)
        json.dumps(report)

    def test_a_raspberry_pi(self):
        self.put("SYS/class/thermal/thermal_zone0/type", "cpu-thermal\n")
        self.put("SYS/class/thermal/thermal_zone0/temp", "61834\n")
        self.put("SYS/class/thermal/cooling_device0/type", "Processor\n")
        self.put("SYS/class/thermal/cooling_device0/cur_state", "0\n")
        self.put("SYS/class/thermal/cooling_device0/max_state", "3\n")
        self.put("SYS/class/thermal/cooling_device1/type", "pwm-fan\n")
        self.put("SYS/class/thermal/cooling_device1/cur_state", "2\n")
        self.put("SYS/class/thermal/cooling_device1/max_state", "4\n")
        self.put("SYS/class/hwmon/hwmon2/fan1_input", "3012\n")
        self.put("SYS/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "1500000\n")
        self.put("SYS/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq", "1800000\n")
        self.put("PROC/meminfo", "MemTotal:        8000 kB\nMemFree:          100 kB\nMemAvailable:    6000 kB\n")
        self.put("PROC/uptime", "3725.12 100.00\n")
        self.put("PROC/device-tree/model", "Raspberry Pi 4 Model B Rev 1.5\0")
        report = health.Health().report("4.4.1")
        self.assertEqual(61.8, report["temperature"])
        self.assertEqual({"step": 2, "steps": 4, "speed": 3012}, report["fan"])
        self.assertEqual({"now": 1500, "most": 1800}, report["clock"])
        self.assertEqual({"total": 8000 * 1024, "free": 6000 * 1024}, report["memory"])
        self.assertEqual(3725, report["uptime"])
        self.assertEqual("Raspberry Pi 4 Model B Rev 1.5", report["versions"]["model"])
        self.assertEqual("4.4.1", report["versions"]["program"])

    def test_a_sensor_without_an_answer(self):
        self.put("SYS/class/thermal/thermal_zone0/type", "cpu-thermal")
        self.put("SYS/class/thermal/thermal_zone0/temp", "")
        self.assertIsNone(health.temperature())
        (self.folder / "SYS/class/thermal/thermal_zone0/temp").unlink()
        (self.folder / "SYS/class/thermal/thermal_zone0/temp").mkdir()  # reading it fails
        self.assertIsNone(health.temperature())

    def test_the_load_is_that_of_now(self):
        computer = health.Health()
        with patch.object(health.time, "monotonic") as clock:
            clock.return_value = 1000.0
            self.put("PROC/stat", "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 1 1 1 1 1 1 1 1 0 0\n")
            self.assertIsNone(computer.load())
            clock.return_value = 1005.0
            self.put("PROC/stat", "cpu  200 0 200 850 150 0 0 0 0 0\n")
            self.assertEqual(50, computer.load())
            self.assertEqual(50, computer.load())  # another page asks at the same moment
            clock.return_value = 5000.0
            self.put("PROC/stat", "cpu  9000 0 200 850 150 0 0 0 0 0\n")
            self.assertIsNone(computer.load())  # the hour since then says nothing


class JudgeTest(unittest.TestCase):
    def judge(self, bits=None, undervoltage=False, degrees=50.0, space=None) -> health.Health:
        computer = health.Health()
        computer.judge(bits, undervoltage, degrees, ROOM if space is None else space)
        return computer

    def test_what_is_wrong_now(self):
        low = {"total": 32 * GIGABYTE, "free": 1000}
        for values, wanted in (
            ({}, ()), ({"bits": 0}, ()), ({"bits": 0x50000}, ()), ({"degrees": None, "space": {}}, ()),
            ({"bits": 0x1}, ("power",)), ({"bits": 0x50005}, ("power",)), ({"undervoltage": True}, ("power",)),
            ({"bits": 0x2}, ("heat",)), ({"bits": 0x4}, ("heat",)), ({"bits": 0x8}, ("heat",)), ({"degrees": 80.0}, ("heat",)),
            ({"space": low}, ("disk",)), ({"bits": 0x1, "space": low}, ("power", "disk")),
            ({"bits": 0x50005, "degrees": 84.0}, ("power", "heat")), ({"bits": 0x9}, ("power", "heat")),
        ):
            with self.subTest(values):
                self.assertEqual(wanted, self.judge(**values).now)

    def test_what_was_wrong_since_the_start(self):
        self.assertEqual(["power"], self.judge(0x50000).report("")["before"])
        self.assertEqual(["heat"], self.judge(0x60000 & ~0x10000).report("")["before"])
        self.assertEqual([], self.judge(0x50005).report("")["before"])  # it still is

    def test_a_moment_between_two_looks(self):
        for past, wanted in (
            ((0, 0x50000), ["power"]), ((0, 0x60000), ["heat"]), ((0, 0x80000), ["heat"]),
            ((0x50000, 0x50000), []), ((None, 0x50000), []), ((0, None, 0x50000), ["power"]), ((0x50000, 0xD0000), ["heat"]),
            ((0x10000, 0x50000), []), ((0x50000, 0, 0x50000), ["power"]),
        ):
            with self.subTest(past):
                computer = health.Health()
                for bits in past:
                    computer.judge(bits, False, 50.0, ROOM)
                    self.assertEqual((), computer.now)
                self.assertEqual(wanted, computer.notices())

    def test_one_problem_does_not_hide_another(self):
        self.assertEqual(["power", "disk"], self.judge(bits=1, space={"total": 32 * GIGABYTE, "free": 1000}).notices())

    def test_pages_tell_of_it_for_a_while(self):
        with patch.object(health.time, "monotonic") as clock:
            clock.return_value = 1000.0
            computer = self.judge(bits=0x4)
            self.assertEqual(["heat"], computer.notices())
            computer.judge(0x40000, False, 50.0, ROOM)
            clock.return_value = 1000.0 + health.TELL_FOR - 1
            self.assertEqual(["heat"], computer.notices())  # after the game, for example
            clock.return_value = 1000.0 + health.TELL_FOR + 1
            self.assertEqual([], computer.notices())
            self.assertIn("heat", computer.report("")["ago"])
            clock.return_value = 1000.0 + health.SHOW_FOR + 1
            self.assertEqual({}, computer.report("")["ago"])

    def test_the_kernel_tells_of_undervoltage_too(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(health, "SYS", Path(folder)):
            sensor = Path(folder) / "class/hwmon/hwmon1"
            sensor.mkdir(parents=True)
            (sensor / "name").write_text("rpi_volt\n", encoding="utf-8")
            for value, wanted in (("0", False), ("1", True)):
                (sensor / "in0_lcrit_alarm").write_text(value, encoding="utf-8")
                self.assertEqual(wanted, health.kernel_undervoltage())


class FirmwareTest(unittest.IsolatedAsyncioTestCase):
    async def ask(self, script: str):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "vcgencmd"
            program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
            program.chmod(0o755)
            with patch.object(health, "VCGENCMD", str(program)):
                return await health.throttled()

    async def test_answers(self):
        self.assertEqual(0x50005, await self.ask("echo throttled=0x50005"))
        self.assertEqual(0, await self.ask("echo throttled=0x0"))
        self.assertIsNone(await self.ask("echo 'Can not open vcio file'; exit 1"))

    async def test_no_answer(self):
        with tempfile.NamedTemporaryFile("r") as number, patch.object(health, "ANSWER_WITHIN", 0.5):
            self.assertIsNone(await self.ask(f"echo $$ > {number.name}; exec sleep 5"))
            with self.assertRaises(ProcessLookupError):  # one more would hang about after every look
                os.kill(int(number.read()), 0)
        with patch.object(health, "VCGENCMD", "/nowhere"):
            self.assertIsNone(await health.throttled())

    async def test_a_failure_ends_here(self):
        computer = health.Health()
        with patch.object(health, "throttled", AsyncMock(side_effect=RuntimeError)), self.assertLogs(health.logger, "ERROR"):
            computer.look()
            await computer._task
        self.assertEqual([], computer.notices())

    async def test_many_pages_are_one_look(self):
        computer = health.Health()
        with patch.object(health, "throttled", AsyncMock(return_value=0)) as firmware:
            for _ in range(5):
                computer.look()
            await computer._task
        firmware.assert_awaited_once()


class WindowsTest(unittest.TestCase):
    def test_nothing_of_unix_is_needed(self):
        """PicoChess loads these modules everywhere. Windows has neither the modules left out here nor os.uname."""
        program = (
            "import sys, os; sys.modules.update(dict.fromkeys(('fcntl', 'grp', 'pwd'))); del os.uname\n"
            "from appliance import health, web; health.Health().report('4.4.1')"
        )
        subprocess.run([sys.executable, "-c", program], cwd=ROOT, check=True, timeout=60)


class PagesTest(tornado.testing.AsyncHTTPTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shared = {"game_running": Mock(return_value=False), "system_info": {"version": "4.4.1"}}
        self.allowed = True
        for target, name, value in (
            (common, "CONFIG_FILE", Path(folder.name) / "conf"), (common, "STATE_DIR", Path(folder.name)),
            (health, "throttled", AsyncMock(return_value=0x50005)),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        super().setUp()

    def get_app(self):
        def allowed(handler, _realm):
            if not self.allowed:
                handler.set_status(401)
            return self.allowed

        return tornado.web.Application(web.handlers(tornado.web.RequestHandler, self.shared, allowed, lambda request: False))

    def ask(self, address: str) -> dict:
        return json.loads(self.fetch(address).body)

    def test_no_word_during_a_game(self):
        self.ask("/update/status")  # begins to look
        self.assertEqual(["power"], self.ask("/update/status")["health"])
        self.shared["game_running"].return_value = True
        self.assertEqual([], self.ask("/update/status")["health"])

    def test_the_values_need_a_password_from_elsewhere(self):
        self.assertEqual("4.4.1", self.ask("/network/system")["versions"]["program"])
        self.assertEqual(["power"], self.ask("/network/system")["now"])
        self.allowed = False
        answer = self.fetch("/network/system")
        self.assertEqual((401, b""), (answer.code, answer.body))

    def test_a_right_password_counts_for_a_while(self):
        self.fetch("/network/system", headers={"Authorization": "Basic right"})
        self.allowed = False
        self.assertEqual([200, 401], [
            self.fetch("/network/system", headers={"Authorization": f"Basic {login}"}).code for login in ("right", "wrong")
        ])

    def test_two_phones_at_a_time(self):
        for login in ("one", "two"):
            self.fetch("/network/system", headers={"Authorization": f"Basic {login}"})
        self.allowed = False
        for login in ("one", "two", "one"):
            self.assertEqual(200, self.fetch("/network/system", headers={"Authorization": f"Basic {login}"}).code)
        with patch.object(network.time, "monotonic", return_value=network.time.monotonic() + network.SIGNED_IN_SECONDS):
            self.assertEqual(401, self.fetch("/network/system", headers={"Authorization": "Basic one"}).code)

    def test_the_pages_know_every_problem(self):
        for name in ("appliance/network.html", "appliance/appliance.js"):
            text = (ROOT / name).read_text(encoding="utf-8")
            words = text[text.index("var WARNINGS = {" if name.endswith("html") else "var HEALTH = {"):]
            self.assertEqual(["power", "heat", "disk"], re.findall(r"^\s+(\w+): (?:\[?t\()", words[:words.index("};")], re.MULTILINE))


if __name__ == "__main__":
    unittest.main()
