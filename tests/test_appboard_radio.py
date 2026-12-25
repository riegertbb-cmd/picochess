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


"""The Bluetooth side of the app board, with a simulated radio and a simulated phone.

These tests need the package bumble, which PicoChess itself does not use. Without
it they are skipped.
"""

import argparse
import asyncio
import contextlib
import errno
import io
import json
import logging
import os
import random
import socket
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import chess

from appboard import texts
from appboard.boards import BOARDS
from appboard.emulation import Lights
from appboard.link import HelperLink
from appboard.moves import LampReader, placements_during
from tests.appboard_phone import Air, ChessnutApp, MillenniumApp, OnlineGame, PegasusApp, Phone

try:
    from bumble import core, rfcomm

    from appboard import adapter, helper, radio, tryout
except ImportError:
    core = None  # type: ignore[assignment]

needs_bumble = unittest.skipUnless(core, "the package bumble is not installed")


def setUpModule():
    # the simulated adapter does not know every command, and some tests do things wrong on purpose
    for name in ("bumble", "appboard"):
        logging.getLogger(name).setLevel(logging.CRITICAL)


def tearDownModule():
    for name in ("bumble", "appboard"):
        logging.getLogger(name).setLevel(logging.NOTSET)


APPS = {"pegasus": PegasusApp, "millennium": MillenniumApp, "chessnut": ChessnutApp}
ADAPTER = "B8:27:EB:00:00:01"
PHONE = "C0:EE:FB:00:00:02"


async def until(condition, seconds: float = 5.0):
    """Wait for something and return it."""
    async with asyncio.timeout(seconds):
        while not (found := condition()):
            await asyncio.sleep(0.01)
    return found


@needs_bumble
class TestAdvertising(unittest.TestCase):
    """What a phone sees before it connects."""

    def test_it_fits_whatever_the_name_is(self):
        for key, board in BOARDS.items():
            for name in ("", "x", "Omas Brett", "x" * helper.NAME_LIMIT):
                with self.subTest(board=key, name=name):
                    data, response = radio.advertising_data(board(name=name).advertising())
                    self.assertLessEqual(len(data), 31)
                    self.assertLessEqual(len(response), 31)
                    fields = core.AdvertisingData.from_bytes(data + response)
                    shown = fields.get(core.AdvertisingData.Type.COMPLETE_LOCAL_NAME)
                    self.assertEqual(shown, name or board.default_name)

    def test_what_the_apps_look_for(self):
        seen = {key: radio.advertising_data(board().advertising()) for key, board in BOARDS.items()}
        service = bytes.fromhex("6e400001b5a3f393e0a9e50e24dcca9e")[::-1]
        self.assertIn(b"\x11\x07" + service, seen["pegasus"][0])
        self.assertIn(b"DGT_PEGASUS", seen["pegasus"][1])
        self.assertIn(b"MILLENNIUM CHESS", seen["millennium"][0])
        self.assertIn(bytes.fromhex("11ff 5044 4353b953056400003e9751101b00"), seen["chessnut"][0])

    def test_every_board_has_an_address_of_its_own_that_stays(self):
        addresses = {radio.board_address(seed, key) for seed in (b"a" * 16, b"b" * 16) for key in BOARDS}
        self.assertEqual(len(addresses), 6)
        self.assertEqual(radio.board_address(b"a" * 16, "pegasus"), radio.board_address(b"a" * 16, "pegasus"))
        for address in addresses:
            self.assertEqual(int(address[:2], 16) & 0xC0, 0xC0)  # "random, but does not change"


class RadioCase(unittest.IsolatedAsyncioTestCase):
    """A helper with a simulated adapter, and a phone nearby."""

    old = False
    phone: Phone

    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = str(self.directory / "socket")
        self.air = Air()
        self.opened = 0
        self.helper = helper.Helper(self.open_adapter, self.directory)
        self.server = asyncio.create_task(helper.serve(self.helper, self.path))
        await until(lambda: os.path.exists(self.path))
        self.events: list[dict] = []
        self.links: list[HelperLink] = []
        self.phone_adapter: Any = None

    async def asyncTearDown(self):
        for link in self.links:
            await link.close()
        await until(lambda: self.helper.unused.is_set())
        self.server.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.server

    async def open_adapter(self):
        self.opened += 1
        self.adapter = self.air.adapter(ADAPTER, old=self.old)
        return self.adapter

    async def show(self, key: str, events: list[dict] | None = None, **options) -> HelperLink:
        """Show a board and wait until it is visible."""
        events = self.events if events is None else events
        link = HelperLink(events.append, self.path)
        self.links.append(link)
        await link.open()
        link.start(key, chess.STARTING_BOARD_FEN, **options)
        await until(lambda: self.state(events) not in ("", "starting"))
        return link

    @staticmethod
    def state(events: list[dict]) -> str:
        return next((event["state"] for event in reversed(events) if event["event"] == "state"), "")

    def reason(self) -> str:
        return next((event["reason"] for event in reversed(self.events) if event["event"] == "state"), "")

    async def find(self, key: str):
        """Let the phone look for the board as an app does."""
        wanted = BOARDS[key]().advertising()

        def fits(advertisement) -> bool:
            text = advertisement.data.to_string()
            return (
                (wanted.manufacturer_data is not None and wanted.manufacturer_data[1].hex() in text)
                or any(uuid.upper() in text for uuid in wanted.service_uuids)
                or wanted.name in text
            )

        return (await self.phone.look_for(fits)).address

    async def new_phone(self, key_file: str | None = None) -> None:
        """Switch a phone on, in place of the one before."""
        if self.phone_adapter is not None:
            await self.phone_adapter.close()
        self.phone_adapter = self.air.adapter(PHONE)
        self.phone = Phone(self.phone_adapter, key_file=key_file)
        await self.phone.start()

    async def connect(self, key: str, app, mtu: int = 247) -> None:
        """Connect the phone and start the app."""
        if self.phone_adapter is None:
            await self.new_phone()
        await self.phone.connect(await self.find(key), mtu)
        app.write = self.phone.write
        await self.phone.subscribe(app)
        await app.start()


@needs_bumble
class TestOverTheAir(RadioCase):
    """From the app to the lamp reader and back, with everything in between."""

    async def play(self, key: str, app, opponent: chess.Color, mtu: int = 247, plies: int = 12) -> None:
        link = await self.show(key)
        self.assertEqual(self.state(self.events), "waiting")
        await self.connect(key, app, mtu)
        await until(lambda: self.state(self.events) == "connected")
        hands, reader, loop = random.Random(5), LampReader(), asyncio.get_running_loop()
        game = OnlineGame(app, opponent, random.Random(6))
        playing = asyncio.create_task(game.play(plies))
        heard = 0
        while not playing.done():
            await asyncio.sleep(0.01)
            for event in self.events[heard:]:
                if event["event"] == "lights":
                    reader.set_lights(Lights(tuple(event["lit"]), event["corners"], event["brief"]), loop.time())
            heard = len(self.events)
            if game.position.board_fen() != reader.board.board_fen() or playing.done():
                continue
            if game.position.turn == opponent:
                reading = reader.look(loop.time())
                if reading is None or reading.move is None:
                    continue
                assert reading.board is not None
                before, move = reading.board, reading.move
            else:
                before = game.position.copy()
                move = hands.choice([move for move in before.legal_moves if move.promotion in (None, chess.QUEEN)])
            for placement in placements_during(before, move):
                reader.set_pieces(placement, loop.time())
                link.position(placement)
                await asyncio.sleep(0.005)
        await playing
        self.assertEqual(app.faults, [])
        self.assertEqual(len(game.position.move_stack), plies)

    async def test_pegasus(self):
        await self.play("pegasus", PegasusApp(None), chess.BLACK)

    async def test_pegasus_with_the_dgt_app(self):
        await self.play("pegasus", PegasusApp(None, dgt_app=True), chess.WHITE)

    async def test_millennium(self):
        await self.play("millennium", MillenniumApp(None), chess.BLACK)

    async def test_chessnut(self):
        await self.play("chessnut", ChessnutApp(None), chess.WHITE)

    async def test_chessnut_with_the_start_sequence_of_picochess(self):
        await self.play("chessnut", ChessnutApp(None, picochess=True), chess.BLACK)

    async def test_apps_that_do_not_ask_for_larger_packets(self):
        self.old = True  # an adapter with Bluetooth 4 as well, as in a Raspberry Pi 3
        for key in BOARDS:
            with self.subTest(board=key):
                await self.play(key, APPS[key](None), chess.BLACK, mtu=0, plies=6)
                self.assertEqual(self.phone.mtu, 23)
                await self.phone.disconnect()
                await self.links.pop().close()
                self.events.clear()

    async def test_the_name_is_seen(self):
        """Many apps go by the name. It may come with the answer to a scan request."""
        for self.old in (False, True):
            for key, board in BOARDS.items():
                with self.subTest(board=key, old=self.old):
                    link = await self.show(key)
                    await self.new_phone()
                    name = core.AdvertisingData.Type.COMPLETE_LOCAL_NAME
                    await self.phone.look_for(lambda seen: seen.data.get(name) == board.default_name)
                    await link.close()
                    await until(lambda: self.helper.unused.is_set())

    async def test_a_phone_that_goes_and_comes_back(self):
        await self.show("millennium")
        for _ in range(3):
            app = MillenniumApp(None)
            await self.connect("millennium", app)
            await until(lambda: self.state(self.events) == "connected")
            self.assertEqual(app.pieces[chess.E1], "K")
            await self.phone.disconnect()
            await until(lambda: self.state(self.events) == "waiting")
        self.assertEqual(self.events[-1]["detail"], "ended by the app")
        self.assertEqual(self.opened, 1)

    async def test_a_phone_that_insists_on_pairing_finds_the_board_again(self):
        """The phone changes its address all the time, and the computer is restarted in between."""
        key_file = str(self.directory / "phone.json")
        for attempt in range(3):
            link = await self.show("chessnut")
            await self.new_phone(key_file)
            app = ChessnutApp(None)
            await self.connect("chessnut", app)
            if attempt == 0:
                await self.phone.connection.pair()
            else:
                await self.phone.connection.encrypt()
            self.assertTrue(self.phone.connection.is_encrypted)
            await app.light([chess.E7, chess.E5])
            await until(lambda: self.events[-1]["event"] == "lights")
            await self.phone.disconnect()
            await link.close()
            await until(lambda: self.helper.unused.is_set())

    async def test_the_serial_port_of_the_millennium_board(self):
        for self.old in (False, True):
            with self.subTest(old=self.old):
                link = await self.show("millennium")
                await self.new_phone()
                connection = await self.phone.device.connect(
                    ADAPTER + "/P", transport=core.PhysicalTransport.BR_EDR, timeout=5
                )
                channel = await rfcomm.find_rfcomm_channel_with_uuid(connection, core.BT_SERIAL_PORT_SERVICE)
                port = await (await rfcomm.Client(connection).start()).open_dlc(channel)

                async def write(_uuid: str, data: bytes, port=port) -> None:
                    port.write(data)

                app = MillenniumApp(write, serial=True)
                port.sink = lambda data, app=app: app.received("", bytes(data))
                await app.start()
                await app.light([chess.E7, chess.E5])
                await until(lambda: self.events[-1].get("lit"))
                self.assertEqual(self.state(self.events), "connected")
                link.position("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
                await app.until(lambda: app.pieces.get(chess.E4) == "P")
                self.assertEqual(app.faults, [])
                await connection.disconnect()
                await until(lambda: self.state(self.events) == "waiting")
                await link.close()
                await until(lambda: self.helper.unused.is_set())

    async def test_the_serial_port_can_be_left_out(self):
        await self.show("millennium", classic=False)
        await self.new_phone()
        # a real adapter would not even answer; the simulated one does, but offers nothing
        connection = await self.phone.device.connect(
            ADAPTER + "/P", transport=core.PhysicalTransport.BR_EDR, timeout=5
        )
        self.assertIsNone(await rfcomm.find_rfcomm_channel_with_uuid(connection, core.BT_SERIAL_PORT_SERVICE))


@needs_bumble
class TestHelper(RadioCase):
    """The process that has the right to use the adapter."""

    async def test_the_next_client_gets_its_turn(self):
        first = await self.show("pegasus")
        events: list[dict] = []
        waiting = asyncio.create_task(self.show("chessnut", events))
        await asyncio.sleep(0.3)
        self.assertEqual(events, [])
        await first.close()
        await waiting
        self.assertEqual(self.state(events), "waiting")

    async def test_a_client_does_not_wait_for_ever(self):
        await self.show("pegasus")
        events: list[dict] = []
        with patch.object(helper, "TURN_TIMEOUT", 0.2):
            await self.show("chessnut", events)
        self.assertEqual((events[0]["state"], events[0]["reason"]), ("error", "in use"))
        self.assertEqual(self.state(self.events), "waiting")

    async def test_another_board_without_closing_the_connection(self):
        link = await self.show("pegasus")
        link.start("chessnut", chess.STARTING_BOARD_FEN)
        await until(lambda: "visible as Chessnut Air" in [event.get("detail") for event in self.events])
        await self.new_phone()
        await self.find("chessnut")
        with self.assertRaises(TimeoutError):
            await self.phone.look_for(lambda seen: "6E400001" in seen.data.to_string(), 0.5)

    async def test_requests_that_make_no_sense(self):
        reader, writer = await asyncio.open_unix_connection(self.path)
        for request in (
            b"nonsense\n",
            b"[]\n",
            b'{"do": "dance"}\n',
            b'{"do": "start", "board": "centaur", "placement": "8/8/8/8/8/8/8/8"}\n',
            b'{"do": "start", "board": "pegasus", "placement": "nonsense"}\n',
            b'{"do": "start", "board": "pegasus"}\n',
            json.dumps({"do": "start", "board": "pegasus", "placement": "8/8/8/8/8/8/8/8", "name": "x" * 30}).encode()
            + b"\n",
            b'{"do": "start", "board": "pegasus", "placement": "8/8/8/8/8/8/8/8", "name": "a\\nb"}\n',
        ):
            with self.subTest(request=request):
                writer.write(request)
                answer = json.loads(await asyncio.wait_for(reader.readline(), 5))
                self.assertEqual((answer["state"], answer["reason"]), ("error", "bad request"))
        self.assertEqual(self.opened, 0)
        writer.write(b'{"do": "position", "placement": "8/8/8/8/8/8/8/8"}\n{"do": "stop"}\n')
        self.assertEqual(json.loads(await asyncio.wait_for(reader.readline(), 5))["state"], "off")
        writer.close()

    async def test_a_line_that_never_ends(self):
        _reader, writer = await asyncio.open_unix_connection(self.path)
        writer.write(b"x" * 20000)
        await until(lambda: self.helper.unused.is_set() and self.helper.clients == 0)
        writer.close()
        await self.show("pegasus")  # the next one is served

    async def test_why_there_is_no_adapter(self):
        async def refuse():
            raise adapter.AdapterError("blocked", "rfkill")

        self.helper.open_adapter = refuse
        await self.show("pegasus")
        self.assertEqual((self.state(self.events), self.reason()), ("error", "blocked"))

    async def test_an_adapter_that_says_nothing(self):
        class Mute(Air):
            def adapter(self, address: str = "", old: bool = False):
                from bumble.transport.common import BaseSource, Transport

                class Deaf:
                    def on_packet(self, packet: bytes) -> None:
                        pass

                return Transport(BaseSource(), Deaf())

        self.air = Mute()
        with patch.object(helper, "START_TIMEOUT", 0.3):
            await self.show("pegasus")
        self.assertEqual((self.state(self.events), self.reason()), ("error", "silent"))

    async def test_an_adapter_that_is_pulled_out(self):
        await self.show("pegasus")
        self.adapter.source.terminated.set_result(None)
        await until(lambda: self.state(self.events) == "error")
        self.assertEqual(self.reason(), "lost")
        await self.links.pop().close()
        self.events.clear()
        await self.show("pegasus")  # it is there again
        self.assertEqual(self.state(self.events), "waiting")

    async def test_the_client_disappears(self):
        link = await self.show("pegasus")
        link._writer.transport.abort()
        await until(lambda: self.helper.unused.is_set())
        self.assertNotIn(ADAPTER, [str(item.public_address)[:17] for item in self.air.link.controllers])

    async def test_it_ends_when_nobody_needs_it(self):
        path = str(self.directory / "second")
        second = helper.Helper(self.open_adapter, self.directory)
        serving = asyncio.create_task(helper.serve(second, path, idle=0.3))
        await until(lambda: os.path.exists(path))
        _reader, writer = await asyncio.open_unix_connection(path)
        await asyncio.sleep(0.8)
        self.assertFalse(serving.done())
        writer.close()
        await asyncio.wait_for(serving, 3)

    async def test_the_address_stays_after_a_restart(self):
        seed = self.helper.seed()
        self.assertEqual(helper.Helper(self.open_adapter, self.directory).seed(), seed)
        nowhere = helper.Helper(self.open_adapter, self.directory / "missing")
        with self.assertLogs("appboard.helper", "WARNING"):
            self.assertEqual(len(nowhere.seed()), 16)


@needs_bumble
class TestAdapter(unittest.IsolatedAsyncioTestCase):
    """Taking the adapter away from the system, with the kernel replaced."""

    async def test_why_it_does_not_work(self):
        for number, reason in (
            (errno.ENODEV, "missing"),
            (errno.EPERM, "permission"),
            (errno.ERFKILL, "blocked"),
            (errno.EUSERS, "taken"),
            (errno.EIO, "failed"),
        ):
            with (
                self.subTest(reason=reason),
                patch.object(adapter, "_open_socket", lambda: socket.socket(socket.AF_UNIX)),
                patch.object(adapter, "_take", side_effect=OSError(number, "no")),
                self.assertRaises(adapter.AdapterError) as caught,
            ):
                await adapter.open_adapter()
            self.assertEqual(caught.exception.reason, reason)

    async def test_a_computer_without_bluetooth(self):
        with (
            patch.object(adapter.socket, "socket", side_effect=OSError(errno.EAFNOSUPPORT, "no")),
            self.assertRaises(adapter.AdapterError) as caught,
        ):
            await adapter.open_adapter()
        self.assertEqual(caught.exception.reason, "unsupported")

    async def test_an_adapter_that_is_busy_for_a_moment(self):
        """The system may switch it on again just when it was switched off."""
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_NONBLOCK)
        busy = OSError(errno.EBUSY, "busy")
        with (
            patch.object(adapter, "_open_socket", lambda: ours),
            patch.object(adapter, "_take", side_effect=[busy, busy, None]) as take,
            patch.object(adapter, "TAKE_PAUSE", 0.01),
        ):
            transport = await adapter.open_adapter(1)
        self.assertEqual(take.call_count, 3)
        self.assertEqual(take.call_args.args[1], 1)
        with patch.object(adapter, "TAKE_TIMEOUT", 0.05), patch.object(adapter, "TAKE_PAUSE", 0.01):
            with (
                patch.object(adapter, "_open_socket", lambda: socket.socket(socket.AF_UNIX)),
                patch.object(adapter, "_take", side_effect=busy),
                self.assertRaises(adapter.AdapterError) as caught,
            ):
                await adapter.open_adapter()
        self.assertEqual(caught.exception.reason, "busy")

        # what is said on the socket
        heard: list[bytes] = []

        class Listener:
            def on_packet(self, packet: bytes) -> None:
                heard.append(packet)

        transport.source.set_packet_sink(Listener())
        reset = bytes.fromhex("01030c00")
        transport.sink.on_packet(reset)
        self.assertEqual(theirs.recv(100), reset)
        done = bytes.fromhex("040e0401030c00")
        theirs.send(done)
        await until(lambda: heard)
        self.assertEqual(heard, [done])

        # more than the kernel takes at once: nothing is lost and the order stays
        packets = [bytes((2, number & 0xFF, number >> 8)) + bytes(1500) for number in range(600)]
        for packet in packets:
            transport.sink.on_packet(packet)
        received: list[bytes] = []
        async with asyncio.timeout(5):
            while len(received) < len(packets):
                try:
                    received.append(theirs.recv(4096))
                except BlockingIOError:
                    await asyncio.sleep(0)
        self.assertEqual(received, packets)

        # the adapter is pulled out
        theirs.close()
        await asyncio.wait_for(transport.source.terminated, 5)
        transport.sink.on_packet(reset)  # nobody listens, and nothing happens
        await transport.close()
        self.assertEqual(ours.fileno(), -1)

    async def test_a_blocked_adapter_is_free_for_a_while(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(adapter, "ADAPTERS", Path(directory)):
            locks = [Path(directory, *name) / "soft" for name in (("hci0", "rfkill3"), ("hci1", "rfkill4"))]
            for lock in locks:
                lock.parent.mkdir(parents=True)
                lock.write_text("1\n")
            with adapter.unblocked("0") as was_blocked:
                self.assertTrue(was_blocked)
                self.assertEqual([lock.read_text().strip() for lock in locks], ["0", "1"])
            self.assertEqual([lock.read_text().strip() for lock in locks], ["1", "1"])
            with patch.object(Path, "write_text", side_effect=PermissionError), adapter.unblocked("0") as was_blocked:
                self.assertFalse(was_blocked)  # and the reason comes when the adapter is taken
            locks[0].write_text("0\n")
            for other in ("0", "7", "tcp-client:127.0.0.1:6500"):
                with self.subTest(adapter=other), adapter.unblocked(other) as was_blocked:
                    self.assertFalse(was_blocked)
            self.assertEqual([lock.read_text().strip() for lock in locks], ["0", "1"])


@needs_bumble
class TestStateDirectory(unittest.TestCase):
    """Where the addresses of the boards and the keys of phones are kept."""

    def test_the_test_program_with_sudo_uses_the_one_of_the_service(self):
        with patch.object(Path, "mkdir"), patch.dict(os.environ, {"HOME": "/home/player"}):
            os.environ.pop("STATE_DIRECTORY", None)
            with patch.object(helper.os, "geteuid", return_value=1000):
                self.assertEqual(helper.make_state_directory(), Path("/home/player/.local/state/picochess-appboard"))
            with patch.object(helper.os, "geteuid", return_value=0):
                self.assertEqual(helper.make_state_directory(), Path("/var/lib/picochess-appboard"))
            os.environ["STATE_DIRECTORY"] = "/var/lib/picochess-appboard"  # systemd says it
            self.assertEqual(helper.make_state_directory(), Path("/var/lib/picochess-appboard"))
            self.assertEqual(helper.make_state_directory("/tmp/own"), Path("/tmp/own"))

    def test_nobody_else_can_read_it(self):
        with tempfile.TemporaryDirectory() as directory:
            made = helper.make_state_directory(f"{directory}/some/where")
            self.assertEqual(stat.S_IMODE(made.stat().st_mode), 0o700)


class TestTypedMoves(unittest.TestCase):
    """What people type into the test program."""

    @needs_bumble
    def test_english_and_german(self):
        board = chess.Board("r3k2r/pPp2ppp/2n2n2/3qp3/1bB5/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 1")
        for text, uci in (
            ("O-O", "e1g1"),
            ("0-0", "e1g1"),
            ("o-o", "e1g1"),
            ("Nxd5", "c3d5"),
            ("Sxd5", "c3d5"),
            ("Lxd5", "c4d5"),
            ("Bxd5", "c4d5"),
            ("bxa8=Q", "b7a8q"),
            ("bxa8=D", "b7a8q"),
            ("b8=S+", "b7b8n"),
            ("d2-d4", "d2d4"),
            ("D2D4", "d2d4"),
            ("d4", "d2d4"),
            ("b7a8", "b7a8q"),
            ("De2", "d1e2"),
            ("Tg1", "h1g1"),
        ):
            with self.subTest(text=text):
                self.assertEqual(tryout.read_move(board, text), chess.Move.from_uci(uci))
        for text in ("", "x", "e9", "Ke5", "0-0-0", "-", "=", "hello"):
            with self.subTest(text=text):
                self.assertIsNone(tryout.read_move(board, text))


@needs_bumble
class TestTryout(RadioCase):
    """The stand-alone test program."""

    async def test_a_conversation(self):
        output, log_file = io.StringIO(), self.directory / "log.txt"
        reading, typing = os.pipe()
        with os.fdopen(reading) as keyboard, os.fdopen(typing, "w", buffering=1) as fingers:
            with patch.object(tryout.sys, "stdin", keyboard), contextlib.redirect_stdout(output):
                program = tryout.Tryout(True, log_file)
                running = asyncio.create_task(program.run("chessnut", self.path, "", True))

                async def shows(text: str) -> None:
                    await until(lambda: text in output.getvalue())

                await shows('Das Handy kann jetzt das Brett "Chessnut Air" sehen.')
                app = ChessnutApp(None)
                await self.connect("chessnut", app)
                await shows("Das Handy ist verbunden.")
                await shows("Die App spricht mit dem Brett.")
                print("e4", file=fingers)
                await app.until(lambda: app.pieces.get(chess.E4) == "P")
                await shows("Auf dem Brett: e2-e4 (e4)")
                await app.light([chess.G8, chess.F6])
                await shows("Die App zeigt ihren Zug: g8-f6 (Sf6).")
                print("d4", file=fingers)
                await shows("Erst den Zug der App ausführen (Enter).")
                print("", file=fingers)
                await app.until(lambda: app.pieces.get(chess.F6) == "n")
                await app.light([])
                print("z\nb\n?\nxyz", file=fingers)
                await shows("xyz ist hier kein Zug.")
                await app.until(lambda: chess.F6 not in app.pieces)
                print("n", file=fingers)
                await app.until(lambda: chess.E4 not in app.pieces)
                await self.phone.disconnect()
                await shows("Das Handy ist weg (von der App getrennt).")
                print("q", file=fingers)
                await asyncio.wait_for(running, 10)
                await shows("Bluetooth geht an das System zurück.")
        written = log_file.read_text(encoding="utf-8")
        for text in ("app: mode: 00", "board: own move e2e4", "the app shows g8f6", "board: app move g8f6", "> z"):
            self.assertIn(text, written)

    async def check(self, path: str, german: bool = False) -> tuple[bool, list[str]]:
        """Run the check. Returns whether everything could be seen, and what it said after the first line."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch.object(tryout, "CHECK_TIME", 0.0):
            fine = await tryout.check(tryout.Tryout(german), path)
        return fine, output.getvalue().splitlines()[1:]

    async def test_a_check_without_a_phone(self):
        fine, lines = await self.check(self.path)
        self.assertTrue(fine)
        self.assertEqual(
            lines,
            [f'{board.label}: visible as "{board.default_name}"' for board in BOARDS.values()],
        )

    async def test_without_the_service(self):
        """It brings a helper of its own, and lifts the lock of the adapter for as long as it runs."""
        lock = self.directory / "hci0" / "rfkill0" / "soft"
        lock.parent.mkdir(parents=True)
        lock.write_text("1")
        options = argparse.Namespace(check=True, direct=True, adapter="0", state=str(self.directory / "own"))
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            patch.object(tryout, "CHECK_TIME", 0.0),
            patch.object(adapter, "ADAPTERS", self.directory),
            patch.object(helper, "adapter_opener", return_value=self.open_adapter) as opener,
        ):
            self.assertTrue(await tryout.run(options, tryout.Tryout(True), ""))
        opener.assert_called_once_with("0")
        self.assertIn("Bluetooth ist auf diesem Rechner gesperrt", output.getvalue())
        self.assertEqual(output.getvalue().count("sichtbar als"), len(BOARDS))
        self.assertEqual(lock.read_text(), "1")
        self.assertTrue((self.directory / "own" / "seed").exists())

    async def test_a_check_says_why_it_does_not_work(self):
        fine, lines = await self.check(str(self.directory / "nobody"), german=True)
        self.assertFalse(fine)
        self.assertEqual(len(lines), len(BOARDS))
        for board, line in zip(BOARDS.values(), lines):
            self.assertIn(f"{board.label}: das hat nicht geklappt: {texts.reason_text('no helper', True)}", line)

        async def refuse():
            raise adapter.AdapterError("permission")

        self.helper.open_adapter = refuse
        fine, lines = await self.check(self.path)
        self.assertFalse(fine)
        self.assertIn(texts.reason_text("permission", False), lines[0])


if __name__ == "__main__":
    unittest.main()
