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

"""A second chess clock for the tests, written the slow and obvious way.

It follows the same rules as ``chessclock.core`` but shares no code with it:
time passes one tick after the other, and every tick takes one tick off one
clock. The real clock calculates from moments instead. The tests let both
run through the same random games and expect the same state after every
step. A mistake in the calculation of the real clock shows up as a
difference; a rule that both got wrong does not, the tests of the single
rules are there for that.
"""

import copy
from typing import List, Optional, Tuple

from chessclock.settings import ClockSettings

#: Ticks in a second. A tick is a quarter of a second.
TICKS = 4

WHITE, BLACK = 0, 1


class TickClock:
    def __init__(self, settings: ClockSettings, first: int = WHITE) -> None:
        self.periods = settings.periods
        self.freeze = settings.freeze
        self.phase = "idle"
        self.turn = first
        self.main = [0, 0]
        self.delay = [0, 0]
        self.period = [0, 0]
        self.moves = [0, 0]
        # The number of moves of the game with which a side's period began.
        self.period_since = [0, 0]
        self.expired = [False, False]
        self.overtime = [0, 0]
        self.used = [0, 0]
        self.flag: Optional[int] = None
        self.period_flag: Optional[Tuple[int, int]] = None
        self.period_flag_age = 0
        self.flags_fell_at: List[Tuple[int, int]] = []  # (tick, side)
        self.zeros = 0  # how often a clock reached 0.00
        self.now = 0
        self.before: Optional["TickClock"] = None  # right before the last press, if it can be taken back
        for side in (WHITE, BLACK):
            first_period = self.periods[0]
            self.main[side] = first_period.time[side] * TICKS
            if first_period.method.value == "fischer":
                self.main[side] += first_period.bonus[side] * TICKS
        self._new_move(first)

    @property
    def period_moves(self) -> List[int]:
        """Moves of each side in its period, counted from the moves of the game."""
        return [self.moves[side] - self.period_since[side] for side in (WHITE, BLACK)]

    def _is_delay(self, side: int) -> bool:
        return self.periods[self.period[side]].method.value in ("delay", "us-delay")

    def _new_move(self, side: int) -> None:
        self.delay[side] = 0
        if self._is_delay(side) and not self.expired[side]:
            self.delay[side] = self.periods[self.period[side]].bonus[side] * TICKS

    # -- time ------------------------------------------------------------

    def look(self) -> None:
        """Let happen what is due at this very moment."""
        while self.phase == "running" and not self.expired[self.turn]:
            if self.main[self.turn] + self.delay[self.turn] > 0:
                break
            self._at_zero(self.turn)

    def tick(self) -> None:
        self.look()
        self.now += 1
        if self.phase != "running":
            return
        side = self.turn
        self.used[side] += 1
        if self.period_flag is not None:
            self.period_flag_age += 1
        if self.expired[side]:
            self.overtime[side] += 1
        elif self.delay[side] > 0:
            self.delay[side] -= 1
        else:
            self.main[side] -= 1
        self.look()

    def _at_zero(self, side: int) -> None:
        self.zeros += 1
        number = self.period[side]
        here = self.periods[number]
        is_last = number == len(self.periods) - 1
        if here.moves > 0 or is_last:
            self.expired[side] = True
            self.flags_fell_at.append((self.now, side))
            if self.flag is None:
                self.flag = side
                if self.freeze:
                    self.phase = "frozen"
            return
        there = self.periods[number + 1]
        other_kind = _kind(there) != _kind(here)
        for member in (side, 1 - side):
            if self.period[member] == number and not self.expired[member]:
                self.period[member] = number + 1
                self.period_since[member] = self.moves[member]
                self.main[member] += there.time[member] * TICKS
                if other_kind and _kind(there) == "fischer":
                    self.main[member] += there.bonus[member] * TICKS
                if other_kind and _kind(there) == "delay" and member == side:
                    self.delay[member] = there.bonus[member] * TICKS
        self.period_flag = (side, number)
        self.period_flag_age = 0

    # -- commands --------------------------------------------------------

    def start(self, first: Optional[int] = None) -> None:
        if self.phase != "idle":
            return
        if first is not None and first != self.turn:
            self.delay[self.turn] = 0
            self.turn = first
            self._new_move(first)
        self.phase = "running"

    def settle(self) -> None:
        """What a command does first: after something that the clock did by
        itself the last press cannot be taken back any more."""
        self.look()
        if self.before is not None and self.zeros != self.before.zeros:
            self.before = None

    def retract(self) -> None:
        if self.before is None:
            return
        before, now = self.before, self.now
        self.__dict__.update(before.__dict__)
        self.before = None
        while self.now < now:  # the time since then was the time of the side that pressed
            self.tick()

    def press(self, side: int) -> None:
        self.settle()
        if self.phase != "running" or side != self.turn:
            return
        self.before = None
        self.before = copy.deepcopy(self)
        self.moves[side] += 1
        if not self.expired[side]:
            while True:
                here = self.periods[self.period[side]]
                if here.moves == 0 or self.moves[side] < self.period_since[side] + here.moves:
                    break
                # The next period begins with the move after the last of this one.
                self.period_since[side] += here.moves
                self.period[side] += 1
                self.main[side] += self.periods[self.period[side]].time[side] * TICKS
            now_in = self.periods[self.period[side]]
            if _kind(now_in) == "fischer":
                self.main[side] += now_in.bonus[side] * TICKS
        self.delay[side] = 0
        self.turn = 1 - side
        self._new_move(self.turn)

    def pause(self) -> None:
        self.settle()
        if self.phase == "running":
            self.phase = "paused"
            self.before = None

    def resume(self) -> None:
        if self.phase == "paused":
            self.phase = "running"

    def set_time(self, side: int, ticks: int) -> None:
        self.settle()
        if self.phase == "running":
            return
        self.main[side] = ticks
        if self.expired[side] and self.main[side] + self.delay[side] > 0:
            self.expired[side] = False
            self.overtime[side] = 0
            if self.flag == side:
                self.flag = (1 - side) if self.expired[1 - side] else None
        if self.phase == "frozen" and self.flag is None:
            self.phase = "paused"

    def set_turn(self, side: int) -> None:
        self.settle()
        if self.phase == "running" or side == self.turn:
            return
        self.delay[self.turn] = 0
        self.turn = side
        self._new_move(side)

    def set_moves(self, side: int, moves: int) -> None:
        self.settle()
        if self.phase == "running":
            return
        # The period began with the same move of the game as before, and so
        # it ends with the same one.
        self.moves[side] = moves

    def set_period(self, side: int, number: int) -> None:
        self.settle()
        if self.phase == "running" or number == self.period[side]:
            return
        self.period[side] = number
        self.period_since[side] = self.moves[side]
        if side == self.turn:
            limit = self.periods[number].bonus[side] * TICKS if self._is_delay(side) else 0
            self.delay[side] = min(self.delay[side], limit)

    def pause_as_after_restart(self) -> None:
        self.settle()
        self.before = None
        if self.phase == "running":
            self.phase = "paused"


def _kind(period) -> str:
    return "delay" if period.method.value in ("delay", "us-delay") else period.method.value
