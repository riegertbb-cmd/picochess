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
"""What the fork has changed in the drivers of the boards that are not from DGT."""

import asyncio
import importlib
import json
import os
import queue
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import chess

import eboard.certabo.command
import eboard.certabo.protocol as certabo
import eboard.chesslink.chess_link as chesslink
import eboard.chessnut.protocol as chessnut
import eboard.ichessone.protocol as ichessone
from dgt.api import Event, Message
from eboard.ble_transport import Transport
from eboard.certabo.board import CertaboBoard, CertaboDisplay
from eboard.certabo.parser import CertaboPiece
from eboard.certabo.sentio import Sentio
from eboard.chesslink import chess_link_usb
from eboard.citrine import board as citrine

START = chess.STARTING_BOARD_FEN


def after(*moves):
    board = chess.Board()
    for move in moves:
        board.push_uci(move)
    return board


class InEmptyFolder(unittest.TestCase):
    """The drivers keep their settings in the working directory."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def protocol(self, module, name, config=None, **more):
        """The driver without a board: ``_connect`` says that it is there."""
        if config is not None:
            with open(name, "w") as file:
                json.dump(config, file)

        def connect(self):
            self.connected, self.error_condition = True, False

        with patch.multiple(module.Protocol, _connect=connect, _open_transport=lambda self: MagicMock(), **more):
            protocol = module.Protocol(queue.Queue(), "Agent")
        self.addCleanup(setattr, protocol, "thread_active", False)
        return protocol

    @staticmethod
    def saved(name):
        with open(name) as file:
            return json.load(file)


class BluetoothAnswerTest(unittest.TestCase):
    """The Chessnut answers on a second characteristic. Its lamps stay dark when nobody listens there."""

    def characteristic(self, uuid, handle):
        return MagicMock(uuid=uuid, getHandle=lambda: handle, supportsRead=lambda: False)

    def written(self, answer, refuse=False):
        transport = Transport.__new__(Transport)
        transport._read_characteristic, transport._write_characteristic = "read", "write"
        transport._answer_characteristic = answer
        services = [
            SimpleNamespace(getCharacteristics=lambda: [self.characteristic("read", 10)]),
            SimpleNamespace(
                getCharacteristics=lambda: [self.characteristic("write", 20), self.characteristic("answer", 30)]
            ),
        ]
        device = MagicMock()
        if refuse:
            device.writeCharacteristic.side_effect = lambda handle, val, withResponse: 1 / 0 if handle == 31 else None
        rx, tx = transport._init_characteristics(device, services)
        self.assertEqual(("read", "write"), (rx.uuid, tx.uuid))
        return [call.kwargs["handle"] for call in device.writeCharacteristic.call_args_list]

    def test_both_notify(self):
        self.assertEqual([11, 31], self.written("answer"))

    def test_other_boards_have_one(self):
        self.assertEqual([11], self.written(""))

    def test_a_refusal_does_not_end_the_connection(self):
        self.assertEqual([11, 31], self.written("answer", refuse=True))


class SideAtTheBoardTest(InEmptyFolder):
    """In an endgame nobody can see which side sits at the board, so it is remembered."""

    BOARDS = (
        (chessnut, "chessnut_config.json"),
        (ichessone, "ichessone_config.json"),
        (certabo, "certabo_config.json"),
    )

    def test_side_is_saved_and_used_after_a_restart(self):
        for module, name in self.BOARDS:
            with self.subTest(name):
                protocol = self.protocol(module, name, {"address": "a"})
                self.assertFalse(protocol.brd_reversed or protocol.parser.reversed)
                protocol.reversed(True)
                self.assertTrue(self.saved(name)["reversed"])
                self.assertEqual("a", self.saved(name)["address"])
                protocol = self.protocol(module, name)
                self.assertTrue(protocol.brd_reversed and protocol.parser.reversed)
                protocol.reversed(False)
                self.assertFalse(self.saved(name)["reversed"])

    def test_ichessone_that_is_switched_on_later_is_found(self):
        found = []

        def search(self):
            found.append(1)
            if len(found) == 2:
                self.config, self.trans = {"address": "b"}, MagicMock()

        with patch.object(ichessone.time, "sleep"):
            protocol = self.protocol(ichessone, "ichessone_config.json", {}, _search_board=search)
        self.assertTrue(protocol.connected)
        self.assertEqual(2, len(found))


class ChessLinkCableTest(InEmptyFolder):
    def search(self, bluetooth, usb):
        link = chesslink.ChessLink.__new__(chesslink.ChessLink)
        link.mill_config, link.trans, link.trque, link.orientation = None, None, queue.Queue(), True
        wireless = MagicMock(is_init=lambda: True, search_board=lambda iface: bluetooth, get_name=lambda: "bluetooth")
        with patch.object(chesslink.tri, "Transport", return_value=wireless), patch.object(
            chess_link_usb.Transport, "search_board", return_value=usb
        ) as cable:
            link._search_board()
        return link, cable

    def test_cable_is_found_when_there_is_no_bluetooth_board(self):
        link, _cable = self.search(None, "/dev/ttyUSB0")
        self.assertIsInstance(link.trans, chess_link_usb.Transport)
        saved = self.saved("chess_link_config.json")
        self.assertEqual("/dev/ttyUSB0", saved["address"])
        # the name is imported at the next start
        self.assertIs(chess_link_usb, importlib.import_module(saved["transport"]))

    def test_cable_comes_first(self):
        """Since PicoChess 4.4.2: a board with a cable answers at once, looking for Bluetooth takes seconds."""
        link, cable = self.search("aa:bb", "/dev/ttyUSB0")
        cable.assert_called_once()
        self.assertIsInstance(link.trans, chess_link_usb.Transport)

    def test_bluetooth_is_found_without_a_cable(self):
        link, _cable = self.search("aa:bb", None)
        self.assertEqual("bluetooth", link.mill_config["transport"])

    def test_no_board_at_all(self):
        link, _cable = self.search(None, None)
        self.assertIsNone(link.trans)
        self.assertIsNone(link.mill_config)

    def test_only_usb_plugs_are_tried(self):
        ports = [SimpleNamespace(device="/dev/ttyS0", vid=None), SimpleNamespace(device="/dev/ttyUSB0", vid=0x0403)]
        transport = chess_link_usb.Transport(queue.Queue())
        with patch.object(chess_link_usb.serial.tools.list_ports, "comports", return_value=ports), patch.object(
            transport, "usb_port_check", return_value=True
        ), patch.object(transport, "test_board", return_value="1.04") as test:
            self.assertEqual(["/dev/ttyUSB0"], transport.usb_port_search())
        test.assert_called_once_with("/dev/ttyUSB0")


class CertaboCalibrationTest(InEmptyFolder):
    """The chips under the pieces are learned from the starting position. A game goes on without it."""

    NAME = "certabo_config.json"
    WHITE_KING, BLACK_KING = CertaboPiece(bytearray(b"\x01\x02\x03\x04\x05")), CertaboPiece(bytearray(b"\x06\0\0\0\1"))

    def setUp(self):
        super().setUp()
        self.fens = []

    def start(self, config=None):
        protocol = self.protocol(certabo, self.NAME, config)
        protocol.debouncer = SimpleNamespace(update=self.fens.append)
        return protocol

    def test_calibration_is_saved_and_used_in_the_middle_of_a_game(self):
        protocol = self.start({"address": "a"})
        protocol.calibration_complete({self.WHITE_KING: "K", self.BLACK_KING: "k"})
        protocol.board_update("4k3/8/8/8/8/8/8/4K3")
        self.assertEqual([], self.fens)  # as before: only after the starting position was seen

        protocol = self.start()
        self.assertFalse(protocol.calibrated)
        protocol.calibration_error()
        self.assertTrue(protocol.calibrated)
        self.assertEqual({self.WHITE_KING: "K", self.BLACK_KING: "k"}, protocol.parser.stones)
        protocol.board_update("4k3/8/8/8/8/8/8/4K3")
        self.assertEqual(["4k3/8/8/8/8/8/8/4K3"], self.fens)

    def test_lamps_of_the_calibration_stay_on_until_it_is_complete(self):
        protocol = self.start({"address": "a"})
        protocol.led_control = MagicMock()
        protocol.has_piece_recognition(True)
        protocol.set_led_off()  # PicoChess clears the lamps when a game begins
        protocol.set_led([[0] * 8] * 8)
        self.assertEqual(1, protocol.led_control.write_led_command.call_count)
        protocol.calibration_complete({self.WHITE_KING: "K"})
        self.assertEqual(2, protocol.led_control.write_led_command.call_count)

    def test_nothing_saved(self):
        protocol = self.start({"address": "a"})
        protocol.calibration_error()
        self.assertFalse(protocol.calibrated)

    def test_board_that_knows_no_pieces_is_ready_in_the_middle_of_a_game(self):
        """PicoChess tells it the position, but only when it is ready."""
        protocol = self.start({"address": "a"})
        protocol.connected = True
        protocol.sentio = Sentio(protocol, MagicMock())
        self.assertFalse(protocol.position_initialized())
        game = after("e2e4", "e7e5", "g1f3")
        occupied = [int(bool(game.piece_at(chess.square(index % 8, 7 - index // 8)))) for index in range(64)]
        protocol.occupied_squares(occupied)
        self.assertEqual([], self.fens)
        self.assertTrue(protocol.position_initialized())
        protocol.expect_position(game)
        protocol.occupied_squares(occupied)
        self.assertEqual([game.board_fen()], self.fens)

    def test_queens_for_the_calibration_choose_no_setting(self):
        protocol = self.start({"address": "a", "stones": {"0102030405": "K"}})
        protocol.calibration_error()
        both, one = (
            "rnbqkbnr/pppppppp/3q4/8/8/3Q4/PPPPPPPP/RNBQKBNR",
            "rnbqkbnr/pppppppp/3q4/8/8/8/PPPPPPPP/RNBQKBNR",
        )
        for fen in (both, one, START, one):
            protocol.board_update(fen)
        self.assertEqual([START, one], self.fens)  # after the starting position a queen is a choice again

    def show(self, protocol, numbers, times=20):
        """The board sends its squares, as the cable brings them: chip number for each square, 0 for none."""
        squares = [numbers.get(chess.square(index % 8, 7 - index // 8), 0) for index in range(64)]
        line = ":" + " ".join("%d 0 0 0 0" % number for number in squares) + "\r\n"
        for _ in range(times):
            protocol._board_message(bytearray(line.encode()))

    def test_other_pieces_are_learned_at_any_time(self):
        """PicoChess starts before the pieces stand there, and they are not the ones that it knows."""
        start = {square: square + 1 for square in chess.Board().piece_map()}
        other = {square: number + 100 for square, number in start.items()}
        one = {**start, chess.A1: 200}
        for before in ({}, {chess.E1: 5, chess.A2: 60}, {**start, chess.E2: 0, chess.E4: 13}):
            for numbers in (other, one):
                with self.subTest(before=len(before), one=numbers is one):
                    self.fens = []
                    if os.path.exists(self.NAME):
                        os.remove(self.NAME)
                    self.show(self.start({"address": "a"}), start)
                    protocol = self.start()
                    self.show(protocol, before, 60)
                    self.fens.clear()
                    self.show(protocol, numbers)
                    self.assertEqual(START, self.fens[-1])
                    moved = {**numbers, chess.E4: numbers[chess.E2], chess.E2: 0}
                    self.show(protocol, moved)
                    self.assertEqual(after("e2e4").board_fen(), self.fens[-1])
                    self.assertFalse(protocol.calibration_from_config)

    def test_known_pieces_are_not_learned_again(self):
        """In the starting position with king and queen exchanged by mistake the known pieces keep their names."""
        start = {square: square + 1 for square in chess.Board().piece_map()}
        self.show(self.start({"address": "a"}), start)
        protocol = self.start()
        self.show(protocol, {})
        self.show(protocol, {**start, chess.D1: start[chess.E1], chess.E1: start[chess.D1]}, 60)
        self.assertEqual("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBKQBNR", self.fens[-1])
        self.show(protocol, start)
        self.assertEqual(START, self.fens[-1])

    def test_file_with_wrong_content(self):
        for stones in ({"zz": "K"}, {"0102030405": 5}, ["K"]):
            with self.subTest(stones=stones):
                protocol = self.start({"address": "a", "stones": stones})
                protocol.calibration_error()
                self.assertFalse(protocol.calibrated)

    def test_rest_of_a_line_is_no_board_without_chips(self):
        protocol = self.start({"address": "a"})
        protocol.occupied_squares([0] * 64)
        protocol.has_piece_recognition(True)
        self.assertFalse(protocol.initial_position_received)


class CertaboTurnedTest(InEmptyFolder):
    """At the calibration the chips do not tell their colour, so a turned board has to be recognized by other signs."""

    NAME = "certabo_config.json"

    def start(self):
        self.now = self.protocol(certabo, self.NAME, None if os.path.exists(self.NAME) else {"address": "a"})
        self.now.led_control = MagicMock()
        self.fens = []
        self.now.debouncer = SimpleNamespace(update=self.fens.append)
        self.now.has_piece_recognition(True)

    def show(self, *moves, turned, queens=False, seen=20, chips=0):
        """The board sends its squares: a piece has the number of the square where it stood at the beginning."""
        numbers = {square: square + 1 + chips for square in chess.Board().piece_map()}
        if queens:
            numbers.update({chess.D3: 99, chess.D6: 98})
        for move in map(chess.Move.from_uci, moves):
            numbers[move.to_square] = numbers.pop(move.from_square)
        squares = [numbers.get(chess.square(index % 8, 7 - index // 8), 0) for index in range(64)]
        pieces = [CertaboPiece(bytearray([number, 0, 0, 0, 0])) for number in (squares[::-1] if turned else squares)]
        for _ in range(seen):
            (self.now.parser if self.now.calibrated else self.now.calibrator).translate(pieces)
        return self.fens[-1] if self.fens else None

    def test_turned_with_the_additional_queens(self):
        for queens in (True, False):  # the first time with them, then without
            self.start()
            self.show(turned=True, queens=queens)
            self.assertEqual(START, self.show(turned=True))
            self.assertTrue(self.now.brd_reversed)
            self.assertEqual(after("e2e4").board_fen(), self.show("e2e4", turned=True))
        self.start()
        self.assertEqual(START, self.show(turned=False))
        self.assertFalse(self.now.brd_reversed)

    def test_turned_at_the_very_first_time(self):
        self.start()
        self.assertEqual(START, self.show(turned=True))
        self.assertEqual(after("g1f3").board_fen(), self.show("g1f3", turned=True))
        self.assertEqual(after("g1f3", "d7d5").board_fen(), self.show("g1f3", "d7d5", turned=True))
        self.assertEqual(after("e2e3", "a7a6", "e1e2", "a6a5", "d1e1").board_fen(),
                         self.show("e2e3", "a7a6", "e1e2", "a6a5", "d1e1", turned=True))
        self.start()  # now it is known
        self.assertEqual(START, self.show(turned=True))
        self.assertTrue(self.now.brd_reversed)

    def test_a_black_piece_moved_by_mistake(self):
        self.start()
        self.assertEqual(START, self.show(turned=False))
        self.show("e7e5", turned=False)  # who does that at the very first time gets out of it with the next game
        self.show(turned=False)
        self.assertEqual(after("d2d4").board_fen(), self.show("d2d4", turned=False))
        self.start()
        self.show(turned=False)
        self.assertEqual(after("d2d4").board_fen(), self.show("d2d4", turned=False))
        self.assertTrue(self.now.config["colours_confirmed"])
        self.show(turned=False)  # later it is only a move that does not count
        wrong = chess.Board()
        wrong.turn = chess.BLACK
        wrong.push_uci("e7e5")
        self.assertEqual(wrong.board_fen(), self.show("e7e5", turned=False))

    def test_other_pieces_begin_anew(self):
        self.start()
        self.show(turned=False)
        self.show("d2d4", turned=False)
        self.assertTrue(self.now.config["colours_confirmed"])
        self.start()
        self.show(turned=True, chips=100)
        self.assertFalse(self.now.config["colours_confirmed"])
        self.assertEqual(after("d2d4").board_fen(), self.show("d2d4", turned=True, chips=100))


class SentioTest(unittest.TestCase):
    """The board knows only which squares are occupied."""

    def setUp(self):
        self.fens, self.sides, self.lamps = [], [], []
        callback = SimpleNamespace(
            board_update=self.fens.append, reversed=self.sides.append, request_promotion_dialog=self.fail
        )
        self.sentio = Sentio(callback, SimpleNamespace(write_led_command=lambda cmd: self.lamps.append(bytes(cmd))))

    def see(self, board, turned=False):
        occupied = board.occupied_co[chess.WHITE] | board.occupied_co[chess.BLACK]
        squares = [chess.square(index % 8, 7 - index // 8) for index in range(64)]
        self.sentio.occupied_squares([int(bool(occupied >> (63 - s if turned else s) & 1)) for s in squares])

    def play(self, board, uci, turned=False):
        move = chess.Move.from_uci(uci)
        lifted = board.copy()
        lifted.remove_piece_at(move.from_square)
        self.see(lifted, turned)
        board.push(move)
        self.see(board, turned)

    def test_first_move_tells_the_side(self):
        for turned in (False, True):
            with self.subTest(turned=turned):
                self.setUp()
                board = chess.Board()
                self.see(board, turned)
                for uci in ("e2e4", "e7e5", "g1f3"):
                    self.play(board, uci, turned)
                    self.assertEqual(board.board_fen(), self.fens[-1])
                self.assertEqual([True] if turned else [], self.sides)

    def test_announced_capture_in_one_grip(self):
        """The square of the captured piece is never empty for the board: it is taken for the move after a while."""
        for turned in (False, True):
            for held in (False, True):  # the piece was only held above the board and comes down later
                with self.subTest(turned=turned, held=held), patch("eboard.certabo.sentio.time.monotonic") as now:
                    now.return_value = 100.0
                    self.setUp()
                    self.sentio.is_reversed = turned
                    board = after("e2e4", "d7d5")
                    self.sentio.board = board.copy()
                    self.sentio.uci_move("e4d5")
                    board.remove_piece_at(chess.E4)
                    self.see(board, turned)
                    now.return_value = 101.5
                    self.see(board, turned)
                    self.assertEqual([], self.fens)
                    now.return_value = 102.1
                    self.see(board, turned)
                    wanted = after("e2e4", "d7d5", "e4d5").board_fen()
                    self.assertEqual([wanted], self.fens)
                    self.assertEqual(bytes(8), self.lamps[-1])
                    if held:
                        board.remove_piece_at(chess.D5)
                        self.see(board, turned)
                        board.set_piece_at(chess.D5, chess.Piece.from_symbol("P"))
                        self.see(board, turned)
                    self.assertEqual(wanted, self.fens[-1])
                    self.assertEqual(wanted, self.sentio.board.board_fen())

    def test_piece_in_the_hand_is_no_move_without_an_announced_capture(self):
        for announced in (None, "g1f3"):
            with self.subTest(announced=announced), patch("eboard.certabo.sentio.time.monotonic") as now:
                now.return_value = 100.0
                self.setUp()
                board = after("e2e4", "d7d5")
                self.sentio.board = board.copy()
                if announced:
                    self.sentio.uci_move(announced)
                board.remove_piece_at(chess.E4)
                self.see(board)
                now.return_value = 110.0
                self.see(board)
                self.assertEqual([], self.fens)

    def test_square_of_the_last_move_is_no_capture(self):
        """A pawn is lifted that could go where the captured piece has just come from."""
        board = after("e2e4", "b8c6", "f1b5", "a7a6")
        self.sentio.board = board.copy()
        self.see(board)
        for square in (chess.C6, chess.B5):  # the bishop takes the knight, slowly
            lifted = board.copy()
            for empty in (chess.C6, square):
                lifted.remove_piece_at(empty)
            self.see(lifted)
        board.push_uci("b5c6")
        self.see(board)
        lifted = board.copy()
        lifted.remove_piece_at(chess.B7)
        self.see(lifted)
        self.assertEqual(board.board_fen(), self.fens[-1])
        lifted.remove_piece_at(chess.C6)
        self.see(lifted)
        board.push_uci("b7c6")
        self.see(board)
        self.assertEqual(board.board_fen(), self.fens[-1])

    def test_promotion_is_not_the_last_piece_sliding_on(self):
        """The king has left the square in front of the pawn: its last move could have ended there as well."""
        board = chess.Board("4k3/3P4/8/8/8/8/8/3R2K1 b - - 0 1")
        self.sentio.board = board.copy()
        self.play(board, "e8f7")
        asked = []
        self.sentio.callback.request_promotion_dialog = asked.append
        self.play(board, "d7d8q")
        self.assertEqual(["d7d8q"], asked)
        self.sentio.promotion_done("d7d8r")
        self.assertEqual("3R4/5k2/8/8/8/8/8/3R2K1", self.fens[-1])

    def see_without(self, board, *squares):
        lifted = board.copy()
        for square in squares:
            lifted.remove_piece_at(square)
        self.see(lifted)

    def test_no_capture_is_guessed_for_the_player(self):
        """A piece is put straight, or both are lifted and put back. Then the pawn goes up to move on to e5."""
        d5, e4 = chess.D5, chess.E4
        for seen in ([[d5]], [[d5], []], [[e4], [e4, d5], []], [[e4], [e4, d5], [d5], []], [[e4, d5], [d5]]):
            with self.subTest(seen=seen), patch("eboard.certabo.sentio.time.monotonic") as now:
                now.return_value = 100.0
                self.setUp()
                board = after("e2e4", "d7d5")
                self.sentio.board = board.copy()
                self.see(board)
                for squares in seen:
                    self.see_without(board, *squares)
                self.see_without(board, e4)
                now.return_value = 110.0  # the piece stays in the hand for a while
                self.see_without(board, e4)
                self.assertEqual({board.board_fen()}, set(self.fens))
                board.push_uci("e4e5")
                self.see(board)
                self.assertEqual(board.board_fen(), self.fens[-1])

    def test_announced_capture_begun_and_put_back(self):
        """The piece was in the hand for a while. No move is taken back, and the move can still be made."""
        board = after("e2e4", "d7d5")
        made = after("e2e4", "d7d5", "e4d5").board_fen()
        lamps = eboard.certabo.command.add_led_squares(bytearray(8), [chess.E4, chess.D5])
        with patch("eboard.certabo.sentio.time.monotonic") as now:
            now.return_value = 100.0
            self.sentio.board = board.copy()
            self.sentio.uci_move("e4d5")
            for _ in range(2):
                self.see_without(board, chess.E4)
                now.return_value += 2.5
                self.see_without(board, chess.E4)
                for lifted in ((), (chess.A2,), ()):  # another piece is put straight as well
                    self.see_without(board, *lifted)
                self.assertEqual({made}, set(self.fens))
                self.assertEqual(bytes(lamps), self.lamps[-1])
            for squares in ((chess.E4,), (chess.E4, chess.D5), (chess.E4,)):
                self.see_without(board, *squares)
            self.assertEqual(made, self.fens[-1])
            self.assertEqual(bytes(8), self.lamps[-1])
            # The same way back afterwards is a takeback.
            for squares in ((chess.E4, chess.D5), (chess.E4,), (chess.E4, chess.D5), (chess.D5,), ()):
                self.see_without(board, *squares)
            self.assertEqual(board.board_fen(), self.fens[-1])

    def test_piece_that_goes_back_is_no_move_of_another_one(self):
        """The bishop goes back to b3, and in the same moment the pawn on b2 is lifted: that is not b2-b3."""
        board = chess.Board("4k3/8/8/8/8/1b6/PP6/4K3 b - - 0 1")
        self.sentio.board = board.copy()
        self.sentio.uci_move("b3a2")
        with patch("eboard.certabo.sentio.time.monotonic") as now:
            for now.return_value in (100.0, 103.0):
                self.see_without(board, chess.B3)
            board.push_uci("b3a2")
            self.assertEqual([board.board_fen()], self.fens)
            before = board.copy()
            before.pop()
            self.see_without(before, chess.B2)
            self.see(before)
            self.assertEqual([board.board_fen()], self.fens)

    def test_answer_to_a_takeback_that_comes_late(self):
        """The knight is back and has moved on already when PicoChess tells the position after the takeback."""
        board = after("e2e4", "e7e5", "g1f3")
        self.sentio.board = board.copy()
        self.see_without(board, chess.F3)
        back = after("e2e4", "e7e5")
        self.see(back)
        self.assertEqual(back.board_fen(), self.fens[-1])
        told = back.copy()
        self.play(back, "g1e2")
        self.sentio.expect_position(told)
        self.see(back)
        self.see_without(back, chess.D7)
        self.assertEqual(bytes(eboard.certabo.command.add_led_squares(bytearray(8), [chess.D7])), self.lamps[-1])

    def test_position_that_fits_from_the_other_side_too(self):
        """Few pieces are left: that they fit by chance turns the board only when nothing was seen of the game."""
        expected = chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        by_chance = chess.Board("3k4/8/8/8/8/8/8/3K4 w - - 0 1")
        for moves, sides in ((0, [True]), (1, [])):
            with self.subTest(moves=moves):
                self.setUp()
                self.sentio.board = chess.Board("3k4/8/8/8/8/8/8/2K5 w - - 0 1")
                if moves:
                    self.sentio.board.push_uci("c1d1")
                self.sentio.expect_position(expected)
                self.see(by_chance)
                self.assertEqual(sides, self.sides)

    def test_lamps_show_what_is_missing_after_a_restart(self):
        """The opponent has moved while PicoChess was not running."""
        before, now = after("e2e4", "e7e5", "g1f3"), after("e2e4", "e7e5", "g1f3", "b8c6")
        self.see(before)
        self.sentio.expect_position(now)
        self.see(before)
        self.assertEqual([], self.fens)
        lamps = eboard.certabo.command.add_led_squares(bytearray(8), [chess.B8, chess.C6])
        self.assertEqual(bytes(lamps), self.lamps[-1])
        self.see(now)
        self.assertEqual([now.board_fen()], self.fens)

    def test_answer_while_the_announced_move_is_put_down(self):
        """Both hands at work: e4 is down and the knight is up before the board has looked again."""
        for steps in ((chess.G8,), (chess.G8, chess.F6)):
            with self.subTest(steps=len(steps)):
                self.setUp()
                board = chess.Board()
                self.see(board)
                self.sentio.uci_move("e2e4")
                board.push_uci("e2e4")
                wanted = board.board_fen()
                board.remove_piece_at(chess.G8)
                if len(steps) == 2:
                    board.set_piece_at(chess.F6, chess.Piece(chess.KNIGHT, chess.BLACK))
                    wanted = board.board_fen()
                self.see(board)
                self.assertEqual(wanted, self.fens[-1])
                board.set_piece_at(chess.F6, chess.Piece(chess.KNIGHT, chess.BLACK))
                self.see(board)
                self.assertEqual(board.board_fen(), self.fens[-1])
                self.assertEqual(["e2e4", "g8f6"], [move.uci() for move in self.sentio.board.move_stack])

    def test_no_question_when_the_opponent_promotes(self):
        for uci in ("g7g8n", "g7h8r"):  # setUp lets the test fail when somebody asks
            with self.subTest(uci=uci):
                self.setUp()
                board = chess.Board("4k2r/6P1/8/8/8/8/8/4K3 w - - 0 1")
                self.sentio.board = board.copy()
                self.see(board)
                self.sentio.uci_move(uci)
                lifted = board.copy()
                for square in (chess.G7, chess.H8) if uci == "g7h8r" else (chess.G7,):
                    lifted.remove_piece_at(square)
                    self.see(lifted)
                board.push_uci(uci)
                self.see(board)
                self.assertEqual(board.board_fen(), self.fens[-1])

    def test_board_turned_back_for_the_next_game(self):
        self.sentio.is_reversed = True
        board = chess.Board()
        self.see(board)
        self.play(board, "d2d4")
        self.assertEqual(board.board_fen(), self.fens[-1])
        self.assertEqual([False], self.sides)

    def test_wrong_piece_does_not_turn_the_board(self):
        board = chess.Board()
        self.see(board)
        self.sentio.uci_move("e2e4")
        wrong = chess.Board("rnbqkbnr/pp1ppppp/8/2p5/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        self.see(wrong)
        self.assertEqual([], self.sides)
        self.assertEqual([START], self.fens)

    def test_lamps_of_a_turned_board(self):
        self.sentio.is_reversed = True
        board = chess.Board()
        self.see(board, True)
        board.remove_piece_at(chess.E2)
        self.see(board, True)
        turned = self.lamps[-1]
        self.setUp()
        board = chess.Board()
        self.see(board)
        board.remove_piece_at(chess.D7)
        self.see(board)
        self.assertEqual(self.lamps[-1], turned)

    def test_position_of_a_running_game_is_taken_over(self):
        for turned in (False, True):
            with self.subTest(turned=turned):
                self.setUp()
                board = after("e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6")
                self.see(board, turned)
                self.assertEqual([], self.fens)
                self.sentio.expect_position(board.copy())
                self.see(board, turned)
                self.assertEqual([board.board_fen()], self.fens)
                self.play(board, "d2d3", turned)
                self.assertEqual(board.board_fen(), self.fens[-1])

    def test_castling_with_the_rook_first(self):
        start = after("e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5")
        self.sentio.board = start.copy()
        self.see(start)
        board = start.copy()
        for square, piece in ((chess.H1, None), (chess.F1, chess.ROOK), (chess.E1, None), (chess.G1, chess.KING)):
            board.set_piece_at(square, piece and chess.Piece(piece, chess.WHITE))
            self.see(board)
        start.push_uci("e1g1")
        self.assertEqual(start.board_fen(), self.fens[-1])
        self.assertEqual(start.move_stack, self.sentio.board.move_stack)

    def test_castling_seen_only_when_it_is_complete(self):
        for turned in (False, True):
            with self.subTest(turned=turned):
                self.setUp()
                board = chess.Board()
                self.see(board, turned)
                for uci in "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6".split():
                    self.play(board, uci, turned)
                lifted = board.copy()
                lifted.remove_piece_at(chess.E1)
                self.see(lifted, turned)
                board.push_uci("e1g1")
                self.see(board, turned)
                self.assertEqual(board.board_fen(), self.fens[-1])
                self.assertFalse(any(self.lamps[-1]))
                self.play(board, "f8c5", turned)
                self.assertEqual(board.board_fen(), self.fens[-1])

    def test_several_moves_taken_back_at_once(self):
        board = chess.Board()
        self.see(board)
        for uci in ("e2e4", "e7e5", "g1f3", "b8c6"):
            self.play(board, uci)
        both_lifted = board.copy()
        both_lifted.remove_piece_at(chess.F3)
        both_lifted.remove_piece_at(chess.C6)
        self.see(both_lifted)
        self.see(after("e2e4", "e7e5"))
        self.assertEqual(after("e2e4", "e7e5").board_fen(), self.fens[-1])
        self.assertEqual(2, len(self.sentio.board.move_stack))

    def test_moves_after_the_expected_position_was_reached_by_a_takeback(self):
        board = chess.Board()
        self.see(board)
        for uci in ("e2e4", "e7e5"):
            self.play(board, uci)
        self.sentio.expect_position(after("e2e4"))
        self.see(after("e2e4"))
        self.assertIsNone(self.sentio.expected_board)
        board = after("e2e4")
        self.play(board, "c7c5")
        self.assertEqual(board.board_fen(), self.fens[-1])


class CertaboDisplayTest(unittest.IsolatedAsyncioTestCase):
    async def test_new_positions_reach_the_board(self):
        board = CertaboBoard(asyncio.get_running_loop())
        display = CertaboDisplay(board, asyncio.get_running_loop())
        task = asyncio.create_task(display.message_consumer())
        self.addCleanup(task.cancel)
        first, second = after("e2e4", "e7e5"), after("e2e4")
        await display.msg_queue.put(Message.EXIT_MENU())
        await display.msg_queue.put(Message.START_NEW_GAME(game=first, newgame=True))
        await display.msg_queue.join()
        self.assertEqual(first, board.expected_position)
        with patch("eboard.certabo.board.CertaboAgent") as agent:  # the agent is ready later than PicoChess
            await board._connect()
        agent.return_value.expect_position.assert_called_once_with(first)
        await display.msg_queue.put(Message.TAKE_BACK(game=second))
        await display.msg_queue.join()
        agent.return_value.expect_position.assert_called_with(second)
        with patch("eboard.certabo.board.two_players_position", return_value=first):  # beside the chess clock
            await display.msg_queue.put(Message.START_NEW_GAME(game=second, newgame=False))
            await display.msg_queue.join()
        agent.return_value.expect_position.assert_called_with(first)


class CitrineTest(unittest.IsolatedAsyncioTestCase):
    async def lines(self, *lines, lichess=False):
        """What reaches PicoChess for these lines of the board."""
        board = citrine.NovagBoard(asyncio.get_running_loop())
        board._heard = True
        with patch.object(citrine.Observable, "fire", new=AsyncMock()) as fire, patch.object(
            citrine.DisplayMsg, "show", new=AsyncMock()
        ) as show, patch.object(citrine, "lichess_is_on", return_value=lichess), patch.object(
            citrine.asyncio, "sleep", new=AsyncMock()
        ):
            for line in lines:
                await board._handle_line(line)
        return [call.args[0] for call in fire.await_args_list], [call.args[0] for call in show.await_args_list]

    async def test_comma_tells_who_castles(self):
        events, _messages = await self.lines("M   7   O-O", "M   7,  O-O-O", "M  12,  O-O", "M  13   O-O-O")
        self.assertEqual(["e1g1", "e8c8", "e8g8", "e1c1"], [event.move.uci() for event in events])

    async def test_line_without_a_number(self):
        events, _messages = await self.lines("M e2-e4", "M O-O")
        self.assertEqual(["e2e4", "e8g8"], [event.move.uci() for event in events])

    async def play(self, *lines, lichess=False, connected=True):
        """The player begins, the opponent answers e7e5, then the board sends these lines."""
        board = citrine.NovagBoard(asyncio.get_running_loop())
        board._heard = board._connected = True
        board._send = AsyncMock()
        fire, show = AsyncMock(), AsyncMock()
        with patch.object(citrine.Observable, "fire", fire), patch.object(citrine.DisplayMsg, "show", show), patch.object(
            citrine, "lichess_is_on", return_value=lichess
        ), patch.object(citrine.asyncio, "sleep", new=AsyncMock()):
            await board._handle_line("M   1   e2-e4")
            await board.send_move(chess.Move.from_uci("e7e5"), after("e2e4"))
            for line in lines:
                await board._handle_line(line)
        events = [call.args[0] for call in fire.await_args_list]
        return board, events, [call.args[0].fen for call in show.await_args_list]

    async def test_echo_with_and_without_a_number(self):
        game = after("e2e4", "e7e5", "g1f3")
        for echo in (["M   1,  e7-e5"], ["M   1,  e7-e5"] * 2, ["M e7-e5"], ["M e7-e5"] * 2):
            for lichess in (False, True):
                with self.subTest(echo=echo, lichess=lichess):
                    board, events, fens = await self.play(*echo, "M   2   g1-f3", lichess=lichess)
                    self.assertEqual(game.move_stack, board._game.move_stack)
                    if lichess:
                        self.assertEqual([after("e2e4", "e7e5").board_fen(), game.board_fen()], fens[-2:])
                        self.assertEqual(3, len(fens))
                    else:
                        moves = [event.move.uci() for event in events]
                        self.assertEqual(["e2e4", "e7e5", "g1f3"] if "," in echo[0] else ["e2e4", "g1f3"], moves)

    async def test_a_move_that_only_the_citrine_knows_is_taken_back(self):
        """It was made while the cable was out."""
        for lichess in (False, True):
            with self.subTest(lichess=lichess):
                board, events, fens = await self.play("M   1,  e7-e5", "T   2   g1-f3", lichess=lichess)
                self.assertEqual(after("e2e4", "e7e5").move_stack, board._game.move_stack)
                self.assertNotIn(Event.TAKE_BACK, [type(event) for event in events])
                if lichess:
                    self.assertEqual(after("e2e4", "e7e5").board_fen(), fens[-1])

    async def test_cable_pulled_out_while_a_move_is_sent(self):
        board = citrine.NovagBoard(asyncio.get_running_loop())
        board._connected, board._game = True, after("e2e4")
        board._writer = MagicMock()
        board._writer.write.side_effect = OSError
        with patch.object(citrine.asyncio, "sleep", new=AsyncMock()):
            await board.send_move(chess.Move.from_uci("e7e5"), after("e2e4"))
        self.assertEqual(chess.Move.from_uci("e7e5"), board._missed[0])

    async def test_against_the_engine_as_before(self):
        events, messages = await self.lines("M   1   e2-e4", "T   1   e2-e4", "New Game")
        self.assertEqual([Event.KEYBOARD_MOVE, Event.TAKE_BACK, Event.NEW_GAME], [type(event) for event in events])
        self.assertEqual([], messages)

    async def test_on_lichess_the_position_is_reported(self):
        """There a takeback of the player is no command, and an unexpected move has to be seen."""
        events, messages = await self.lines(
            "M   1   e2-e4", "M   1,  e7-e5", "T   1,  e7-e5", "New Game", lichess=True
        )
        self.assertEqual([], events)
        fens = [after("e2e4"), after("e2e4", "e7e5"), after("e2e4"), chess.Board()]
        self.assertEqual([board.board_fen() for board in fens], [message.fen for message in messages])
        self.assertFalse(any(message.raw for message in messages))

    async def test_a_citrine_that_is_switched_on_later_is_greeted_again(self):
        board = citrine.NovagBoard(asyncio.get_running_loop())
        board._send = AsyncMock()
        board._writer = None
        shown = AsyncMock()
        rounds = []

        async def connect(_port):
            board._connected = True
            rounds.append("connect")

        async def sleep(seconds):
            if seconds < 1:
                return
            rounds.append(seconds)
            greeted = [call.args[0] for call in board._send.await_args_list]
            if len(rounds) == 3:  # connected, waited, greeted while it was silent, waited
                self.assertEqual(["Xon", "Xon", "I", "N", "Uon", "Uon"], greeted)
                board._send.reset_mock()
                await board._handle_line("UCB CITRINE VI.01")
            elif len(rounds) == 4:
                self.assertEqual([], greeted)
                raise asyncio.CancelledError

        with patch.object(board, "connect", connect), patch.object(citrine.asyncio, "sleep", sleep), patch.object(
            citrine.DisplayMsg, "show", shown
        ):
            with self.assertRaises(asyncio.CancelledError):
                await board.keep_connected("/dev/ttyUSB0")
        self.assertEqual([True], [call.args[0].connected for call in shown.await_args_list])

    async def test_no_new_game_when_only_the_cable_was_out(self):
        board = citrine.NovagBoard(asyncio.get_running_loop())
        board._send = AsyncMock()
        board._game = after("e2e4")
        with patch.object(citrine.asyncio, "sleep", new=AsyncMock()):
            await board._greet()
        self.assertNotIn("N", [call.args[0] for call in board._send.await_args_list])

    async def test_a_move_for_a_citrine_that_was_away_follows(self):
        for position, wanted in ((after("e2e4"), ["me7e5", "me7e5"]), (chess.Board(), [])):
            board = citrine.NovagBoard(asyncio.get_running_loop())
            await board.send_move(chess.Move.from_uci("e7e5"), after("e2e4"))
            board._game, board._connected, board._heard = position, True, True
            board._send = AsyncMock()

            async def sleep(seconds):
                if seconds > 1:
                    raise asyncio.CancelledError

            with self.subTest(wanted=wanted), patch.object(citrine.asyncio, "sleep", sleep):
                with self.assertRaises(asyncio.CancelledError):
                    await board.keep_connected("/dev/ttyUSB0")
                self.assertEqual(wanted, [call.args[0] for call in board._send.await_args_list])
                self.assertIsNone(board._missed)

    async def test_on_lichess_a_move_that_does_not_fit_is_reported_as_a_move(self):
        events, messages = await self.lines("M  20   d4-d5", lichess=True)
        self.assertEqual(["d4d5"], [event.move.uci() for event in events])
        self.assertEqual([], messages)


if __name__ == "__main__":
    unittest.main()
