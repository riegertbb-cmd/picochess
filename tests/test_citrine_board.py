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
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import chess

from dgt.api import Event, Message
from eboard.citrine import board as citrine
from eboard.citrine.board import NovagBoard, NovagDisplay
from utilities import msgdisplay_devices


class _FakeWriter:
    def __init__(self):
        self.lines = []

    def write(self, data):
        self.lines.append(data.decode("ascii").strip())

    async def drain(self):
        pass


class TestCitrineDisplaySync(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        loop = asyncio.get_running_loop()
        self.board = NovagBoard(loop)
        self.board._connected = True
        self.writer = _FakeWriter()
        self.board._writer = self.writer
        self.display = NovagDisplay(self.board, loop)
        self.consumer = asyncio.create_task(self.display.message_consumer())

    async def asyncTearDown(self):
        self.consumer.cancel()
        msgdisplay_devices.remove(self.display)

    async def _show(self, message):
        await self.display.add_to_queue(message)
        await asyncio.wait_for(self.display.msg_queue.join(), timeout=2.0)

    async def test_take_back_resyncs_side_to_move(self):
        game = chess.Board()
        game.push_uci("e2e4")
        self.board._turn = chess.WHITE  # stale: one ply was taken back on the board

        await self._show(Message.TAKE_BACK(game=game))

        self.assertEqual(self.board._turn, chess.BLACK)

    async def test_picochess_new_game_resets_board_and_orientation_lock(self):
        with patch("eboard.citrine.board.Observable.fire", new=AsyncMock()):
            await self.board._handle_move_line("e2-e4")  # first human move locks orientation
        self.writer.lines.clear()

        await self._show(Message.START_NEW_GAME(game=chess.Board(), newgame=True))

        self.assertIn("N", self.writer.lines)
        self.assertEqual(self.board._turn, chess.WHITE)
        await self.board.set_computer_color(True)
        self.assertEqual(self.writer.lines[-1], "F")

    async def test_board_button_new_game_is_not_sent_back(self):
        with patch("eboard.citrine.board.Observable.fire", new=AsyncMock()):
            await self.board._handle_move_line("e2-e4")
            await self.board._handle_line("New Game")
        self.writer.lines.clear()

        await self._show(Message.START_NEW_GAME(game=chess.Board(), newgame=True))

        self.assertNotIn("N", self.writer.lines)


class TestCitrineEchoSuppression(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.board = NovagBoard(asyncio.get_running_loop())
        self.board._connected = True
        self.board._writer = _FakeWriter()

    async def _send_white_castling(self):
        game = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        with patch("eboard.citrine.board.asyncio.sleep", new=AsyncMock()):
            await self.board.send_move(chess.Move.from_uci("e1g1"), game)

    async def test_numbered_echo_of_both_sends_counts_once(self):
        # Fork: the first one tells PicoChess that the Citrine has made the move of the engine.
        await self._send_white_castling()
        self.board._game = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        with patch("eboard.citrine.board.Observable.fire", new=AsyncMock()) as fire:
            await self.board._handle_move_line("10   O-O")
            await self.board._handle_move_line("10   O-O")

        fire.assert_awaited_once()
        self.assertEqual(fire.await_args.args[0].move, chess.Move.from_uci("e1g1"))
        self.assertEqual(self.board._game.turn, chess.BLACK)

    async def test_plain_echo_of_both_sends_is_suppressed(self):
        await self._send_white_castling()
        with patch("eboard.citrine.board.Observable.fire", new=AsyncMock()) as fire:
            await self.board._handle_move_line("O-O")
            await self.board._handle_move_line("O-O")

        fire.assert_not_awaited()
        self.assertEqual(self.board._turn, chess.BLACK)

    async def test_same_castling_reply_after_echo_window_is_a_human_move(self):
        await self._send_white_castling()
        with patch("eboard.citrine.board.Observable.fire", new=AsyncMock()) as fire:
            await self.board._handle_move_line("O-O")
            self.board._echo_deadline = self.board._loop.time()  # window has passed
            await self.board._handle_move_line("O-O")

        fire.assert_awaited_once()
        self.assertEqual(fire.await_args.args[0].move, chess.Move.from_uci("e8g8"))


class CitrineFollowsNewGameTest(unittest.IsolatedAsyncioTestCase):
    """Fork: a new game that did not begin on the Citrine."""

    async def follow(self, game, newgame, lichess):
        board = NovagBoard(asyncio.get_running_loop())
        board._connected, board._at_new_game = True, False
        board._game.push_uci("e2e4")
        board._send = AsyncMock()
        show = AsyncMock()
        with patch.object(citrine, "lichess_is_on", return_value=lichess), patch.object(
            citrine.DisplayMsg, "show", show
        ), patch.object(citrine.asyncio, "sleep", new=AsyncMock()):
            await board.follow_game(game, newgame)
        return board, [call.args[0].fen for call in show.await_args_list]

    async def test_new_game_from_the_start(self):
        for lichess in (False, True):
            with self.subTest(lichess=lichess):
                board, shown = await self.follow(chess.Board(), True, lichess)
                self.assertIn("N", [call.args[0] for call in board._send.await_args_list])
                self.assertEqual([], board._game.move_stack)
                self.assertEqual([chess.STARTING_BOARD_FEN] if lichess else [], shown)

    async def test_a_position_that_was_set_up_leaves_the_game_of_the_citrine(self):
        game = chess.Board()
        game.push_uci("d2d4")
        for newgame in (False, True):
            for lichess in (False, True):
                with self.subTest(newgame=newgame, lichess=lichess):
                    board, shown = await self.follow(game, newgame, lichess)
                    board._send.assert_not_awaited()
                    self.assertEqual([chess.Move.from_uci("e2e4")], board._game.move_stack)
                    self.assertEqual([], shown)

    async def test_new_game_while_the_cable_is_out(self):
        board = NovagBoard(asyncio.get_running_loop())
        board._at_new_game = False
        board._game.push_uci("e2e4")
        await board.follow_game(chess.Board(), True)
        self.assertEqual([], board._game.move_stack)  # so the greeting sends N


class CitrineGameOverTest(unittest.IsolatedAsyncioTestCase):
    async def test_board_is_still_read_after_the_end_of_a_game(self):
        for line in (b"# 6 mate\r\n", b"# 1 draw\r\n", b"#\r\n"):
            with self.subTest(line=line), patch.object(citrine.Observable, "fire", new=AsyncMock()) as fire:
                board = citrine.NovagBoard(asyncio.get_running_loop())
                board._reader = asyncio.StreamReader()
                board._writer = MagicMock(drain=AsyncMock())
                board._connected = True
                reading = asyncio.create_task(board._read_loop())
                board._reader.feed_data(line + b"T   2   g1-f3\r\n")
                await asyncio.sleep(0.05)
                self.assertFalse(reading.done())
                self.assertTrue(board._connected)
                self.assertEqual([Event.TAKE_BACK], [type(call.args[0]) for call in fire.await_args_list])
                reading.cancel()
                await asyncio.gather(reading, return_exceptions=True)


if __name__ == "__main__":
    unittest.main()
