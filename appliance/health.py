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

"""How the computer is doing: temperature, clock rate, load, memory, card, fan, and what is wrong.

Everything here is read without any rights, and nothing is written. A value that a computer does not tell is left out.
What the firmware of a Raspberry Pi knows about undervoltage and throttling comes from ``vcgencmd get_throttled``
(bits: https://www.raspberrypi.com/documentation/computers/os.html#get_throttled); the kernel itself tells of
undervoltage only (hwmon ``rpi_volt``), which has to do where vcgencmd is missing.

There is no timer: ``look()`` is called whenever a page asks for updates, on the display every 20 seconds.
"""

import asyncio
import logging
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

VCGENCMD = "/usr/bin/vcgencmd"
SYS = Path("/sys")
PROC = Path("/proc")
OS_RELEASE = Path("/etc/os-release")
LOOK_EVERY = 10.0  # seconds, however many pages ask
TELL_FOR = 1800.0  # how long every page tells of something that is over
SHOW_FOR = 24 * 3600  # and how long the page of the computer does
ANSWER_WITHIN = 3.0
LOAD_OVER = 60.0  # the load is an average, and one over hours says nothing about now
# bits of get_throttled; those of the past are 16 higher
UNDERVOLTAGE, CAPPED, THROTTLED, SOFT_LIMIT = 1, 2, 4, 8
HOT = 80.0  # degrees at which a Raspberry Pi begins to slow down
DISK_LOW = 500 * 1024 * 1024
PROCESSORS = ("cpu-thermal", "cpu_thermal", "soc-thermal", "x86_pkg_temp")


def read(path: Path) -> str:
    """Return what a file of the kernel says; nothing when it does not exist or its device has no answer."""
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip("\0\n ")
    except OSError:
        return ""


def number(path: Path) -> Optional[int]:
    text = read(path)
    return int(text) if re.fullmatch(r"-?\d+", text) else None


def temperature() -> Optional[float]:
    """Return the temperature of the processor in degrees Celsius."""
    for zone in sorted((SYS / "class/thermal").glob("thermal_zone*")):
        value = number(zone / "temp") if read(zone / "type") in PROCESSORS else None
        if value is not None:
            return round(value / 1000, 1)
    return None


def clock_rate() -> dict[str, int]:
    """Return the present and the highest clock rate in MHz."""
    folder = SYS / "devices/system/cpu/cpu0/cpufreq"
    now, most = number(folder / "scaling_cur_freq"), number(folder / "cpuinfo_max_freq")
    return {"now": now // 1000, "most": most // 1000} if now and most else {}


def memory() -> dict[str, int]:
    """Return the memory in bytes."""
    values = dict(re.findall(r"^(\w+):\s+(\d+) kB$", read(PROC / "meminfo"), re.MULTILINE))
    if "MemTotal" not in values or "MemAvailable" not in values:
        return {}
    return {"total": int(values["MemTotal"]) * 1024, "free": int(values["MemAvailable"]) * 1024}


def disk() -> dict[str, int]:
    """Return the space on the card that holds PicoChess, in bytes."""
    try:
        usage = shutil.disk_usage(Path(__file__).parent)
    except OSError:
        return {}
    return {"total": usage.total, "free": usage.free}


def fan() -> dict[str, int]:
    """Return the step of the fan out of how many, and its speed when it is measured."""
    answer = {}
    for device in sorted((SYS / "class/thermal").glob("cooling_device*")):
        now, most = number(device / "cur_state"), number(device / "max_state")
        if "fan" in read(device / "type").lower() and now is not None and most:
            answer = {"step": now, "steps": most}
            break
    for sensor in sorted((SYS / "class/hwmon").glob("hwmon*/fan1_input")):
        speed = number(sensor)
        if speed is not None:
            answer["speed"] = speed
            break
    return answer


def uptime() -> Optional[int]:
    """Return for how many seconds the computer has been on."""
    words = read(PROC / "uptime").split()
    return int(float(words[0])) if words else None


def processor_time() -> tuple[int, int]:
    """Return how long the processor has worked and how long it was there, in ticks since the start."""
    words = read(PROC / "stat").split("\n", 1)[0].split()[1:9]  # guests are counted in user already
    values = [int(word) for word in words if word.isdecimal()]
    return (sum(values) - sum(values[3:5]), sum(values)) if len(values) == 8 else (0, 0)


def versions(program: str) -> dict[str, str]:
    """Return what runs here, for whoever asks for help."""
    system = re.search(r'^PRETTY_NAME="?([^"\n]*)', read(OS_RELEASE), re.MULTILINE)
    model = read(PROC / "device-tree/model")
    names = {"program": program, "system": system.group(1) if system else "", "kernel": platform.release(), "model": model}
    return {key: value for key, value in names.items() if value}


def kernel_undervoltage() -> bool:
    """Return whether the kernel tells of undervoltage at this moment."""
    sensors = [sensor for sensor in (SYS / "class/hwmon").glob("hwmon*") if read(sensor / "name") == "rpi_volt"]
    return any(number(sensor / "in0_lcrit_alarm") == 1 for sensor in sensors)


async def throttled() -> Optional[int]:
    """Return what the firmware says about voltage and throttling, or None when there is none to ask."""
    if not os.access(VCGENCMD, os.X_OK):
        return None
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            VCGENCMD, "get_throttled", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        answer, _ = await asyncio.wait_for(process.communicate(), ANSWER_WITHIN)
    except (OSError, asyncio.TimeoutError):  # the same since Python 3.11
        return None
    finally:
        if process is not None and process.returncode is None:
            process.kill()
            await process.wait()
    found = re.search(rb"throttled=0x([0-9a-fA-F]{1,8})\b", answer)
    return int(found.group(1), 16) if found else None


def problems(bits: int, weak: int = 0) -> list[str]:
    """Return what the bits mean. A weak supply slows the computer down as well; ``weak`` tells of one besides."""
    found = ["power"] if bits & UNDERVOLTAGE else []
    if bits & SOFT_LIMIT or (bits & (CAPPED | THROTTLED) and not (bits | weak) & UNDERVOLTAGE):
        found.append("heat")
    return found


class Health:
    """What is wrong or was wrong lately. ``power``: not enough voltage; ``heat``; ``disk``: hardly any space."""

    def __init__(self) -> None:
        self.seen: dict[str, float] = {}  # when each problem was there last
        self.now: tuple[str, ...] = ()
        self.before: tuple[str, ...] = ()  # since the computer was switched on, says the firmware
        self._past: Optional[int] = None  # the bits of the past at the last look
        self._looked_at = -LOOK_EVERY
        self._task: Optional[asyncio.Task] = None
        self._ticks = (0, 0)
        self._ticks_at = -LOAD_OVER
        self._load: Optional[int] = None

    def look(self) -> None:
        """Look in the background, unless somebody has just done so."""
        if time.monotonic() - self._looked_at >= LOOK_EVERY:
            self._looked_at = time.monotonic()
            self._task = asyncio.get_running_loop().create_task(self._look())

    async def _look(self) -> None:
        try:
            self.judge(await throttled(), kernel_undervoltage(), temperature(), disk())
        except Exception:  # whoever only asks for updates must not suffer from this
            logger.exception("cannot tell how the computer is doing")

    def judge(self, bits: Optional[int], undervoltage: bool, degrees: Optional[float], space: dict[str, int]) -> None:
        now = problems((bits or 0) | (UNDERVOLTAGE if undervoltage else 0))
        if degrees is not None and degrees >= HOT and "heat" not in now:
            now.append("heat")
        if space and space["free"] < DISK_LOW:
            now.append("disk")
        lately: list[str] = []
        if bits is not None:
            past = bits >> 16
            if self._past is not None:  # most often the voltage fails for a moment only, between two looks
                lately = problems(past & ~self._past, past)
            self.before, self._past = tuple(problems(past)), past
        self.now = tuple(now)
        self.seen.update({problem: time.monotonic() for problem in (*now, *lately)})

    def notices(self) -> list[str]:
        """Return the problems that a page should tell of, also when they are over since a few minutes."""
        lately = [problem for problem, moment in self.seen.items() if time.monotonic() - moment < TELL_FOR]
        return [problem for problem in ("power", "heat", "disk") if problem in lately]

    def load(self) -> Optional[int]:
        """Return how busy the processor was since the last question, in percent; nothing when that is long ago."""
        ticks, now = processor_time(), time.monotonic()
        if now - self._ticks_at >= LOAD_OVER:
            self._load = None
        elif now - self._ticks_at < 1 or ticks[1] <= self._ticks[1]:
            return self._load  # too soon to say something new
        else:
            self._load = round(100 * (ticks[0] - self._ticks[0]) / (ticks[1] - self._ticks[1]))
        self._ticks, self._ticks_at = ticks, now
        return self._load

    def report(self, program: str) -> dict[str, Any]:
        """Return everything that the page shows."""
        ago = {problem: int(time.monotonic() - moment) for problem, moment in self.seen.items() if problem not in self.now}
        ago = {problem: seconds for problem, seconds in ago.items() if seconds < SHOW_FOR}
        return {
            "now": list(self.now), "ago": ago, "before": [problem for problem in self.before if problem not in self.now],
            "temperature": temperature(), "clock": clock_rate(), "load": self.load(), "memory": memory(), "disk": disk(),
            "fan": fan(), "uptime": uptime(), "versions": versions(program),
        }


def handlers(base: Any, shared: Optional[dict], allowed: Callable, health: Health) -> list[tuple]:
    """Return the address where the page ``/network`` gets the values."""

    class SystemStatusHandler(base):
        def get(self):
            if not allowed(self, "Settings"):
                return
            health.look()
            info = (shared or {}).get("system_info") or {}
            self.set_header("Cache-Control", "no-store")
            self.write(health.report(str(info.get("version", ""))))

    return [(r"/network/system", SystemStatusHandler)]
