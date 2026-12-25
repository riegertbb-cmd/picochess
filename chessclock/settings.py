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

"""What a chess clock is set to: methods, periods and the two sides.

Settings are given in whole seconds and never change once they exist. The
running clock (``chessclock.core``) counts in nanoseconds.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

NS_PER_SECOND = 1_000_000_000

#: Longest time of one period and longest bonus, in seconds (99:59:59).
MAX_SECONDS = 100 * 3600 - 1
#: The DGT 3000 has four periods; a few more cost nothing here.
MAX_PERIODS = 8
#: Largest number of moves after which a period can end.
MAX_MOVES = 999


class Side(enum.IntEnum):
    """One of the two players. The value is the index into every pair."""

    WHITE = 0
    BLACK = 1

    @property
    def other(self) -> "Side":
        return Side(1 - self.value)

    @property
    def chess_color(self) -> bool:
        """The colour as python-chess names it (``chess.WHITE`` is True)."""
        return self is Side.WHITE

    @classmethod
    def from_chess(cls, color: bool) -> "Side":
        return cls.WHITE if color else cls.BLACK


class Method(enum.Enum):
    """How a period counts, named as on the DGT 3000."""

    TIME = "time"  # the time only runs down
    FISCHER = "fischer"  # every move brings a bonus, which can be saved up
    DELAY = "delay"  # Bronstein: the delay of a move is lost when not used
    US_DELAY = "us-delay"  # counts like DELAY, the delay is shown on its own

    @property
    def is_delay(self) -> bool:
        return self in (Method.DELAY, Method.US_DELAY)

    @property
    def kind(self) -> str:
        """DELAY and US_DELAY count the same and are one kind."""
        return "delay" if self.is_delay else self.value

    @property
    def default_freeze(self) -> bool:
        """The factory setting of the DGT 3000 for "freeze"."""
        return self in (Method.FISCHER, Method.DELAY)


def _pair(value: Any, what: str) -> Tuple[int, int]:
    """Turn one number or a pair of numbers into a checked pair of seconds."""
    if isinstance(value, bool):
        raise ValueError(f"{what}: {value!r} is not a number of seconds")
    if isinstance(value, int):
        pair: Tuple[Any, ...] = (value, value)
    else:
        try:
            pair = tuple(value)
        except TypeError:
            raise ValueError(f"{what}: {value!r} is not a number of seconds") from None
    if len(pair) != 2:
        raise ValueError(f"{what}: one value or one for each side is needed, got {value!r}")
    for seconds in pair:
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            raise ValueError(f"{what}: {seconds!r} is not a whole number of seconds")
        if not 0 <= seconds <= MAX_SECONDS:
            raise ValueError(f"{what}: {seconds} is outside 0..{MAX_SECONDS} seconds")
    return (pair[0], pair[1])


@dataclass(frozen=True)
class Period:
    """One period of a game.

    ``time`` is what each side gets when it enters the period, ``bonus`` the
    increment (FISCHER) or the delay (DELAY, US_DELAY) of each move. Both are
    pairs in seconds, White first, so that the sides can differ.

    ``moves`` says when the period ends. 0: when a clock reaches 0.00, and
    then for both sides, as on the DGT 3000. A number: for each side by itself
    when it has made that many moves in this period. The last period of a
    setting has no end, its ``moves`` is 0.
    """

    method: Method
    time: Tuple[int, int]
    bonus: Tuple[int, int] = (0, 0)
    moves: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.method, Method):
            raise ValueError(f"{self.method!r} is not a method")
        object.__setattr__(self, "time", _pair(self.time, "time"))
        object.__setattr__(self, "bonus", _pair(self.bonus, "bonus"))
        if self.method is Method.TIME and self.bonus != (0, 0):
            raise ValueError("a TIME period has no bonus")
        if isinstance(self.moves, bool) or not isinstance(self.moves, int):
            raise ValueError(f"moves: {self.moves!r} is not a whole number")
        if not 0 <= self.moves <= MAX_MOVES:
            raise ValueError(f"moves: {self.moves} is outside 0..{MAX_MOVES}")

    def swapped(self) -> "Period":
        return Period(self.method, (self.time[1], self.time[0]), (self.bonus[1], self.bonus[0]), self.moves)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "method": self.method.value,
            "time": list(self.time),
            "bonus": list(self.bonus),
            "moves": self.moves,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Period":
        if not isinstance(data, dict):
            raise ValueError("a period has to be a table of values")
        try:
            method = Method(data["method"])
            return cls(method, data["time"], data.get("bonus", 0), data.get("moves", 0))
        except KeyError as missing:
            raise ValueError(f"a period lacks {missing}") from None


@dataclass(frozen=True)
class ClockSettings:
    """A complete setting of the clock: one to ``MAX_PERIODS`` periods.

    ``freeze``: when the first flag falls in earnest, the clock stops for good
    and takes no more presses. Without it the other side's time goes on.
    ``None`` asks for the factory setting of the DGT 3000, which depends on
    the method of the first period.

    ``name`` is free text for lists and logs and has no effect.
    """

    periods: Tuple[Period, ...]
    freeze: Optional[bool] = None
    name: str = ""

    def __post_init__(self) -> None:
        periods = tuple(self.periods)
        object.__setattr__(self, "periods", periods)
        if not 1 <= len(periods) <= MAX_PERIODS:
            raise ValueError(f"a setting has 1 to {MAX_PERIODS} periods, not {len(periods)}")
        for period in periods:
            if not isinstance(period, Period):
                raise ValueError(f"{period!r} is not a period")
        if periods[-1].moves != 0:
            raise ValueError("the last period cannot end after a number of moves")
        first = periods[0]
        for side in Side:
            if first.time[side] + first.bonus[side] == 0:
                raise ValueError(f"{side.name.lower()} would start without any time")
        if self.freeze is None:
            object.__setattr__(self, "freeze", first.method.default_freeze)
        elif not isinstance(self.freeze, bool):
            raise ValueError(f"freeze: {self.freeze!r} is neither on nor off")
        if not isinstance(self.name, str):
            raise ValueError("the name has to be text")

    def swapped(self) -> "ClockSettings":
        """The same setting with the two sides exchanged."""
        return ClockSettings(tuple(p.swapped() for p in self.periods), self.freeze, self.name)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "periods": [period.to_dict() for period in self.periods],
            "freeze": self.freeze,
            "name": self.name,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ClockSettings":
        if not isinstance(data, dict):
            raise ValueError("a setting has to be a table of values")
        periods = data.get("periods")
        if not isinstance(periods, list):
            raise ValueError("a setting needs a list of periods")
        return cls(
            tuple(Period.from_dict(period) for period in periods),
            data.get("freeze"),
            data.get("name", ""),
        )


def simple(method: Method, *times: Any, bonus: Any = 0, freeze: Optional[bool] = None, name: str = "") -> ClockSettings:
    """A setting whose periods all use one method and end at 0.00.

    ``simple(Method.FISCHER, 5400, 1800, bonus=30)`` is 1 h 30 + 30 min with
    30 s for every move. A time or the bonus may be a pair, White first.
    """
    if not times:
        raise ValueError("at least one time is needed")
    return ClockSettings(tuple(Period(method, time, bonus) for time in times), freeze, name)
