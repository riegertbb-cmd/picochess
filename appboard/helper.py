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

"""The process that owns the Bluetooth adapter while a board is emulated.

Only this process needs the right to take the adapter away from the system
(CAP_NET_ADMIN), so it is kept small and apart from PicoChess. systemd starts it
when PicoChess opens the socket, and it ends by itself when nobody has used it for
a while. It serves one client at a time; the next one waits a moment for its turn.
The adapter goes back to the system as soon as the client says "stop" or closes the
connection, however that happens.

Both sides send one JSON object per line. The client says:

    {"do": "start", "board": "pegasus", "placement": "...", "name": "", "classic": true}
    {"do": "position", "placement": "..."}
    {"do": "stop"}

and the helper says:

    {"event": "state", "state": "starting|waiting|connected|off|error", "reason": "...", "detail": "..."}
    {"event": "lights", "lit": [12, 28], "corners": false, "brief": false, "occupied_only": false}
    {"event": "command", "text": "..."}

``reason`` is one word and only comes with an error; see ``appboard.texts``.
"""

import argparse
import asyncio
import contextlib
import json
import logging
import os
import socket
import sys
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path

from bumble.transport import open_transport
from bumble.transport.common import Transport

from appboard.adapter import AdapterError, open_adapter
from appboard.boards import BOARDS
from appboard.emulation import EmulatedBoard, Lights
from appboard.link import SOCKET_PATH
from appboard.radio import Radio, board_address

logger = logging.getLogger(__name__)

FIRST_PASSED_FD = 3  # systemd passes its sockets from this number on
LINE_LIMIT = 4096
NAME_LIMIT = 29  # bytes; more does not fit into an advertisement
START_TIMEOUT = 15.0
TURN_TIMEOUT = 8.0  # how long a client waits for the one before it, whose board is being put away


class Helper:
    """Serves the socket."""

    def __init__(self, open_radio_adapter: Callable[[], Awaitable[Transport]], state_directory: Path):
        self.open_adapter = open_radio_adapter
        self.state_directory = state_directory
        self.clients = 0
        self.unused = asyncio.Event()  # set while there is no client
        self.unused.set()
        self._turn = asyncio.Lock()

    async def client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Serve one client; the callback for asyncio.start_unix_server()."""
        session = Session(self, reader, writer)
        self.clients += 1
        self.unused.clear()
        try:
            try:
                async with asyncio.timeout(TURN_TIMEOUT):
                    await self._turn.acquire()
            except TimeoutError:
                session.state("error", "in use")
                await writer.drain()
                return
            try:
                await session.run()
            finally:
                self._turn.release()
        except (ConnectionError, ValueError) as problem:
            logger.warning("client lost: %s", problem)
        finally:
            writer.close()
            self.clients -= 1
            if not self.clients:
                self.unused.set()

    def seed(self) -> bytes:
        """Return the random number that the Bluetooth addresses of this computer are made of."""
        path = self.state_directory / "seed"
        try:
            seed = path.read_bytes()
            if len(seed) >= 16:
                return seed
        except OSError:
            pass
        seed = os.urandom(16)
        try:
            path.write_bytes(seed)
        except OSError as problem:
            logger.warning("the address of the board will change with every start: %s", problem)
        return seed

    def key_file(self) -> str:
        """Return the file for the keys of paired phones."""
        return str(self.state_directory / "keys.json")


class Session:
    """What one client wants."""

    def __init__(self, helper: Helper, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self._helper = helper
        self._reader = reader
        self._writer = writer
        self._board: EmulatedBoard | None = None
        self._show: asyncio.Task | None = None

    async def run(self) -> None:
        """Do what the client says until it goes away."""
        try:
            while line := await self._reader.readline():
                try:
                    message = json.loads(line)
                    await self._do(message)
                except (ValueError, KeyError, TypeError) as problem:
                    logger.warning("not understood: %s (%s)", line[:200], problem)
                    self.state("error", "bad request", str(problem))
        finally:
            await self._stop()

    async def _do(self, message: dict) -> None:
        action = message["do"]
        if action == "start":
            board_class = BOARDS[message["board"]]
            name = str(message.get("name") or "")
            if len(name.encode()) > NAME_LIMIT or not (name == "" or name.isprintable()):
                raise ValueError("this name cannot be used")
            board = board_class(message["placement"], name)
            await self._stop()
            self._board = board
            self._show = asyncio.create_task(self._run(board, bool(message.get("classic", True))))
        elif action == "position":
            if self._board is not None:
                self._board.set_placement(message["placement"])
        elif action == "stop":
            await self._stop()
            self.state("off")
        else:
            raise ValueError(f"unknown action {action}")

    async def _stop(self) -> None:
        show, self._show, self._board = self._show, None, None
        if show is not None:
            show.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await show

    async def _run(self, board: EmulatedBoard, classic: bool) -> None:
        """Show the board until this task is cancelled or the adapter is gone."""
        lost = asyncio.Event()

        def on_link(state: str, text: str) -> None:
            if state == "lost":
                lost.set()
            else:
                self.state(state, detail=text)

        board.on_lights = self._lights
        board.on_command = lambda text: self._say(event="command", text=text)
        self.state("starting")
        try:
            transport = await self._helper.open_adapter()
        except AdapterError as problem:
            self.state("error", problem.reason, problem.detail)
            return
        try:
            radio = Radio(
                board,
                transport,
                address=board_address(self._helper.seed(), board.key),
                key_file=self._helper.key_file(),
                classic=classic,
                on_link=on_link,
            )
            try:
                async with asyncio.timeout(START_TIMEOUT):
                    await radio.start()
                await lost.wait()
                self.state("error", "lost")
            except TimeoutError:
                self.state("error", "silent")
            except Exception as problem:
                logger.exception("the board could not be shown")
                self.state("error", "failed", f"{type(problem).__name__}: {problem}")
            finally:
                await radio.stop()
        finally:
            await transport.close()

    def state(self, state: str, reason: str = "", detail: str = "") -> None:
        """Tell the client how things stand."""
        logger.info("%s %s %s", state, reason, detail)
        self._say(event="state", state=state, reason=reason, detail=detail)

    def _lights(self, lights: Lights) -> None:
        self._say(event="lights", **asdict(lights))

    def _say(self, **message: object) -> None:
        if not self._writer.is_closing():
            self._writer.write(json.dumps(message).encode() + b"\n")


async def serve(helper: Helper, listener: socket.socket | str, idle: float = 0.0) -> None:
    """Serve the socket, for ever or until it has been unused for ``idle`` seconds."""
    if isinstance(listener, str):
        server = await asyncio.start_unix_server(helper.client, path=listener, limit=LINE_LIMIT)
    else:
        server = await asyncio.start_unix_server(helper.client, sock=listener, limit=LINE_LIMIT)
    async with server:
        while True:
            await helper.unused.wait()
            if not idle:
                await asyncio.sleep(3600)
                continue
            await asyncio.sleep(idle)
            if helper.unused.is_set():
                return


def _passed_socket() -> socket.socket | None:
    """Return the socket that systemd has opened for this process."""
    if os.environ.get("LISTEN_PID") != str(os.getpid()) or os.environ.get("LISTEN_FDS") != "1":
        return None
    return socket.socket(fileno=FIRST_PASSED_FD)


def make_state_directory(path: str = "") -> Path:
    """Return the directory for the keys of phones, which only its owner can read.

    The test program with sudo takes the one of the service, so that a phone finds the
    same board again later. Systemd gives that directory to the user of the service.
    """
    own = Path("/var/lib") if os.geteuid() == 0 else Path.home() / ".local/state"
    directory = Path(path or os.environ.get("STATE_DIRECTORY") or own / "picochess-appboard")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def adapter_opener(spec: str) -> Callable[[], Awaitable[Transport]]:
    """Return the way to an adapter: "0" for hci0, or anything that Bumble calls a transport."""
    if spec.isdecimal():
        return lambda: open_adapter(int(spec))

    async def open_other() -> Transport:
        try:
            return await open_transport(spec)
        except Exception as problem:
            raise AdapterError("missing", f"{spec}: {problem}") from problem

    return open_other


def main() -> None:
    """Run the helper."""
    parser = argparse.ArgumentParser(description="Bluetooth for the boards that PicoChess emulates")
    parser.add_argument("--socket", default=SOCKET_PATH, help="where to listen when systemd does not say it")
    parser.add_argument("--adapter", default="0", help="number of the Bluetooth adapter, or a transport of Bumble")
    parser.add_argument("--state", default="", help="directory for the keys of paired phones")
    parser.add_argument("--idle", type=float, default=0.0, help="end after so many seconds without a client")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    logging.getLogger("bumble").setLevel(logging.WARNING)
    os.umask(0o077)

    async def run() -> None:
        helper = Helper(adapter_opener(options.adapter), make_state_directory(options.state))
        await serve(helper, _passed_socket() or options.socket, options.idle)

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run())


if __name__ == "__main__":
    main()
