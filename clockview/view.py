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

"""What the page shows, worked out from a snapshot of the clock.

The page gets finished strings and only draws them. ``display_wait_ns`` says
when the next string changes, so that nothing is sent more often than needed.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from chessclock.core import ClockSnapshot, Phase, SideSnapshot
from chessclock.presets import describe
from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Side

TENTH_NS = NS_PER_SECOND // 10
#: Up to this a time is shown with tenths (from 9.9 down).
TENTHS_BELOW_NS = 10 * NS_PER_SECOND
#: How long the DGT 3000 shows that a period ran out at 0.00, in running time.
PERIOD_FLAG_NS = 5 * 60 * NS_PER_SECOND

HOUR = 3600
#: Where the hour hand stands when the first time is up.
SIX_OCLOCK = 6 * HOUR

LEFT, RIGHT = "left", "right"
POSITIONS = (LEFT, RIGHT)


def side_at(position: str, white_left: bool) -> Side:
    """The colour that sits at a position of the display."""
    if position not in POSITIONS:
        raise ValueError(f"{position!r} is not a position")
    return Side.WHITE if (position == LEFT) == white_left else Side.BLACK


def format_time(ns: int) -> str:
    """A remaining time, rounded up: 0:00 is shown only when nothing is left."""
    if ns <= 0:
        return "0:00"
    tenths = -(-ns // TENTH_NS)
    if ns < TENTHS_BELOW_NS and tenths < 100:
        return f"{tenths // 10}.{tenths % 10}"
    seconds = -(-ns // NS_PER_SECOND)
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def format_overtime(ns: int) -> str:
    minutes, seconds = divmod(ns // NS_PER_SECOND, 60)
    return f"+{minutes}:{seconds:02d}"


def display_wait_ns(snapshot: ClockSnapshot, tenths: bool = True) -> Optional[int]:
    """Nanoseconds until what is shown changes by itself, or None. Without
    ``tenths`` only whole seconds are shown, as by hands."""
    if snapshot.phase is not Phase.RUNNING:
        return None
    side = snapshot.side(snapshot.turn)
    if side.expired:
        return NS_PER_SECOND - side.overtime_ns % NS_PER_SECOND
    # With US delay the delay and the main time are shown on their own.
    if snapshot.settings.periods[side.period].method is Method.US_DELAY and side.delay_ns:
        left = side.delay_ns
    else:
        left = side.display_ns
    step = TENTH_NS if tenths and left <= TENTHS_BELOW_NS else NS_PER_SECOND
    return left % step or step


def suits_analog(settings: ClockSettings) -> bool:
    """Whether the classic clock with hands can show this setting: fixed times
    only, and every control a whole number of hours after the one before, as
    a flag falls at the full hour only."""
    return all(period.method is Method.TIME and not period.moves for period in settings.periods) and all(
        seconds % HOUR == 0 for period in settings.periods[1:] for seconds in period.time
    )


def dial_seconds(settings: ClockSettings, side: Side, state: SideSnapshot) -> int:
    """What the dial of a side shows, in seconds after 12 o'clock (below 0:
    before it). The first time is up at 6 o'clock. A further period does not
    move the hands: its end lies that much later on the dial. After the last
    one the hands go on."""
    periods = settings.periods
    later = sum(period.time[side] for period in periods[1:][: state.period])
    # Rounded up as the remaining time is: 6 o'clock only when nothing is left.
    remaining = -(-state.main_ns // NS_PER_SECOND)
    return SIX_OCLOCK + later - remaining + state.overtime_ns // NS_PER_SECOND


def passed_control(settings: ClockSettings, side: Side, state: SideSnapshot) -> bool:
    """Whether the hands stand at or beyond the control that was passed last.
    Time given back afterwards moves them before it again."""
    periods = settings.periods
    control = SIX_OCLOCK + sum(period.time[side] for period in periods[1:][: max(state.period - 1, 0)])
    return dial_seconds(settings, side, state) >= control


def view_of(snapshot: ClockSnapshot, white_left: bool, language: str) -> Dict[str, Any]:
    """The clock as plain values for the page."""
    periods = snapshot.settings.periods
    sides = {}
    for position in POSITIONS:
        side_name = side_at(position, white_left)
        side = snapshot.side(side_name)
        us_delay = periods[side.period].method is Method.US_DELAY
        flagged = snapshot.flag is side_name
        period_flag = (
            snapshot.period_flag is not None
            and snapshot.period_flag[0] is side_name
            and snapshot.period_flag_age_ns < PERIOD_FLAG_NS
        )
        text = format_time(side.main_ns if us_delay else side.display_ns)
        sides[position] = {
            "color": side_name.name.lower(),
            "time": text,
            "delay": format_time(side.delay_ns) if us_delay and side.delay_ns else "",
            "to_move": snapshot.turn is side_name,
            "low": not side.expired and "." in text,  # tenths: the last ten seconds
            "expired": side.expired,
            "flag": "fallen" if flagged else ("period" if period_flag else ""),
            "over": format_overtime(side.overtime_ns) if side.expired and side.overtime_ns >= NS_PER_SECOND else "",
            "moves": side.moves,
            "seen": f"{snapshot.phase.value}-{side.moves}",
            "period": f"{side.period + 1}/{len(periods)}" if len(periods) > 1 else "",
            "dial": dial_seconds(snapshot.settings, side_name, side),
            "left_s": -(-side.main_ns // NS_PER_SECOND),
            "over_s": side.overtime_ns // NS_PER_SECOND,
            "passed": passed_control(snapshot.settings, side_name, side),
        }
    return {
        "phase": snapshot.phase.value,
        "restored": snapshot.restored,
        "freeze": bool(snapshot.settings.freeze),
        "setting": describe(snapshot.settings, language),
        "periods": len(periods),
        "suits_analog": suits_analog(snapshot.settings),
        "sides": sides,
    }
