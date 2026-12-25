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

from dgt.api import Event
from eboard.citrine import board as citrine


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
