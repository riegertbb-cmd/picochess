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

import asyncio
import random
import unittest

import chess

from appboard import chessnut, millennium, pegasus
from appboard.boards import BOARDS
from appboard.emulation import SERIAL_PORT, Lights
from appboard.moves import LampReader, corner_lamps, placements_during
from eboard.chesslink import chess_link_protocol
from eboard.chesslink.chess_link import ChessLink
from eboard.chessnut import command as chessnut_command
from eboard.chessnut.parser import Battery, BoardType, Parser, ParserCallback
from tests.appboard_phone import (
    DEVELOPER_KEY,
    BackAndForth,
    ChessnutApp,
    GuidingGame,
    MillenniumApp,
    OnlineGame,
    PegasusApp,
)

AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
# a position that no symmetry can hide a swapped file or rank in
UNEVEN = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R"


class Clock:
    """A clock that only goes on when a test says so."""

    def __init__(self):
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class Bench:
    """One board with everything it has said."""

    def __init__(self, key: str, placement: str = chess.STARTING_BOARD_FEN, connected: bool = True):
        self.clock = Clock()
        self.board = BOARDS[key](placement, clock=self.clock)
        self.sent: list[tuple[str, bytes]] = []
        self.lights: list[Lights] = []
        self.commands: list[str] = []
        self.board.send = lambda channel, data: self.sent.append((channel, data))
        self.board.on_lights = self.lights.append
        self.board.on_command = self.commands.append
        if connected:
            self.board.connected()

    def say(self, channel: str, *writes: bytes) -> list[bytes]:
        """Write as an app does and return what the board answers."""
        self.sent.clear()
        for data in writes:
            self.board.receive(channel, data)
        return [data for _channel, data in self.sent]

    def tick(self, seconds: float) -> list[bytes]:
        """Let time go by; returns what the board says by itself."""
        self.sent.clear()
        end = self.clock.now + seconds
        while self.clock.now < end:
            self.clock.now += self.board.interval or 1.0
            self.board.tick()
        return [data for _channel, data in self.sent]


def squares(text: str) -> tuple[int, ...]:
    return tuple(chess.parse_square(name) for name in text.split())


async def play_without_radio(
    key: str, app, opponent: chess.Color, seed: int, plies: int = 60, make_game=OnlineGame, make_moves=random.Random
) -> int:
    """Play a game: app, board and lamp reader together, with hands that lift one piece after the other."""
    hands = random.Random(seed)
    clock = Clock()
    board = BOARDS[key](clock=clock)
    reader = LampReader()

    async def write(channel: str, data: bytes) -> None:
        board.receive(channel, data)

    app.write = write
    board.send = lambda channel, data: app.received(channel, data) if channel in app.notify else None
    board.on_lights = lambda lights: reader.set_lights(lights, clock.now)
    board.connected()
    await app.start()
    game = make_game(app, opponent, make_moves(seed + 1000))
    playing = asyncio.create_task(game.play(plies))
    while not playing.done():
        await asyncio.sleep(0)
        clock.now += 0.3
        if game.position.board_fen() != reader.board.board_fen() or game.position.is_game_over():
            continue
        reading = reader.look(clock.now)
        if game.position.turn == opponent:
            if reading is None or reading.move is None:
                continue
            assert reading.board is not None
            before, move = reading.board, reading.move
        else:
            assert reading is None or reading.move is None, f"the app has not shown {reading.move}"
            before = game.position.copy()
            move = hands.choice([move for move in before.legal_moves if move.promotion in (None, chess.QUEEN)])
        for placement in placements_during(before, move):
            clock.now += 0.4
            reader.set_pieces(placement, clock.now)
            board.set_placement(placement)
            board.tick()
            await asyncio.sleep(0)
    await playing
    assert not app.faults, app.faults
    assert reader.board.board_fen() == game.position.board_fen()
    return len(game.position.move_stack)


class TestGames(unittest.IsolatedAsyncioTestCase):
    """Whole games of a simulated app with every board."""

    async def _games(self, key: str, make_app, **options) -> None:
        for seed, opponent in ((1, chess.BLACK), (2, chess.WHITE), (3, chess.BLACK)):
            with self.subTest(seed=seed):
                plies = await asyncio.wait_for(play_without_radio(key, make_app(), opponent, seed, **options), 30)
                self.assertGreater(plies, 8)

    async def test_pegasus(self):
        await self._games("pegasus", lambda: PegasusApp(None))

    async def test_pegasus_with_the_start_sequence_of_the_dgt_app(self):
        await self._games("pegasus", lambda: PegasusApp(None, dgt_app=True))

    async def test_an_app_that_guides_the_hand(self):
        await self._games("pegasus", lambda: PegasusApp(None, asks_for_key=True), make_game=GuidingGame)
        await self._games("chessnut", lambda: ChessnutApp(None), make_game=GuidingGame)
        await self._games("millennium", lambda: MillenniumApp(None), make_game=GuidingGame)

    async def test_pegasus_with_an_app_that_leaves_the_lamps_to_the_board(self):
        """The opponent moves back and forth between the same squares, so that the same lamps have to go on again."""
        await self._games("pegasus", lambda: PegasusApp(None, leaves_lamps=True), make_moves=BackAndForth)

    async def test_millennium(self):
        await self._games("millennium", lambda: MillenniumApp(None))

    async def test_chessnut(self):
        await self._games("chessnut", lambda: ChessnutApp(None))

    async def test_chessnut_with_the_start_sequence_of_picochess(self):
        await self._games("chessnut", lambda: ChessnutApp(None, picochess=True))


class TestAllBoards(unittest.TestCase):
    """What is the same for every board."""

    def test_nothing_is_said_before_a_phone_is_there(self):
        for key in BOARDS:
            with self.subTest(board=key):
                bench = Bench(key, connected=False)
                bench.board.set_placement(AFTER_E4)
                self.assertEqual(bench.tick(3), [])
                self.assertEqual(bench.sent, [])
                self.assertEqual(bench.board.pieces[chess.E4], "P")

    def test_the_lamps_go_out_with_the_phone(self):
        for key in BOARDS:
            with self.subTest(board=key):
                bench = Bench(key)
                bench.board.disconnected()
                self.assertFalse(bench.lights[-1])
                self.assertFalse(bench.board.online)

    def test_a_position_that_is_none_is_refused(self):
        for key in BOARDS:
            with self.subTest(board=key):
                bench = Bench(key)
                with self.assertRaises(ValueError):
                    bench.board.set_placement("nonsense")
                self.assertEqual(len(bench.board.pieces), 32)

    def test_noise_does_no_harm(self):
        noise = random.Random(7)
        for key in BOARDS:
            channels = [item.uuid for service in BOARDS[key]().services() for item in service.characteristics]
            with self.subTest(board=key):
                bench = Bench(key)
                for _ in range(3000):
                    bench.clock.now += noise.random()
                    bench.board.receive(noise.choice(channels + [SERIAL_PORT]), noise.randbytes(noise.randint(0, 30)))
                    bench.board.tick()
                for lights in bench.lights:
                    self.assertLessEqual(set(lights.lit), set(range(81 if lights.corners else 64)))

    def test_the_names_can_be_changed(self):
        for key, board in BOARDS.items():
            with self.subTest(board=key):
                self.assertEqual(board().advertising().name, board.default_name)
                self.assertEqual(board(name="Mein Brett").advertising().name, "Mein Brett")


class TestPegasus(unittest.TestCase):
    def ask(self, bench: Bench, text: str) -> list[str]:
        return [data.hex(" ") for data in bench.say(pegasus.UART_WRITE, bytes.fromhex(text))]

    def test_answers(self):
        bench = Bench("pegasus")
        self.assertEqual(self.ask(bench, "4d"), ["93 00 05 01 00"])  # what the driver checks
        self.assertEqual(self.ask(bench, "45"), ["91 00 08 30 30 30 30 31"])
        self.assertEqual(self.ask(bench, "4c"), ["a0 00 0c 58 00 00 00 00 00 00 00 02"])
        self.assertEqual(self.ask(bench, "40"), [])  # the real board does not answer a reset
        (trademark,) = bench.say(pegasus.UART_WRITE, b"\x47")
        self.assertEqual(trademark[0], 0x92)
        self.assertEqual(trademark[1] << 7 | trademark[2], len(trademark))

    def test_a_dump_says_which_squares_are_occupied(self):
        bench = Bench("pegasus", UNEVEN)
        (dump,) = bench.say(pegasus.UART_WRITE, b"\x42")
        self.assertEqual(dump[:3], bytes((0x86, 0, 67)))
        occupied = {number ^ 56 for number in range(64) if dump[3 + number]}
        self.assertEqual(occupied, set(chess.BaseBoard(UNEVEN).piece_map()))

    def test_several_commands_in_one_write(self):
        answers = self.ask(Bench("pegasus"), f"40 60 02 00 00 {DEVELOPER_KEY} 5a 47 42 44")
        self.assertEqual([answer[:2] for answer in answers], ["a5", "92", "86"])

    def test_the_key_of_the_app_is_accepted(self):
        """An app asks for this and tells its user that something is wrong if the answer is no."""
        bench = Bench("pegasus")
        self.assertEqual(self.ask(bench, "5a"), ["a5 00 04 00"])  # it has not sent one
        self.assertEqual(self.ask(bench, f"{DEVELOPER_KEY} 5a"), ["a5 00 04 01"])
        self.assertEqual(self.ask(bench, "40 5a"), ["a5 00 04 01"])  # a reset does not ask for it again
        bench.board.disconnected()
        bench.board.connected()
        self.assertEqual(self.ask(bench, "5a"), ["a5 00 04 00"])

    def test_the_key_of_the_app_is_not_written_down(self):
        """It belongs to the maker of the app, and people pass their logs on."""
        bench = Bench("pegasus")
        self.ask(bench, DEVELOPER_KEY)
        self.assertEqual(bench.commands, ["developer key, 7 bytes"])
        self.ask(bench, DEVELOPER_KEY[:14])
        bench.tick(60)
        self.ask(bench, "5a")
        self.assertEqual(bench.commands[1:], ["dropped an unfinished command: 63 07", "developer key state"])

    def test_a_command_in_two_parts(self):
        bench = Bench("pegasus")
        self.ask(bench, "60 07 05 02 00")
        self.assertEqual(bench.lights, [])
        self.ask(bench, "02 34 24 00")
        self.assertEqual(bench.lights[-1].lit, squares("e2 e4"))

    def test_an_unfinished_command_does_not_swallow_the_next_ones(self):
        bench = Bench("pegasus")
        self.ask(bench, "60 40 05 02")
        bench.clock.now += 10
        self.assertEqual(self.ask(bench, "4d"), ["93 00 05 01 00"])

    def test_lamps(self):
        bench = Bench("pegasus")
        for command, lit in (
            ("60 07 05 02 00 02 34 24 00", "e2 e4"),
            ("60 06 05 02 00 02 00 00", "a8"),  # a8 has the number 0, like the end of the list
            ("60 07 05 02 00 02 08 00 00", "a7 a8"),
            ("60 07 05 02 00 02 00 08 00", "a8 a7"),
            ("60 02 00 00", ""),
            ("60 05 05 02 00 02 00", ""),
        ):
            with self.subTest(command=command):
                self.ask(bench, command)
                self.assertEqual(bench.lights[-1].lit, squares(lit))
                self.assertFalse(bench.lights[-1].brief)

    def test_lamps_that_go_off_by_themselves(self):
        bench = Bench("pegasus")
        self.ask(bench, "60 07 05 02 01 02 34 24 00")
        self.assertTrue(bench.lights[-1].brief)

    def test_the_lamps_go_off_with_a_piece_on_a_lit_square(self):
        """The real board does that by itself, and an app may leave it to the board."""
        bench = Bench("pegasus")
        self.ask(bench, "60 07 05 02 00 02 34 24 00")
        bench.board.set_placement("rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R")
        self.assertEqual([lights.lit for lights in bench.lights], [squares("e2 e4")])  # it was another piece
        bench.board.set_placement("rnbqkbnr/pppppppp/8/8/8/5N2/PPPP1PPP/RNBQKB1R")
        self.assertEqual(bench.lights[1:], [Lights(brief=True, occupied_only=True)])  # nobody has switched them off
        bench.board.set_placement("rnbqkbnr/pppppppp/8/8/4P3/5N2/PPPP1PPP/RNBQKB1R")
        self.assertEqual(len(bench.lights), 2)
        self.ask(bench, "60 07 05 02 00 02 34 24 00")
        self.assertEqual(bench.lights[-1], Lights(squares("e2 e4"), occupied_only=True))

    def test_a_captured_piece_leaves_before_the_other_one_arrives(self):
        before = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR"
        after = "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR"
        bench = Bench("pegasus", before)
        bench.board.set_placement(after)
        reports = [(data[0], chess.square_name(data[3] ^ 56), data[4]) for _channel, data in bench.sent]
        self.assertEqual(reports, [(0x8E, "d5", 0), (0x8E, "e4", 0), (0x8E, "d5", 1)])


class TestMillennium(unittest.TestCase):
    def ask(self, bench: Bench, text: str, channel: str = millennium.UART_WRITE) -> list[str]:
        data = (text + millennium.checksum(text)).encode()
        return [answer.decode("ascii") for answer in bench.say(channel, data)]

    def test_answers_pass_the_check_of_picochess(self):
        bench = Bench("millennium")
        for command, answer in (
            ("V", "v3130"),
            ("X", "x"),
            ("W0203", "w0203"),
            ("R02", "r0203"),
            ("L32" + "00" * 81, "l"),
        ):
            with self.subTest(command=command[:5]):
                (said,) = self.ask(bench, command)
                self.assertEqual(said[:-2], answer)
                self.assertTrue(chess_link_protocol.check_block_crc(said))

    def test_the_position_is_read_by_the_client_of_picochess(self):
        bench = Bench("millennium", UNEVEN)
        (said,) = self.ask(bench, "S")
        client = ChessLink.__new__(ChessLink)
        client.figrep = {"int": [0, 1, 2, 3, 4, 5, 6, -1, -2, -3, -4, -5, -6], "ascii": ".PNBRQKpnbrqk"}
        client.orientation = True
        raw = said[1:65]
        position = [
            [client.figrep["int"][client.figrep["ascii"].find(raw[7 - x + y * 8])] for x in range(8)] for y in range(8)
        ]
        self.assertEqual(client.short_fen(client.position_to_fen(position)), UNEVEN)

    def test_lamps_as_the_client_of_picochess_sets_them(self):
        commands: list[str] = []

        class Transport:
            @staticmethod
            def write_mt(command: str) -> None:
                commands.append(command)

        client = ChessLink.__new__(ChessLink)
        client.connected, client.orientation, client.trans = True, True, Transport()
        for names in ("e2 e4", "a1 h8", "g8 f6", "h1 h2", "a7 a8"):
            with self.subTest(squares=names):
                bench = Bench("millennium")
                position = [[0] * 8 for _ in range(8)]
                for square in squares(names):
                    position[chess.square_rank(square)][chess.square_file(square)] = 1
                client.set_led(position, 0x20, 0x0F, 0xF0)
                self.assertEqual(self.ask(bench, commands[-1])[0][0], "l")
                expected = frozenset().union(*(corner_lamps(square) for square in squares(names)))
                self.assertEqual(frozenset(bench.lights[-1].lit), expected)
                self.assertTrue(bench.lights[-1].corners)

    def test_parity_only_on_the_serial_port(self):
        bench = Bench("millennium")
        command = millennium.with_parity(b"V56")
        self.assertEqual(command, bytes(chess_link_protocol.add_odd_par(letter) for letter in "V56"))
        (low_energy,) = bench.say(millennium.UART_WRITE, command)
        self.assertEqual(low_energy, b"v3130" + millennium.checksum("v3130").encode())
        (serial,) = bench.say(SERIAL_PORT, command)
        self.assertTrue(all(byte.bit_count() % 2 for byte in serial))
        self.assertEqual(bytes(byte & 0x7F for byte in serial), low_energy)
        self.assertEqual(bench.sent[-1][0], SERIAL_PORT)

    def test_commands_in_pieces_and_with_noise_between(self):
        bench = Bench("millennium")
        answers = bench.say(millennium.UART_WRITE, b"\r\nV5", b"6X5", b"8")
        self.assertEqual([answer[:1] for answer in answers], [b"v", b"x"])

    def test_a_wrong_checksum_is_skipped(self):
        bench = Bench("millennium")
        answers = bench.say(millennium.UART_WRITE, b"V57X58")
        self.assertEqual([answer[:1] for answer in answers], [b"x"])

    def test_blanks_where_digits_belong_are_no_number(self):
        # bytes.fromhex() passes over blanks: "W  01" would be one number where the board needs two
        for command in ("W  01", "W01  ", "W    ", "R  ", "L32" + "  " * 81, "L  " + "00" * 81):
            with self.subTest(command=command[:5]):
                bench = Bench("millennium")
                text = command + millennium.checksum(command) + "V" + millennium.checksum("V")
                answers = bench.say(millennium.UART_WRITE, text.encode())
                self.assertEqual([answer[:1] for answer in answers], [b"v"])  # and the next command is heard
                self.assertEqual(bench.lights, [])
                self.assertIn("not a number", bench.commands[0])

    def test_an_unfinished_command_does_not_swallow_the_next_ones(self):
        bench = Bench("millennium")
        bench.say(millennium.UART_WRITE, b"L3200")
        bench.clock.now += 10
        self.assertEqual(self.ask(bench, "X"), ["x" + millennium.checksum("x")])

    def test_identity_with_and_without_what_nobody_has_described(self):
        for command in ("I", "I0", "I01", "I01FF"):
            with self.subTest(command=command):
                self.assertEqual(self.ask(Bench("millennium"), command)[0][:8], "i0055mm\n")
        bench = Bench("millennium")
        self.assertEqual(bench.say(millennium.UART_WRITE, b"I"), [])
        self.assertIn(b"i0055mm\n", b"".join(bench.tick(0.5)))

    def test_the_position_is_repeated_as_the_app_has_set_it(self):
        bench = Bench("millennium")
        self.assertAlmostEqual(len(bench.tick(5)), 5, delta=1)  # by default, like the real board, only less often
        self.ask(bench, "W0203")
        self.assertEqual(bench.tick(5), [])
        bench.board.set_placement(AFTER_E4)
        self.assertEqual([data[:1] for _channel, data in bench.sent], [b"s"])
        self.ask(bench, "W0201")
        self.assertEqual(bench.tick(5), [])
        bench.board.set_placement(chess.STARTING_BOARD_FEN)
        self.assertEqual(bench.sent, [])
        self.ask(bench, "W0202")
        self.ask(bench, "W03F4")  # about a second
        self.assertAlmostEqual(len(bench.tick(5)), 5, delta=1)

    def test_a_new_phone_finds_the_settings_of_a_fresh_board(self):
        bench = Bench("millennium")
        self.ask(bench, "W0201")
        bench.board.disconnected()
        bench.board.connected()
        self.assertEqual(self.ask(bench, "R02")[0][:5], "r0200")


class TestChessnut(unittest.TestCase):
    class Heard(ParserCallback):
        """What the client of PicoChess understands."""

        def __init__(self):
            self.positions: list[str] = []
            self.percent = -1
            self.type: BoardType | None = None

        def board_update(self, short_fen: str) -> None:
            self.positions.append(short_fen)

        def battery(self, percent: int, status: Battery) -> None:
            self.percent = percent

        def reversed(self, value: bool) -> None:
            pass

        def board_type(self, btype: BoardType) -> None:
            self.type = btype

    def test_the_client_of_picochess_understands_everything(self):
        bench = Bench("chessnut", UNEVEN)
        heard = self.Heard()
        parser = Parser(heard)
        for command in (
            chessnut_command.query_files_count(),
            chessnut_command.request_realtime_mode(),
            chessnut_command.request_battery_status(),
        ):
            for data in bench.say(chessnut.COMMAND_WRITE, command):
                parser.parse(bytearray(data))
        self.assertEqual(heard.positions, [UNEVEN])
        self.assertEqual(heard.type, BoardType.CHESSNUT_REGULAR)
        self.assertEqual(heard.percent, 100)

    def test_lamps_that_are_set_again_and_again_are_said_once(self):
        """The app of the maker repeats its lamps five times a second (seen with a real phone)."""
        bench = Bench("chessnut")
        dark, shown, other = (bytes((0x0A, 0x08, *rows)) for rows in ([0] * 8, [0, 8, 0, 8, 0, 0, 0, 0], [0] * 7 + [1]))
        writes = [dark] * 40 + [shown] * 25 + [dark] * 3 + [shown, other, other, shown]
        before = len(bench.lights)
        for lamps in writes:
            self.assertEqual(bench.say(chessnut.COMMAND_WRITE, lamps), [chessnut.READY])  # every one is answered
        said = [text for text in bench.commands if text.startswith("lamps")]
        self.assertEqual([text.split(": ")[1] for text in said], [
            "00 00 00 00 00 00 00 00",
            "00 08 00 08 00 00 00 00",
            "00 00 00 00 00 00 00 00",
            "00 08 00 08 00 00 00 00",
            "00 00 00 00 00 00 00 01",
            "00 08 00 08 00 00 00 00",
        ])
        self.assertEqual(len(bench.lights) - before, len(writes))  # the lamp reader still gets every one, as before
        bench.board.connected()  # another phone, or the same one again
        bench.say(chessnut.COMMAND_WRITE, shown, shown)
        self.assertEqual(len([text for text in bench.commands if text.startswith("lamps")]), len(said) + 1)

    def test_lamps_as_the_client_of_picochess_sets_them(self):
        bench = Bench("chessnut")
        for names in ("e2 e4", "a1 h8", "g8 f6", "h1 h2", "a7 a8"):
            with self.subTest(squares=names):
                position = [[0] * 8 for _ in range(8)]
                for square in squares(names):
                    position[chess.square_rank(square)][chess.square_file(square)] = 1
                command = chessnut_command.set_led_regular_chessnut(position, False)
                self.assertEqual(bench.say(chessnut.COMMAND_WRITE, command), [b"\x23\x01\x00"])
                self.assertEqual(set(bench.lights[-1].lit), set(squares(names)))
        bench.say(chessnut.COMMAND_WRITE, chessnut_command.set_led_off_regular_chessnut())
        self.assertFalse(bench.lights[-1])

    def test_a_tone_is_confirmed(self):
        bench = Bench("chessnut")
        self.assertEqual(bench.say(chessnut.COMMAND_WRITE, bytes.fromhex("0b 04 07 d0 01 f4")), [b"\x23\x01\x00"])

    def test_the_position_is_only_sent_in_the_live_mode(self):
        bench = Bench("chessnut")
        self.assertEqual({data[0] for data in bench.tick(2)}, {chessnut.CONFIRMATION})
        self.assertEqual(len(bench.say(chessnut.COMMAND_WRITE, b"\x21\x01\x00")), 2)
        said = bench.tick(2)
        positions = [data for data in said if data[0] == chessnut.POSITION]
        self.assertIn(len(positions), (10, 11))  # five times a second, changed or not
        self.assertTrue(all(len(data) == 38 for data in positions))
        bench.say(chessnut.COMMAND_WRITE, b"\x21\x01\x01")
        self.assertEqual({data[0] for data in bench.tick(2)}, {chessnut.CONFIRMATION})

    def test_a_change_is_reported_at_once(self):
        bench = Bench("chessnut")
        bench.say(chessnut.COMMAND_WRITE, b"\x21\x01\x00")
        bench.sent.clear()
        bench.board.set_placement(AFTER_E4)
        ((channel, data),) = bench.sent
        self.assertEqual((channel, data[:2]), (chessnut.POSITION_NOTIFY, b"\x01\x24"))

    def test_commands_in_pieces(self):
        bench = Bench("chessnut")
        bench.say(chessnut.COMMAND_WRITE, b"\x0a\x08\x00\x00\x00", b"\x00\x08\x00\x08\x00")
        self.assertEqual(set(bench.lights[-1].lit), set(squares("e4 e2")))

    def test_versions(self):
        bench = Bench("chessnut")
        (answer,) = bench.say(chessnut.COMMAND_WRITE, b"\x27\x01\x00")
        self.assertEqual((answer[0], answer[1], answer[3:]), (0x27, len(answer) - 2, b"CNCA100_V201"))
