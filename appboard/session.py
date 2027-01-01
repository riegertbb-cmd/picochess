# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""One use of an emulated board, from switching it on to switching it off.

``AppBoard`` stands between the pieces and the phone. It passes the pieces to the
helper process, follows them, and tells its listener in plain terms what is going
on: whether a phone is there, which move the app wants to have made, whether that
move stands on the board. PicoChess and the test program both use it.
"""

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Protocol

import chess

from appboard.boards import BOARDS
from appboard.emulation import Lights
from appboard.finder import PositionFinder
from appboard.link import SOCKET_PATH, HelperLink
from appboard.moves import (
    BLINK_TIME,
    MOVE_SIZE,
    LampReader,
    Pieces,
    Reading,
    changed_squares,
    lit_squares,
    placements_during,
)

logger = logging.getLogger(__name__)

LOOK_INTERVAL = 0.1  # seconds; how often lamps that stay on are looked at again
LOG_SIZE = 200
HAND_PAUSE = 0.15  # seconds between two steps of a move that a virtual hand makes
RETRY_AFTER = (1.0, 3.0, 10.0, 30.0)  # seconds; when the Bluetooth service has died, it is started again after these
STEADY_TIME = 120.0  # seconds; a service that has run for this long gets all tries again
ANSWER_TIME = 2.0  # seconds that an app has to answer with its lamps when it is asked for its pieces
ANSWER_SETTLED = 0.15  # the answer counts once the lamps have stayed the same for this long
ANSWER_LOOK = 0.05  # so often it is looked at


class Listener(Protocol):
    """What the user of an ``AppBoard`` has to offer. The calls come one after the other."""

    async def appboard_state(self) -> None:
        """The state or the lit squares have changed."""

    async def appboard_shows(self, reading: Reading) -> None:
        """The app shows a move, or squares that are no move."""

    async def appboard_moved(self, what: Pieces, move: chess.Move | None) -> None:
        """Something has happened on the board. ``move`` is the last one, if it was a move."""


class AppBoard:
    """The board that an app sees.

    ``state`` is "off", "starting", "waiting" (visible, no phone), "connected" or
    "error"; ``reason`` is then one of the words in ``appboard.texts``.
    """

    def __init__(self, listener: Listener, path: str = SOCKET_PATH):
        self.key = ""  # which board is shown
        self.name = ""  # the name the phone sees
        self.state = "off"
        self.reason = ""
        self.detail = ""
        self.lit: tuple[int, ...] = ()  # the squares the app has lit
        self.spoken = False  # whether the app has said anything since it connected
        self.reader = LampReader()
        self.log: deque[tuple[float, str]] = deque(maxlen=LOG_SIZE)
        self._distance = ""  # what the log says about an app that has another position than the board
        self._listener = listener
        self._link = HelperLink(self._heard, path)
        self._news: asyncio.Queue[Awaitable[None]] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []
        self._hand = asyncio.Lock()
        self._lights = Lights()  # the last lamps that the app has set
        self._lights_since = 0.0
        self._classic = True
        self._shown_name = ""  # as it was asked for
        self._gone = asyncio.Event()  # the Bluetooth service has ended
        self._started = 0.0
        self.asking = False  # they answer pieces that nobody has set up

    # ------------------------------------------------------------ on and off

    async def start(self, key: str, placement: str, name: str = "", classic: bool = True) -> None:
        """Show a board with these pieces. Whether that works is told by ``state``."""
        self.key = key
        self.name = name or BOARDS[key].default_name
        self._classic, self._shown_name = classic, name
        self._gone.clear()
        self._tasks = [asyncio.create_task(work()) for work in (self._tell, self._watch, self._revive)]
        self.reader.set_pieces(placement, time.monotonic())
        self._set_state("starting")
        try:
            await self._link.open()
        except OSError as problem:
            if self.state != "off":
                self._set_state("error", "no helper", str(problem))
            return
        if self.state == "off":  # stopped in the meantime
            await self._link.close()
            return
        self._started = time.monotonic()
        self._link.start(key, placement, name, classic)

    async def _revive(self) -> None:
        """Start the Bluetooth service again when it has died. After a few tries in a row the error stays."""
        tries = 0
        while True:
            await self._gone.wait()
            self._gone.clear()
            if time.monotonic() - self._started > STEADY_TIME:
                tries = 0
            if tries == len(RETRY_AFTER):
                logger.warning("the Bluetooth service of the app board keeps dying")
                continue
            await asyncio.sleep(RETRY_AFTER[tries])
            tries += 1
            self._set_state("starting")
            self._started = time.monotonic()  # before the try: one that fails is no service that has run for long
            try:
                await self._link.open()
            except OSError as problem:
                self._set_state("error", "helper gone", str(problem))
                self._gone.set()
                continue
            self._link.start(self.key, self.reader.pieces.board_fen(), self._shown_name, self._classic)

    async def stop(self) -> None:
        """Take the board away and give the Bluetooth adapter back."""
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        while not self._news.empty():
            self._news.get_nowait().close()  # type: ignore[attr-defined]
        await self._link.close()
        self.state, self.reason, self.detail, self.lit = "off", "", "", ()

    async def _tell(self) -> None:
        """Give the listener its news, one at a time and in their order."""
        while True:
            news = await self._news.get()
            try:
                await news
            except Exception:
                logger.exception("news about the app were lost")

    async def _watch(self) -> None:
        """Some lamps only mean something once they have stayed on."""
        while True:
            await asyncio.sleep(LOOK_INTERVAL)
            self._look()

    # ------------------------------------------------------------- the board

    def set_placement(self, placement: str) -> None:
        """Take the pieces that stand on the board now."""
        what = self.reader.set_pieces(placement, time.monotonic())
        self._link.position(placement)
        if what is not Pieces.NOTHING:
            self._has_moved(what)
        self._look()

    def _has_moved(self, what: Pieces) -> None:
        stack = self.reader.board.move_stack
        move = stack[-1] if stack and what in (Pieces.APP_MOVE, Pieces.OWN_MOVE) else None
        self._note(f"board: {what.value} {move.uci() if move else self.reader.pieces.board_fen()}")
        self._news.put_nowait(self._listener.appboard_moved(what, move))

    def take_back(self) -> None:
        """Take the last move on a virtual board back, or all those that the app does not have."""
        earlier = self.reader.earlier
        if earlier is None and self.reader.board.move_stack:
            earlier = self.reader.board.copy()
            earlier.pop()
        if earlier is not None:
            self.set_placement(earlier.board_fen())

    async def make_move(self, board: chess.Board, move: chess.Move) -> None:
        """Move the pieces of a virtual board like a hand does."""
        async with self._hand:
            for placement in placements_during(board, move):
                self.set_placement(placement)
                await asyncio.sleep(HAND_PAUSE)

    @property
    def can_take_over(self) -> bool:
        """The app can be asked for its pieces.

        It has to light all squares on which they differ from those of the board. Lamps on the corners of the
        squares do not say clearly enough which, and some boards only tell which squares are occupied.
        """
        lights = self._lights
        if self.asking or self.state != "connected" or not lights or lights.corners or lights.occupied_only:
            return False
        return self.reader.shows_all or len(lights.lit) > MOVE_SIZE

    async def take_over(self) -> bool:
        """Give a virtual board the position of the app, which is found out by trying. Returns whether that worked."""
        async with self._hand:
            if not self.can_take_over:
                return False
            self._note("asks the app for its pieces")
            finder = PositionFinder(self.reader.pieces, self._lights.lit)
            self.asking = True
            self._news.put_nowait(self._listener.appboard_state())
            try:
                found = await self._ask(finder)
            finally:
                self.asking = False
            self._note(f"tries: {finder.tries}, found: {found}")
            self.set_placement((finder.known if found else self.reader.pieces).board_fen())
            if found:
                self._take_lights(self._lights)
                await self._until(self._board_is_known, BLINK_TIME + ANSWER_TIME)
            self._news.put_nowait(self._listener.appboard_state())
            return found

    def _board_is_known(self) -> bool:
        return not changed_squares(self.reader.board, self.reader.pieces)

    async def _ask(self, finder: PositionFinder) -> bool:
        """Show the app one try after the other, until its lamps say that nothing is wrong."""
        while True:
            last = finder.found
            pieces = finder.next_try()
            if pieces is None:
                return False
            self._link.position(pieces.board_fen())
            if await self._until(lambda: self._lamps_rest() and finder.answer(self._lights.lit), ANSWER_TIME):
                if last:
                    return True
            elif self.state != "connected" or not finder.no_answer(self._lights.lit):
                return False

    def _lamps_rest(self) -> bool:
        return time.monotonic() - self._lights_since > ANSWER_SETTLED

    async def _until(self, happens: Callable[[], bool], seconds: float) -> bool:
        """Wait until something happens. Returns False if it takes longer than this, or if the phone is gone."""
        end = time.monotonic() + seconds
        while self.state == "connected" and time.monotonic() < end:
            await asyncio.sleep(ANSWER_LOOK)
            if happens():
                return True
        return False

    # --------------------------------------------------------------- the app

    def _heard(self, event: dict) -> None:
        """Take a message of the helper."""
        kind = event.get("event")
        if kind == "state":
            self._set_state(event["state"], event.get("reason", ""), event.get("detail", ""))
            if event.get("reason") == "helper gone":
                self._gone.set()
        elif kind == "command":
            self._note("app: " + event["text"])
            if not self.spoken and not event["text"].startswith("listens to"):
                self.spoken = True
                self._news.put_nowait(self._listener.appboard_state())
        elif kind == "lights":
            # a helper that was started before an update does not know the last one yet
            occupied_only = event.get("occupied_only", False)
            self._lights = Lights(tuple(event["lit"]), event["corners"], event["brief"], occupied_only)
            self._lights_since = time.monotonic()
            if not self.asking:
                self._take_lights(self._lights)

    def _take_lights(self, lights: Lights) -> None:
        self.reader.set_lights(lights, time.monotonic())
        lit = lit_squares(lights)
        if lit != self.lit:
            self.lit = lit
            self._news.put_nowait(self._listener.appboard_state())
        self._look()

    def _look(self) -> None:
        if self.asking:
            return
        reading = self.reader.look(time.monotonic())
        if self.reader.found is not Pieces.NOTHING:
            self._has_moved(self.reader.found)
        distance = self._app_is_elsewhere()
        if distance != self._distance:
            self._distance = distance
            if distance:
                self._note(distance)
        if reading is None:
            return
        if reading.move is not None:
            self._note(f"the app shows {reading.move.uci()}")
        else:
            self._note("the app shows " + " ".join(chess.square_name(square) for square in reading.squares))
        self._news.put_nowait(self._listener.appboard_shows(reading))

    def _app_is_elsewhere(self) -> str:
        """Return what the log says about an app that is several moves ahead of the board, or behind it."""
        reader = self.reader
        if reader.undone:
            text = "the app does not have " + " ".join(move.uci() for move in reader.undone)
            return text + (f" but {reader.later}" if any(reader.later.ways) else "")
        if any(len(way) > 1 for way in reader.wanted.ways):
            return f"the app is ahead by {reader.wanted}"
        return ""

    def _set_state(self, state: str, reason: str = "", detail: str = "") -> None:
        if state == self.state == "starting":
            return
        self.state, self.reason, self.detail = state, reason, detail
        if state != "connected":
            self.spoken = False
            self.lit, self._lights = (), Lights()
            self.reader.app_left()
        self._note(" ".join(part for part in (state, reason, detail) if part))
        self._news.put_nowait(self._listener.appboard_state())

    def _note(self, text: str) -> None:
        logger.debug("%s", text)
        self.log.append((time.time(), text))
