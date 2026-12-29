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

"""Ready-made settings: those of the DGT 3000 and those PicoChess offers.

The numbers and values of the DGT 3000 are from its manual (version 1.0,
July 2014). Left out on purpose: 19 (Canadian byo-yomi), 20 (byo-yomi, to
come later), 21 (Scrabble) and 25 (clock driven by a computer).

On the DGT 3000 every period of a preset ends when a clock reaches 0.00,
and so it is here. In presets 13 and 14 the bonus counts from the first
move in all periods, as the long manual says.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from chessclock.settings import ClockSettings, Method, Period, Side, simple

MINUTE = 60
HOUR = 3600

#: Groups a list of settings is sorted into, in the order they are shown.
GROUPS = ("blitz", "rapid", "classical")

GROUP_NAMES = {
    "en": {"blitz": "Blitz", "rapid": "Rapid", "classical": "Tournament"},
    "de": {"blitz": "Blitz", "rapid": "Schnellschach", "classical": "Turnier"},
    "nl": {"blitz": "Blitz", "rapid": "Rapid", "classical": "Toernooi"},
    "fr": {"blitz": "Blitz", "rapid": "Rapide", "classical": "Tournoi"},
    "es": {"blitz": "Blitz", "rapid": "Rápidas", "classical": "Torneo"},
    "it": {"blitz": "Blitz", "rapid": "Rapid", "classical": "Torneo"},
}

METHOD_NAMES = {
    "en": {Method.TIME: "Time", Method.FISCHER: "Fischer", Method.DELAY: "Delay", Method.US_DELAY: "US delay"},
    "de": {Method.TIME: "Zeit", Method.FISCHER: "Fischer", Method.DELAY: "Aufschub", Method.US_DELAY: "US-Aufschub"},
    "nl": {
        Method.TIME: "Tijd",
        Method.FISCHER: "Fischer",
        Method.DELAY: "Uitstel",
        Method.US_DELAY: "US-uitstel",
    },
    "fr": {
        Method.TIME: "Temps",
        Method.FISCHER: "Fischer",
        Method.DELAY: "Délai",
        Method.US_DELAY: "Délai US",
    },
    "es": {
        Method.TIME: "Tiempo",
        Method.FISCHER: "Fischer",
        Method.DELAY: "Retardo",
        Method.US_DELAY: "Retardo EE. UU.",
    },
    "it": {
        Method.TIME: "Tempo",
        Method.FISCHER: "Fischer",
        Method.DELAY: "Ritardo",
        Method.US_DELAY: "Ritardo USA",
    },
}

_WORDS = {
    "en": {"move": "per move", "delay": "delay", "moves": "moves", "then": "then"},
    "de": {"move": "pro Zug", "delay": "Aufschub", "moves": "Züge", "then": "dann"},
    "nl": {"move": "per zet", "delay": "uitstel", "moves": "zetten", "then": "daarna"},
    "fr": {"move": "par coup", "delay": "délai", "moves": "coups", "then": "puis"},
    "es": {"move": "por jugada", "delay": "retardo", "moves": "jugadas", "then": "luego"},
    "it": {"move": "per mossa", "delay": "ritardo", "moves": "mosse", "then": "poi"},
}


@dataclass(frozen=True)
class Preset:
    """A setting with what a list needs to show it."""

    key: str  # stays the same for good: "dgt-10", "pico-fischer-5-3"
    settings: ClockSettings
    dgt_number: Optional[int] = None  # option number on the DGT 3000

    @property
    def group(self) -> str:
        return group_of(self.settings)

    def label(self, language: str = "en") -> str:
        return describe(self.settings, language)


def _dgt(number: int, method: Method, *times: int, bonus: int = 0) -> Preset:
    return Preset(f"dgt-{number:02d}", simple(method, *times, bonus=bonus, name=f"DGT 3000 {number:02d}"), number)


DGT_3000_PRESETS: Tuple[Preset, ...] = (
    _dgt(1, Method.TIME, 5 * MINUTE),
    _dgt(2, Method.TIME, 10 * MINUTE),
    _dgt(3, Method.TIME, 25 * MINUTE),
    _dgt(4, Method.TIME, 1 * HOUR),
    _dgt(5, Method.TIME, 2 * HOUR),
    _dgt(6, Method.TIME, 2 * HOUR, 30 * MINUTE),
    _dgt(7, Method.TIME, 2 * HOUR, 1 * HOUR),
    _dgt(8, Method.TIME, 2 * HOUR, 1 * HOUR, 30 * MINUTE),
    _dgt(9, Method.TIME, 2 * HOUR, 1 * HOUR, 1 * HOUR),
    _dgt(10, Method.FISCHER, 3 * MINUTE, bonus=2),
    _dgt(11, Method.FISCHER, 25 * MINUTE, bonus=10),
    _dgt(12, Method.FISCHER, 90 * MINUTE, bonus=30),
    _dgt(13, Method.FISCHER, 90 * MINUTE, 30 * MINUTE, bonus=30),
    _dgt(14, Method.FISCHER, 100 * MINUTE, 50 * MINUTE, 15 * MINUTE, bonus=30),
    _dgt(15, Method.DELAY, 25 * MINUTE, bonus=10),
    _dgt(16, Method.DELAY, 115 * MINUTE, bonus=5),
    _dgt(17, Method.DELAY, 2 * HOUR, 15 * MINUTE, bonus=30),
    _dgt(18, Method.DELAY, 2 * HOUR, 1 * HOUR, 15 * MINUTE, bonus=30),
    _dgt(22, Method.US_DELAY, 5 * MINUTE, bonus=2),
    _dgt(23, Method.US_DELAY, 25 * MINUTE, bonus=5),
    _dgt(24, Method.US_DELAY, 115 * MINUTE, 1 * HOUR, bonus=5),
)


def _pico(method: Method, minutes: int, bonus: int = 0) -> Preset:
    key = f"pico-{method.value}-{minutes}" + (f"-{bonus}" if bonus else "")
    return Preset(key, simple(method, minutes * MINUTE, bonus=bonus))


#: Times of the PicoChess menu that the DGT 3000 does not have ready.
PICOCHESS_PRESETS: Tuple[Preset, ...] = (
    _pico(Method.TIME, 1),
    _pico(Method.TIME, 3),
    _pico(Method.TIME, 15),
    _pico(Method.TIME, 30),
    _pico(Method.TIME, 90),
    _pico(Method.FISCHER, 1, 1),
    _pico(Method.FISCHER, 5, 3),
    _pico(Method.FISCHER, 10, 5),
    _pico(Method.FISCHER, 15, 10),
    _pico(Method.FISCHER, 30, 15),
    _pico(Method.FISCHER, 60, 20),
)

ALL_PRESETS: Tuple[Preset, ...] = DGT_3000_PRESETS + PICOCHESS_PRESETS

_BY_KEY: Dict[str, Preset] = {preset.key: preset for preset in ALL_PRESETS}


def preset(key: str) -> Preset:
    """The preset with this key. Raises ``KeyError`` for an unknown one."""
    return _BY_KEY[key]


def dgt_preset(number: int) -> Preset:
    """The preset with this option number of the DGT 3000."""
    return _BY_KEY[f"dgt-{number:02d}"]


def by_group() -> Dict[str, List[Preset]]:
    """All presets sorted into ``GROUPS``, shortest game first."""
    groups: Dict[str, List[Preset]] = {group: [] for group in GROUPS}
    for item in ALL_PRESETS:
        groups[item.group].append(item)
    for members in groups.values():
        members.sort(key=lambda item: (_game_seconds(item.settings), item.key))
    return groups


def handicap(white_seconds: int, black_seconds: int, method: Method = Method.TIME, bonus: int = 0) -> ClockSettings:
    """A game in which the two sides get different times."""
    return ClockSettings((Period(method, (white_seconds, black_seconds), (bonus, bonus)),))


def _game_seconds(settings: ClockSettings) -> int:
    """Time of the longer side for a game of 60 moves, as FIDE counts it."""
    total = 0
    for side in Side:
        seconds = sum(period.time[side] for period in settings.periods)
        seconds += 60 * settings.periods[0].bonus[side]
        total = max(total, seconds)
    return total


def group_of(settings: ClockSettings) -> str:
    """Blitz up to 10 minutes, rapid below 60 minutes, else classical."""
    seconds = _game_seconds(settings)
    if seconds <= 10 * MINUTE:
        return "blitz"
    if seconds < 60 * MINUTE:
        return "rapid"
    return "classical"


def duration(seconds: int) -> str:
    """A time for lists: "5 min", "1 h 30", "2 h", "30 s", "2 min 30 s"."""
    hours, rest = divmod(seconds, HOUR)
    minutes, secs = divmod(rest, MINUTE)
    if hours:
        text = f"{hours} h"
        if minutes or secs:
            text += f" {minutes:02d}"
        if secs:
            text += f":{secs:02d}"
        return text
    if minutes and secs:
        return f"{minutes} min {secs} s"
    if minutes:
        return f"{minutes} min"
    return f"{secs} s"


def _sides(pair: Tuple[int, int]) -> str:
    if pair[0] == pair[1]:
        return duration(pair[0])
    return f"{duration(pair[0])} / {duration(pair[1])}"


def describe(settings: ClockSettings, language: str = "en") -> str:
    """A setting in plain words, for example "Blitz 3 min + 2 s per move"."""
    words = _WORDS.get(language, _WORDS["en"])
    groups = GROUP_NAMES.get(language, GROUP_NAMES["en"])
    parts = []
    for period in settings.periods:
        part = _sides(period.time)
        if period.moves:
            part = f"{period.moves} {words['moves']} {part}"
        parts.append(part)
    text = f"{groups[group_of(settings)]} " + f", {words['then']} ".join(parts)
    bonuses = {(period.method.kind, period.bonus) for period in settings.periods if period.method is not Method.TIME}
    methods = {period.method.kind for period in settings.periods}
    if len(bonuses) == 1 and len(methods) == 1:
        kind, bonus = next(iter(bonuses))
        if bonus != (0, 0):
            text += f" + {_sides(bonus)} " + (words["move"] if kind == "fischer" else words["delay"])
    elif bonuses:
        names = METHOD_NAMES.get(language, METHOD_NAMES["en"])
        text += " (" + ", ".join(
            names[period.method] + (f" {_sides(period.bonus)}" if period.bonus != (0, 0) else "")
            for period in settings.periods
        ) + ")"
    return text
