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
import logging
import time
from typing import Any, Callable, Dict, List, Optional

from chessclock.core import ChessClock, ClockEvent, ClockSnapshot, EventKind, Phase
from chessclock.settings import NS_PER_SECOND, ClockSettings, Side
from chessclock.store import ClockStore

logger = logging.getLogger(__name__)

Listener = Callable[[ClockEvent, ClockSnapshot], None]

#: While a clock runs its state is saved this often, in seconds. More is lost
#: by a power cut at no time, and the clock comes back paused anyway.
SAVE_EVERY = 5.0
#: After a command the state is saved at once, but not more often than this.
SAVE_NOT_BEFORE = 0.5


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
        self._wake = asyncio.Event()
        self._task: Optional["asyncio.Task[None]"] = None
        self._unsaved = False
        self._last_save_ns: Optional[int] = None
        self._save_failed = False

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
        Listeners are called in the event loop and must not wait."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: Listener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _tell(self, events: List[ClockEvent]) -> List[ClockEvent]:
        if events:
            snapshot = self.clock.snapshot(self._now_ns())
            for event in events:
                for listener in list(self._listeners):
                    try:
                        listener(event, snapshot)
                    except Exception:  # a view must not stop the clock
                        logger.exception("a listener of the clock failed")
            if any(event.kind is not EventKind.IGNORED for event in events):
                self._unsaved = True
            self._wake.set()
        return events

    # --------------------------------------------------------------- commands

    def snapshot(self) -> ClockSnapshot:
        return self.clock.snapshot(self._now_ns())

    def start(self, first: Optional[Side] = None) -> List[ClockEvent]:
        return self._tell(self.clock.start(self._now_ns(), first))

    def press(self, side: Side, earlier_ns: int = 0) -> List[ClockEvent]:
        """``side`` completed its move. ``earlier_ns`` gives time back: the
        move counts as completed that long ago (see ``ChessClock``)."""
        return self._tell(self.clock.press(self._now_ns() - max(0, earlier_ns), side))

    def pause(self) -> List[ClockEvent]:
        return self._tell(self.clock.pause(self._now_ns()))

    def resume(self) -> List[ClockEvent]:
        return self._tell(self.clock.resume(self._now_ns()))

    def reset(self, settings: Optional[ClockSettings] = None, first: Optional[Side] = None) -> List[ClockEvent]:
        return self._tell(self.clock.reset(self._now_ns(), settings, first))

    def set_first(self, first: Side) -> List[ClockEvent]:
        return self._tell(self.clock.set_first(self._now_ns(), first))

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
        """Stop watching and save the present state."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        await self._save()

    async def _watch(self) -> None:
        while True:
            try:
                now = self._now_ns()
                self._tell(self.clock.poll(now))
                if self._save_is_due(now):
                    await self._save()
                wait = self._seconds_to_wait(self._now_ns())
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=wait)
                except asyncio.TimeoutError:
                    pass
            except asyncio.CancelledError:
                raise
            except Exception:  # the clock has to go on
                logger.exception("the clock service failed, going on")
                await asyncio.sleep(1)

    def _save_is_due(self, now: int) -> bool:
        if self._store is None:
            return False
        since = None if self._last_save_ns is None else (now - self._last_save_ns) / NS_PER_SECOND
        if self._unsaved:
            return since is None or since >= self._save_not_before
        return self.clock.phase is Phase.RUNNING and (since is None or since >= self._save_every)

    def _seconds_to_wait(self, now: int) -> Optional[float]:
        """Until the clock does something by itself or a save is due."""
        waits: List[float] = []
        due = self.clock.next_event_ns()
        if due is not None:
            waits.append((due - now) / NS_PER_SECOND)
        if self._store is not None and self._last_save_ns is not None:
            since = (now - self._last_save_ns) / NS_PER_SECOND
            if self._unsaved:
                waits.append(self._save_not_before - since)
            elif self.clock.phase is Phase.RUNNING:
                waits.append(self._save_every - since)
        elif self._store is not None and (self._unsaved or self.clock.phase is Phase.RUNNING):
            waits.append(0.0)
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
        try:
            await asyncio.get_running_loop().run_in_executor(None, self._store.save, state)
        except OSError as error:
            # Try again soon, and say so once only.
            self._unsaved = True
            if not self._save_failed:
                logger.warning("the clock could not be saved: %s", error)
            self._save_failed = True
        else:
            self._save_failed = False
