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


"""Shows live what the lever of the case tells the Raspberry Pi.

For checking the wiring and the adjusting screws of the sensors, in the folder
of PicoChess:

    venv/bin/python -m clockview.lever_check [en|de]

The lever has to be switched off in PicoChess meanwhile, because only one
program can read the pins. Ctrl+C ends it.
"""

from __future__ import annotations

import locale
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from clockview.lever import FAULT, MIDDLE, PINS, SETTLE_NS, Contacts, LeverError, Levels, Pins, position_of
from clockview.view import LEFT, RIGHT

TEXT: Dict[str, Dict[str, str]] = {
    "en": {
        "title": "Lever of the chess clock. Move it slowly and quickly, to both ends. Ctrl+C ends.",
        "pins": "Left: GPIO {0}, pin 29.  Right: GPIO {1}, pin 31.  Pressed is 0.",
        LEFT: "LEFT is down",
        RIGHT: "RIGHT is down",
        MIDDLE: "middle, or the cable is off",
        FAULT: "FAULT: both at once",
        "press": "press {0}",
        "travel": "{0:.0f} ms after the other end was released",
        "summary": "Presses: left {0}, right {1}.  Both at once: {2}.  Short pulses below {3} ms: {4}.",
        "hint_none": "Nothing was seen. Check 5 V, ground, the plug and which side of the magnet points to the sensor.",
        "hint_fault": "Both at once must not happen: check for a short circuit, or turn the sensors away from the magnets.",
        "hint_left": "Only the left sensor answered.",
        "hint_right": "Only the right sensor answered.",
        "hint_good": "Both sensors answer.",
        "error": "The lever cannot be read: {0}",
        "busy": "Switch the lever off in PicoChess first (chess clock, Sound & look).",
    },
    "de": {
        "title": "Wippe der Schachuhr. Langsam und schnell nach beiden Seiten kippen. Strg+C beendet.",
        "pins": "Links: GPIO {0}, Pin 29.  Rechts: GPIO {1}, Pin 31.  Gedrückt ist 0.",
        LEFT: "LINKS ist unten",
        RIGHT: "RECHTS ist unten",
        MIDDLE: "Mitte, oder das Kabel ist ab",
        FAULT: "FEHLER: beide zugleich",
        "press": "Druck {0}",
        "travel": "{0:.0f} ms nach dem Loslassen der anderen Seite",
        "summary": "Drücke: links {0}, rechts {1}.  Beide zugleich: {2}.  Kurze Impulse unter {3} ms: {4}.",
        "hint_none": "Es kam nichts an. 5 V, Masse, Stecker prüfen und welche Seite des Magneten zum Sensor zeigt.",
        "hint_fault": "Beide zugleich darf nicht vorkommen: auf Kurzschluss prüfen oder die Sensoren von den Magneten wegdrehen.",
        "hint_left": "Nur der linke Sensor hat sich gemeldet.",
        "hint_right": "Nur der rechte Sensor hat sich gemeldet.",
        "hint_good": "Beide Sensoren melden sich.",
        "error": "Die Wippe lässt sich nicht lesen: {0}",
        "busy": "Zuerst die Wippe in PicoChess ausschalten (Schachuhr, Ton & Aussehen).",
    },
}


class Check:
    """Counts and describes what the pins do."""

    def __init__(self, levels: Levels, language: str, say: Callable[[str], None]) -> None:
        self.contacts = Contacts(levels)
        self.presses = {LEFT: 0, RIGHT: 0}
        self.seen = {position_of(levels)}
        self.faults = 0
        self.pulses = 0
        self._text = TEXT[language]
        self._say = say
        self._start: Optional[int] = None
        self._released: Optional[int] = None
        self._told: Optional[Levels] = None

    def begin(self, now_ns: int) -> None:
        self._start = now_ns
        self._show(now_ns)

    def edge(self, moment_ns: int, levels: Levels) -> None:
        before, since = self.contacts.levels, self.contacts.since_ns
        if levels == before:
            return
        press = self.contacts.change(moment_ns, levels)
        if since is not None and moment_ns - since < SETTLE_NS:
            self.pulses += 1
            return
        if since is not None:
            self._held(before, since, press)
        if position_of(before) in (LEFT, RIGHT):
            self._released = moment_ns

    def rest(self, now_ns: int) -> None:
        """No edge has come for a while."""
        since = self.contacts.since_ns
        press = self.contacts.settle(now_ns)
        if since is not None and self.contacts.since_ns is None:
            self._held(self.contacts.levels, since, press)

    def _held(self, levels: Levels, since: int, press: Optional[Tuple[str, int]]) -> None:
        position = position_of(levels)
        self.seen.add(position)
        if position == FAULT:
            self.faults += 1
        if press is not None:
            self.presses[press[0]] += 1
        if levels != self._told or press is not None:
            self._show(since, press, levels)

    def _show(self, moment: int, press: Optional[Tuple[str, int]] = None, levels: Optional[Levels] = None) -> None:
        levels = levels or self.contacts.levels
        self._told = levels
        line = f"{(moment - (self._start or 0)) / 1e9:8.3f} s   L={levels[0]} R={levels[1]}   "
        line += self._text[position_of(levels)]
        if press is not None:
            line += "   " + self._text["press"].format(self.presses[press[0]])
            if self._released is not None:
                line += ", " + self._text["travel"].format((press[1] - self._released) / 1e6)
        self._say(line)

    def summary(self) -> List[str]:
        text = self._text
        if self.faults or FAULT in self.seen:
            hint = "hint_fault"
        elif {LEFT, RIGHT} <= self.seen:
            hint = "hint_good"
        elif LEFT in self.seen:
            hint = "hint_left"
        elif RIGHT in self.seen:
            hint = "hint_right"
        else:
            hint = "hint_none"
        counts = (self.presses[LEFT], self.presses[RIGHT], self.faults, SETTLE_NS // 1_000_000, self.pulses)
        return [text["summary"].format(*counts), text[hint]]


def watch(pins: Any, check: Check, now_ns: Callable[[], int] = time.monotonic_ns) -> None:
    """Until Ctrl+C."""
    check.begin(now_ns())
    while True:
        if pins.wait(SETTLE_NS / 1e9 if check.contacts.since_ns is not None else 1.0):
            edges, lost = pins.edges()
            for moment, pin, level in edges:
                left, right = check.contacts.levels
                check.edge(moment, (level, right) if pin == PINS[0] else (left, level))
            if lost:
                check.edge(now_ns(), pins.levels())
        else:
            check.rest(now_ns())


def main(arguments: Sequence[str]) -> int:
    language = arguments[0] if arguments else (locale.getlocale()[0] or "")[:2]
    if arguments and language not in TEXT:
        print(__doc__)
        return 2
    language = language if language in TEXT else "en"
    text = TEXT[language]
    try:
        pins = Pins.open()
    except LeverError as error:
        print(text["error"].format(error))
        if error.state == "busy":
            print(text["busy"])
        return 1
    print(text["title"])
    print(text["pins"].format(*PINS), flush=True)
    check = Check(pins.levels(), language, lambda line: print(line, flush=True))
    try:
        watch(pins, check)
    except KeyboardInterrupt:
        print()
    finally:
        pins.close()
    print("\n".join(check.summary()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
