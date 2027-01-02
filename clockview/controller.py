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
from clockview.sounds import GONGS, MODES, VOLUMES, Player, Ticker, Warnings
from twoplayers.feed import feed as board_feed
from twoplayers.record import GameStore
from twoplayers.table import MODES as BOARD_MODES
from twoplayers.table import Table
from clockview.view import LEFT, POSITIONS, RIGHT, dial_seconds, display_wait_ns, side_at, suits_analog, view_of

logger = logging.getLogger(__name__)

#: Setting of a clock that was never used.
FIRST_PRESET = "pico-fischer-5-3"
CLOCK_FILE = "chessclock.json"
PREFERENCES_FILE = "chessclock-view.json"
#: The two looks of the clock.
FACES = ("digital", "analog")
#: The gong of the clock with hands: one of the recordings, or none.
GONG_MODES = ("off",) + GONGS
#: A press is taken to have happened at most this long before it arrived.
#: How long the star of the clock with hands waits for the sound of its tick: a
#: player takes a moment until it is heard. To be adjusted on the device.
TICK_DELAY_MS = 100
MAX_TICK_DELAY_MS = 300
MAX_AGE_MS = 500
#: A time corrected by hand moves by no more than this at once, in seconds.
MAX_STEP = 3600
#: Longest own time of a side, in minutes, and longest bonus, in seconds.
MAX_MINUTES = 600
MAX_BONUS = 180
#: A clock in a pause without a command, or one that runs on after the time of
#: the side to move was up, was left behind by its players after this long.
LEFT_BEHIND_NS = 30 * 60 * NS_PER_SECOND
#: So long a page is believed that its hands are being set; it says so every second.
SETTING_NS = 3 * NS_PER_SECOND
#: Commands that belong to playing. From another device they need no password;
#: all others do, like the settings of PicoChess.
PLAYING = frozenset({"tap", "start", "pause", "resume", "promote"})
#: Events after which the tones before the end of a time start anew.
ANEW = (EventKind.STARTED, EventKind.RESUMED, EventKind.RESET, EventKind.ADJUSTED, EventKind.RETRACTED)

View = Callable[[Dict[str, Any]], None]


def _whole(value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{value!r} is not a whole number within {low}..{high}")
    return value


def _one_of(value: Any, allowed: tuple) -> Any:
    if type(value) is not type(allowed[0]) or value not in allowed:
        raise ValueError(f"{value!r} is not one of {allowed}")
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
        #: The look that was chosen; a setting with a bonus is always digital.
        self.face = "digital"
        self.gong = "gong3"  # the bright one
        self.digits = False  # the remaining time in figures beside the hands
        #: The clock with hands ticks, and shows red when a time is up.
        self.tick = True
        self.red = True
        #: Milliseconds the star waits for the sound of its tick to come out.
        self.tick_delay = TICK_DELAY_MS
        #: What the electronic board does for two players: "write" the game
        #: down, "switch" the clock as well, or nothing ("off").
        self.board = BOARD_MODES[0]
        #: Remind a player who has moved and forgets to press the clock.
        self.remind = False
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
            # Added later: a file without them keeps the factory settings.
            face, gong = data.get("face", self.face), data.get("gong", self.gong)
            digits = data.get("digits", self.digits)
            tick, red = data.get("tick", self.tick), data.get("red", self.red)
            remind = data.get("remind", self.remind)
            if (
                face not in FACES
                or gong not in GONG_MODES
                or not all(isinstance(value, bool) for value in (digits, tick, red, remind))
                or data.get("board", self.board) not in BOARD_MODES
            ):
                raise ValueError("unknown values")
            self.face, self.gong, self.digits = face, gong, digits
            self.tick, self.red, self.remind = tick, red, remind
            self.board = data.get("board", self.board)
            self.tick_delay = _whole(data.get("tick_delay", self.tick_delay), 0, MAX_TICK_DELAY_MS)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as error:
            logger.warning("the settings of the clock view are not usable: %s", error)

    def to_dict(self) -> Dict[str, Any]:
        values = {
            "white_left": self.white_left,
            "sound": self.sound,
            "volume": self.volume,
            "face": self.face,
            "gong": self.gong,
            "digits": self.digits,
            "tick": self.tick,
            "red": self.red,
            "tick_delay": self.tick_delay,
            "board": self.board,
            "remind": self.remind,
        }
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
        ticker: Optional[Player] = None,
        games: Optional[GameStore] = None,
    ) -> None:
        self.service = service
        self.preferences = preferences or Preferences()
        self.player = player or Player()
        self.ticker = ticker or Ticker()
        self._ticked: Optional[tuple] = None  # which second of each side the hands showed last
        self.set_language(language)
        self._views: List[View] = []
        #: The pages on which the hands are being set, and until when to believe it.
        self._setting: Dict[View, int] = {}
        #: The lever was pressed to start the game while that held it back.
        self._held_back = False
        self._warnings = Warnings()
        self._generation = 0
        self._last_command_ns = 0
        self._wake = asyncio.Event()
        self._task: Optional["asyncio.Task[None]"] = None
        self._sent: Optional[Dict[str, Any]] = None
        self.lever_pins = LeverPins(self.rocker, self._publish)
        #: The game of two players on the electronic board.
        self.table = Table(
            service, board_feed, store=games, changed=self._changed, in_use=self.in_use, mode=self.preferences.board
        )
        self.table.remind = self.preferences.remind
        service.before_due = self._catch_up
        service.subscribe(self._heard)

    @classmethod
    def create(cls, folder: str, language: str) -> "ClockController":
        """The clock as it was saved in ``folder``, or a new one."""
        store = ClockStore(os.path.join(folder, CLOCK_FILE))
        service = ClockService.restore(store, preset(FIRST_PRESET).settings)
        preferences = Preferences(Path(folder) / PREFERENCES_FILE)
        preferences.load()
        controller = cls(
            service, preferences, language=language, games=GameStore(folder, os.path.join(folder, "games"))
        )
        controller.table.load()
        return controller

    def set_language(self, language: str) -> None:
        self.language = language if language in GROUP_NAMES else "en"

    # ------------------------------------------------------------------- views

    def view(self) -> Dict[str, Any]:
        snapshot = self.service.snapshot()
        state = view_of(snapshot, self.preferences.white_left, self.language)
        state["sound"] = self.preferences.sound
        state["volume"] = self.preferences.volume
        state["lever"] = self.lever_pins.state
        # The lever did nothing because the hands are being set, on this page or on another one.
        state["lever_waits"] = self._held_back and snapshot.phase is Phase.IDLE and self._hands_are_set()
        state["face_chosen"] = self.preferences.face
        state["face"] = self.preferences.face if state["suits_analog"] else "digital"
        state["gong"] = self.preferences.gong
        state["digits"] = self.preferences.digits
        state["tick"] = self.preferences.tick
        state["red"] = self.preferences.red
        state["tick_delay"] = self.preferences.tick_delay
        state["game"] = self.table.view()
        return state

    def choices(self) -> List[Dict[str, Any]]:
        """The ready-made settings, sorted into groups."""
        groups = by_group()
        return [
            {
                "name": GROUP_NAMES[self.language][group],
                "presets": [
                    {
                        "key": item.key,
                        "label": item.label(self.language),
                        "dgt": item.dgt_number,
                        "analog": suits_analog(item.settings),
                    }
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
        self._setting.pop(view, None)
        self._let_lever_go()

    def hands_being_set(self, view: View, on: bool) -> None:
        """A page says, and repeats every second, whether the hands are being
        set on it. A page that fell silent does not hold the lever for long."""
        if on != (view in self._setting):  # not every second: a touch that is no press yet would count
            self._catch_up()  # what the lever did before counts as before
        if on and view in self._views:
            self._setting[view] = self.service.now_ns() + SETTING_NS
        else:
            self._setting.pop(view, None)
        self._let_lever_go()

    def _hands_are_set(self) -> bool:
        """Whether somebody is setting the hands just now, on any page."""
        return any(until > self.service.now_ns() for until in self._setting.values())

    def _let_lever_go(self) -> None:
        """Take the notice off the pages once the lever may start the game again."""
        if self._held_back and not self._hands_are_set():
            self._held_back = False
            self._publish()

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
        self._catch_up()  # a press made before this command counts before it
        self._last_command_ns = self.service.now_ns()
        try:
            handler(message)
        except KeyError as missing:
            raise ValueError(f"{name} lacks {missing}") from None
        except TypeError as error:
            raise ValueError(f"{name}: {error}") from None
        self._publish()
        self._wake.set()

    def _catch_up(self) -> None:
        """What the lever did before now counts first, and before a flag also a
        move that stands on the board. Commands that stop the clock ask for
        that move themselves; all others leave the board alone, where a piece
        may be on its way."""
        self.lever_pins.catch_up()
        self.table.catch_up()

    def _changed(self) -> None:
        """The game on the board has changed something."""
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
            earlier_ns = int(min(max(age_ms, 0), MAX_AGE_MS) * 1_000_000)
            if not self.table.takes_press(side, self.service.now_ns() - earlier_ns):
                self.service.press(side, earlier_ns=earlier_ns)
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
        in passing does not start a clock that nobody sees. Nor does it start a
        game while the hands are being set; the pages then say why."""
        side = side_at(position, self.preferences.white_left)
        snapshot = self.service.snapshot()
        if snapshot.phase in (Phase.IDLE, Phase.PAUSED) and not self._views:
            return
        if snapshot.phase is Phase.IDLE and self._hands_are_set():
            self._held_back = True  # say why nothing happens
            self._publish()
            self._wake.set()
            return
        self._held_back = False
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
        elif not self.table.takes_press(side, moment_ns):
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
        self.table.catch_up(stops=True)
        self.service.pause()

    def _do_resume(self, message: Dict[str, Any]) -> None:
        self.service.resume()

    def _do_again(self, message: Dict[str, Any]) -> None:
        """The same setting once more."""
        self.table.catch_up(stops=True)
        self.service.reset()

    def _do_preset(self, message: Dict[str, Any]) -> None:
        settings = preset(message["key"]).settings
        self.table.catch_up(stops=True)
        self.service.reset(settings)

    def _do_own(self, message: Dict[str, Any]) -> None:
        """One period with its own times, which may differ for the two sides."""
        method = Method(message["method"])
        times = tuple(_whole(message[key], 0, MAX_MINUTES) * 60 for key in ("white", "black"))
        bonus = _whole(message.get("bonus", 0), 0, MAX_BONUS)
        if method is Method.TIME:
            bonus = 0
        settings = ClockSettings((Period(method, (times[0], times[1]), (bonus, bonus)),))
        self.table.catch_up(stops=True)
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

    def _do_hands(self, message: Dict[str, Any]) -> None:
        """Set the hands of one side, or of both: to full ``minutes`` before 6
        o'clock, or ``by`` so many minutes more or less than now, seconds and
        all. Before the start this is a new setting of one period, in a pause a
        correction. Not while the clock runs."""
        side = self._side(message)
        both = message.get("both", False)
        if not isinstance(both, bool):
            raise ValueError("both is yes or no")
        if "by" not in message:
            minutes = _whole(message["minutes"], 1, MAX_MINUTES)
            value = minutes * 60 * NS_PER_SECOND
            self._set_hands({member: value for member in ((side, side.other) if both else (side,))})
            return
        if both or "minutes" in message:
            raise ValueError("a change by so many minutes is for one side")
        step = _whole(message["by"], -MAX_MINUTES, MAX_MINUTES) * 60 * NS_PER_SECOND
        snapshot = self.service.snapshot()
        if snapshot.phase is Phase.IDLE:
            now = snapshot.settings.periods[0].time[side] * NS_PER_SECOND
        else:
            now = snapshot.side(side).main_ns
        # The limits of the hands, 1..600 minutes, do not move a time that is
        # already beyond them the other way.
        if step > 0:
            value = min(now + step, max(now, MAX_MINUTES * 60 * NS_PER_SECOND))
        else:
            value = max(now + step, min(now, 60 * NS_PER_SECOND))
        if value != now:
            self._set_hands({side: value})

    def _do_equal(self, message: Dict[str, Any]) -> None:
        """Give the other side the time of the side at ``at``."""
        side = self._side(message)
        snapshot = self.service.snapshot()
        if snapshot.phase is Phase.IDLE:
            self._set_hands({side.other: snapshot.settings.periods[0].time[side] * NS_PER_SECOND})
        elif snapshot.phase is not Phase.RUNNING and snapshot.side(side).main_ns:
            # A time that is up is not handed on: the other side would have lost.
            self.service.set_time(side.other, snapshot.side(side).main_ns)

    def _set_hands(self, times_ns: Dict[Side, int]) -> None:
        snapshot = self.service.snapshot()
        if snapshot.phase is Phase.RUNNING:
            return  # not under the hands of the players
        if not suits_analog(snapshot.settings):
            return  # another device has chosen a setting without hands meanwhile
        if snapshot.phase is not Phase.IDLE:
            for side, value in times_ns.items():
                self.service.set_time(side, value)
            return
        first = snapshot.settings.periods[0]
        seconds = {side: value // NS_PER_SECOND for side, value in times_ns.items()}
        times = tuple(seconds.get(side, first.time[side]) for side in Side)
        # A touch that changes nothing keeps the further periods of the setting.
        if any(value != first.time[side] for side, value in seconds.items()):
            self.service.reset(ClockSettings((Period(Method.TIME, (times[0], times[1])),)))

    def _do_face(self, message: Dict[str, Any]) -> None:
        self.preferences.face = _one_of(message["face"], FACES)
        self.preferences.save()

    def _do_gong(self, message: Dict[str, Any]) -> None:
        self.preferences.gong = _one_of(message["mode"], GONG_MODES)
        self.preferences.save()

    def _do_digits(self, message: Dict[str, Any]) -> None:
        self.preferences.digits = _one_of(message["on"], (False, True))
        self.preferences.save()

    def _do_tick(self, message: Dict[str, Any]) -> None:
        self.preferences.tick = _one_of(message["on"], (False, True))
        self.preferences.save()

    def _do_tick_delay(self, message: Dict[str, Any]) -> None:
        self.preferences.tick_delay = _whole(message["ms"], 0, MAX_TICK_DELAY_MS)
        self.preferences.save()

    def _do_red(self, message: Dict[str, Any]) -> None:
        self.preferences.red = _one_of(message["on"], (False, True))
        self.preferences.save()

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

    def _do_board(self, message: Dict[str, Any]) -> None:
        """What the electronic board does for two players."""
        self.table.set_mode(message["mode"])
        self.preferences.board = self.table.mode
        self.preferences.save()

    def _do_remind(self, message: Dict[str, Any]) -> None:
        """Remind a player who forgets to press the clock, or not."""
        self.table.set_remind(message["on"])
        self.preferences.remind = self.table.remind
        self.preferences.save()

    def _do_names(self, message: Dict[str, Any]) -> None:
        self.table.set_names(message["white"], message["black"])

    def _do_result(self, message: Dict[str, Any]) -> None:
        self.table.set_result(message["result"])

    def _do_show(self, message: Dict[str, Any]) -> None:
        """Load the game into PicoChess, to look at it with an engine."""
        self.table.show()

    def _do_promote(self, message: Dict[str, Any]) -> None:
        """Which piece a pawn became, for a board that cannot tell."""
        self.table.promote(message["piece"])

    def _do_try_sound(self, message: Dict[str, Any]) -> None:
        # Without a name: the tone that this clock gives when a time is up.
        gong = self.preferences.gong
        usual = gong if gong != "off" and self._analog(self.service.snapshot()) else "end"
        tone = _one_of(message.get("tone", usual), ("end",) + GONGS)
        # A gong takes the place of the one that is still sounding.
        if tone != "end" or not self.player.busy:
            self.player.play(tone, self.preferences.volume)

    # ------------------------------------------------------------------ tones

    def _analog(self, snapshot: ClockSnapshot) -> bool:
        return self.preferences.face == "analog" and suits_analog(snapshot.settings)

    def _heard(self, event: ClockEvent, snapshot: ClockSnapshot) -> None:
        """A listener of the clock: the long tone, or the gong, when a time is
        up. The clock with hands gives it for that only, not at a control."""
        mode = self.preferences.sound
        analog = self._analog(snapshot)
        if event.kind in ANEW:
            self._generation += 1
        if event.kind is EventKind.PAUSED:  # perhaps by a mate on the board, long after the last command
            self._last_command_ns = self.service.now_ns()
        ended = False
        if event.kind is EventKind.FLAG:
            ended = bool(event.data.get("first")) and (analog or mode != "off")
        elif event.kind is EventKind.PERIOD and event.data.get("by") == "zero":
            side = "" if event.side is None else event.side.name.lower()
            # The game goes on: only the digital clock sounds here, as the DGT 3000 does.
            ended = event.data.get("reached_zero") == side and not analog and mode == "dgt"
        if ended:
            tone = self.preferences.gong if analog else "end"
            if tone != "off":
                self.player.play(tone, self.preferences.volume)
        self._wake.set()

    def _warn(self, snapshot: ClockSnapshot) -> None:
        tone = self._warnings.check(snapshot, self._generation)
        # The clock with hands gives no warnings: it has its gong only.
        if tone and self.preferences.sound == "dgt" and not self._analog(snapshot):
            self.player.play(tone, self.preferences.volume)

    def _ticking(self, snapshot: ClockSnapshot) -> bool:
        """Whether the clock ticks: with hands, while it runs and no time is up."""
        running = snapshot.phase is Phase.RUNNING and snapshot.flag is None
        return running and self.preferences.tick and self._analog(snapshot)

    def _tick(self, snapshot: ClockSnapshot) -> None:
        """A tick with every step of the star, out of the speaker at the seat
        of the running clock."""
        if not self._ticking(snapshot):
            self._ticked = None
            return
        turn = snapshot.turn
        seconds = {side: dial_seconds(snapshot.settings, side, snapshot.side(side)) for side in Side}
        second = seconds[turn]
        before, self._ticked = self._ticked, (self._generation, seconds)
        # A press and a start begin no new second: the side goes on with what was
        # left of the one it was in, and ticks when that is full. That can be at
        # once, because a press counts from the moment of the touch. The gong
        # has the sound to itself.
        if before is None or before[0] != self._generation or before[1][turn] == second or self.player.busy:
            return
        seat = "left" if side_at(LEFT, self.preferences.white_left) is turn else "right"
        # Tick and tock take turns, each a little different.
        self.ticker.play(f"tick-{seat}-{second % 4 + 1}", self.preferences.volume)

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
        await self.table.close()
        await self.service.close()
        await self.preferences.close()
        await self.player.close()
        await self.ticker.close()

    async def _watch(self) -> None:
        """Send the views what changes by itself and sound the warnings."""
        loop = asyncio.get_running_loop()
        while True:
            try:
                self._wake.clear()
                snapshot = self.service.snapshot()
                self._warn(snapshot)
                self._tick(snapshot)
                self._publish()
                # Hands without figures move once a second, also in the last ten.
                tenths = self.preferences.digits or not self._analog(snapshot)
                waits = [self._warnings.wait_ns(snapshot), display_wait_ns(snapshot, tenths) if self._views else None]
                if self._ticking(snapshot):
                    waits.append(display_wait_ns(snapshot, tenths=False))
                held = self.service.held_ns()
                if held is not None:
                    waits = [held]  # it stands right before a flag: nothing changes until then
                if self._held_back:  # a page that fell silent no longer sets the hands
                    self._let_lever_go()
                if self._held_back:
                    left = [until - self.service.now_ns() for until in self._setting.values()]
                    waits += [wait for wait in left if wait > 0]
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
