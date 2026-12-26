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

"""The protocol of the Chessnut Air.

A message is a type, a length and data. The board knows its pieces and has a lamp
on every square. Once an app has asked for the live mode it sends its position
five times a second, changed or not, and some apps rely on that.

The details come from "Chessnut communications" by Graham O'Neill, the
EasyLinkSDK of the maker (MIT), the driver ``chessnutdriver`` (Khadim Fall, MIT),
which is the app's side, notes by joojoooo on what the official app expects,
Universal-Chess (Copyright (C) 2025-2026 Adrian Dybwad, GPL-3.0-or-later) and what
MoveAPiece (Copyright (C) 2026 Christian Kierdorf, GPL-3.0-or-later) measured on a
real board. No code was copied.
"""

import chess

from appboard.emulation import Advertising, Characteristic, EmulatedBoard, Lights, Service, hex_text


def _uuid(number: int) -> str:
    return f"1b7e{number:04x}-2877-41c3-b46e-cf057c562023"


POSITION_SERVICE, POSITION_NOTIFY = _uuid(0x8261), _uuid(0x8262)
COMMAND_SERVICE, COMMAND_WRITE, COMMAND_NOTIFY = _uuid(0x8271), _uuid(0x8272), _uuid(0x8273)
FILE_SERVICE, FILE_WRITE, FILE_NOTIFY = _uuid(0x8281), _uuid(0x8282), _uuid(0x8283)
UPDATE_SERVICE = "9e5d1e47-5c13-43a0-8635-82ad38a1386f"
UPDATE_CONTROL = "e3dd50bf-f7a7-4e99-838e-570a086c666b"
UPDATE_DATA = "92e86c7a-d961-4091-b74f-2409e72efe36"
UPDATE_VERSION = "347f7608-2e2d-47eb-913b-75d4edc4de3b"

# The official app only lists boards that send this with their advertisement.
MANUFACTURER = 0x4450
MANUFACTURER_DATA = bytes.fromhex("4353b953056400003e9751101b00")

PIECE_CODES = {symbol: code for code, symbol in enumerate(".qkbpnRPrBNQK")}

POSITION = 0x01
LAMPS = 0x0A
BEEP = 0x0B
MODE = 0x21
CONFIRMATION = 0x23
VERSION = 0x27
BATTERY = 0x29
FILE_COUNT = 0x31
LIVE_MODE = 0x00
COMMANDS = {
    LAMPS: "lamps",
    BEEP: "beep",
    MODE: "mode",
    VERSION: "version",
    BATTERY: "battery",
    FILE_COUNT: "number of stored games",
    0x33: "stored game",
    0x34: "stored game",
    0x39: "delete a stored game",
    0x41: "question for a Chessnut Move",
    0x42: "move the pieces of a Chessnut Move",
    0x43: "lamps of a Chessnut Move",
}
READY = bytes((CONFIRMATION, 0x01, 0x00))
VERSIONS = {0x00: b"CNCA100_V201", 0x01: b"CN_DVT9_210659"}

REST_TIMEOUT = 2.0


class ChessnutBoard(EmulatedBoard):
    """A Chessnut Air."""

    key = "chessnut"
    label = "Chessnut Air"
    default_name = "Chessnut Air"
    interval = 0.2

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._switched_on = self.clock()
        self._live = False
        self._rest = b""
        self._rest_since = 0.0
        self._lamps_said: bytes | None = None  # the lamps that were reported as a command last

    def services(self) -> tuple[Service, ...]:
        write = ("write", "write-without-response")
        return (
            Service(POSITION_SERVICE, (Characteristic(POSITION_NOTIFY, ("notify",)),)),
            Service(
                COMMAND_SERVICE,
                (Characteristic(COMMAND_WRITE, write), Characteristic(COMMAND_NOTIFY, ("notify",))),
            ),
            Service(FILE_SERVICE, (Characteristic(FILE_WRITE, write), Characteristic(FILE_NOTIFY, ("notify",)))),
            Service(
                UPDATE_SERVICE,
                (
                    Characteristic(UPDATE_CONTROL, ("write", "notify", "indicate")),
                    Characteristic(UPDATE_DATA, ("write",)),
                    Characteristic(UPDATE_VERSION, ("read",), b"\x00"),
                ),
            ),
        )

    def advertising(self) -> Advertising:
        return Advertising(self.name, manufacturer_data=(MANUFACTURER, MANUFACTURER_DATA))

    def connected(self) -> None:
        super().connected()
        self._live = False
        self._rest = b""
        self._lamps_said = None

    # ------------------------------------------------------------- commands

    def receive(self, channel: str, data: bytes) -> None:
        if channel == FILE_WRITE:
            self.on_command(f"file channel: {hex_text(data)}")
            return
        if channel != COMMAND_WRITE:
            return
        now = self.clock()
        if self._rest and now - self._rest_since > REST_TIMEOUT:
            self.on_command(f"dropped an unfinished command: {hex_text(self._rest)}")
            self._rest = b""
        data = self._rest + data
        self._rest = b""
        while data:
            if len(data) < 2 or len(data) < 2 + data[1]:
                self._rest, self._rest_since = data, now
                return
            self._command(data[0], data[2:2 + data[1]])
            data = data[2 + data[1]:]

    def _command(self, command: int, content: bytes) -> None:
        name = COMMANDS.get(command, f"unknown command 0x{command:02x}")
        # The app of the maker sets its lamps five times a second, changed or not. Said every time, that
        # fills the page and the log in less than a minute, and nothing else can be found there.
        if command != LAMPS or content != self._lamps_said:
            self.on_command(f"{name}: {hex_text(content)}")
        if command == LAMPS:
            self._lamps_said = content
        if command == MODE:
            self._live = content[:1] == bytes((LIVE_MODE,))
            self.send(COMMAND_NOTIFY, READY)
            if self._live:
                self._report()
        elif command == LAMPS and len(content) >= 8:
            self.send(COMMAND_NOTIFY, READY)
            lit = tuple(
                chess.square(file, 7 - row) for row in range(8) for file in range(8) if content[row] & (0x80 >> file)
            )
            self.on_lights(Lights(lit))
        elif command == BEEP:
            self.send(COMMAND_NOTIFY, READY)
        elif command == BATTERY:
            self.send(COMMAND_NOTIFY, bytes((0x2A, 0x02, 100, 0x00)))
        elif command == VERSION:
            kind = content[0] if content and content[0] in VERSIONS else 0x00
            text = VERSIONS[kind]
            self.send(COMMAND_NOTIFY, bytes((0x27, len(text) + 1, kind)) + text)
        elif command == FILE_COUNT:
            self.send(COMMAND_NOTIFY, bytes((0x32, 0x01, 0x00)))

    # -------------------------------------------------------------- answers

    def _position(self) -> bytes:
        """Return 32 bytes: the squares h8, g8 ... a8, h7 ... a1, two in a byte, the first one low."""
        codes = [
            PIECE_CODES[self.pieces.get(chess.square(file, rank), ".")]
            for rank in range(7, -1, -1)
            for file in range(7, -1, -1)
        ]
        return bytes(codes[index] | codes[index + 1] << 4 for index in range(0, 64, 2))

    def _report(self) -> None:
        running = int(self.clock() - self._switched_on) & 0xFFFF
        self.send(POSITION_NOTIFY, bytes((POSITION, 0x24)) + self._position() + running.to_bytes(4, "little"))

    def pieces_changed(self, before: dict[int, str]) -> None:
        if self._live:
            self._report()

    def tick(self) -> None:
        """Tell the app that the board is there, and where the pieces are."""
        if not self.online:
            return
        self.send(COMMAND_NOTIFY, READY)
        if self._live:
            self._report()
