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

"""Who has signed in gets their name into the game at once (presence.py)."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import chess

from accounts.service import Visitor
from accounts.web import COOKIE
from dgt.api import Event
from dgt.util import PlayMode
from gamekeys import note_new_game
from pgn import ModeInfo
from presence import READ_AGAIN, Presence
from server import EventHandler

ROOT = Path(__file__).resolve().parent.parent


class Accounts:
    """Ada (a) has the devices a1 and a2, Ben (b) has b1."""

    ready = True

    def __init__(self):
        self.devices = {"a1": "a", "a2": "a", "b1": "b"}
        self.names = {"a": "Ada", "b": "Ben"}
        self.overview = AsyncMock(side_effect=self._overview)

    def who(self, token):
        return Visitor(self.devices[token], False) if token in self.devices else None

    async def _overview(self, visitor):
        return {"users": [{"kennung": visitor.kennung, "name": self.names[visitor.kennung]}]}


class PresenceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        ModeInfo.set_game_ending("*")
        self.addCleanup(ModeInfo.set_game_ending, "*")
        self.accounts = Accounts()
        self.state = SimpleNamespace(
            game=chess.Board(), game_generation=1, game_declared=False, player="", play_mode=PlayMode.USER_WHITE,
            loaded_pgn_game=None,
        )  # fmt: skip
        self.shared = {"accounts": self.accounts, "headers": {}, "system_info": {"own_name": "Player"}}
        self.main = SimpleNamespace(
            state=self.state, shared=self.shared, appboard=None, online_mode=lambda: False, pgn_mode=lambda: False
        )
        self.presence = self.shared["presence"] = Presence(self.main)
        self.now = 0.0
        self.pages: list = []
        for patcher in (
            patch.object(EventHandler, "clients", self.pages),
            patch("gamekeys.EventHandler.write_to_clients"),
            patch("presence.trainer_on", lambda main: self.trainer),
            patch("presence.two_players_have_pieces", lambda main: self.two_players),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        shown = patch("presence.DisplayMsg.show", new_callable=AsyncMock)
        self.shown = shown.start()
        self.addCleanup(shown.stop)
        self.trainer = self.two_players = False

    def open(self, device="", again=False, address="192.168.1.7", host="picochess.local"):
        cookies = {COOKIE: SimpleNamespace(value=device)} if device else {}
        page = SimpleNamespace(
            request=SimpleNamespace(remote_ip=address, host_name=host, cookies=cookies, query_arguments={"again": [b"1"]} if again else {}),
            just_opened=True,
        )
        self.pages.append(page)
        return page

    async def look(self):
        self.now += 0.5
        self.shown.reset_mock()
        await self.presence.look(self.now)
        if self.shown.called:
            self.assertEqual(self.state.player, self.shown.await_args.args[0].player)
        return self.state.player

    def new_game(self, **event):
        note_new_game(self.main, Event.NEW_GAME(pos960=518, **event))
        return self.state.player

    def move(self):
        self.state.game.push_uci("e2e4")

    async def test_the_name_comes_with_the_page(self):
        self.assertEqual("", await self.look())
        self.open()
        self.assertEqual("", await self.look(), "nobody has signed in")
        self.open("a1")
        self.assertEqual("Ada", await self.look())
        self.shown.assert_awaited_once()
        self.assertEqual("Ada", await self.look())
        self.shown.assert_not_awaited()

    async def test_the_display_is_nobody(self):
        self.open("a1", address="127.0.0.1", host="localhost")
        self.assertEqual("", await self.look())

    async def test_a_name_of_picochess_ini_gives_way_before_the_first_move_only(self):
        self.shared["system_info"]["own_name"] = "Eva"
        self.move()
        self.open("a1")
        self.assertEqual("", await self.look(), "Eva is playing")
        self.assertEqual("", self.new_game())
        self.state.game = chess.Board()
        self.assertEqual("", await self.look(), "the page was only left open")
        self.open("a2", again=True)
        self.assertEqual("", await self.look(), "it was only connected again")
        self.open("a2")
        self.assertEqual("Ada", await self.look())

    async def test_a_running_game_without_a_name_gets_one(self):
        self.move()
        self.open("a1", again=True)
        self.assertEqual("Ada", await self.look())
        self.open("b1")
        self.assertEqual("Ada", await self.look(), "somebody else looks on")

    async def test_nobody_takes_the_name_of_another_player(self):
        self.open("a1")
        self.assertEqual("Ada", self.new_game(player="Ada"))
        self.pages.clear()
        self.open("b1")
        self.assertEqual("Ada", await self.look(), "started by Ada, whose phone sleeps")
        self.move()
        self.open("b1")
        self.assertEqual("Ada", await self.look())

    async def test_two_users_are_there(self):
        self.move()
        self.open("a1")
        self.open("b1")
        self.assertEqual("", await self.look(), "nobody knows which of them plays")
        self.assertEqual("", self.new_game())
        self.state.game = chess.Board()
        self.assertEqual("", await self.look())
        self.open("b1")
        self.assertEqual("Ben", await self.look(), "who opens the page now")
        self.open("a1")
        self.assertEqual("Ben", await self.look())

    async def test_a_lent_name_goes_with_its_user(self):
        page = self.open("a1")
        await self.look()
        self.pages.remove(page)
        self.assertEqual("Ada", await self.look(), "the phone sleeps")
        self.open("b1")
        self.assertEqual("Ben", await self.look(), "Ada has gone without a move")

    async def test_signing_out(self):
        self.open("a1")
        await self.look()
        del self.accounts.devices["a1"]
        self.assertEqual("", await self.look())
        self.open("a2")
        await self.look()
        self.move()
        del self.accounts.devices["a2"]
        self.assertEqual("Ada", await self.look(), "the game is Ada's")
        self.state.game = chess.Board()
        self.assertEqual("Ada", self.new_game(player="Ada"))
        self.assertEqual("Ada", await self.look(), "started on the page")

    async def test_the_next_game_on_the_board(self):
        self.open("a1")
        await self.look()
        self.move()
        self.assertEqual("Ada", self.new_game(), "Ada is still there")
        self.assertEqual("Ada", self.new_game(player=""), "started at the display")
        self.pages.clear()
        await self.look()
        self.assertEqual("", self.new_game())

    async def test_a_guest_starts_a_game_on_another_device(self):
        self.open("a1")
        await self.look()
        self.assertEqual("", self.new_game(player="", guest=True), "Ada has only left her page open")
        self.assertEqual("", await self.look())
        self.assertEqual("", self.new_game(), "the pieces were set up for it")
        self.open("a2", again=True)
        self.move()
        self.assertEqual("", await self.look())
        self.open("b1")
        self.assertEqual("", await self.look(), "two are there")
        self.pages.pop()
        self.assertEqual("", await self.look())
        self.open("a2")
        self.assertEqual("Ada", await self.look(), "the guest was Ada, who has signed in now")
        self.assertEqual("Ada", self.new_game(), "the next one on the board")
        self.assertEqual("", self.new_game(player="", guest=True))
        self.assertEqual("Ada", self.new_game(), "the game of the guest is over")

    async def test_a_game_that_is_played_on_another_device(self):
        elsewhere = True
        self.shared["control"] = SimpleNamespace(begun_elsewhere=lambda: elsewhere, new_game=lambda **_: None)
        self.open("a1")
        self.assertEqual("", await self.look())
        self.move()
        self.open("b1")
        self.pages.pop(0)  # Ben is the only one who looks on
        self.assertEqual("", await self.look())
        self.assertEqual("", self.presence.name_for_new_game())
        elsewhere = False
        self.assertEqual("Ben", await self.look())

    async def test_a_guest_signs_in_before_the_first_move(self):
        self.new_game(player="", guest=True)
        self.open("a1")
        self.open("b1", again=True)
        self.assertEqual("Ada", await self.look())
        self.assertEqual("Ben", self.new_game(player="Ben"))
        self.assertFalse(self.presence.guest)

    async def test_finished_and_loaded_games_keep_their_names(self):
        self.open("a1")
        for name, value in (("game_declared", True), ("loaded_pgn_game", object()), ("game", chess.Board("7k/5KQ1/8/8/8/8/8/8 b - - 0 1"))):
            with patch.object(self.state, name, value):
                self.assertEqual("", await self.look(), name)
        ModeInfo.set_game_ending("0-1")
        self.assertEqual("", await self.look())
        ModeInfo.set_game_ending("*")
        self.assertEqual("Ada", await self.look())

    async def test_games_of_others(self):
        self.open("a1")
        yes = lambda: True  # noqa: E731
        for where, name, value in (
            (self.main, "online_mode", yes), (self.main, "pgn_mode", yes), (self.main, "appboard", Mock()),
            (self, "trainer", True), (self, "two_players", True),
        ):  # fmt: skip
            with patch.object(where, name, value):
                self.assertEqual("", await self.look(), name)
                self.assertEqual("", self.new_game(), name)
        self.assertEqual("Ada", await self.look())

    async def test_names_are_read_now_and_then(self):
        self.open("a1")
        await self.look()
        self.accounts.names["a"] = "Adele"
        await self.look()
        self.accounts.overview.assert_awaited_once()
        self.now += READ_AGAIN
        self.assertEqual("Ada", await self.look(), "the game that has begun keeps its name")
        self.move()
        self.assertEqual("Adele", self.new_game())

    async def test_before_everything_is_ready(self):
        page = self.open("a1")
        for where, key in ((self.shared, "headers"), (self.shared, "accounts"), (self.shared["system_info"], "own_name")):
            value = where.pop(key)
            self.assertEqual("", await self.look(), key)
            where[key] = value
        self.accounts.ready = False
        self.assertEqual("", await self.look())
        self.assertTrue(page.just_opened, "not forgotten")

    async def test_an_error_does_not_end_picochess(self):
        with (
            patch.object(self.presence, "look", AsyncMock(side_effect=[KeyError, None])) as look,
            patch("presence.asyncio.sleep", AsyncMock(side_effect=[None, InterruptedError])),
            self.assertLogs("presence", "ERROR"),
            self.assertRaises(InterruptedError),
        ):
            await self.presence.run()
        self.assertEqual(2, look.await_count)


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge from upstream, put it back."""

    def test_they_are_there(self):
        for name, *texts in (
            ("server.py", "self.just_opened = True", "isinstance(message, Message.PLAYER_NAME)"),
            ("picochess.py", "install_presence(my_main)"),
            ("dgt/api.py", 'ClassFactory(MessageApi.PLAYER_NAME, ["player"])'),
            ("server.py", "player=player, guest=guest"),
            ("web/picoweb/static/js/app.js", "(connectedBefore ? '?again=1' : '')", "connectedBefore = true;"),
            ("web/picoweb/templates/retro_clock.html", "(connectedBefore ? '?again=1' : '')", "connectedBefore = true;"),
        ):
            source = (ROOT / name).read_text(encoding="utf-8")
            for text in texts:
                self.assertIn(text, source, name)


if __name__ == "__main__":
    unittest.main()
