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

"""The line from PicoChess to the helper process that has the Bluetooth adapter.

What is said on it is described in ``appboard.helper``.
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable

logger = logging.getLogger(__name__)

SOCKET_PATH = "/run/picochess-appboard.sock"


class HelperLink:
    """One connection to the helper. While it is open and started, the board is visible.

    ``on_event`` gets every message of the helper as a dictionary, and
    ``{"event": "state", "state": "error", "reason": "helper gone"}`` when the
    connection ends without having been closed from here.
    """

    def __init__(self, on_event: Callable[[dict], None], path: str = SOCKET_PATH):
        self._on_event = on_event
        self._path = path
        self._writer: asyncio.StreamWriter | None = None
        self._reading: asyncio.Task | None = None

    async def open(self) -> None:
        """Connect to the helper. Raises OSError when there is none."""
        reader, self._writer = await asyncio.open_unix_connection(self._path)
        self._reading = asyncio.create_task(self._read(reader))

    async def _read(self, reader: asyncio.StreamReader) -> None:
        # ValueError: a line without an end. What follows it cannot be read either, so the line is over.
        with contextlib.suppress(ConnectionError, ValueError):
            while line := await reader.readline():
                try:
                    message = json.loads(line)
                except ValueError:
                    logger.warning("the helper said something odd: %s", line[:200])
                    continue
                try:
                    self._on_event(message)
                except Exception:
                    # One message that cannot be used must not end the reading: nobody would
                    # notice, and the board would look connected for ever.
                    logger.exception("what the helper said could not be used: %s", line[:200])
        writer, self._writer = self._writer, None
        if writer is not None:
            writer.close()
        self._on_event({"event": "state", "state": "error", "reason": "helper gone", "detail": ""})

    def _say(self, **message: object) -> None:
        if self._writer is not None and not self._writer.is_closing():
            self._writer.write(json.dumps(message).encode() + b"\n")

    def start(self, board: str, placement: str, name: str = "", classic: bool = True) -> None:
        """Show a board with these pieces to the phones around."""
        self._say(do="start", board=board, placement=placement, name=name, classic=classic)

    def position(self, placement: str) -> None:
        """Tell where the pieces are now."""
        self._say(do="position", placement=placement)

    async def close(self) -> None:
        """Give the adapter back to the system."""
        reading, self._reading = self._reading, None
        writer, self._writer = self._writer, None
        if reading is not None:
            reading.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reading
        if writer is not None:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()
