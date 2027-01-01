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

"""The name in the game: of the user who started it on a page, else the one of picochess.ini (playername.py)."""

import asyncio
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import chess
import chess.pgn

import server
import mainloop
from accounts.service import AccountError, Visitor
from accounts.web import Guard
from dgt.api import Event, Message
from dgt.util import Mode, PlayMode
from gamekeys import note_new_game
from pgn import ModeInfo
from picostate import PicochessState
from server import ChannelHandler, WebDisplay

ROOT = Path(__file__).resolve().parent.parent


class WhoPlaysTest(unittest.TestCase):
    def setUp(self):
        ModeInfo.set_game_ending("*")
        self.addCleanup(ModeInfo.set_game_ending, "*")
        self.state = SimpleNamespace(
            game=chess.Board(), game_generation=1, game_declared=False, player="", play_mode=PlayMode.USER_WHITE
        )
        self.main = SimpleNamespace(state=self.state, shared={})

    def new_game(self, **event) -> str:
        with patch("gamekeys.EventHandler.write_to_clients"):
            note_new_game(self.main, Event.NEW_GAME(pos960=518, **event))
        return self.state.player

    def test_the_page_says_it_and_the_pieces_follow(self):
        self.state.game.push_uci("e2e4")
        self.assertEqual("Ada", self.new_game(player="Ada", side="white"))
        self.state.game = chess.Board()
        self.assertEqual("Ada", self.new_game(), "the pieces are set up")
        self.assertEqual("", self.new_game(player=""), "a new game from the display")

    def test_the_next_game_on_the_board_is_somebody_elses(self):
        self.new_game(player="Ada")
        self.state.game.push_uci("e2e4")
        self.assertEqual("", self.new_game())
        self.new_game(player="Ada")
        self.state.game = chess.Board()
        ModeInfo.set_game_ending("0-1")  # resigned before the first move
        self.assertEqual("", self.new_game())

    def test_the_message_carries_it(self):
        state = PicochessState(Mock(), Mock(), Mock())
        self.assertEqual("", state.new_game_msg(newgame=True).player)
        state.player = "Ada"
        self.assertEqual("Ada", state.new_game_msg(newgame=False).player)


class RatingTest(unittest.IsolatedAsyncioTestCase):
    """There is one rating. Only games of the player it belongs to change it."""

    async def rated(self, player, own_name):
        main = object.__new__(mainloop.MainLoop)
        main.engine = Mock(is_adaptive=True, update_rating=AsyncMock(return_value="new"))
        main.state = SimpleNamespace(player=player, rating="old", play_mode=PlayMode.USER_WHITE, game=chess.Board())
        main.shared = {} if own_name is None else {"system_info": {"own_name": own_name}}
        await main.update_elo("1-0")
        return main.state.rating == "new"

    async def test_whose_result_counts(self):
        for player, own_name, counts in (
            ("", "Ada", True),  # at the display, where nobody signs in
            ("Ada", "Ada", True),
            ('Ada "x"', "Ada 'x'", True),  # as it is written in the game
            ("Ben", "Ada", False),
            ("Ben", "Player", True),  # nobody in particular owns the rating
            ("Ben", None, True),
        ):
            with self.subTest(player=player, own_name=own_name):
                self.assertEqual(counts, await self.rated(player, own_name))


class HeadersTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        names = ("level_text_sav", "level_name_sav", "engine_elo_sav", "user_elo_sav", "result_sav")
        saved = {name: getattr(WebDisplay, name) for name in names}
        for name in names:
            setattr(WebDisplay, name, "")
        self.addCleanup(lambda: [setattr(WebDisplay, name, value) for name, value in saved.items()])
        patcher = patch("server.EventHandler.write_to_clients")
        self.pages = patcher.start()
        self.addCleanup(patcher.stop)
        self.shared = {}
        self.display = WebDisplay(self.shared, asyncio.get_running_loop())
        info = {"engine_name": "Lc0", "engine_elo": "3000", "user_name": "Player", "user_elo": "1500"}
        await self.display.task(Message.SYSTEM_INFO(info=info))
        await self.display.task(Message.STARTUP_INFO(info={
            "game": chess.Board(), "interaction_mode": Mode.NORMAL, "play_mode": PlayMode.USER_WHITE, "books": [],
            "book_index": None, "level_text": Mock(large_text=""), "level_name": "",
        }))  # fmt: skip

    async def begin(self, player=None, newgame=True):
        message = Message.START_NEW_GAME(game=chess.Board(), newgame=newgame)
        if player is not None:
            message.player = player
        await self.display.task(message)
        headers = self.shared["headers"]
        seen = chess.pgn.read_game(io.StringIO(self.shared["last_dgt_move_msg"]["pgn"])).headers
        self.assertEqual((headers["White"], headers["WhiteElo"]), (seen["White"], seen["WhiteElo"]))
        return headers["White"], headers["WhiteElo"], headers["Black"]

    async def mode(self, mode):
        await self.display.task(Message.INTERACTION_MODE(mode=mode, mode_text=mode.name, show_ok=False))

    async def set_player(self, **arguments):
        handler = ChannelHandler.__new__(ChannelHandler)
        handler.shared = self.shared
        arguments["action"] = "set_player"
        with (
            patch.object(ChannelHandler, "get_argument", lambda _, name, default=None: arguments.get(name, default)),
            patch.object(ChannelHandler, "write", Mock()),
            patch.object(server, "_require_auth_if_remote", return_value=True),
            patch.object(server, "write_picochess_ini") as ini,
        ):
            await handler.post()
        return [call.args for call in ini.call_args_list]

    async def test_the_name_comes_and_goes_with_the_game(self):
        self.assertEqual(("Player", "1500", "Lc0"), await self.begin(""))
        for newgame in (True, False):  # nothing was moved yet: no real new game, but another player
            self.assertEqual(("Ada", "-", "Lc0"), await self.begin("Ada", newgame))
            self.assertIn({"event": "SystemInfo", "msg": {"user_name": "Ada", "user_elo": "-"}}, [c.args[0] for c in self.pages.call_args_list])
            self.assertEqual("Ada", (await self.begin("Ada", False))[0])
            self.assertEqual(("Player", "1500", "Lc0"), await self.begin("", newgame))
        self.assertEqual("Player", (await self.begin())[0], "a message that says nothing about it")
        self.assertEqual(("Player", "1500"), await self.begin("Player") and tuple((await self.begin())[:2]), "the owner has a rating")

    async def test_the_name_comes_during_the_game(self):
        await self.begin()
        for player, name, elo in (("Ada", "Ada", "-"), ("", "Player", "1500")):
            self.pages.reset_mock()
            await self.display.task(Message.PLAYER_NAME(player=player))
            events = [call.args[0] for call in self.pages.call_args_list]
            self.assertIn({"event": "SystemInfo", "msg": {"user_name": name, "user_elo": elo}}, events)
            self.assertEqual([name], [event["headers"]["White"] for event in events if event["event"] == "Header"])
            seen = chess.pgn.read_game(io.StringIO(self.shared["last_dgt_move_msg"]["pgn"])).headers
            for headers in (seen, self.shared["headers"]):  # the page, and what the saved PGN takes over
                self.assertEqual((name, elo, "Lc0"), (headers["White"], headers["WhiteElo"], headers["Black"]))
            self.pages.reset_mock()
            await self.display.task(Message.PLAYER_NAME(player=player))
            self.pages.assert_not_called()

    async def test_a_change_of_the_mode_keeps_it(self):
        await self.begin("Ada")
        for mode in (Mode.PONDER, Mode.OBSERVE, Mode.REMOTE, Mode.NORMAL):
            await self.mode(mode)
            self.assertEqual("Player A" if mode == Mode.OBSERVE else "Ada", self.shared["headers"]["White"], mode)
        self.assertEqual("-", self.shared["headers"]["WhiteElo"])
        await self.mode(Mode.OBSERVE)
        self.assertEqual("Player A", (await self.begin("Ben"))[0])
        await self.mode(Mode.NORMAL)
        self.assertEqual(("Ben", "-"), (self.shared["headers"]["White"], self.shared["headers"]["WhiteElo"]))
        await self.mode(Mode.OBSERVE)
        await self.begin("")
        await self.mode(Mode.NORMAL)
        self.assertEqual(("Player", "1500"), (self.shared["headers"]["White"], self.shared["headers"]["WhiteElo"]))

    async def test_a_rating_that_comes_later_is_the_owners(self):
        # PicoChess says it before every new game and after a change of the engine, see update_elo_display()
        await self.begin("Ada")
        await self.display.task(Message.SYSTEM_INFO(info={"user_elo": "1500", "engine_elo": 3000}))
        self.assertEqual(("Ada", "-", "Lc0"), await self.begin("Ada"))
        self.assertEqual("-", self.shared["system_info"]["user_elo"])
        await self.mode(Mode.NORMAL)
        self.assertEqual("-", self.shared["headers"]["WhiteElo"])
        self.assertEqual(("Player", "1500", "Lc0"), await self.begin(""), "the owner keeps theirs")
        await self.display.task(Message.SYSTEM_INFO(info={"user_elo": "1520"}))
        self.assertEqual(("Player", "1520", "Lc0"), await self.begin("Player"))

    async def test_the_owner_who_has_signed_in_changes_their_rating(self):
        await self.begin("Player")
        await self.set_player(name="Player", elo="1800")
        self.assertEqual("1800", self.shared["system_info"]["user_elo"])
        self.assertEqual({"own_name": "Player", "own_elo": "1800", "user_elo": "1800"}, self.pages.call_args.args[0]["msg"])
        await self.set_player(name="Eva", elo="1900")  # another name: the game keeps its player and rating
        self.assertEqual(("Player", "1800"), tuple(self.shared["system_info"][k] for k in ("user_name", "user_elo")))

    async def test_a_name_with_quotation_marks(self):
        self.assertEqual("Ada 'die Schnelle'", (await self.begin('Ada "die Schnelle"'))[0])

    async def test_the_setting_in_the_menu(self):
        await self.begin("Ada")
        self.assertEqual([("pgn-user", "Eva"), ("pgn-elo", "1700")], await self.set_player(name="Eva", elo="1700"))
        info = self.shared["system_info"]
        self.assertEqual(("Ada", "-", "Eva", "1700"), tuple(info[k] for k in ("user_name", "user_elo", "own_name", "own_elo")))
        self.assertEqual({"own_name": "Eva", "own_elo": "1700"}, self.pages.call_args.args[0]["msg"])
        self.assertEqual(("Eva", "1700", "Lc0"), await self.begin(""))
        await self.set_player(name="Eve")
        self.assertEqual({"user_name": "Eve", "own_name": "Eve"}, self.pages.call_args.args[0]["msg"])
        await self.mode(Mode.PONDER)
        self.assertEqual("Eve", self.shared["headers"]["White"])


class GuardTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_name_of_who_asks(self):
        users = {"users": [{"kennung": "a1", "name": "Ada"}, {"kennung": "b2", "name": "Ben"}]}
        accounts = SimpleNamespace(overview=AsyncMock(return_value=users))
        guard = Guard({"accounts": accounts}, lambda request: False, None)
        for visitor, name in ((Visitor("b2", False), "Ben"), (Visitor("", True), ""), (None, ""), (Visitor("c3", True), "")):
            with patch.object(guard, "visitor", return_value=visitor):
                self.assertEqual(name, await guard.name(Mock()), visitor)
                accounts.overview.side_effect = AccountError("disk")
                self.assertEqual("", await guard.name(Mock()), "the game begins all the same")
                accounts.overview.side_effect = None


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge from upstream, put it back."""

    def test_they_are_there(self):
        for name, *texts in (
            ("server.py", 'settings["guard"].name(self)', "playername.give_name(self.shared, message)", "playername.note_news("),
            ("server.py", "playername.set_own(self.shared, update)"),
            ("picostate.py", "msg.player = self.player"),
            ("pgn.py", "pgn_game.mainline_moves(),  # fork"),  # no names in the log
            ("web/picoweb/templates/clock.html", "si.own_name || si.user_name", "_picoSystemInfo.own_name = val"),
        ):
            source = (ROOT / name).read_text(encoding="utf-8")
            for text in texts:
                self.assertIn(text, source, name)
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        self.assertNotIn("_picoSystemInfo.user_name = val", page, "it may be the name of somebody else")


if __name__ == "__main__":
    unittest.main()
