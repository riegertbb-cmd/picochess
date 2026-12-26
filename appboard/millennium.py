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

"""The protocol of the Millennium ChessLink.

Messages are ASCII text with a two digit checksum. The phone reaches the board
over Bluetooth Low Energy or over a classic serial port; the characters carry an
odd parity bit there, which the real board leaves out over Bluetooth Low Energy.
The board knows its pieces. Its lamps are on the corners of the squares.

The details come from Universal-Chess (Copyright (C) 2025-2026 Adrian Dybwad),
DGTCentaur Mods (EdNekebno and contributors), both GPL-3.0-or-later, who watched
a real board, from the driver ``chesslinkdriver`` (Khadim Fall, MIT) and from
PicoChess's own client in ``eboard/chesslink``. No code was copied.
"""

import chess

from appboard.emulation import SERIAL_PORT, Advertising, Characteristic, EmulatedBoard, Lights, Service

UART_SERVICE = "49535343-fe7d-4ae5-8fa9-9fafd205e455"
UART_CONFIG = "49535343-6daa-4d02-abf6-19569aca69fe"
UART_CONTROL = "49535343-aca3-481c-91ec-d85e28a60318"
UART_NOTIFY = "49535343-1e4d-4bd9-ba61-23c647249616"
UART_WRITE = "49535343-8841-43f4-a8d4-ecbe34729bb3"
UART_EXTRA = "49535343-026e-3a9b-954c-97daef17e26e"

DEVICE_INFORMATION = "180A"
DEVICE_TEXTS = (
    ("2A29", b"MCHP"),  # manufacturer
    ("2A24", b"BT5056"),  # model
    ("2A25", b"3481F4ED7834"),  # serial number
    ("2A27", b"5056_SPP     "),  # hardware
    ("2A26", b"2220013"),  # firmware
    ("2A28", b"0000"),  # software
    ("2A23", bytes(8)),  # system id
    ("2A2A", bytes.fromhex("0001000400000000")),  # regulatory certification
    ("2A50", bytes.fromhex("010D0000000100")),  # PnP id
)

LAMPS = 81
# characters that follow the letter of a command, without the checksum
COMMAND_LENGTHS: dict[str, tuple[int, ...]] = {
    "S": (0,),
    "V": (0,),
    "X": (0,),
    "T": (0,),
    "R": (2,),
    "W": (4,),
    "L": (2 + 2 * LAMPS,),
    # The Chess.com app sends something along with this command that nobody has described.
    "I": (0, 1, 2, 3, 4),
}

# the settings of the board and what they are when nothing was written
SCAN_TIME = 0x01
REPORTS = 0x02
REPORT_TIME = 0x03
DEFAULT_SETTINGS = {0x00: 0x00, SCAN_TIME: 20, REPORTS: 0x00, REPORT_TIME: 0x00, 0x04: 0x0F}
REPORTS_EVERY_SCAN, REPORTS_OFF, REPORTS_TIMED = 0, 1, 2

# The real board repeats its position with every scan, 24 times a second. That is
# more than a phone needs to hear about a position that has not changed.
REPEAT_TIME = 1.0
REST_TIMEOUT = 2.0
# how long an identity command may stay without a valid checksum before it is answered anyway
IDENTITY_PATIENCE = 0.3


def corner_lamps(square: int) -> frozenset[int]:
    """Return the four lamps around a square."""
    row, column = 7 - chess.square_file(square), chess.square_rank(square)
    first = row * 9 + column
    return frozenset((first, first + 1, first + 9, first + 10))


def checksum(text: str) -> str:
    """Return the checksum of a message: all characters combined by exclusive or."""
    total = 0
    for character in text:
        total ^= ord(character)
    return f"{total:02X}"


def with_parity(data: bytes) -> bytes:
    """Set the top bit of every character so that its number of ones is odd."""
    return bytes(byte if byte.bit_count() % 2 else byte | 0x80 for byte in data)


class MillenniumBoard(EmulatedBoard):
    """A Millennium board with a ChessLink module."""

    key = "millennium"
    label = "Millennium ChessLink"
    default_name = "MILLENNIUM CHESS"
    interval = 0.1
    classic = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = dict(DEFAULT_SETTINGS)
        self._channel = UART_NOTIFY
        self._rest = ""
        self._rest_since = 0.0
        self._reported = 0.0

    def services(self) -> tuple[Service, ...]:
        write = ("write", "write-without-response")
        return (
            Service(DEVICE_INFORMATION, tuple(Characteristic(uuid, ("read",), text) for uuid, text in DEVICE_TEXTS)),
            Service(
                UART_SERVICE,
                (
                    Characteristic(UART_CONFIG, ("read", "write"), bytes.fromhex("00240024000000F401")),
                    Characteristic(UART_CONTROL, ("write", "notify")),
                    Characteristic(UART_NOTIFY, ("read",) + write + ("notify",)),
                    Characteristic(UART_WRITE, write),
                    Characteristic(UART_EXTRA, ("write", "notify")),
                ),
            ),
        )

    def advertising(self) -> Advertising:
        return Advertising(self.name, tx_power=0)

    def connected(self) -> None:
        super().connected()
        self._settings = dict(DEFAULT_SETTINGS)
        self._channel = UART_NOTIFY
        self._rest = ""
        self._reported = self.clock()

    # ------------------------------------------------------------- commands

    def receive(self, channel: str, data: bytes) -> None:
        if channel not in (UART_WRITE, UART_NOTIFY, SERIAL_PORT):
            return  # the settings of the Bluetooth chip, not of the board
        # answers go where the last command came from
        self._channel = SERIAL_PORT if channel == SERIAL_PORT else UART_NOTIFY
        now = self.clock()
        if self._rest and now - self._rest_since > REST_TIMEOUT:
            self.on_command(f"dropped an unfinished command: {self._rest!r}")
            self._rest = ""
        text = self._rest + bytes(byte & 0x7F for byte in data).decode("ascii")
        self._rest = ""
        skipped = ""
        while text:
            lengths = COMMAND_LENGTHS.get(text[0])
            if lengths is None:  # line ends and noise between two commands
                skipped, text = skipped + text[0], text[1:]
                continue
            taken = self._complete(text, lengths)
            if taken:
                message = text[: taken - self._checksum_length()]
                text = text[taken:]
                self._command(message[0], message[1:])
            elif len(text) < 1 + lengths[-1] + self._checksum_length():
                self._rest, self._rest_since = text, now
                break
            else:
                if text[0] == "I":
                    self._command("I", "")
                skipped, text = skipped + text[0], text[1:]
        if skipped.strip("\r\n\0"):
            self.on_command(f"skipped: {skipped!r}")

    def _checksum_length(self) -> int:
        """Return 2, or 0 after the app has switched the checksum off."""
        return 0 if self._settings[0x00] & 0x01 else 2

    def _complete(self, text: str, lengths: tuple[int, ...]) -> int:
        """Return how many characters the command at the start of the text has, 0 if it is not complete."""
        for length in lengths:
            end = 1 + length
            taken = end + self._checksum_length()
            if len(text) >= taken and (taken == end or text[end:taken].upper() == checksum(text[:end])):
                return taken
        return 0

    def _command(self, command: str, content: str) -> None:
        if command == "I":
            self.on_command(f"identity {content!r}" if content else "identity")
            # The line end belongs to it: HIARCS reads on until it finds one.
            self._answer("i0055mm\n")
            return
        try:
            numbers = bytes.fromhex(content)
        except ValueError:
            numbers = b""
        if len(numbers) * 2 != len(content):  # fromhex() passes over blanks, and the digits are counted on below
            self.on_command(f"not a number: {command}{content}")
            return
        if command == "S":
            self.on_command("position")
            self._report()
        elif command == "V":
            self.on_command("version")
            self._answer("v3130")
        elif command == "X":
            self.on_command("lamps off")
            self._answer("x")
            self.on_lights(Lights(corners=True))
        elif command == "L":
            self._lamps(numbers)
        elif command == "W":
            self.on_command(f"set {numbers[0]:02X} to {numbers[1]:02X}")
            self._settings[numbers[0]] = numbers[1]
            self._answer("w" + content.upper())
        elif command == "R":
            self.on_command(f"read setting {numbers[0]:02X}")
            self._answer(f"r{numbers[0]:02X}{self._settings.get(numbers[0], 0):02X}")
        elif command == "T":
            # The real board restarts and says nothing.
            self.on_command("reset")
            self._settings = dict(DEFAULT_SETTINGS)
            self.on_lights(Lights(corners=True))

    def _lamps(self, numbers: bytes) -> None:
        """Every lamp has eight time slots, one bit each. Any bit means that the lamp is in use."""
        lit = tuple(lamp for lamp, slots in enumerate(numbers[1:]) if slots)
        self.on_command("lamps: " + (" ".join(f"{lamp}={numbers[1 + lamp]:02X}" for lamp in lit) or "off"))
        self._answer("l")
        self.on_lights(Lights(lit, corners=True))

    # -------------------------------------------------------------- answers

    def _position(self) -> str:
        """Return the 64 squares from h1, g1 ... a1 to h8 ... a8, a dot for an empty one."""
        return "".join(
            self.pieces.get(chess.square(file, rank), ".") for rank in range(8) for file in range(7, -1, -1)
        )

    def _report(self) -> None:
        self._reported = self.clock()
        self._answer("s" + self._position())

    def _answer(self, message: str) -> None:
        data = (message + checksum(message)).encode("ascii")
        self.send(self._channel, with_parity(data) if self._channel == SERIAL_PORT else data)

    def pieces_changed(self, before: dict[int, str]) -> None:
        if self._settings[REPORTS] & 0x07 not in (REPORTS_OFF, REPORTS_TIMED):
            self._report()

    def tick(self) -> None:
        """Repeat the position if the app has asked the board to do that."""
        if not self.online:
            return
        if self._rest.startswith("I") and self.clock() - self._rest_since > IDENTITY_PATIENCE:
            self.on_command(f"identity without a checksum: {self._rest!r}")
            self._rest = ""
            self._command("I", "")
        reports = self._settings[REPORTS] & 0x07
        if reports == REPORTS_EVERY_SCAN:
            pause = REPEAT_TIME
        elif reports == REPORTS_TIMED:
            pause = max(self.interval, self._settings[REPORT_TIME] * 0.004096)
        else:
            return
        if self.clock() - self._reported >= pause:
            self._report()
