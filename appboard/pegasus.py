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

"""The protocol of the DGT Pegasus.

The Pegasus speaks the serial protocol of the older DGT boards over the Nordic
UART service, but only knows whether a square is occupied. A command is a single
byte, or a type, a length and that many bytes. An answer is a type with the high
bit set, the length of the whole message in two times seven bits, and the data.

The details come from Universal-Chess (Copyright (C) 2025-2026 Adrian Dybwad),
DGTCentaur Mods (EdNekebno and contributors), both GPL-3.0-or-later, who watched
a real board, and from two apps: the driver ``dgtdriver`` (Khadim Fall, MIT) and
MoveAPiece (Copyright (C) 2026 Christian Kierdorf, GPL-3.0-or-later), whose notes
tell what real boards do with the key of an app and with their lamps. No code was
copied.
"""

from appboard.emulation import Advertising, Characteristic, EmulatedBoard, Lights, Service, hex_text

UART_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
UART_WRITE = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
UART_NOTIFY = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

SERIAL_NUMBER = "P000000001"

RESET = 0x40
BOARD_DUMP = 0x42
LAMPS = 0x60
DEVELOPER_KEY = 0x63
CLOCK_MESSAGE = 0x2B
# commands that are followed by a length and data
DATA_COMMANDS = {LAMPS: "lamps", DEVELOPER_KEY: "developer key", CLOCK_MESSAGE: "clock message"}
# commands that switch on the reports of changes; they have no answer
UPDATE_COMMANDS = (0x43, 0x44, 0x4B)

BOARD_DUMP_ANSWER = 0x86
FIELD_UPDATE = 0x8E

LAMPS_FROM_LIST = 5

# How long the rest of a command that came in two parts may take. Without a limit
# one broken command would swallow everything that follows it.
REST_TIMEOUT = 2.0


def to_field(square: int) -> int:
    """Return the DGT number of a square: a8 is 0, h1 is 63."""
    return square ^ 56


class PegasusBoard(EmulatedBoard):
    """A DGT Pegasus."""

    key = "pegasus"
    label = "DGT Pegasus"
    default_name = f"DGT_PEGASUS_{SERIAL_NUMBER}"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._rest = b""
        self._rest_since = 0.0
        self._has_key = False  # whether the app has sent its developer key; any key will do
        self._lit: tuple[int, ...] = ()

    def services(self) -> tuple[Service, ...]:
        return (
            Service(
                UART_SERVICE,
                (
                    Characteristic(UART_WRITE, ("write", "write-without-response")),
                    Characteristic(UART_NOTIFY, ("notify",)),
                ),
            ),
        )

    def advertising(self) -> Advertising:
        return Advertising(self.name, service_uuids=(UART_SERVICE,))

    def connected(self) -> None:
        super().connected()
        self._rest = b""
        self._has_key = False
        self._lit = ()

    # ------------------------------------------------------------- commands

    def receive(self, channel: str, data: bytes) -> None:
        now = self.clock()
        if self._rest and now - self._rest_since > REST_TIMEOUT:
            self.on_command(f"dropped an unfinished command: {hex_text(self._without_key(self._rest))}")
            self._rest = b""
        data = self._rest + data
        self._rest = b""
        # The DGT app sends its first commands in one write, so this is a stream.
        while data:
            command = data[0]
            if command not in DATA_COMMANDS:
                self._short_command(command)
                data = data[1:]
                continue
            if len(data) < 2 or len(data) < 2 + data[1]:
                self._rest, self._rest_since = data, now
                return
            self._data_command(command, data[2:2 + data[1]])
            data = data[2 + data[1]:]

    def _short_command(self, command: int) -> None:
        answers: dict[int, tuple[str, int, bytes]] = {
            0x45: ("short serial number", 0x91, SERIAL_NUMBER[-5:].encode()),
            0x46: ("bus address", 0x90, b"\x00"),
            0x47: ("trademark", 0x92, self._trademark()),
            0x48: ("hardware version", 0x96, b"\x01\x00"),
            0x49: ("stored moves", 0x8F, b""),
            # a real board answered this; the DGT app shows it as full
            0x4C: ("battery", 0xA0, bytes((0x58, 0, 0, 0, 0, 0, 0, 0, 2))),
            0x4D: ("version", 0x93, b"\x01\x00"),
            0x55: ("serial number", 0xA2, SERIAL_NUMBER.encode()),
            0x56: ("unknown 0x56", 0xA3, b"\x00"),
            0x59: ("lock state", 0xA4, b"\x00"),
            0x5A: ("developer key state", 0xA5, bytes((self._has_key,))),
        }
        if command == BOARD_DUMP:
            self.on_command("board dump")
            self._answer(BOARD_DUMP_ANSWER, self._occupied())
        elif command in answers:
            text, kind, content = answers[command]
            self.on_command(text)
            self._answer(kind, content)
        elif command in UPDATE_COMMANDS:
            self.on_command("report changes")
        elif command == RESET:
            # The real board does not answer. The DGT app sends this in the middle
            # of a game too, so changes are still reported afterwards.
            self.on_command("reset")
        elif command != 0:
            self.on_command(f"unknown command 0x{command:02x}")

    def _data_command(self, command: int, content: bytes) -> None:
        if command == LAMPS:
            self._lamps(content)
            return
        if command == DEVELOPER_KEY:
            self._has_key = True
            self.on_command(f"developer key, {len(content)} bytes")
            return
        self.on_command(f"{DATA_COMMANDS[command]}: {hex_text(content)}")

    @staticmethod
    def _without_key(data: bytes) -> bytes:
        """Return what may be written down of a command. The key is the app's own, and logs are passed on."""
        return data[:2] if data[0] == DEVELOPER_KEY else data

    def _lamps(self, content: bytes) -> None:
        """Read a lamp command: 5, speed, repeat, brightness, fields, 0; anything short is "off"."""
        self.on_command(f"lamps: {hex_text(content)}")
        fields: bytes = b""
        repeat = 0
        if content and content[0] == LAMPS_FROM_LIST and len(content) >= 4:
            repeat = content[2]
            fields = content[4:]
            if fields and fields[-1] == 0:
                # the command ends with a zero, which is also the number of a8
                fields = fields[:-1]
        elif len(content) > 2 and content[0] not in (0, 2):
            self.on_command("this kind of lamp command is unknown")
            return
        self._lit = tuple(dict.fromkeys(to_field(number) for number in fields if number < 64))
        self.on_lights(Lights(self._lit, brief=bool(self._lit) and repeat != 0, occupied_only=True))

    # -------------------------------------------------------------- answers

    @staticmethod
    def _trademark() -> bytes:
        return (
            "Digital Game Technology\r\nCopyright (c) 2021 DGT\r\n"
            "software version: 1.00, build: 210722\r\n"
            f"hardware version: 1.00, serial no: {SERIAL_NUMBER}"
        ).encode()

    def _occupied(self) -> bytes:
        return bytes(1 if to_field(number) in self.pieces else 0 for number in range(64))

    def _answer(self, kind: int, content: bytes) -> None:
        length = len(content) + 3
        self.send(UART_NOTIFY, bytes((kind, length >> 7, length & 0x7F)) + content)

    def pieces_changed(self, before: dict[int, str]) -> None:
        """Report what a hand would have done: first the lifted pieces, then those put down.

        A captured piece leaves its square before the capturing piece arrives there,
        although PicoChess may only have seen the position after the move.
        """
        after = self.pieces
        changed = [square for square in range(64) if before.get(square) != after.get(square)]
        if not set(self._lit).isdisjoint(changed):
            # The real board does this by itself, and an app may leave it to the board.
            # Other apps light the same squares again as soon as they get the report.
            self._lit = ()
            self.on_lights(Lights(brief=True, occupied_only=True))
        lifted = [square for square in changed if square in before]
        # the captured piece goes first: its square is occupied again in the end
        lifted.sort(key=lambda square: square not in after)
        for square in lifted:
            self._field(square, False)
        for square in changed:
            if square in after:
                self._field(square, True)

    def _field(self, square: int, occupied: bool) -> None:
        self._answer(FIELD_UPDATE, bytes((to_field(square), int(occupied))))
