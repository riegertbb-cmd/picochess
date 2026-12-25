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

"""The lever of the case: two Hall sensors, pressed is 0.

This is the logic only. ``clockview/lever.py`` reads the pins and calls
``Rocker.levels`` for every position that has held; an end it returns goes to
``ClockController.rocker``.
"""

from __future__ import annotations

from typing import Optional

from clockview.view import LEFT, RIGHT


class Rocker:
    """Turns the two levels into "this end went down".

    Both 1 is the middle position or a cable that is off, both 0 a fault; in
    neither case anything is reported, and the end that was down last stays
    known, so that a lever that only trembles does not press twice.
    """

    def __init__(self) -> None:
        self._down: Optional[str] = None

    def levels(self, left: int, right: int) -> Optional[str]:
        if bool(left) == bool(right):
            return None
        down = LEFT if not left else RIGHT
        before, self._down = self._down, down
        # The first end that is seen down is where the lever stands, not a press:
        # also when the cable is plugged in only after the start.
        return None if before in (None, down) else down
