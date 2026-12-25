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

"""A simulated phone with chess apps, for the tests of the emulated Bluetooth boards.

``PegasusApp``, ``MillenniumApp`` and ``ChessnutApp`` speak to a board the way the
apps do: they were written after the published drivers of the app White Pawn
(``dgtdriver``, ``chesslinkdriver``, ``chessnutdriver``) and after recordings of the
DGT app, HIARCS and Chess.com in Universal-Chess, without copying code. They only
need something that can write to a characteristic and that passes on notifications.
That is either the protocol of a board directly, or a phone on a simulated radio
link (``Air``), which needs the package ``bumble``.

``GuidingGame`` has the habits of MoveAPiece (Copyright (C) 2026 Christian Kierdorf,
GPL-3.0-or-later), an app whose source is open. No code was copied from there either.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import Any

import chess

from appboard import chessnut, millennium, pegasus

ANSWER_TIME = 3.0
DEVELOPER_KEY = "63 07 01 02 03 04 05 06 00"  # made up: every app for the Pegasus has one of its own

Write = Callable[[str, bytes], Awaitable[None]]


class App:
    """What all apps have in common: they wait for answers and know what the board reported."""

    notify: tuple[str, ...] = ()

    def __init__(self, write: Write):
        self.write = write
        self.small_packets = False  # messages come in pieces; otherwise each one must come whole
        self.heard: list[bytes] = []  # everything the board has sent
        self.changed = asyncio.Event()
        self.faults: list[str] = []

    def received(self, uuid: str, data: bytes) -> None:
        """Take one notification."""
        self.heard.append(data)
        self.read(uuid, data)
        self.changed.set()

    def read(self, uuid: str, data: bytes) -> None:
        """Understand one notification."""
        raise NotImplementedError

    async def until(self, condition: Callable[[], object], seconds: float = ANSWER_TIME):
        """Wait until the board has said something; returns what the condition returns."""
        async with asyncio.timeout(seconds):
            while not (found := condition()):
                self.changed.clear()
                await self.changed.wait()
        return found

    async def start(self) -> None:
        """Do what the app does after the connection."""
        raise NotImplementedError

    async def light(self, squares: list[int]) -> None:
        """Switch on the lamps of these squares and all others off."""
        raise NotImplementedError

    def shows(self, before: chess.Board, move: chess.Move) -> bool:
        """Return whether the board reports the position after a move."""
        raise NotImplementedError

    def reported(self) -> set[int]:
        """Return the squares that are occupied, as far as the app knows."""
        raise NotImplementedError

    def move_made(self, position: chess.Board) -> chess.Move | None:
        """Return the legal move that the board reports."""
        for move in position.legal_moves:
            if move.promotion in (None, chess.QUEEN) and self.shows(position, move):
                return move
        return None

    def forget(self) -> None:
        """A move is complete: what was lifted before it does not matter any more."""


class PegasusApp(App):
    """An app that is connected to a DGT Pegasus. It only sees whether a square is occupied."""

    notify = (pegasus.UART_NOTIFY,)

    def __init__(self, write: Write, dgt_app: bool = False, asks_for_key: bool = False, leaves_lamps: bool = False):
        super().__init__(write)
        self.dgt_app = dgt_app  # the start sequence of the DGT app
        self.asks_for_key = asks_for_key  # the one of MoveAPiece, which complains about a refused key
        self.leaves_lamps = leaves_lamps  # never switches them off: the board does that by itself
        self.occupied: set[int] | None = None
        self.lifted: set[int] = set()
        self.answers: dict[int, bytes] = {}
        self._rest = b""

    def read(self, uuid: str, data: bytes) -> None:
        if self.small_packets:
            data = self._rest + data
            unfinished = len(data) < 3 or len(data) < (data[1] << 7 | data[2])
            self._rest = data if unfinished else b""
            if unfinished:
                return
        # one message in one notification, as the driver expects it
        if len(data) < 3 or (data[1] << 7 | data[2]) != len(data):
            self.faults.append(f"wrong length: {data.hex(' ')}")
            return
        kind, content = data[0], data[3:]
        self.answers[kind] = content
        if kind == 0x86:
            self.occupied = {number ^ 56 for number in range(64) if content[number]}
        elif kind == 0x8E and self.occupied is not None:
            square = content[0] ^ 56
            if content[1]:
                self.occupied.add(square)
            else:
                self.occupied.discard(square)
                self.lifted.add(square)

    async def _ask(self, command: int, answer: int) -> bytes:
        self.answers.pop(answer, None)
        await self.write(pegasus.UART_WRITE, bytes((command,)))
        await self.until(lambda: answer in self.answers)
        return self.answers[answer]

    async def start(self) -> None:
        if self.dgt_app:
            # reset, lamps off, developer key, trademark, version, position, reports: all in one write
            everything = f"40 60 02 00 00 {DEVELOPER_KEY} 5a 47 42 44"
            await self.write(pegasus.UART_WRITE, bytes.fromhex(everything))
            await self.until(lambda: 0x92 in self.answers and 0x86 in self.answers)
            return
        if self.asks_for_key:
            for command in ("40", DEVELOPER_KEY, "5a", "55", "47", "42", "4c", "44", "42"):
                await self.write(pegasus.UART_WRITE, bytes.fromhex(command))
            await self.until(lambda: {0x86, 0x92, 0xA0, 0xA2, 0xA5} <= self.answers.keys())
            if self.answers[0xA5] != b"\x01":
                self.faults.append("the board has refused the key")
            return
        await self.write(pegasus.UART_WRITE, b"\x40")
        await self._ask(0x45, 0x91)
        version = await self._ask(0x4D, 0x93)
        if version != b"\x01\x00":
            self.faults.append(f"this is no Pegasus: {version.hex(' ')}")
        await self.write(pegasus.UART_WRITE, bytes.fromhex(DEVELOPER_KEY))
        await self._ask(0x47, 0x92)
        await self.write(pegasus.UART_WRITE, b"\x40")
        await self._ask(0x42, 0x86)
        await self.write(pegasus.UART_WRITE, b"\x44")

    async def light(self, squares: list[int], speed: int = 2, repeat: int = 0, brightness: int = 2) -> None:
        if self.leaves_lamps and not squares:
            return
        if squares:
            content = bytes((5, speed, repeat, brightness)) + bytes(square ^ 56 for square in squares) + b"\0"
        else:
            content = b"\0\0"
        await self.write(pegasus.UART_WRITE, bytes((0x60, len(content))) + content)

    def shows(self, before: chess.Board, move: chess.Move) -> bool:
        after = before.copy(stack=False)
        after.push(move)
        if self.occupied != set(after.piece_map()):
            return False
        return not before.is_capture(move) or before.is_en_passant(move) or move.to_square in self.lifted

    def forget(self) -> None:
        self.lifted.clear()

    def reported(self) -> set[int]:
        return set(self.occupied or ())


class MillenniumApp(App):
    """An app that is connected to a Millennium board."""

    notify = (millennium.UART_NOTIFY,)

    def __init__(self, write: Write, serial: bool = False):
        super().__init__(write)
        self.serial = serial  # over the classic serial port, where the answers carry parity
        self.pieces: dict[int, str] | None = None
        self.answers: list[str] = []
        self._text = ""

    LENGTHS = {"s": 67, "l": 3, "x": 3, "w": 7, "r": 7, "v": 7}

    def read(self, uuid: str, data: bytes) -> None:
        if self.serial:
            self.faults += ["parity" for byte in data if byte.bit_count() % 2 == 0]
        self._text += bytes(byte & 0x7F for byte in data).decode("ascii")
        while self._text:
            length = self.LENGTHS.get(self._text[0])
            if length is None:
                self.faults.append(f"unknown answer {self._text!r}")
                self._text = ""
                return
            if len(self._text) < length:
                return
            message, self._text = self._text[:length], self._text[length:]
            total = 0
            for character in message[:-2]:
                total ^= ord(character)
            if message[-2:] != f"{total:02X}":  # PicoChess's own client insists on capital letters
                self.faults.append(f"wrong checksum: {message}")
            elif message[0] == "s":
                squares = message[1:65]
                self.pieces = {}
                for index, symbol in enumerate(squares):
                    if symbol != ".":
                        self.pieces[chess.square(7 - index % 8, index // 8)] = symbol
            else:
                self.answers.append(message[:-2])

    async def command(self, text: str, answer: str) -> str:
        """Send a command and wait for its acknowledgement, as the driver does."""
        total = 0
        for character in text:
            total ^= ord(character)
        data = (text + f"{total:02X}").encode()
        data = bytes(byte if byte.bit_count() % 2 else byte | 0x80 for byte in data)
        self.answers.clear()
        await self.write(millennium.UART_WRITE, data)
        await self.until(lambda: any(text.startswith(answer) for text in self.answers))
        return next(text for text in self.answers if text.startswith(answer))

    async def start(self) -> None:
        version = await self.command("V", "v")
        if version != "v3130":
            self.faults.append(f"unexpected version {version}")
        await self.command("W0203", "w0203")  # report changes only
        await self.command("W011E", "w011E")  # scan time
        await self.command("X", "x")
        self.pieces = None
        await self.write(millennium.UART_WRITE, b"S53")
        await self.until(lambda: self.pieces is not None)

    async def light(self, squares: list[int]) -> None:
        if not squares:
            await self.command("X", "x")
            return
        slots = [0] * 81
        for square in squares:
            row, column = 7 - chess.square_file(square), chess.square_rank(square)
            for corner in (0, 1, 9, 10):
                slots[row * 9 + column + corner] = 0xFF
        await self.command("L32" + "".join(f"{slot:02X}" for slot in slots), "l")

    def shows(self, before: chess.Board, move: chess.Move) -> bool:
        after = before.copy(stack=False)
        after.push(move)
        return self.pieces == {square: piece.symbol() for square, piece in after.piece_map().items()}

    def reported(self) -> set[int]:
        return set(self.pieces or ())


class ChessnutApp(App):
    """An app that is connected to a Chessnut Air."""

    notify = (chessnut.POSITION_NOTIFY, chessnut.COMMAND_NOTIFY)
    CODES = ".qkbpnRPrBNQK"

    def __init__(self, write: Write, picochess: bool = False):
        super().__init__(write)
        self.picochess = picochess  # the start sequence of PicoChess's own client
        self.pieces: dict[int, str] | None = None
        self.confirmations = 0
        self.battery: int | None = None
        self._rest = b""

    def read(self, uuid: str, data: bytes) -> None:
        if uuid == chessnut.COMMAND_NOTIFY:
            if data == b"\x23\x01\x00":
                self.confirmations += 1
            elif data[:2] == b"\x2a\x02":
                self.battery = data[2]
            elif data[:2] != b"\x32\x01":  # the number of stored games
                self.faults.append(f"unknown answer {data.hex(' ')}")
            return
        if self.small_packets:
            data = self._rest + data
            self._rest = data if len(data) < 38 else b""
            if self._rest:
                return
        if data[:2] != b"\x01\x24" or len(data) != 38:
            self.faults.append(f"not a position: {data.hex(' ')}")
            return
        self.pieces = {}
        for index in range(64):
            code = data[2 + index // 2] >> (4 if index % 2 else 0) & 0x0F
            if code:
                self.pieces[chess.square(7 - index % 8, 7 - index // 8)] = self.CODES[code]

    async def _command(self, data: bytes) -> None:
        heard = self.confirmations
        await self.write(chessnut.COMMAND_WRITE, data)
        await self.until(lambda: self.confirmations > heard)

    async def start(self) -> None:
        if self.picochess:
            await self.write(chessnut.COMMAND_WRITE, bytes.fromhex("41 01 15 31 01 00"))
        await self._command(b"\x21\x01\x00")
        await self.until(lambda: self.pieces is not None)
        await self.write(chessnut.COMMAND_WRITE, b"\x29\x01\x00")
        await self.until(lambda: self.battery is not None)

    async def light(self, squares: list[int]) -> None:
        rows = bytearray(8)
        for square in squares:
            rows[7 - chess.square_rank(square)] |= 0x80 >> chess.square_file(square)
        await self._command(b"\x0a\x08" + bytes(rows))

    def shows(self, before: chess.Board, move: chess.Move) -> bool:
        after = before.copy(stack=False)
        after.push(move)
        return self.pieces == {square: piece.symbol() for square, piece in after.piece_map().items()}

    def reported(self) -> set[int]:
        return set(self.pieces or ())


class OnlineGame:
    """A game that an app plays with the board: the opponent answers with random moves."""

    def __init__(self, app: App, opponent: chess.Color, moves: random.Random, position: chess.Board | None = None):
        self.app = app
        self.opponent = opponent
        self.moves = moves
        self.position = position or chess.Board()

    async def opponent_moves(self) -> chess.Move:
        """Choose a move, show it with the lamps and wait until it stands on the board."""
        move = self.moves.choice([move for move in self.position.legal_moves if not _underpromotes(move)])
        await self.app.light([move.from_square, move.to_square])
        await self.app.until(lambda: self.app.move_made(self.position) == move, 20)
        self._made(move)
        await self.app.light([])
        return move

    async def player_moves(self) -> chess.Move:
        """Wait until the board shows a move of the player."""
        move = await self.app.until(lambda: self.app.move_made(self.position), 20)
        self._made(move)
        return move

    def _made(self, move: chess.Move) -> None:
        self.position.push(move)
        self.app.forget()

    async def play(self, plies: int) -> None:
        """Play until the game is over or has this many moves of both sides."""
        while len(self.position.move_stack) < plies and not self.position.is_game_over():
            if self.position.turn == self.opponent:
                await self.opponent_moves()
            else:
                await self.player_moves()


class GuidingGame(OnlineGame):
    """The same with an app that helps the hand along.

    It lights its squares again after every report until its move is complete, because a
    real Pegasus switches them off when a piece leaves or reaches one of them. For a
    capture it corrects itself at once, and shows only the target while its piece is in
    the hand. A king in check stays lit until the next move.
    """

    async def opponent_moves(self) -> chess.Move:
        move = self.moves.choice([move for move in self.position.legal_moves if not _underpromotes(move)])
        both = [move.from_square, move.to_square]
        capture = self.position.is_capture(move) and not self.position.is_en_passant(move)
        if capture:
            await self.app.light(both[:1])
        await self.app.light(both)
        await self._guide(lambda: self.app.move_made(self.position) == move, both, both[1:] if capture else both)
        self._made(move)
        await self._show_check()
        return move

    async def player_moves(self) -> chess.Move:
        king = self._king_in_check()
        await self._guide(lambda: self.app.move_made(self.position), king, king)
        move = self.app.move_made(self.position)
        assert move is not None
        self._made(move)
        await self._show_check()
        return move

    async def _guide(self, done: Callable[[], object], at_first: list[int], in_hand: list[int]) -> None:
        """Wait for a move and light the squares again whenever the pieces have changed."""
        pieces = self.app.reported()
        while not done():
            await self.app.until(lambda: done() or self.app.reported() != pieces, 20)
            pieces = self.app.reported()
            lit = at_first if set(at_first[:1]) <= pieces else in_hand
            if lit and not done():
                await self.app.light(lit)

    def _king_in_check(self) -> list[int]:
        king = self.position.king(self.position.turn)
        return [king] if king is not None and self.position.is_check() else []

    async def _show_check(self) -> None:
        await self.app.light(self._king_in_check())


class BackAndForth(random.Random):
    """An opponent that takes his last move back whenever he can: the same lamps again and again."""

    last = chess.Move.null()

    def choice(self, moves):
        """Choose a move."""
        back = [move for move in moves if move.from_square == self.last.to_square != move.to_square == self.last.from_square]
        self.last = back[0] if back else super().choice(moves)
        return self.last


def _underpromotes(move: chess.Move) -> bool:
    return move.promotion not in (None, chess.QUEEN)


# --------------------------------------------------------------- the radio link


class Air:
    """The space between simulated Bluetooth adapters. Needs the package bumble."""

    def __init__(self):
        from bumble.link import LocalLink

        self.link = LocalLink()

    def controller(self, address: str, **options):
        """Return a simulated adapter that reports advertisements the way real ones do.

        The one of Bumble shows the advertisement a second time where the answer to a
        scan request belongs, and calls all of them new-style advertisements. Phones
        leave those out unless an app insists, so this makes a difference.
        """
        from bumble import hci
        from bumble.controller import Controller

        Properties = hci.HCI_LE_Set_Extended_Advertising_Parameters_Command.AdvertisingProperties
        Event = hci.HCI_LE_Extended_Advertising_Report_Event
        OldEvent = hci.HCI_LE_Advertising_Report_Event

        class Adapter(Controller):
            def send_advertising_pdu(self, packet) -> None:
                if hasattr(packet, "data"):
                    packet.response, packet.legacy = self.le_legacy_advertiser.scan_response_data, True
                    for shown in self.advertising_sets.values():
                        if shown.enabled and shown.parameters and shown.address == packet.advertiser_address:
                            packet.response = shown.scan_response_data
                            properties = shown.parameters.advertising_event_properties
                            packet.legacy = bool(properties & Properties.USE_LEGACY_ADVERTISING_PDUS)
                super().send_advertising_pdu(packet)

            def on_hci_le_set_extended_scan_parameters_command(self, command):
                self.le_scan_type = command.scan_types[0]
                return super().on_hci_le_set_extended_scan_parameters_command(command)

            def on_advertising_pdu(self, pdu) -> None:
                scanning, self.le_scan_enable = self.le_scan_enable, False
                super().on_advertising_pdu(pdu)  # connects, if the host waits for this address
                self.le_scan_enable = scanning
                if scanning and pdu.legacy:
                    self._report(pdu, False, bytes(pdu.data))
                    if self.le_scan_type:
                        self._report(pdu, True, bytes(pdu.response))

            def _report(self, pdu, response: bool, data: bytes) -> None:
                address = pdu.advertiser_address
                if self.le_features & hci.LeFeatureMask.LE_EXTENDED_ADVERTISING:
                    kind = Event.EventType.CONNECTABLE_ADVERTISING | Event.EventType.SCANNABLE_ADVERTISING
                    kind |= Event.EventType.LEGACY_ADVERTISING_PDU_USED
                    if response:
                        kind |= Event.EventType.SCAN_RESPONSE
                    report = Event.Report(
                        event_type=kind,
                        address_type=address.address_type,
                        address=address,
                        primary_phy=hci.Phy.LE_1M,
                        secondary_phy=0,
                        advertising_sid=Event.NO_ADI_FIELD_PROVIDED,
                        tx_power=Event.TX_POWER_INFORMATION_NOT_AVAILABLE,
                        rssi=-50,
                        periodic_advertising_interval=0,
                        direct_address_type=0,
                        direct_address=hci.Address.ANY,
                        data=data,
                    )
                    self.send_hci_packet(Event([report]))
                else:
                    old_kind = OldEvent.EventType.SCAN_RSP if response else OldEvent.EventType.ADV_IND
                    self.send_hci_packet(
                        OldEvent([OldEvent.Report(old_kind, address.address_type, address, data=data, rssi=-50)])
                    )

        return Adapter(address, link=self.link, public_address=address, **options)

    def adapter(self, address: str = "B8:27:EB:00:00:01", old: bool = False):
        """Return a simulated adapter, as ``open_adapter()`` would. ``old``: one with Bluetooth 4."""
        from bumble import hci
        from bumble.transport.common import AsyncPipeSink, Transport

        controller = self.controller(address)
        if old:
            controller.le_features &= ~hci.LeFeatureMask.LE_EXTENDED_ADVERTISING
        link = self.link

        class SimulatedAdapter(Transport):
            async def close(self) -> None:
                if controller in link.controllers:
                    link.remove_controller(controller)

        return SimulatedAdapter(controller, AsyncPipeSink(controller))


class Phone:
    """A phone that looks for boards and connects to them."""

    def __init__(self, transport, address: str = "F0:F1:F2:F3:F4:F5", key_file: str | None = None):
        from bumble import hci
        from bumble.device import Device, DeviceConfiguration

        config = DeviceConfiguration(
            name="phone",
            address=hci.Address(address),
            classic_enabled=True,
            keystore=f"JsonKeyStore:{key_file}" if key_file else None,
            irk=bytes(range(16)),
            le_privacy_enabled=key_file is not None,  # as phones do: another address every time
        )
        self.device = Device.from_config_with_hci(config, transport.source, transport.sink)
        self.connection: Any = None
        self.mtu = 0
        self._peer: Any = None

    async def start(self) -> None:
        """Switch Bluetooth on."""
        await self.device.power_on()

    async def look_for(self, wanted: Callable[[object], bool], seconds: float = 5.0):
        """Scan until an advertisement fits; returns it."""
        found: asyncio.Future = asyncio.get_running_loop().create_future()

        def seen(advertisement) -> None:
            if not found.done() and wanted(advertisement):
                found.set_result(advertisement)

        self.device.on("advertisement", seen)
        await self.device.start_scanning(active=True)
        try:
            return await asyncio.wait_for(found, seconds)
        finally:
            await self.device.stop_scanning()
            self.device.remove_listener("advertisement", seen)

    async def connect(self, address, mtu: int = 247) -> None:
        """Connect and find the services. ``mtu`` 0: an app that does not ask for larger packets."""
        from bumble.device import Peer

        self.connection = await self.device.connect(address)
        self._peer = Peer(self.connection)
        self.mtu = await self._peer.request_mtu(mtu) if mtu else 23
        await self._peer.discover_services()
        for service in self._peer.services:
            await service.discover_characteristics()

    def characteristic(self, uuid: str):
        """Return a characteristic of the board."""
        from bumble.core import UUID

        return self._peer.get_characteristics_by_uuid(UUID(uuid))[0]

    async def subscribe(self, app: App) -> None:
        """Pass on what the board says to the app."""
        app.small_packets = self.mtu < 100
        for uuid in app.notify:
            await self.characteristic(uuid).subscribe(lambda data, uuid=uuid: app.received(uuid, bytes(data)))

    async def write(self, uuid: str, data: bytes) -> None:
        """Write as the drivers do: with an answer, so in as many pieces as needed."""
        await self.characteristic(uuid).write_value(data, with_response=True)

    async def disconnect(self) -> None:
        """Go away."""
        if self.connection is not None:
            await self.connection.disconnect()
            self.connection = None
