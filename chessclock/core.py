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

"""The chess clock itself: the one place where time is calculated.

``ChessClock`` reads no clock and starts no timer. Every command is given the
moment it happens at, in nanoseconds of a clock that never goes back
(``time.monotonic_ns()``), and the state is worked out from the last command
and the time that has passed since. Because of that

* nothing adds up: a press stops one side and starts the other at the same
  nanosecond, however late the program gets round to it, and whole numbers
  have no rounding;
* everything the clock does by itself (a period that ends, a flag that falls)
  happens at its exact moment, even when nobody looked at the clock then;
* reading (``snapshot``) changes nothing, so any number of views show the same
  state;
* a test can let hours pass in no time.

The rules, as on the DGT 3000 unless said otherwise:

* The time of a side is up when it reaches 0, not after it. A press at that
  very nanosecond comes too late.
* A period with ``moves == 0`` ends when a clock in it reaches 0.00. Then every
  side that is in this period gets the time of the next one. The side that
  reached 0.00 is remembered (``period_flag``); the clock does not check the
  number of moves.
* A period with ``moves > 0`` ends for each side by itself when it has made
  that many moves in it. Reaching 0.00 before that is the end of the time.
* The time is up for good in the last period, or in a period that ends after
  a number of moves. The first side this happens to gets the flag, a second
  one gets none. With "freeze" the clock then stops and takes nothing but a
  correction or a new game. Without it the game can go on: the side at 0.00
  stays there and the time it goes over is counted (``overtime_ns``).
* FISCHER: the bonus of the first move is there from the beginning, the bonus
  of every further move is added when the move before it is completed.
* DELAY and US_DELAY count the same: a move first uses up its delay, then the
  main time. What is left of a delay is lost with the press. The two differ
  in the display only, which gets main time and delay separately.
* The clock never decides a game. It shows what happened to the times.

A side that enters a FISCHER period because a clock reached 0.00, coming from
another kind of period, gets the bonus for its next move with the time of the
period, as the manual of the DGT 3000 says. Assumptions where that manual is
silent (they only matter for own settings): a delay period entered the same
way gives the side on the move the delay for the move under way, and a side
that reaches 0.00 before it has made the moves of its period has used up its
time for good.

A command that raises ``ValueError`` leaves the clock exactly as it was.
"""

from __future__ import annotations

import enum
import functools
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar, cast

from chessclock.settings import MAX_SECONDS, NS_PER_SECOND, ClockSettings, Method, Period, Side

#: Version of the saved state (``ChessClock.to_dict``).
STATE_VERSION = 1
#: Largest time a side can hold, in nanoseconds. A bonus adds up no further.
MAX_NS = (MAX_SECONDS + 1) * NS_PER_SECOND - 1
#: The move counter stops here. A period can end after MAX_MOVES moves at most.
MAX_COUNTED_MOVES = 9999
#: So many corrections are kept for the game record.
MAX_CORRECTIONS = 200


class Phase(enum.Enum):
    """What the clock as a whole is doing."""

    IDLE = "idle"  # set, never started
    RUNNING = "running"
    PAUSED = "paused"
    FROZEN = "frozen"  # a flag fell with "freeze" on


class EventKind(enum.Enum):
    """What can happen to a clock."""

    STARTED = "started"
    PRESSED = "pressed"
    RETRACTED = "retracted"  # the last press was none
    PAUSED = "paused"
    RESUMED = "resumed"
    PERIOD = "period"  # a side entered its next period
    FLAG = "flag"  # the time of a side is up for good
    FROZEN = "frozen"
    ADJUSTED = "adjusted"
    RESET = "reset"
    IGNORED = "ignored"  # a command that does not fit the state of the clock


@dataclass(frozen=True)
class ClockEvent:
    """Something that happened, with the exact moment it happened at."""

    kind: EventKind
    at_ns: int
    side: Optional[Side] = None
    data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind.value,
            "side": None if self.side is None else self.side.name.lower(),
            "data": dict(self.data),
        }


@dataclass(frozen=True)
class SideSnapshot:
    """One side of the clock at one moment. Times in nanoseconds."""

    main_ns: int  # main time, without the delay of the move under way
    delay_ns: int  # what is left of the delay of the move under way
    period: int  # index of the period the side is in, from 0
    moves: int  # completed moves
    #: Completed moves in this period. Below 0 after the move counter was
    #: corrected downwards past the beginning of the period: the side then has
    #: that many more moves to make before a period with a number of moves ends.
    period_moves: int
    expired: bool  # the time is up for good
    overtime_ns: int  # time on the move after that
    used_ns: int  # all the time this side was on the move
    move_used_ns: int  # time used for the move under way

    @property
    def display_ns(self) -> int:
        """Main time and delay together, as the DGT 3000 shows DELAY."""
        return self.main_ns + self.delay_ns


@dataclass(frozen=True)
class ClockSnapshot:
    """The whole clock at one moment."""

    phase: Phase
    turn: Side  # the side to move; its clock runs when the phase is RUNNING
    sides: Tuple[SideSnapshot, SideSnapshot]
    flag: Optional[Side]  # the first side whose time was up for good
    period_flag: Optional[Tuple[Side, int]]  # who ended which period at 0.00
    period_flag_age_ns: int  # running time since then
    next_event_in_ns: Optional[int]  # until the clock does something by itself
    restored: bool  # read back after a crash or a power cut, not resumed since
    settings: ClockSettings

    @property
    def running(self) -> Optional[Side]:
        """The side whose clock is running, if any."""
        return self.turn if self.phase is Phase.RUNNING else None

    def side(self, side: Side) -> SideSnapshot:
        return self.sides[side]

    def to_dict(self) -> Dict[str, Any]:
        """Plain values for a view, times in nanoseconds."""
        return {
            "phase": self.phase.value,
            "turn": self.turn.name.lower(),
            "running": None if self.running is None else self.running.name.lower(),
            "flag": None if self.flag is None else self.flag.name.lower(),
            "period_flag": (
                None
                if self.period_flag is None
                else {"side": self.period_flag[0].name.lower(), "period": self.period_flag[1]}
            ),
            "period_flag_age_ns": self.period_flag_age_ns,
            "next_event_in_ns": self.next_event_in_ns,
            "restored": self.restored,
            "sides": {
                side.name.lower(): {
                    "main_ns": s.main_ns,
                    "delay_ns": s.delay_ns,
                    "display_ns": s.display_ns,
                    "period": s.period,
                    "method": self.settings.periods[s.period].method.value,
                    "moves": s.moves,
                    "period_moves": s.period_moves,
                    "expired": s.expired,
                    "overtime_ns": s.overtime_ns,
                    "used_ns": s.used_ns,
                    "move_used_ns": s.move_used_ns,
                }
                for side, s in zip(Side, self.sides)
            },
        }


class _State:
    """Everything that changes, true for the moment ``anchor_ns``."""

    __slots__ = (
        "phase",
        "turn",
        "anchor_ns",
        "main",
        "delay",
        "period",
        "moves",
        "period_moves",
        "expired",
        "overtime",
        "used",
        "move_used",
        "flag",
        "period_flag",
        "period_flag_age",
    )

    def __init__(self) -> None:
        self.phase = Phase.IDLE
        self.turn = Side.WHITE
        self.anchor_ns = 0
        self.main = [0, 0]
        self.delay = [0, 0]
        self.period = [0, 0]
        self.moves = [0, 0]
        self.period_moves = [0, 0]
        self.expired = [False, False]
        self.overtime = [0, 0]
        self.used = [0, 0]
        self.move_used = [0, 0]
        self.flag: Optional[Side] = None
        self.period_flag: Optional[Tuple[Side, int]] = None
        self.period_flag_age = 0

    def copy(self) -> "_State":
        other = _State.__new__(_State)
        other.phase = self.phase
        other.turn = self.turn
        other.anchor_ns = self.anchor_ns
        other.main = list(self.main)
        other.delay = list(self.delay)
        other.period = list(self.period)
        other.moves = list(self.moves)
        other.period_moves = list(self.period_moves)
        other.expired = list(self.expired)
        other.overtime = list(self.overtime)
        other.used = list(self.used)
        other.move_used = list(self.move_used)
        other.flag = self.flag
        other.period_flag = self.period_flag
        other.period_flag_age = self.period_flag_age
        return other


def _ns(seconds: int) -> int:
    return seconds * NS_PER_SECOND


def _side(value: Any) -> Side:
    """Only a ``Side`` names a side.

    A colour of python-chess is refused on purpose: ``chess.WHITE`` is True,
    which as a number would be ``Side.BLACK``. ``Side.from_chess`` converts.
    """
    if not isinstance(value, Side):
        raise ValueError(f"{value!r} is not a Side (for a colour of python-chess use Side.from_chess)")
    return value


_Command = TypeVar("_Command", bound=Callable[..., Any])


def _all_or_nothing(command: _Command) -> _Command:
    """A command that raises leaves the clock as it was before the command.

    Without this a correction that is refused for one of its values could
    leave the other one set, or lose what the clock had done by itself up to
    the moment of the command (a flag that fell).
    """

    @functools.wraps(command)
    def guarded(self: "ChessClock", *args: Any, **kwargs: Any) -> Any:
        kept = (self._settings, self._s.copy(), self._last_ns, self._restored, list(self._corrections), self._before)
        try:
            return command(self, *args, **kwargs)
        except BaseException:
            self._settings, self._s, self._last_ns, self._restored, self._corrections, self._before = kept
            raise

    return cast(_Command, guarded)


class ChessClock:
    """A chess clock for two sides.

    Commands (``start``, ``press``, ``retract``, ``pause``, ``resume``, the
    corrections, ``reset``) take the moment they happen at and return what happened as a
    list of ``ClockEvent``. A command that does not fit the state of the clock
    changes nothing and returns one event of the kind ``IGNORED`` with the
    reason. ``poll`` returns what the clock did by itself up to a moment.

    Moments must not go back. A moment before the last one given counts as
    that last one. This is also the way to give a player time back, for
    example the time a board needed to be sure of a move: press with the
    earlier moment, as long as no later command or ``poll`` got there first.
    """

    def __init__(self, settings: ClockSettings, first: Side = Side.WHITE) -> None:
        if not isinstance(settings, ClockSettings):
            raise ValueError("a clock needs a ClockSettings")
        self._settings = settings
        self._last_ns: Optional[int] = None
        self._restored = False
        self._corrections: List[Dict[str, Any]] = []
        #: The clock right before the last press, as long as nothing else has
        #: happened since (see ``retract``).
        self._before: Optional[_State] = None
        self._s = self._fresh_state(_side(first))

    # ------------------------------------------------------------------ setup

    @property
    def settings(self) -> ClockSettings:
        return self._settings

    @property
    def phase(self) -> Phase:
        """The phase as of the last command. ``snapshot`` knows of a flag
        that has fallen since."""
        return self._s.phase

    @property
    def corrections(self) -> List[Dict[str, Any]]:
        """All corrections of this game, oldest first, for the game record."""
        return [dict(entry) for entry in self._corrections]

    def _fresh_state(self, first: Side) -> _State:
        state = _State()
        state.turn = first
        opening = self._settings.periods[0]
        for side in Side:
            state.main[side] = _ns(opening.time[side])
            if opening.method is Method.FISCHER:
                state.main[side] += _ns(opening.bonus[side])
            state.main[side] = min(MAX_NS, state.main[side])
        self._begin_move(state, first)
        return state

    def _period_of(self, state: _State, side: Side) -> Period:
        return self._settings.periods[state.period[side]]

    def _begin_move(self, state: _State, side: Side) -> None:
        """``side`` is on the move from now on."""
        state.move_used[side] = 0
        period = self._period_of(state, side)
        if period.method.is_delay and not state.expired[side]:
            state.delay[side] = _ns(period.bonus[side])
        else:
            state.delay[side] = 0

    # ------------------------------------------------------- the passing time

    def _moment(self, now_ns: int) -> int:
        """Check a moment and keep it from going back."""
        if isinstance(now_ns, bool) or not isinstance(now_ns, int):
            raise ValueError(f"a moment is a whole number of nanoseconds, not {now_ns!r}")
        if self._last_ns is not None and now_ns < self._last_ns:
            return self._last_ns
        return now_ns

    def _advance(self, state: _State, now_ns: int, events: Optional[List[ClockEvent]]) -> None:
        """Bring ``state`` from its anchor to ``now_ns``.

        This is the only place where time is taken off a clock.
        """
        if state.phase is not Phase.RUNNING:
            return
        left = now_ns - state.anchor_ns
        if left < 0:
            return
        side = state.turn
        while True:
            if state.expired[side]:
                self._spend(state, side, left)
                state.overtime[side] += left
                break
            available = state.delay[side] + state.main[side]
            if left < available:
                from_delay = min(state.delay[side], left)
                state.delay[side] -= from_delay
                state.main[side] -= left - from_delay
                self._spend(state, side, left)
                break
            # The clock reaches 0.00 at this moment or reached it before.
            state.delay[side] = 0
            state.main[side] = 0
            self._spend(state, side, available)
            left -= available
            self._reached_zero(state, side, state.anchor_ns, events)
            if state.phase is not Phase.RUNNING:
                return  # frozen at the moment the flag fell
        state.anchor_ns = now_ns

    @staticmethod
    def _spend(state: _State, side: Side, amount: int) -> None:
        """Book ``amount`` of running time and move the anchor along."""
        state.anchor_ns += amount
        state.used[side] += amount
        state.move_used[side] += amount
        if state.period_flag is not None:
            state.period_flag_age += amount

    def _reached_zero(self, state: _State, side: Side, at_ns: int, events: Optional[List[ClockEvent]]) -> None:
        index = state.period[side]
        period = self._settings.periods[index]
        if period.moves == 0 and index + 1 < len(self._settings.periods):
            following = self._settings.periods[index + 1]
            for member in (side, side.other):
                if state.period[member] != index or state.expired[member]:
                    continue
                state.period[member] = index + 1
                state.period_moves[member] = 0
                added = _ns(following.time[member])
                if following.method.kind != period.method.kind:
                    if following.method is Method.FISCHER:
                        added += _ns(following.bonus[member])
                    elif following.method.is_delay and member is side:
                        state.delay[member] = _ns(following.bonus[member])
                state.main[member] = min(MAX_NS, state.main[member] + added)
                if events is not None:
                    events.append(
                        ClockEvent(
                            EventKind.PERIOD,
                            at_ns,
                            member,
                            {
                                "period": index + 1,
                                "by": "zero",
                                "reached_zero": side.name.lower(),
                                "moves": state.moves[member],
                            },
                        )
                    )
            state.period_flag = (side, index)
            state.period_flag_age = 0
            return
        state.expired[side] = True
        first = state.flag is None
        if first:
            state.flag = side
        if events is not None:
            events.append(ClockEvent(EventKind.FLAG, at_ns, side, {"first": first, "period": index}))
        if first and self._settings.freeze:
            state.phase = Phase.FROZEN
            if events is not None:
                events.append(ClockEvent(EventKind.FROZEN, at_ns, side))

    # ---------------------------------------------------------------- reading

    def snapshot(self, now_ns: int) -> ClockSnapshot:
        """The clock at ``now_ns``. Changes nothing."""
        now_ns = self._moment(now_ns)
        state = self._s.copy()
        self._advance(state, now_ns, None)
        return self._snapshot_of(state)

    def _snapshot_of(self, state: _State) -> ClockSnapshot:
        sides = tuple(
            SideSnapshot(
                main_ns=state.main[side],
                delay_ns=state.delay[side],
                period=state.period[side],
                moves=state.moves[side],
                period_moves=state.period_moves[side],
                expired=state.expired[side],
                overtime_ns=state.overtime[side],
                used_ns=state.used[side],
                move_used_ns=state.move_used[side],
            )
            for side in Side
        )
        return ClockSnapshot(
            phase=state.phase,
            turn=state.turn,
            sides=(sides[0], sides[1]),
            flag=state.flag,
            period_flag=state.period_flag,
            period_flag_age_ns=state.period_flag_age,
            next_event_in_ns=self._until_event(state),
            restored=self._restored,
            settings=self._settings,
        )

    @staticmethod
    def _until_event(state: _State) -> Optional[int]:
        if state.phase is not Phase.RUNNING or state.expired[state.turn]:
            return None
        return state.delay[state.turn] + state.main[state.turn]

    def next_event_ns(self) -> Optional[int]:
        """The moment at which the clock will do something by itself (a period
        ends, a flag falls) if no command comes first, or None."""
        until = self._until_event(self._s)
        return None if until is None else self._s.anchor_ns + until

    @_all_or_nothing
    def poll(self, now_ns: int) -> List[ClockEvent]:
        """What the clock did by itself up to ``now_ns``."""
        now_ns = self._moment(now_ns)
        events: List[ClockEvent] = []
        self._advance(self._s, now_ns, events)
        self._last_ns = now_ns
        if events:
            self._before = None
        return events

    # --------------------------------------------------------------- commands

    def _settle(self, now_ns: int, events: List[ClockEvent]) -> None:
        """Let a running clock do what it did by itself up to ``now_ns``."""
        if self._s.phase is Phase.RUNNING:
            self._advance(self._s, now_ns, events)
            self._last_ns = now_ns
            if events:
                self._before = None

    def _ignored(self, now_ns: int, reason: str, side: Optional[Side] = None) -> List[ClockEvent]:
        return [ClockEvent(EventKind.IGNORED, now_ns, side, {"reason": reason})]

    @_all_or_nothing
    def start(self, now_ns: int, first: Optional[Side] = None) -> List[ClockEvent]:
        """Start a clock that was set. ``first`` names the side to move, if it
        is not the one the clock was set for."""
        now_ns = self._moment(now_ns)
        state = self._s
        if state.phase is not Phase.IDLE:
            return self._ignored(now_ns, "already started")
        if first is not None and _side(first) is not state.turn:
            self._give_the_move_to(_side(first))
        state.phase = Phase.RUNNING
        state.anchor_ns = now_ns
        self._last_ns = now_ns
        return [ClockEvent(EventKind.STARTED, now_ns, state.turn)]

    def _give_the_move_to(self, side: Side) -> None:
        """Another side is on the move, without a move having been made."""
        state = self._s
        state.delay[state.turn] = 0
        state.turn = side
        self._begin_move(state, side)

    @_all_or_nothing
    def set_turn(self, now_ns: int, side: Side) -> List[ClockEvent]:
        """Say which side is on the move. Not while the clock runs.

        Before the start this chooses who begins. In a pause it is a
        correction, for a press that was forgotten or made by mistake: no move
        is counted and no bonus given, and the delay of the move begins anew.
        """
        now_ns = self._moment(now_ns)
        side = _side(side)
        events: List[ClockEvent] = []
        if not self._correctable(now_ns, events):
            return events
        state = self._s
        before = state.turn
        self._last_ns = now_ns
        if before is side:
            return events
        self._give_the_move_to(side)
        if state.phase is Phase.IDLE:
            return events  # nothing has happened yet that could be corrected
        return events + self._corrected(now_ns, side, "turn", before.name.lower(), side.name.lower())

    @_all_or_nothing
    def press(self, now_ns: int, side: Side) -> List[ClockEvent]:
        """``side`` has completed its move: its clock stops, the other starts.

        A press of the side that is not on the move changes nothing, like a
        lever that is down already.
        """
        now_ns = self._moment(now_ns)
        side = _side(side)
        events: List[ClockEvent] = []
        state = self._s
        self._settle(now_ns, events)
        if state.phase is not Phase.RUNNING:
            return events + self._ignored(now_ns, "not running: " + state.phase.value, side)
        if side is not state.turn:
            return events + self._ignored(now_ns, "not on the move", side)

        self._before = state.copy()
        move_used = state.move_used[side]
        state.moves[side] = min(MAX_COUNTED_MOVES, state.moves[side] + 1)
        state.period_moves[side] = min(MAX_COUNTED_MOVES, state.period_moves[side] + 1)
        state.delay[side] = 0
        entered: List[int] = []
        if not state.expired[side]:
            # The last period has moves == 0, so there is always a next one.
            while 0 < self._period_of(state, side).moves <= state.period_moves[side]:
                # Moves beyond the end of the period (the counter was corrected
                # upwards) belong to the next one.
                beyond = state.period_moves[side] - self._period_of(state, side).moves
                state.period_moves[side] = beyond
                state.period[side] += 1
                entered.append(state.period[side])
                state.main[side] += _ns(self._settings.periods[state.period[side]].time[side])
            current = self._period_of(state, side)
            if current.method is Method.FISCHER:
                state.main[side] += _ns(current.bonus[side])
            state.main[side] = min(MAX_NS, state.main[side])
        state.turn = side.other
        self._begin_move(state, side.other)
        events.append(
            ClockEvent(EventKind.PRESSED, now_ns, side, {"move": state.moves[side], "used_ns": move_used})
        )
        for index in entered:
            events.append(ClockEvent(EventKind.PERIOD, now_ns, side, {"period": index, "by": "moves"}))
        return events

    @_all_or_nothing
    def retract(self, now_ns: int) -> List[ClockEvent]:
        """The last press was none: the clock is as if it had not been given.

        For a board that took a piece for moved which was only on its way: the
        time since then was the time of the side that pressed. Only as long as
        nothing else has happened since the press, neither a command nor
        something the clock did by itself. The next press may carry any moment
        from the one of the retracted press on.
        """
        now_ns = self._moment(now_ns)
        if self._before is None or self._s.phase is not Phase.RUNNING:
            return self._ignored(now_ns, "no press to take back")
        self._s, self._before = self._before, None
        self._last_ns = self._s.anchor_ns
        return [ClockEvent(EventKind.RETRACTED, now_ns, self._s.turn, {"move": self._s.moves[self._s.turn] + 1})]

    @_all_or_nothing
    def pause(self, now_ns: int) -> List[ClockEvent]:
        now_ns = self._moment(now_ns)
        events: List[ClockEvent] = []
        state = self._s
        self._settle(now_ns, events)
        if state.phase is not Phase.RUNNING:
            return events + self._ignored(now_ns, "not running: " + state.phase.value)
        state.phase = Phase.PAUSED
        self._before = None
        events.append(ClockEvent(EventKind.PAUSED, now_ns, state.turn))
        return events

    @_all_or_nothing
    def resume(self, now_ns: int) -> List[ClockEvent]:
        now_ns = self._moment(now_ns)
        state = self._s
        if state.phase is not Phase.PAUSED:
            return self._ignored(now_ns, "not paused: " + state.phase.value)
        state.phase = Phase.RUNNING
        state.anchor_ns = now_ns
        self._last_ns = now_ns
        self._restored = False
        return [ClockEvent(EventKind.RESUMED, now_ns, state.turn)]

    @_all_or_nothing
    def reset(
        self, now_ns: int, settings: Optional[ClockSettings] = None, first: Optional[Side] = None
    ) -> List[ClockEvent]:
        """Set the clock anew: the same setting once more, or another one."""
        now_ns = self._moment(now_ns)
        first = Side.WHITE if first is None else _side(first)
        if settings is not None:
            if not isinstance(settings, ClockSettings):
                raise ValueError("a clock needs a ClockSettings")
            self._settings = settings
        self._s = self._fresh_state(first)
        self._before = None
        self._corrections = []
        self._restored = False
        self._last_ns = now_ns
        return [ClockEvent(EventKind.RESET, now_ns)]

    # ------------------------------------------------------------ corrections

    def _correctable(self, now_ns: int, events: List[ClockEvent]) -> bool:
        """Whether a correction is possible now. A flag that fell unseen and
        froze the clock is taken into account first."""
        self._settle(now_ns, events)
        if self._s.phase is Phase.RUNNING:
            events += self._ignored(now_ns, "pause the clock before a correction")
            return False
        return True

    def _corrected(self, now_ns: int, side: Side, what: str, before: Any, after: Any) -> List[ClockEvent]:
        self._last_ns = now_ns
        if before == after:
            return []
        entry = {"side": side.name.lower(), "what": what, "before": before, "after": after}
        self._corrections.append(entry)
        del self._corrections[:-MAX_CORRECTIONS]
        return [ClockEvent(EventKind.ADJUSTED, now_ns, side, dict(entry))]

    def _time_changed(self, side: Side) -> None:
        """Bring flag and phase in line after the time of ``side`` was set."""
        state = self._s
        if state.expired[side] and state.main[side] + state.delay[side] > 0:
            state.expired[side] = False
            state.overtime[side] = 0
            if state.flag is side:
                state.flag = side.other if state.expired[side.other] else None
        if state.phase is Phase.FROZEN and state.flag is None:
            state.phase = Phase.PAUSED

    @_all_or_nothing
    def set_time(self, now_ns: int, side: Side, main_ns: int, delay_ns: Optional[int] = None) -> List[ClockEvent]:
        """Set the main time of a side, and if wanted what is left of the delay
        of the move under way. Not while the clock runs.

        Time for a side whose time was up takes its flag back, and a frozen
        clock is then paused instead.
        """
        now_ns = self._moment(now_ns)
        side = _side(side)
        for value in (main_ns,) if delay_ns is None else (main_ns, delay_ns):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"a time is a whole number of nanoseconds, not {value!r}")
        if not 0 <= main_ns <= MAX_NS:
            raise ValueError(f"the time has to be within 0..{MAX_NS} ns")
        events: List[ClockEvent] = []
        if not self._correctable(now_ns, events):
            return events
        state = self._s
        if delay_ns is not None:
            # Only now is it known which period the side is in and whose move
            # it is. A refusal here undoes what the clock did by itself up to
            # this moment (see ``_all_or_nothing``); the next command or
            # ``poll`` does it again and reports it.
            limit = self._delay_limit(state, side) if side is state.turn else 0
            if not 0 <= delay_ns <= limit:
                raise ValueError(f"the delay has to be within 0..{limit} ns")
        before = state.main[side]
        state.main[side] = main_ns
        events += self._corrected(now_ns, side, "main_ns", before, main_ns)
        if delay_ns is not None:
            before = state.delay[side]
            state.delay[side] = delay_ns
            events += self._corrected(now_ns, side, "delay_ns", before, delay_ns)
        self._time_changed(side)
        return events

    @_all_or_nothing
    def add_time(self, now_ns: int, side: Side, delta_ns: int) -> List[ClockEvent]:
        """Give a side time, or take it away with a negative amount. The time
        does not go below 0. Not while the clock runs."""
        now_ns = self._moment(now_ns)
        side = _side(side)
        if isinstance(delta_ns, bool) or not isinstance(delta_ns, int):
            raise ValueError(f"a time is a whole number of nanoseconds, not {delta_ns!r}")
        events: List[ClockEvent] = []
        if not self._correctable(now_ns, events):
            return events
        target = max(0, min(MAX_NS, self._s.main[side] + delta_ns))
        return events + self.set_time(now_ns, side, target)

    @_all_or_nothing
    def set_moves(self, now_ns: int, side: Side, moves: int) -> List[ClockEvent]:
        """Correct the number of completed moves of a side. The moves made in
        its period change by the same amount, so the period still ends with
        the same move of the game. Not while the clock runs.

        A period that ends after a number of moves is not left by a
        correction: the next press of the side does that if the number is
        reached. Moves counted beyond that number count for the period after.
        """
        now_ns = self._moment(now_ns)
        side = _side(side)
        if isinstance(moves, bool) or not isinstance(moves, int) or not 0 <= moves <= MAX_COUNTED_MOVES:
            raise ValueError(f"the number of moves has to be within 0..{MAX_COUNTED_MOVES}")
        events: List[ClockEvent] = []
        if not self._correctable(now_ns, events):
            return events
        state = self._s
        before = state.moves[side]
        # No limit at 0: see the note on ``period_moves`` in ``SideSnapshot``.
        state.period_moves[side] += moves - before
        state.moves[side] = moves
        return events + self._corrected(now_ns, side, "moves", before, moves)

    @_all_or_nothing
    def set_period(self, now_ns: int, side: Side, period: int) -> List[ClockEvent]:
        """Put a side into another period. Its time stays as it is and the
        moves of the period count from 0. Not while the clock runs."""
        now_ns = self._moment(now_ns)
        side = _side(side)
        count = len(self._settings.periods)
        if isinstance(period, bool) or not isinstance(period, int) or not 0 <= period < count:
            raise ValueError(f"the period has to be within 0..{count - 1}")
        events: List[ClockEvent] = []
        if not self._correctable(now_ns, events):
            return events
        state = self._s
        before = state.period[side]
        if before == period:
            self._last_ns = now_ns
            return events
        state.period[side] = period
        state.period_moves[side] = 0
        if side is state.turn:
            # The delay of the move under way belongs to the period left.
            state.delay[side] = min(state.delay[side], self._delay_limit(state, side))
        return events + self._corrected(now_ns, side, "period", before, period)

    def _delay_limit(self, state: _State, side: Side) -> int:
        period = self._period_of(state, side)
        return _ns(period.bonus[side]) if period.method.is_delay else 0

    # ----------------------------------------------------------------- saving

    def to_dict(self, now_ns: int) -> Dict[str, Any]:
        """The clock at ``now_ns`` as plain values that can be saved.

        Nothing in it depends on the clock of the running system, so it means
        the same after a restart. Changes nothing.
        """
        now_ns = self._moment(now_ns)
        state = self._s.copy()
        self._advance(state, now_ns, None)
        return {
            "version": STATE_VERSION,
            "settings": self._settings.to_dict(),
            "phase": state.phase.value,
            "turn": int(state.turn),
            "main": list(state.main),
            "delay": list(state.delay),
            "period": list(state.period),
            "moves": list(state.moves),
            "period_moves": list(state.period_moves),
            "expired": list(state.expired),
            "overtime": list(state.overtime),
            "used": list(state.used),
            "move_used": list(state.move_used),
            "flag": None if state.flag is None else int(state.flag),
            "period_flag": None if state.period_flag is None else [int(state.period_flag[0]), state.period_flag[1]],
            "period_flag_age": state.period_flag_age,
            "corrections": [dict(entry) for entry in self._corrections],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ChessClock":
        """Build the clock from what ``to_dict`` gave.

        A clock that was running or paused comes back paused, with
        ``restored`` set until it is resumed. Raises ``ValueError`` for
        anything that is not a state this program could have saved.
        """
        if not isinstance(data, dict):
            raise ValueError("a saved clock has to be a table of values")
        if data.get("version") != STATE_VERSION:
            raise ValueError(f"unknown version of a saved clock: {data.get('version')!r}")
        try:
            clock = cls(ClockSettings.from_dict(data["settings"]))
            count = len(clock._settings.periods)
            state = _State()
            phase = Phase(data["phase"])
            state.turn = Side(_whole(data["turn"], 0, 1))
            state.main = _pair_of(data["main"], 0, MAX_NS)
            state.period = _pair_of(data["period"], 0, count - 1)
            state.moves = _pair_of(data["moves"], 0, MAX_COUNTED_MOVES)
            state.period_moves = _pair_of(data["period_moves"], -MAX_COUNTED_MOVES, MAX_COUNTED_MOVES)
            if any(state.period_moves[side] > state.moves[side] for side in Side):
                raise ValueError("a saved clock has more moves in a period than in the game")
            state.expired = _flags_of(data["expired"])
            state.overtime = _pair_of(data["overtime"], 0, None)
            state.used = _pair_of(data["used"], 0, None)
            state.move_used = _pair_of(data["move_used"], 0, None)
            state.delay = _pair_of(data["delay"], 0, MAX_NS)
            for side in Side:
                limit = clock._delay_limit(state, side) if side is state.turn else 0
                if state.delay[side] > limit:
                    raise ValueError("a saved delay is longer than the setting allows")
                if state.expired[side] and state.main[side] + state.delay[side] > 0:
                    raise ValueError("a side whose time is up cannot have time")
            flag = data["flag"]
            state.flag = None if flag is None else Side(_whole(flag, 0, 1))
            if (state.flag is None) != (not any(state.expired)):
                raise ValueError("flag and times of a saved clock do not agree")
            if state.flag is not None and not state.expired[state.flag]:
                raise ValueError("flag and times of a saved clock do not agree")
            period_flag = data["period_flag"]
            if period_flag is not None:
                if not isinstance(period_flag, list) or len(period_flag) != 2:
                    raise ValueError("unknown form of a saved period flag")
                # Only a period that has a next one can have ended at 0.00.
                state.period_flag = (Side(_whole(period_flag[0], 0, 1)), _whole(period_flag[1], 0, count - 2))
            state.period_flag_age = _whole(data["period_flag_age"], 0, None)
            corrections = data["corrections"]
            if not isinstance(corrections, list) or not all(isinstance(entry, dict) for entry in corrections):
                raise ValueError("unknown form of the saved corrections")
        except KeyError as missing:
            raise ValueError(f"a saved clock lacks {missing}") from None
        if phase is Phase.FROZEN and state.flag is None:
            raise ValueError("a saved clock is frozen without a flag")
        if phase in (Phase.RUNNING, Phase.PAUSED):
            phase = Phase.PAUSED
            clock._restored = True
        state.phase = phase
        clock._s = state
        clock._corrections = [dict(entry) for entry in corrections[-MAX_CORRECTIONS:]]
        return clock


def _whole(value: Any, low: int, high: Optional[int]) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{value!r} is not a whole number")
    if value < low or (high is not None and value > high):
        raise ValueError(f"{value} is outside the range of a saved clock")
    return value


def _pair_of(value: Any, low: int, high: Optional[int]) -> List[int]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{value!r} is not a pair of values")
    return [_whole(value[0], low, high), _whole(value[1], low, high)]


def _flags_of(value: Any) -> List[bool]:
    if not isinstance(value, list) or len(value) != 2 or not all(isinstance(flag, bool) for flag in value):
        raise ValueError(f"{value!r} is not a pair of yes and no")
    return [value[0], value[1]]
