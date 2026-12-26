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

"""What the emulated boards have in common.

An ``EmulatedBoard`` is the protocol of one board and nothing else. It describes
the Bluetooth services of the real board, answers what an app writes and reports
the pieces. It has no Bluetooth and no asyncio code: the radio calls it and gets
its output through callbacks, and so do the tests.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

import chess

# The channel of a board that also speaks classic Bluetooth. Used in place of the
# UUID of a characteristic.
SERIAL_PORT = "serial port"


@dataclass(frozen=True)
class Characteristic:
    """One value of a Bluetooth service, with what a phone may do with it."""

    uuid: str
    properties: tuple[str, ...]  # read, write, write-without-response, notify, indicate
    value: bytes = b""


@dataclass(frozen=True)
class Service:
    """A Bluetooth Low Energy service and its characteristics, in the order of the real board."""

    uuid: str
    characteristics: tuple[Characteristic, ...]


@dataclass(frozen=True)
class Advertising:
    """What the board sends out so that apps can find it."""

    name: str
    service_uuids: tuple[str, ...] = ()
    manufacturer_data: tuple[int, bytes] | None = None  # company number and data
    tx_power: int | None = None


@dataclass(frozen=True)
class Lights:
    """The lamps that an app has switched on.

    The Pegasus and the Chessnut have a lamp on every square. ``lit`` then holds
    squares as python-chess counts them, in the order the app named them. The
    Millennium board has its lamps where four squares meet: ``corners`` is true
    and ``lit`` holds the numbers of these lamps, 0 to 80.
    """

    lit: tuple[int, ...] = ()
    corners: bool = False
    # lamps that go off on their own after a moment, as an app's confirmation does;
    # without any lamps: the board has switched them off, not the app
    brief: bool = False
    # the board only tells the app which squares are occupied, not what stands there
    occupied_only: bool = False

    def __bool__(self) -> bool:
        return bool(self.lit)


def read_placement(placement: str) -> dict[int, str]:
    """Return the pieces of the first field of a FEN as square -> symbol.

    Raises ValueError for anything that is not a placement.
    """
    board = chess.BaseBoard(placement.split(" ")[0])
    return {square: piece.symbol() for square, piece in board.piece_map().items()}


def hex_text(data: bytes) -> str:
    """Return bytes the way people read them in a protocol listing."""
    return " ".join(f"{byte:02x}" for byte in data)


def _ignore(*_args: object) -> None:
    """Stand in for a callback that nobody has set."""


class EmulatedBoard:
    """One emulated board. Subclasses fill in the protocol.

    ``send`` gets the UUID of a characteristic (or ``SERIAL_PORT``) and the bytes
    of one message, which must reach the phone as one notification. ``on_lights``
    gets the lamps whenever the app sets them. ``on_command`` gets a short English
    text for every command, so that a person can follow what an app does.
    """

    # the name in settings and in the protocol with the helper
    key = ""
    # what people call the real board
    label = ""
    default_name = ""
    # seconds between two calls of tick(); 0 if the board does nothing by itself
    interval = 0.0
    # whether the real board also offers a serial port over classic Bluetooth
    classic = False

    def __init__(
        self,
        placement: str = chess.STARTING_BOARD_FEN,
        name: str = "",
        clock: Callable[[], float] = time.monotonic,
    ):
        self.name = name or self.default_name
        self.clock = clock  # seconds; tests bring a clock of their own
        self.pieces = read_placement(placement)
        self.online = False
        self.send: Callable[[str, bytes], None] = _ignore
        self.on_lights: Callable[[Lights], None] = _ignore
        self.on_command: Callable[[str], None] = _ignore

    def services(self) -> tuple[Service, ...]:
        """Return the services of the real board."""
        raise NotImplementedError

    def advertising(self) -> Advertising:
        """Return what the real board sends out while no phone is connected."""
        raise NotImplementedError

    def connected(self) -> None:
        """A phone has connected: forget what the last one had set."""
        self.online = True

    def disconnected(self) -> None:
        """The phone is gone. Its lamps go out."""
        self.online = False
        self.on_lights(Lights())

    def receive(self, channel: str, data: bytes) -> None:
        """Take what the app wrote to a characteristic (or to ``SERIAL_PORT``)."""
        raise NotImplementedError

    def set_placement(self, placement: str) -> None:
        """Take the pieces that stand on the real board now."""
        pieces = read_placement(placement)
        if pieces == self.pieces:
            return
        before, self.pieces = self.pieces, pieces
        if self.online:
            self.pieces_changed(before)

    def pieces_changed(self, before: dict[int, str]) -> None:
        """Report the change to the app."""
        raise NotImplementedError

    def tick(self) -> None:
        """Do what the real board does by itself, every ``interval`` seconds."""
