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

"""The clock inside PicoChess' event loop.

``ClockService`` gives the commands of ``ChessClock`` the present moment,
wakes up when the clock does something by itself, tells the listeners, and
keeps the saved state up to date. It runs on the shared asyncio loop and
starts no thread of its own; only writing the file is handed to the loop's
executor, because a disk can be slow.

Being late changes no time. The clock calculates from the moment a command
was given, and what it does by itself carries its exact moment.
"""

from __future__ import annotations

import asyncio
import collections
import logging
import time
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

from chessclock.core import ChessClock, ClockEvent, ClockSnapshot, EventKind
from chessclock.settings import NS_PER_SECOND, ClockSettings, Side
from chessclock.store import ClockStore

logger = logging.getLogger(__name__)

Listener = Callable[[ClockEvent, ClockSnapshot], None]

#: While a clock runs its state is saved this often, in seconds. More is lost
#: by a power cut at no time, and the clock comes back paused anyway.
SAVE_EVERY = 5.0
#: After a command the state is saved at once, but not more often than this.
SAVE_NOT_BEFORE = 0.5
#: Pause after something went wrong in the watcher, in seconds.
RETRY_AFTER_ERROR = 1.0
#: So many events are told in one go. A listener that answers every event with
#: a command would otherwise hold the event loop for ever.
MAX_EVENTS_IN_A_ROW = 1000


class ClockService:
    """One clock, its listeners and its saved state."""

    def __init__(
        self,
        clock: ChessClock,
        store: Optional[ClockStore] = None,
        now_ns: Callable[[], int] = time.monotonic_ns,
        save_every: float = SAVE_EVERY,
        save_not_before: float = SAVE_NOT_BEFORE,
    ) -> None:
        self.clock = clock
        self._store = store
        self._now_ns = now_ns
        self._save_every = save_every
        self._save_not_before = save_not_before
        self._listeners: List[Listener] = []
        #: Called before the clock does something by itself, such as dropping a
        #: flag: a press that was made before, but has not been read yet, is to
        #: be given now. Must not raise.
        self.before_due: Optional[Callable[[], None]] = None
        #: So long the clock waits before it does something by itself. A board
        #: needs a moment to report a move: one that was made before a time
        #: was up, but is reported just after it, can still be given with its
        #: moment. What the clock then does carries its exact moment all the
        #: same.
        self._grace_ns = 0
        self._to_tell: Deque[Tuple[ClockEvent, ClockSnapshot]] = collections.deque()
        self._telling = False
        self._wake = asyncio.Event()
        self._task: Optional["asyncio.Task[None]"] = None
        self._unsaved = False
        self._last_save_ns: Optional[int] = None
        self._save_failed = False
        self._saving: Optional["asyncio.Task[None]"] = None

    @classmethod
    def restore(cls, store: ClockStore, fallback: ClockSettings, **options: Any) -> "ClockService":
        """The service for the saved clock, or for a new one with the
        ``fallback`` setting. Reads the file, so call it before the loop is
        busy."""
        clock = store.load()
        return cls(clock if clock is not None else ChessClock(fallback), store, **options)

    # -------------------------------------------------------------- listeners

    def subscribe(self, listener: Listener) -> None:
        """Call ``listener(event, snapshot)`` for everything that happens.
        Listeners are called in the event loop and must not wait.

        A listener may give the clock a command. What that command does is
        told after the event that is being told, to every listener in the
        same order, so the last snapshot a view gets is the latest one."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: Listener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _tell(self, events: List[ClockEvent]) -> List[ClockEvent]:
        if not events:
            return events
        snapshot = self.clock.snapshot(self._now_ns())
        self._to_tell.extend((event, snapshot) for event in events)
        if any(event.kind is not EventKind.IGNORED for event in events):
            self._unsaved = True
        self._wake.set()
        if self._telling:
            # A listener gave this command. Its events wait for their turn:
            # told at once they would reach the other listeners before the
            # event that caused them.
            return events
        self._telling = True
        try:
            told = 0
            while self._to_tell:
                if told >= MAX_EVENTS_IN_A_ROW:
                    logger.error(
                        "a listener of the clock gives commands without end, %d events dropped", len(self._to_tell)
                    )
                    self._to_tell.clear()
                    break
                told += 1
                event, snapshot = self._to_tell.popleft()
                for listener in list(self._listeners):
                    try:
                        listener(event, snapshot)
                    except Exception:  # a view must not stop the clock
                        logger.exception("a listener of the clock failed")
        finally:
            self._telling = False
        return events

    @property
    def grace_ns(self) -> int:
        return self._grace_ns

    @grace_ns.setter
    def grace_ns(self, value: int) -> None:
        if value != self._grace_ns:
            self._grace_ns = value
            self._wake.set()  # the watcher sleeps until the old moment

    # --------------------------------------------------------------- commands

    def now_ns(self) -> int:
        """The moment a command given now would get."""
        return self._now_ns()

    def snapshot(self) -> ClockSnapshot:
        """The clock now. While a flag is held back (``grace_ns``) it stands
        right before it."""
        now = self._now_ns()
        due = self.clock.next_event_ns()
        if due is not None and due <= now < due + self.grace_ns:
            now = due - 1
        return self.clock.snapshot(now)

    def held_ns(self) -> Optional[int]:
        """While something the clock does by itself is held back: how long still."""
        now = self._now_ns()
        due = self.clock.next_event_ns()
        return due + self.grace_ns - now if due is not None and due <= now < due + self.grace_ns else None

    def start(self, first: Optional[Side] = None, earlier_ns: int = 0) -> List[ClockEvent]:
        return self._tell(self.clock.start(self._now_ns() - max(0, earlier_ns), first))

    def press(self, side: Side, earlier_ns: int = 0) -> List[ClockEvent]:
        """``side`` completed its move. ``earlier_ns`` gives time back: the
        move counts as completed that long ago, but not before the last
        command or the last thing the clock did by itself (see
        ``ChessClock``)."""
        return self._tell(self.clock.press(self._now_ns() - max(0, earlier_ns), side))

    def retract(self) -> List[ClockEvent]:
        """The last press was none (see ``ChessClock.retract``)."""
        return self._tell(self.clock.retract(self._now_ns()))

    def pause(self, earlier_ns: int = 0) -> List[ClockEvent]:
        """``earlier_ns``: the game stopped that long ago (see ``press``)."""
        return self._tell(self.clock.pause(self._now_ns() - max(0, earlier_ns)))

    def resume(self) -> List[ClockEvent]:
        return self._tell(self.clock.resume(self._now_ns()))

    def reset(
        self, settings: Optional[ClockSettings] = None, first: Optional[Side] = None, earlier_ns: int = 0
    ) -> List[ClockEvent]:
        return self._tell(self.clock.reset(self._now_ns() - max(0, earlier_ns), settings, first))

    def set_turn(self, side: Side) -> List[ClockEvent]:
        return self._tell(self.clock.set_turn(self._now_ns(), side))

    def set_time(self, side: Side, main_ns: int, delay_ns: Optional[int] = None) -> List[ClockEvent]:
        return self._tell(self.clock.set_time(self._now_ns(), side, main_ns, delay_ns))

    def add_time(self, side: Side, delta_ns: int) -> List[ClockEvent]:
        return self._tell(self.clock.add_time(self._now_ns(), side, delta_ns))

    def set_moves(self, side: Side, moves: int) -> List[ClockEvent]:
        return self._tell(self.clock.set_moves(self._now_ns(), side, moves))

    def set_period(self, side: Side, period: int) -> List[ClockEvent]:
        return self._tell(self.clock.set_period(self._now_ns(), side, period))

    # ---------------------------------------------------------------- running

    def run(self) -> "asyncio.Task[None]":
        """Start the task that watches the clock. Needs the running loop."""
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._watch())
        return self._task

    async def close(self) -> None:
        """Stop watching and save the present state. Commands given while the
        disk is busy are saved as well."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.wait([task])
        saving = self._saving
        if saving is not None and not saving.done():
            await asyncio.wait([saving])
        for _ in range(3):
            await self._save()
            # A command given while the disk was busy set ``_unsaved`` again.
            # After a failed write there is nothing to gain by trying at once.
            if not self._unsaved or self._save_failed:
                break

    async def _watch(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            try:
                self.do_due()
                now = self._now_ns()
                if self._save_is_due(now):
                    # Not awaited: a slow disk must not make a flag late.
                    self._saving = loop.create_task(self._save())
                    self._saving.add_done_callback(lambda _task: self._wake.set())
                wait = self._seconds_to_wait(self._now_ns())
                self._wake.clear()
                # Not ``asyncio.wait_for``: up to Python 3.11 it swallows a
                # cancellation that arrives together with the wake-up, and
                # ``close`` would wait for this task for ever.
                alarm = None if wait is None else loop.call_later(wait, self._wake.set)
                try:
                    await self._wake.wait()
                finally:
                    if alarm is not None:
                        alarm.cancel()
            except asyncio.CancelledError:
                raise
            except Exception:  # the clock has to go on
                logger.exception("the clock service failed, going on")
                await asyncio.sleep(RETRY_AFTER_ERROR)

    def do_due(self) -> None:
        """Let the clock do what it does by itself, if it is time for that."""
        now = self._now_ns()
        while True:
            due = self.clock.next_event_ns()
            if due is not None and due + self.grace_ns <= now and self.before_due is not None:
                self.before_due()
                due = self.clock.next_event_ns()  # a press may have come first
            if due is None or due + self.grace_ns > now:
                return
            # Only when the clock has something to do, and only as far as that.
            # ``poll`` fixes the moment for good, and a press that gives time
            # back (``earlier_ns``) could not reach behind it any more.
            self._tell(self.clock.poll(due))

    def _seconds_to_save(self, now: int) -> Optional[float]:
        """Seconds until the state should be saved (0 or less: now), or None
        when there is nothing to save or a save is under way."""
        if self._store is None or (self._saving is not None and not self._saving.done()):
            return None
        # A clock whose time is up only counts what it goes over. Nobody may be
        # there any more, and the card need not be written to for ever.
        running = self.clock.next_event_ns() is not None
        if not self._unsaved and not running:
            return None
        if self._last_save_ns is None:
            return 0.0
        since = (now - self._last_save_ns) / NS_PER_SECOND
        if self._unsaved and not self._save_failed:
            return self._save_not_before - since
        # A clock that runs, or a disk that refused: at the slow pace.
        return self._save_every - since

    def _save_is_due(self, now: int) -> bool:
        wait = self._seconds_to_save(now)
        return wait is not None and wait <= 0

    def _seconds_to_wait(self, now: int) -> Optional[float]:
        """Until the clock does something by itself or a save is due."""
        waits: List[float] = []
        due = self.clock.next_event_ns()
        if due is not None:
            waits.append((due + self.grace_ns - now) / NS_PER_SECOND)
        save = self._seconds_to_save(now)
        if save is not None:
            waits.append(save)
        if not waits:
            return None
        return max(0.0, min(waits))

    async def _save(self) -> None:
        if self._store is None:
            return
        now = self._now_ns()
        state: Dict[str, Any] = self.clock.to_dict(now)
        self._unsaved = False
        self._last_save_ns = now
        number = self._store.number()  # with the state, not when the disk is free
        try:
            await asyncio.get_running_loop().run_in_executor(None, self._store.save, state, number)
        except Exception as error:  # the clock goes on without its file
            # Try again at the slow pace, and say so once only.
            self._unsaved = True
            if not self._save_failed:
                logger.warning("the clock could not be saved: %s", error)
            self._save_failed = True
        else:
            self._save_failed = False
