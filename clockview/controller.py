# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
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

"""The clock of the display: what the page and the lever can do with it.

``ClockController`` owns a ``ClockService``, remembers on which side White sits
and how loud the tones are, sends the views what they show and plays the
tones. It runs on PicoChess' event loop.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from chessclock.core import ClockEvent, ClockSnapshot, EventKind, Phase
from chessclock.presets import by_group, preset, GROUPS, GROUP_NAMES
from chessclock.service import ClockService
from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Period, Side
from chessclock.store import ClockStore
from clockview.lever import LeverPins
from clockview.sounds import MODES, VOLUMES, Player, Warnings
from clockview.view import POSITIONS, RIGHT, display_wait_ns, side_at, view_of

logger = logging.getLogger(__name__)

#: Setting of a clock that was never used.
FIRST_PRESET = "pico-fischer-5-3"
CLOCK_FILE = "chessclock.json"
PREFERENCES_FILE = "chessclock-view.json"
#: A press is taken to have happened at most this long before it arrived.
MAX_AGE_MS = 500
#: A time corrected by hand moves by no more than this at once, in seconds.
MAX_STEP = 3600
#: Longest own time of a side, in minutes, and longest bonus, in seconds.
MAX_MINUTES = 600
MAX_BONUS = 180
#: A clock in a pause without a command, or one that runs on after the time of
#: the side to move was up, was left behind by its players after this long.
LEFT_BEHIND_NS = 30 * 60 * NS_PER_SECOND
#: Commands that belong to playing. From another device they need no password;
#: all others do, like the settings of PicoChess.
PLAYING = frozenset({"tap", "start", "pause", "resume"})
#: Events after which the tones before the end of a time start anew.
ANEW = (EventKind.STARTED, EventKind.RESUMED, EventKind.RESET, EventKind.ADJUSTED)

View = Callable[[Dict[str, Any]], None]


def _whole(value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{value!r} is not a whole number within {low}..{high}")
    return value


class Preferences:
    """What the view remembers beside the clock itself."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path
        self.white_left = True
        self.sound = "flag"
        self.volume = 2
        #: Read the lever of the case. Off from the factory: on a computer
        #: without a lever the two pins may serve something else.
        self.lever = False
        self._unsaved = False
        self._saving: Optional["asyncio.Task[None]"] = None

    def load(self) -> None:
        if self.path is None:
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            white_left, sound, volume = data["white_left"], data["sound"], data["volume"]
            if not isinstance(white_left, bool) or sound not in MODES:
                raise ValueError("unknown values")
            self.volume = _whole(volume, 1, len(VOLUMES))
            self.white_left, self.sound = white_left, sound
            self.lever = data.get("lever") is True
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as error:
            logger.warning("the settings of the clock view are not usable: %s", error)

    def to_dict(self) -> Dict[str, Any]:
        values = {"white_left": self.white_left, "sound": self.sound, "volume": self.volume}
        return {**values, "lever": True} if self.lever else values

    def save(self) -> None:
        """Write them soon, without holding up the loop. Changes made while
        the disk is busy are written together."""
        if self.path is not None:
            self._unsaved = True
            if self._saving is None or self._saving.done():
                self._saving = asyncio.get_running_loop().create_task(self._save())

    async def _save(self) -> None:
        while self._unsaved:
            self._unsaved = False
            text = json.dumps(self.to_dict())
            try:
                await asyncio.to_thread(self._write, text)
            except OSError as error:
                logger.warning("the settings of the clock view could not be saved: %s", error)

    def _write(self, text: str) -> None:
        temporary = f"{self.path}.new"
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self.path)  # type: ignore[arg-type]

    async def close(self) -> None:
        if self._saving is not None:
            await asyncio.wait([self._saving])


class ClockController:
    """One clock on the display and everything that can be done with it."""

    def __init__(
        self,
        service: ClockService,
        preferences: Optional[Preferences] = None,
        player: Optional[Player] = None,
        language: str = "en",
    ) -> None:
        self.service = service
        self.preferences = preferences or Preferences()
        self.player = player or Player()
        self.set_language(language)
        self._views: List[View] = []
        self._warnings = Warnings()
        self._generation = 0
        self._last_command_ns = 0
        self._wake = asyncio.Event()
        self._task: Optional["asyncio.Task[None]"] = None
        self._sent: Optional[Dict[str, Any]] = None
        self.lever_pins = LeverPins(self.rocker, self._publish)
        service.before_due = self.lever_pins.catch_up
        service.subscribe(self._heard)

    @classmethod
    def create(cls, folder: str, language: str) -> "ClockController":
        """The clock as it was saved in ``folder``, or a new one."""
        store = ClockStore(os.path.join(folder, CLOCK_FILE))
        service = ClockService.restore(store, preset(FIRST_PRESET).settings)
        preferences = Preferences(Path(folder) / PREFERENCES_FILE)
        preferences.load()
        return cls(service, preferences, language=language)

    def set_language(self, language: str) -> None:
        self.language = "de" if language == "de" else "en"

    # ------------------------------------------------------------------- views

    def view(self) -> Dict[str, Any]:
        state = view_of(self.service.snapshot(), self.preferences.white_left, self.language)
        state["sound"] = self.preferences.sound
        state["volume"] = self.preferences.volume
        state["lever"] = self.lever_pins.state
        return state

    def choices(self) -> List[Dict[str, Any]]:
        """The ready-made settings, sorted into groups."""
        groups = by_group()
        return [
            {
                "name": GROUP_NAMES[self.language][group],
                "presets": [
                    {"key": item.key, "label": item.label(self.language), "dgt": item.dgt_number}
                    for item in groups[group]
                ],
            }
            for group in GROUPS
        ]

    def subscribe(self, view: View) -> None:
        """``view(state)`` is called now and after every change."""
        self._views.append(view)
        self._tell(view, self.view())
        self._wake.set()

    def unsubscribe(self, view: View) -> None:
        if view in self._views:
            self._views.remove(view)

    def in_use(self) -> bool:
        """Whether a game is under way on this clock. A clock that was brought
        back after a restart and not resumed does not count: it may be weeks
        old. Nor does one that was left behind."""
        snapshot = self.service.snapshot()
        if snapshot.phase is Phase.RUNNING:
            return snapshot.side(snapshot.turn).overtime_ns < LEFT_BEHIND_NS
        if snapshot.phase is not Phase.PAUSED or snapshot.restored:
            return False
        return self.service.now_ns() - self._last_command_ns < LEFT_BEHIND_NS

    @staticmethod
    def _tell(view: View, state: Dict[str, Any]) -> None:
        try:
            view(state)
        except Exception:  # one view must not take the others with it
            logger.exception("a view of the clock failed")

    def _publish(self) -> None:
        if not self._views:
            self._sent = None
            return
        state = self.view()
        if state != self._sent:
            self._sent = state
            for view in list(self._views):
                self._tell(view, state)

    # ---------------------------------------------------------------- commands

    def command(self, message: Any) -> None:
        """Do what a page asks for. Raises ``ValueError`` for a message that
        makes no sense; the clock is unchanged then."""
        if not isinstance(message, dict):
            raise ValueError("a command is a table of values")
        name = message.get("cmd")
        handler = getattr(self, f"_do_{name}", None) if isinstance(name, str) else None
        if handler is None:
            raise ValueError(f"unknown command {name!r}")
        self.lever_pins.catch_up()  # a press made before this command counts before it
        self._last_command_ns = self.service.now_ns()
        try:
            handler(message)
        except KeyError as missing:
            raise ValueError(f"{name} lacks {missing}") from None
        except TypeError as error:
            raise ValueError(f"{name}: {error}") from None
        self._publish()
        self._wake.set()

    def lever(self, position: str, age_ms: float = 0) -> None:
        """The end of the lever at ``position`` went down, or the field there
        was tapped: the player there has moved. Before the start it starts the
        opponent's clock and, when both have the same time, makes the player
        who pressed Black."""
        side = side_at(position, self.preferences.white_left)
        snapshot = self.service.snapshot()
        if snapshot.phase is Phase.IDLE:
            if snapshot.settings.swapped() == snapshot.settings:
                white_left = position == RIGHT
                if white_left != self.preferences.white_left:
                    self.preferences.white_left = white_left
                    self.preferences.save()
            self.service.start(Side.WHITE)
        else:
            age = min(max(age_ms, 0), MAX_AGE_MS)
            self.service.press(side, earlier_ns=int(age * 1_000_000))
        self._publish()
        self._wake.set()

    def rocker(self, position: str, moment_ns: int) -> None:
        """The end of the real lever at ``position`` went down at ``moment_ns``
        (of ``time.monotonic_ns``). Unlike a field of the page it stays down,
        so the clock of the end that is up is the one that runs next:

        - before the start this end becomes White and its clock starts; both
          players keep the times of their seats,
        - in a pause it chooses who is on the move, without counting a move.

        In both cases only while a page shows the clock, so that a lever moved
        in passing does not start a clock that nobody sees."""
        side = side_at(position, self.preferences.white_left)
        snapshot = self.service.snapshot()
        if snapshot.phase in (Phase.IDLE, Phase.PAUSED) and not self._views:
            return
        self._last_command_ns = now = self.service.now_ns()
        if snapshot.phase is Phase.IDLE:
            if side is Side.WHITE:
                if snapshot.settings.swapped() != snapshot.settings:
                    self.service.reset(snapshot.settings.swapped(), earlier_ns=now - moment_ns)
                self.preferences.white_left = not self.preferences.white_left
                self.preferences.save()
            self.service.start(Side.WHITE, earlier_ns=now - moment_ns)
        elif snapshot.phase is Phase.PAUSED:
            self.service.set_turn(side.other)
        else:
            self.service.press(side, earlier_ns=now - moment_ns)
        self._publish()
        self._wake.set()

    @staticmethod
    def _position(message: Dict[str, Any]) -> str:
        if message["at"] not in POSITIONS:
            raise ValueError(f"{message['at']!r} is not a position")
        return message["at"]

    def _side(self, message: Dict[str, Any]) -> Side:
        return side_at(message["at"], self.preferences.white_left)

    def _do_tap(self, message: Dict[str, Any]) -> None:
        age = message.get("age_ms", 0)
        if isinstance(age, bool) or not isinstance(age, (int, float)) or age != age:
            raise ValueError("age_ms is a number")
        # What the page showed of the side when it was tapped. A tap that comes
        # late (a second one by mistake, held up in a wireless network) would
        # otherwise count as the next move.
        if "seen" in message and message["seen"] != self.view()["sides"][self._position(message)]["seen"]:
            return
        self.lever(message["at"], age)

    def _do_start(self, message: Dict[str, Any]) -> None:
        self.service.start(Side.WHITE)

    def _do_pause(self, message: Dict[str, Any]) -> None:
        self.service.pause()

    def _do_resume(self, message: Dict[str, Any]) -> None:
        self.service.resume()

    def _do_again(self, message: Dict[str, Any]) -> None:
        """The same setting once more."""
        self.service.reset()

    def _do_preset(self, message: Dict[str, Any]) -> None:
        settings = preset(message["key"]).settings
        self.service.reset(settings)

    def _do_own(self, message: Dict[str, Any]) -> None:
        """One period with its own times, which may differ for the two sides."""
        method = Method(message["method"])
        times = tuple(_whole(message[key], 0, MAX_MINUTES) * 60 for key in ("white", "black"))
        bonus = _whole(message.get("bonus", 0), 0, MAX_BONUS)
        if method is Method.TIME:
            bonus = 0
        settings = ClockSettings((Period(method, (times[0], times[1]), (bonus, bonus)),))
        self.service.reset(settings)

    def _do_swap(self, message: Dict[str, Any]) -> None:
        if self.service.snapshot().phase is Phase.RUNNING:
            return  # not under the hands of the players
        self.preferences.white_left = not self.preferences.white_left
        self.preferences.save()

    def _do_time(self, message: Dict[str, Any]) -> None:
        seconds = _whole(message["seconds"], -MAX_STEP, MAX_STEP)
        self.service.add_time(self._side(message), seconds * NS_PER_SECOND)

    def _do_moves(self, message: Dict[str, Any]) -> None:
        step = _whole(message["step"], -1, 1)
        side = self._side(message)
        moves = self.service.snapshot().side(side).moves
        self.service.set_moves(side, max(0, moves + step))

    def _do_turn(self, message: Dict[str, Any]) -> None:
        self.service.set_turn(self._side(message))

    def _do_sound(self, message: Dict[str, Any]) -> None:
        mode = message["mode"]
        if mode not in MODES:
            raise ValueError(f"unknown sound mode {mode!r}")
        self.preferences.sound = mode
        self.preferences.save()

    def _do_volume(self, message: Dict[str, Any]) -> None:
        self.preferences.volume = _whole(message["level"], 1, len(VOLUMES))
        self.preferences.save()

    def _do_lever(self, message: Dict[str, Any]) -> None:
        """Read the lever of the case, or leave its pins alone. Switching it on
        again tries once more to take the pins."""
        wanted = message["on"]
        if not isinstance(wanted, bool):
            raise ValueError("on is yes or no")
        if wanted:
            self.lever_pins.start()
        else:
            self.lever_pins.stop()
        if wanted != self.preferences.lever:
            self.preferences.lever = wanted
            self.preferences.save()

    def _do_try_sound(self, message: Dict[str, Any]) -> None:
        if not self.player.busy:
            self.player.play("end", self.preferences.volume)

    # ------------------------------------------------------------------ tones

    def _heard(self, event: ClockEvent, snapshot: ClockSnapshot) -> None:
        """A listener of the clock: the long tone at the end of a time."""
        mode = self.preferences.sound
        if event.kind in ANEW:
            self._generation += 1
        if event.kind is EventKind.FLAG:
            if mode != "off" and event.data.get("first"):
                self.player.play("end", self.preferences.volume)
        elif event.kind is EventKind.PERIOD and event.data.get("by") == "zero":
            side = "" if event.side is None else event.side.name.lower()
            if mode == "dgt" and event.data.get("reached_zero") == side:
                self.player.play("end", self.preferences.volume)
        self._wake.set()

    def _warn(self, snapshot: ClockSnapshot) -> None:
        tone = self._warnings.check(snapshot, self._generation)
        if tone and self.preferences.sound == "dgt":
            self.player.play(tone, self.preferences.volume)

    # ---------------------------------------------------------------- running

    def run(self) -> None:
        """Start watching the clock. Needs the running loop."""
        self.service.run()
        if self.preferences.lever:
            self.lever_pins.start()
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._watch())

    async def close(self) -> None:
        self.lever_pins.stop()
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.wait([task])
        await self.service.close()
        await self.preferences.close()
        await self.player.close()

    async def _watch(self) -> None:
        """Send the views what changes by itself and sound the warnings."""
        loop = asyncio.get_running_loop()
        while True:
            try:
                self._wake.clear()
                snapshot = self.service.snapshot()
                self._warn(snapshot)
                self._publish()
                waits = [self._warnings.wait_ns(snapshot), display_wait_ns(snapshot) if self._views else None]
                due = [wait for wait in waits if wait is not None]
                # A millisecond late, so that the moment has passed for sure.
                alarm = loop.call_later(min(due) / NS_PER_SECOND + 0.001, self._wake.set) if due else None
                try:
                    await self._wake.wait()
                finally:
                    if alarm is not None:
                        alarm.cancel()
            except asyncio.CancelledError:
                raise
            except Exception:  # the clock has to go on
                logger.exception("the clock view failed, going on")
                await asyncio.sleep(1.0)
