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


"""Reading the lever of the case: two Hall sensors at GPIO 5 (left) and 6 (right).

``LeverPins`` waits for edges at the two pins inside the event loop, without a
thread. The kernel notes the moment of every edge on the clock of
``time.monotonic_ns``, and with this moment a press reaches the chess clock:
however busy PicoChess is, no player loses time by it.

Where there is no lever, no Raspberry Pi, no library or no permission,
``state`` says so and nothing else happens. The wiring is described in
``docs/chessclock.md``; ``python -m clockview.lever_check`` shows it live.
"""

from __future__ import annotations

import asyncio
import errno
import glob
import logging
import time
from typing import Any, Callable, List, Optional, Tuple

from clockview.rocker import Rocker
from clockview.view import LEFT, RIGHT

logger = logging.getLogger(__name__)

#: BCM numbers of the pins, left and right: pins 29 and 31 of the header.
PINS = (5, 6)
#: The chips behind the header of a Raspberry Pi: up to 3, 4, and 5. Their lines
#: are numbered like the pins. Other computers have other chips, whose lines 5
#: and 6 may be anything, and are left alone.
CHIP_LABELS = ("pinctrl-bcm2835", "pinctrl-bcm2711", "pinctrl-rp1")
CHIP_FILES = "/dev/gpiochip*"
#: A position counts when it has held this long. The press is still dated back
#: to the edge, so this costs the player nothing.
SETTLE_NS = 5_000_000
#: More edges in a second than any lever makes: a signal from elsewhere at the
#: pins. Reading it would cost the time of PicoChess, so the lever is given up.
FLOOD = 1000
#: When no position has held for so long, or more positions have come in one
#: second than any player makes, the signal is called restless: a loose contact,
#: a magnet too far away or a disturbance. Presses count as before.
UNREST_NS = 1_000_000_000
MANY_POSITIONS = 24
#: So long a restless signal has to be quiet before its position is shown again.
CALM_NS = 2_000_000_000
#: So many times at once the waiting edges are read; then the loop gets its turn.
READS = 4
#: So many edges wait in the kernel while PicoChess is busy.
BUFFER = 256

#: States besides ``LEFT`` and ``RIGHT``, which name the end that is down.
OFF, MIDDLE, FAULT, SHAKY = "off", "middle", "fault", "shaky"
NO_PINS, NO_LIBRARY, DENIED, BUSY = "no_pins", "no_library", "denied", "busy"
NOISE, FAILED = "noise", "failed"

Levels = Tuple[int, int]


class LeverError(Exception):
    """The pins cannot be read; ``state`` says why."""

    def __init__(self, state: str, reason: str) -> None:
        super().__init__(reason)
        self.state = state


def position_of(levels: Levels) -> str:
    """What two levels mean; pressed is 0."""
    left, right = levels
    if left and right:
        return MIDDLE  # or the cable is off
    if not left and not right:
        return FAULT
    return LEFT if not left else RIGHT


class Contacts:
    """Tells presses from the edges of the two pins, by their moments only."""

    def __init__(self, levels: Levels) -> None:
        self.levels = levels
        #: Since when the levels have stood without having been counted yet.
        self.since_ns: Optional[int] = None
        #: Since when no position has held, while ``since_ns`` is set.
        self.restless_ns = 0
        #: The end that was touched first since the last position that held, and
        #: when. A contact that bounces is dated to its beginning.
        self._touched: Optional[Tuple[str, int]] = None
        self._rocker = Rocker()
        self._rocker.levels(*levels)  # where the lever stands is not a press

    def change(self, moment_ns: int, levels: Levels) -> Optional[Tuple[str, int]]:
        """The levels became ``levels``. Returns the press that this ends: the
        position before it, when it had held long enough and was not noticed."""
        if levels == self.levels:
            return None
        press = self.settle(moment_ns)
        if self.since_ns is None:
            self.restless_ns = moment_ns
        self.levels, self.since_ns = levels, moment_ns
        end = position_of(levels)
        if end in (LEFT, RIGHT) and (self._touched is None or self._touched[0] != end):
            self._touched = (end, moment_ns)
        return press

    def settle(self, now_ns: int) -> Optional[Tuple[str, int]]:
        """The end that went down and when, once its position has held."""
        since = self.since_ns
        if since is None or now_ns - since < SETTLE_NS:
            return None
        self.since_ns = None
        touched, self._touched = self._touched, None
        end = self._rocker.levels(*self.levels)
        if end is None:
            return None
        return touched if touched is not None and touched[0] == end else (end, since)

    def hurry(self) -> Optional[Tuple[str, int]]:
        """The end that was touched, although its position has not held long
        enough yet: something is about to happen for which it matters whether
        the press came before. That it bounces afterwards is no second press."""
        touched, self._touched = self._touched, None
        if touched is None or self._rocker.levels(*((0, 1) if touched[0] == LEFT else (1, 0))) is None:
            return None
        return touched


class Pins:
    """The two input lines, as the kernel gives them to this program."""

    def __init__(self, request: Any) -> None:
        self._request = request
        self._number = 0

    @classmethod
    def open(cls) -> "Pins":
        """Take the lines. Raises ``LeverError``."""
        try:
            import gpiod  # type: ignore
            from gpiod.line import Bias, Clock, Direction, Edge  # type: ignore
        except ImportError as error:
            raise LeverError(NO_LIBRARY, f"the library gpiod is not installed ({error})") from None
        settings = gpiod.LineSettings(
            direction=Direction.INPUT,
            edge_detection=Edge.BOTH,
            bias=Bias.PULL_UP,  # nothing connected reads as "not pressed"
            event_clock=Clock.MONOTONIC,
        )
        denied: Optional[OSError] = None
        for path in sorted(glob.glob(CHIP_FILES)):
            try:
                with gpiod.Chip(path) as chip:
                    if chip.get_info().label not in CHIP_LABELS:
                        continue
                    return cls(
                        chip.request_lines({PINS: settings}, consumer="picochess-lever", event_buffer_size=BUFFER)
                    )
            except PermissionError as error:
                denied = error
            except OSError as error:
                if error.errno == errno.EBUSY:
                    raise LeverError(BUSY, "another program uses GPIO 5 or 6") from None
                raise LeverError(FAILED, f"{path}: {error}") from None
        if denied is not None:
            raise LeverError(DENIED, f"no permission, the user has to be in the group gpio ({denied})")
        raise LeverError(NO_PINS, "this computer has no GPIO header of a Raspberry Pi")

    def fileno(self) -> int:
        return self._request.fd

    def levels(self) -> Levels:
        left, right = self._request.get_values(list(PINS))
        return int(left.value), int(right.value)

    def wait(self, seconds: float) -> bool:
        """Whether edges are there to be read, at the latest after ``seconds``."""
        return self._request.wait_edge_events(seconds)

    def edges(self) -> Tuple[List[Tuple[int, int, int]], bool]:
        """The edges that wait, as (moment, pin, new level), and whether some
        before them were lost because too many had come."""
        found, lost = [], False
        for event in self._request.read_edge_events():
            # The kernel numbers the edges of the request from 1.
            lost = lost or event.global_seqno != self._number + 1
            self._number = event.global_seqno
            rising = event.event_type is event.Type.RISING_EDGE
            found.append((event.timestamp_ns, event.line_offset, int(rising)))
        return found, lost

    def close(self) -> None:
        self._request.release()


class LeverPins:
    """Reads the lever while it is switched on.

    ``pressed(end, moment_ns)`` is called when an end went down, ``changed()``
    when ``state`` is another one. Both are called in the event loop.
    """

    def __init__(
        self,
        pressed: Callable[[str, int], None],
        changed: Callable[[], None],
        open_pins: Callable[[], Any] = Pins.open,
        now_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self.state = OFF
        self._pressed = pressed
        self._changed = changed
        self._open = open_pins
        self._now_ns = now_ns
        self._pins: Any = None
        self._contacts = Contacts((1, 1))
        self._alarm: Optional[asyncio.TimerHandle] = None
        self._warned = False
        self._second_ns = 0
        self._edges = 0
        self._positions = 0  # how many came in this second
        self._position = OFF  # the last one that held
        self._calm_ns = 0  # until then the signal counts as restless

    def start(self) -> None:
        """Take the pins. Never raises: ``state`` says what is wrong."""
        if self._pins is not None:
            return
        try:
            self._pins = self._open()
            self._contacts = Contacts(self._pins.levels())
            self._warned, self._edges, self._positions, self._calm_ns = False, 0, 0, 0
            self._position = position_of(self._contacts.levels)
            asyncio.get_running_loop().add_reader(self._pins.fileno(), self._read)
        except LeverError as error:
            logger.warning("the lever of the clock cannot be read: %s", error)
            self._give_up(error.state)
        except Exception:  # PicoChess plays without it
            logger.exception("the lever of the clock cannot be read")
            self._give_up(FAILED)
        else:
            logger.info("the lever of the clock is read at GPIO %d and %d", *PINS)
            self._set_state(position_of(self._contacts.levels))

    def stop(self) -> None:
        self._give_up(OFF)

    def _give_up(self, state: str) -> None:
        self._alarm_off()
        pins, self._pins = self._pins, None
        if pins is not None:
            try:
                asyncio.get_running_loop().remove_reader(pins.fileno())
                pins.close()
            except Exception:
                logger.exception("the pins of the lever could not be given back")
        self._set_state(state)

    def _set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self._changed()

    def catch_up(self) -> None:
        """Report now what the lever did up to this moment. To be called before
        anything that a press may have come before: a pause, a correction, the
        end of a time. The press then counts in the state it was made in."""
        if self._pins is not None:
            self._read()
            if self._pins is not None:
                self._report(self._contacts.hurry())

    def _read(self) -> None:
        """Edges have come, or a position may have held long enough."""
        self._alarm_off()
        try:
            for _ in range(READS):
                if self._pins is None or not self._pins.wait(0):
                    break
                self._take(*self._pins.edges())
            else:
                self._alarm = asyncio.get_running_loop().call_later(0, self._read)
                return  # there may be more, but the loop has other work as well
            if self._pins is not None:
                self._report(self._contacts.settle(self._now_ns()))
            if self._pins is None:  # switched off meanwhile
                return
            now, since = self._now_ns(), self._contacts.since_ns
            if since is None:
                self._show(position_of(self._contacts.levels), now)
                again = self._calm_ns if self._calm_ns > now else None
            else:
                if now - self._contacts.restless_ns >= UNREST_NS:
                    self._restless(now)
                again = since + SETTLE_NS
            if again is not None:
                wait = max(0, again - now) / 1_000_000_000
                self._alarm = asyncio.get_running_loop().call_later(wait, self._read)
        except Exception:
            # Left in place, a broken file would call here without end.
            logger.exception("the lever of the clock can no longer be read")
            self._give_up(FAILED)

    def _show(self, position: str, now: int) -> None:
        """A position holds: tell it, unless the signal has been restless until just now."""
        if position != self._position:
            self._position = position
            self._new_second(now)
            self._positions += 1
            if self._positions > MANY_POSITIONS:
                self._restless(now)
        if now >= self._calm_ns:
            self._set_state(position)

    def _restless(self, now: int) -> None:
        if self.state != SHAKY:
            logger.warning("the lever of the clock: the signal at GPIO %d or %d does not come to rest", *PINS)
        self._calm_ns = now + CALM_NS
        self._set_state(SHAKY)

    def _new_second(self, now: int) -> None:
        if now - self._second_ns >= 1_000_000_000:
            self._second_ns, self._edges, self._positions = now, 0, 0

    def _take(self, edges: List[Tuple[int, int, int]], lost: bool) -> None:
        self._new_second(self._now_ns())
        self._edges += len(edges)
        if self._edges > FLOOD:
            logger.error("the lever of the clock: a fast signal at GPIO %d or %d, the pins are left alone", *PINS)
            self._give_up(NOISE)
            return
        for moment, pin, level in edges:
            left, right = self._contacts.levels
            self._report(self._contacts.change(moment, (level, right) if pin == PINS[0] else (left, level)))
        if lost and self._pins is not None:
            if not self._warned:
                self._warned = True
                logger.warning("the lever of the clock: edges are missing or came in another order (said once)")
            self._report(self._contacts.change(self._now_ns(), self._pins.levels()))

    def _alarm_off(self) -> None:
        if self._alarm is not None:
            self._alarm.cancel()
            self._alarm = None

    def _report(self, press: Optional[Tuple[str, int]]) -> None:
        if press is not None:
            try:
                self._pressed(*press)
            except Exception:  # one press that fails must not end the reading
                logger.exception("a press of the lever failed")
