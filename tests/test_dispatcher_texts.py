# Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
# This file is part of the PicoChess fork riegertbb-cmd/picochess.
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
"""Texts that come again on the clock (dispatcher.py)."""

import asyncio
import threading
import time
import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import dispatcher
from dgt.api import Dgt
from dgt.translate import DgtTranslate


class RepeatedTextTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dispatcher = dispatcher.Dispatcher(
            SimpleNamespace(
                inside_updt_menu=lambda: False, enable_picochess_displayed=Mock(), disable_picochess_displayed=Mock()
            ),
            None,
        )
        self.dispatcher.register("ser")
        self.dispatcher.clock_connected["ser"] = True
        self.show = AsyncMock()
        for name, value in (("AsyncRepeatingTimer", Mock()), ("DisplayDgt", SimpleNamespace(show=self.show))):
            patcher = patch.object(dispatcher, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.translate = DgtTranslate("none", 0, "de", "4")

    async def say(self) -> None:
        text = self.translate.text("C10_setpieces")
        text.devs = {"ser"}
        await self.dispatcher.process_dispatch_message(text)

    def shown(self) -> list:
        return [repr(call.args[0]) for call in self.show.await_args_list]

    async def test_after_the_clock_has_shown_the_time(self):
        await self.say()
        await self.dispatcher._stopped_maxtimer("ser")
        await self.say()
        self.assertEqual(["DGT_DISPLAY_TEXT", "DGT_DISPLAY_TIME", "DGT_DISPLAY_TEXT"], self.shown())
        self.assertTrue(self.dispatcher.maxtimer_running["ser"], "and the time comes back once more")

    async def test_said_twice_while_it_is_shown(self):
        await self.say()
        await self.say()
        self.assertEqual(["DGT_DISPLAY_TEXT"], self.shown(), "it is still on the clock")
        for _ in range(2):
            await self.dispatcher._stopped_maxtimer("ser")
        self.assertEqual(["DGT_DISPLAY_TEXT", "DGT_DISPLAY_TEXT", "DGT_DISPLAY_TIME"], self.shown(), "it must not stay for ever")


class WaitingCommandTest(unittest.TestCase):
    """A text that reads the tags of Git before it is shown, and a command that arrives meanwhile."""

    def setUp(self):
        self.shown: list = []

    async def play(self) -> None:
        async def read_tags(_dev):
            await asyncio.to_thread(time.sleep, 0.05)

        async def show(message):
            self.shown.append(repr(message))

        menu: Any = SimpleNamespace(
            inside_updt_menu=lambda: False, enable_picochess_displayed=read_tags, disable_picochess_displayed=Mock()
        )
        clock = dispatcher.Dispatcher(menu, asyncio.get_running_loop())
        clock.register("ser")
        clock.clock_connected["ser"] = True
        picochess = DgtTranslate("none", 0, "de", "4").text("Y21_picochess")
        picochess.devs = {"ser"}
        picochess.wait = True
        self.assertEqual(2.1, picochess.maxtime)
        clock.tasks["ser"] = [picochess]
        clock.maxtimer_running["ser"] = True
        with (
            patch.object(dispatcher, "AsyncRepeatingTimer", Mock()),
            patch.object(dispatcher, "DisplayDgt", SimpleNamespace(show=show)),
        ):
            over = asyncio.create_task(clock._stopped_maxtimer("ser"))
            await asyncio.sleep(0.01)
            await clock.process_dispatch_message(Dgt.CLOCK_SET(time_left=300, time_right=300, devs={"ser"}))
            await clock.process_dispatch_message(Dgt.DISPLAY_TIME(force=False, wait=True, devs={"ser"}))
            await over
        self.assertEqual(["DGT_DISPLAY_TIME"], [repr(task) for task in clock.tasks["ser"]], "it waits for the text")

    def test_the_program_goes_on(self):
        failed: list = []

        def run():
            try:
                asyncio.run(self.play())
            except BaseException as problem:  # pylint: disable=broad-except
                failed.append(problem)

        # in a thread of its own: an event loop that hangs would hang the tests as well
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(5)
        self.assertFalse(thread.is_alive(), "the event loop hangs")
        self.assertEqual([], failed)
        self.assertEqual(["DGT_DISPLAY_TEXT", "DGT_CLOCK_SET"], self.shown)


if __name__ == "__main__":
    unittest.main()
