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

"""A clock that comes back with the board is set up once, also when it is quicker than PicoChess (fork)."""

import asyncio
import unittest
from typing import Any
from unittest.mock import Mock, patch

from dgt.api import Message
from dgt.board import DgtBoard
from dgt.util import DgtClk, DgtCmd, DgtMsg

BOARD_VERSION = (1, 8)
CLOCK_VERSION = (0x0A, 0x10, 0x09, 0x0A, 0x22, 0x00, 0x00)  # a DGT 3000, version 2.2
CLOCK_TIME = (0, 0x10, 0x07, 0, 0x09, 0x48, 0x01)  # it runs, 9:48 to 10:07


class ReconnectedClockTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 100.0
        clock = patch("dgt.board.time.monotonic", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def board(self) -> Any:
        board: Any = DgtBoard("/dev/test", False, False, False, asyncio.get_running_loop())
        board.serial = Mock()
        board.write_command = Mock(return_value=True)
        board._queue_display = Mock()
        board.l_time = board.r_time = 3600
        for timer in ("watchdog_timer", "version_timer"):
            fake = Mock()
            fake.is_running.return_value = False
            fake.start.side_effect = lambda fake=fake: setattr(fake.is_running, "return_value", True)
            fake.stop.side_effect = lambda fake=fake: setattr(fake.is_running, "return_value", False)
            setattr(board, timer, fake)
        return board

    @staticmethod
    def tell(board: Any, *messages: tuple) -> None:
        for message in messages:
            kind = DgtMsg.DGT_MSG_VERSION if message is BOARD_VERSION else DgtMsg.DGT_MSG_BWTIME
            board._process_board_message(kind, message, len(message))

    @staticmethod
    def found(board: Any) -> int:
        shown = [call.args[0] for call in board._queue_display.call_args_list]
        return sum(isinstance(message, Message.DGT_CLOCK_VERSION) for message in shown)

    @staticmethod
    def asked(board: Any, command) -> int:
        sent = [call.args[0] for call in board.write_command.call_args_list]
        return sum(command in message for message in sent)

    async def test_a_time_before_the_version_does_not_set_the_clock_up_twice(self):
        board = self.board()
        self.tell(board, BOARD_VERSION, CLOCK_TIME)
        self.assertEqual(self.asked(board, DgtClk.DGT_CMD_CLOCK_VERSION), 2)
        self.now += 0.1
        self.tell(board, CLOCK_VERSION, CLOCK_VERSION)
        self.assertEqual(self.found(board), 1)
        self.assertTrue(board.enable_ser_clock)

    async def test_the_board_is_not_asked_for_everything_again(self):
        board = self.board()
        self.tell(board, BOARD_VERSION, CLOCK_TIME, CLOCK_VERSION, CLOCK_VERSION)
        board.write_command.reset_mock()
        board._retry_handshake_blocking()
        self.assertEqual(self.asked(board, DgtCmd.DGT_SEND_VERSION), 0)
        self.assertFalse(board.version_timer.is_running())

    async def test_a_question_without_an_answer_is_asked_again(self):
        board = self.board()
        self.tell(board, BOARD_VERSION, CLOCK_TIME)
        board.write_command.reset_mock()
        board._retry_handshake_blocking()
        self.assertEqual(self.asked(board, DgtCmd.DGT_SEND_VERSION), 1)

    async def test_a_clock_that_is_connected_later_is_found(self):
        board = self.board()
        self.tell(board, BOARD_VERSION)
        self.now += 60
        self.tell(board, CLOCK_TIME, CLOCK_VERSION)
        self.assertEqual(self.found(board), 1)

    async def test_a_board_that_answers_twice_does_not_set_the_clock_up_twice(self):
        """The timer for retries has asked the board once more while its first answer was being read."""
        for order in (
            (BOARD_VERSION, CLOCK_VERSION, BOARD_VERSION, CLOCK_VERSION),
            (BOARD_VERSION, CLOCK_TIME, CLOCK_VERSION, BOARD_VERSION, CLOCK_VERSION),
            (BOARD_VERSION, BOARD_VERSION, CLOCK_VERSION, CLOCK_VERSION),
        ):
            with self.subTest(order=order):
                board = self.board()
                for message in order:
                    self.now += 0.1
                    self.tell(board, message)
                self.assertEqual(self.found(board), 1)
                self.assertTrue(board.enable_ser_clock)
                self.assertFalse(board.handshake_pending)

    async def test_every_reconnection_sets_the_clock_up(self):
        board = self.board()
        self.tell(board, BOARD_VERSION, CLOCK_VERSION)
        self.now += 0.5
        board._on_disconnect()  # the cable was out for a moment only
        board.serial = Mock()
        self.tell(board, BOARD_VERSION, CLOCK_VERSION)
        self.now += 10
        self.tell(board, CLOCK_VERSION)  # the clock speaks up by itself
        self.assertEqual(self.found(board), 3)


if __name__ == "__main__":
    unittest.main()
