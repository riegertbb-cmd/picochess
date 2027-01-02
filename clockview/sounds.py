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

"""The tones of the clock: when they are due and how they are played.

The tones are played on the computer itself, each by a program of its own, so
that they neither wait behind an announcement of PicoChess nor come out of a
phone that happens to look at the clock. The WAV files are made by
``make_sounds.py``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path
from typing import Optional, Sequence, Set, Tuple

from chessclock.core import ClockSnapshot, Phase
from chessclock.settings import NS_PER_SECOND

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).parent / "sounds"

#: Off, only when a time is up, or as the DGT 3000 does it.
MODES = ("off", "flag", "dgt")
#: The gongs of the clock with hands, to choose from.
GONGS = ("gong1", "gong2", "gong3")
#: Tones that mark the end of a time.
END_TONES = ("end",) + GONGS
#: Volume levels as a factor for the player, quiet to loud.
VOLUMES = (0.2, 0.5, 1.0)
#: A player that takes longer than this is stopped, in seconds.
PLAY_TIMEOUT = 5.0
#: No more tones than this at once, whatever is asked for.
MAX_AT_ONCE = 2

#: Seconds before the end at which the DGT 3000 sounds, and with which tone.
WARNINGS: Tuple[Tuple[int, str], ...] = ((10, "warn"), (5, "tick"), (4, "tick"), (3, "tick"), (2, "tick"), (1, "tick"))


class Warnings:
    """Finds the moments before the end of the time of the side to move."""

    def __init__(self) -> None:
        self._key: Optional[tuple] = None
        self._left = 0

    def check(self, snapshot: ClockSnapshot, generation: int) -> Optional[str]:
        """The tone that is due, or None. ``generation`` changes with every
        command other than a press, so that a corrected time starts anew. A
        tone that was passed before the move began is not made up for, and of
        several that a late wake-up passed only the last one sounds."""
        if snapshot.next_event_in_ns is None:
            self._key = None
            return None
        side = snapshot.side(snapshot.turn)
        key = (generation, snapshot.turn, side.moves, side.period)
        left = snapshot.next_event_in_ns
        before, self._left = self._left, left
        if key != self._key:
            self._key = key
            return None
        passed = [tone for seconds, tone in WARNINGS if before > seconds * NS_PER_SECOND >= left]
        return passed[-1] if passed else None

    @staticmethod
    def wait_ns(snapshot: ClockSnapshot) -> Optional[int]:
        """Nanoseconds until the next tone is due, or None."""
        left = snapshot.next_event_in_ns
        if snapshot.phase is not Phase.RUNNING or left is None:
            return None
        for seconds, _ in WARNINGS:
            if left > seconds * NS_PER_SECOND:
                return left - seconds * NS_PER_SECOND
        return None


class Player:
    """Plays one tone file. Tries SoX, as PicoChess does, then ALSA."""

    def __init__(self, commands: Sequence[Tuple[str, bool]] = (("play", True), ("aplay", False))) -> None:
        self._commands = commands  # program, whether it takes a volume
        self._running: Set["asyncio.Task[None]"] = set()
        self._complained = False

    @property
    def busy(self) -> bool:
        return bool(self._running)

    def play(self, tone: str, volume: int) -> None:
        """Start the tone and return at once. ``volume`` counts from 1. A tone
        of the end (or a gong) always sounds and silences the others; another
        one is left out when too many are playing already."""
        if tone in END_TONES:
            for running in list(self._running):
                running.cancel()
        elif len(self._running) >= MAX_AT_ONCE:
            return
        factor = VOLUMES[min(max(volume, 1), len(VOLUMES)) - 1]
        task = asyncio.get_running_loop().create_task(self._play(FOLDER / f"{tone}.wav", factor))
        self._running.add(task)
        task.add_done_callback(self._running.discard)

    async def _play(self, path: Path, factor: float) -> None:
        for program, takes_volume in self._commands:
            arguments = [program, "-q", str(path)] + (["vol", str(factor)] if takes_volume else [])
            try:
                process = await asyncio.create_subprocess_exec(
                    *arguments,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
            except OSError:
                continue
            done = await self._finished(process)
            if done is None:  # it hung; said once until a tone plays again
                if not self._complained:
                    self._complained = True
                    logger.warning("a player of the clock's tones hung and is stopped")
                return
            if done:
                self._complained = False
                return
        if not self._complained:
            self._complained = True
            logger.warning("the clock cannot play its tones: neither SoX nor ALSA works")

    @staticmethod
    async def _finished(process: "asyncio.subprocess.Process") -> Optional[bool]:
        """Whether the tone was played, or None if the player hung. Then nothing
        is left to do either: the moment is over, and another program would
        only sound too late."""
        waiting = asyncio.ensure_future(process.wait())
        try:
            done, _ = await asyncio.wait([waiting], timeout=PLAY_TIMEOUT)
            if not done:
                return None
            return waiting.result() == 0
        finally:
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):  # it just ended
                    process.kill()
                await asyncio.wait([waiting])

    async def close(self) -> None:
        for task in list(self._running):
            task.cancel()
        if self._running:
            await asyncio.wait(list(self._running))


class Ticker(Player):
    """The quiet tick of a running clock, out of the speaker on its side.

    It has a player of its own, so that it never takes one of the places of the
    tones. ALSA comes first here: it starts much faster than SoX, which matters
    once a second. It takes no volume, so there is a file for each level. After
    a quick move the ticks of both sides can follow each other closely: the
    second one sounds as well, although the program of the first still runs."""

    def __init__(self, commands: Sequence[Tuple[str, bool]] = (("aplay", False), ("play", True))) -> None:
        super().__init__(commands)

    def play(self, tone: str, volume: int) -> None:
        level = min(max(volume, 1), len(VOLUMES))
        super().play(f"{tone}-{level}", len(VOLUMES))  # SoX, the second choice, changes nothing more
