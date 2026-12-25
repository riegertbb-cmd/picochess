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

"""A chess clock for two players, as a replacement for a clock on the table.

``chessclock.core`` calculates the times, ``chessclock.settings`` describes
what a clock is set to. See ``docs/chessclock.md``.
"""

from chessclock.core import ChessClock, ClockEvent, ClockSnapshot, EventKind, Phase, SideSnapshot
from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Period, Side, simple

__all__ = [
    "ChessClock",
    "ClockEvent",
    "ClockSettings",
    "ClockSnapshot",
    "EventKind",
    "Method",
    "NS_PER_SECOND",
    "Period",
    "Phase",
    "Side",
    "SideSnapshot",
    "simple",
]
