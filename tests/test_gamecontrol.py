# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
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

"""Who controls the game against the engine, and how another device gets it (gamecontrol.py)."""

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import types
import unittest
from http.cookies import SimpleCookie
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import chess
from tornado.testing import AsyncHTTPTestCase
from tornado.web import Application, RequestHandler

import gamecontrol as module
import upload_pgn
from accounts.store import AccountError
from dgt.api import Event, Message
from dgt.util import EBoard, Mode, PlayMode
from gamecontrol import COOKIE, DISPLAY, HEADER, Control, Who, who_asks
from upload_pgn import UploadHandler
from web import control_texts
from web.menu_translate import get_menu_catalog

ROOT = Path(__file__).parent.parent
LANGUAGES = ("en", "de", "nl", "fr", "es", "it")
A, B, ADMIN = "aaaaaaaa", "bbbbbbbb", "cccccccc"
NAMES = {A: "Anna", B: "Ben", ADMIN: "Chef"}
VALUE = {name: (name * 24)[:24] for name in "pqrstu"}  # the cookies of six browsers


def request(browser="", user="", address="192.168.1.20", host="picochess"):
    """A request as Tornado gives it. ``user`` has signed in with a cookie of that name."""
    cookies = SimpleCookie()
    if browser:
        cookies[COOKIE] = VALUE[browser]
    if user:
        cookies["picochess_login"] = user
    return types.SimpleNamespace(
        cookies=cookies, remote_ip=address, host=host, host_name=host, headers={"Host": host}, method="GET", path="/",
        protocol="http",
    )  # fmt: skip


class Page:
    """A page that is open on a device."""

    def __init__(self, browser="", user="", **more):
        self.request = request(browser, user, **more)
        self.said = []

    def write_message(self, message):
        self.said.append(message)

    def news(self):
        return [message["msg"] for message in self.said if message["event"] == "ControlNews"]


class Accounts:
    ready = True

    def __init__(self):
        self.signed_out = set()

    def who(self, token):
        if token in self.signed_out:
            return None
        return types.SimpleNamespace(kennung=token, admin=token == ADMIN) if token in NAMES else None

    async def overview(self, _visitor):
        return {"users": [{"kennung": kennung, "name": name} for kennung, name in NAMES.items()]}

    async def check(self, kennung, password, _address):
        if password != "right" or kennung not in NAMES:
            raise AccountError("password_wrong")


class Main:
    """MainLoop as far as this needs it, with what the events do that gamecontrol.py fires."""

    def __init__(self, kind=EBoard.NOEBOARD, moves="e2e4 e7e5"):
        board = chess.Board()
        for move in moves.split():
            board.push_uci(move)
        self.board_type = kind
        self.lichess = self.appboard = None
        self.online = False
        self.online_mode = lambda: self.online
        self.pgn_mode = lambda: False
        self.presence = types.SimpleNamespace(forget=Mock(), guest=False, lent="", lent_by=lambda: self.presence.lent)
        self.shared = {"accounts": Accounts(), "presence": self.presence}
        self.events = []
        self.messages = []
        self.pieces = board.board_fen()
        self.saves = self.reads = True
        self.menu = False
        self.state = types.SimpleNamespace(
            game=board,
            game_started=bool(moves),
            game_declared=False,
            interaction_mode=Mode.NORMAL,
            play_mode=PlayMode.USER_WHITE,
            player="",
            stop_clock=AsyncMock(),
            time_control=types.SimpleNamespace(get_parameters=lambda: {"internal_time": {}}),
            dgtmenu=types.SimpleNamespace(get_dgt_fen=lambda: self.pieces, inside_main_menu=lambda: self.menu),
            done_computer_fen=None,
            game_generation=1,
            loaded_pgn_game=None,
        )

    async def fire(self, event):
        self.events.append(event)
        if isinstance(event, Event.NEW_GAME):
            self.state.game, self.state.game_started, self.state.player = chess.Board(), False, event.player
        elif isinstance(event, Event.READ_GAME):
            if self.reads:
                self.state.game = chess.Board()
                self.state.game.push_uci("d2d4")
                self.state.play_mode = PlayMode.USER_BLACK  # the side to move
            event.on_complete(5 if self.reads else None)
        elif isinstance(event, Event.SWITCH_SIDES):
            white = self.state.play_mode == PlayMode.USER_BLACK
            self.state.play_mode = PlayMode.USER_WHITE if white else PlayMode.USER_BLACK

    async def show(self, message):
        self.messages.append(message)
        if isinstance(message, Message.SAVE_GAME) and self.saves:
            Path("games", message.pgn_filename).write_text("1. e4 *", encoding="utf-8")


class ControlTest(unittest.IsolatedAsyncioTestCase):
    """All of it with a clock of its own, and files in a folder of its own."""

    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "games").mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)
        self.time = 1000.0
        self.pages = []
        self.controls = []
        for patched in (
            patch.object(module, "trainer_on", lambda main: False),
            patch("twoplayers.host.two_players_have_pieces", lambda main: False),
            patch.object(module.ModeInfo, "get_game_ending", lambda: "*"),
            patch.object(module.Observable, "fire", lambda event: self.main.fire(event)),
            patch.object(module.DisplayMsg, "show", lambda message: self.main.show(message)),
            patch.object(Control, "_pages", lambda _self: list(self.pages)),
        ):
            patched.start()
            self.addCleanup(patched.stop)
        self.begin()

    async def asyncTearDown(self):
        await self.settle()

    def begin(self, kind=EBoard.NOEBOARD, moves="e2e4 e7e5"):
        self.main = Main(kind, moves)
        self.control = Control(self.main, self.folder / "data", lambda: self.time)
        self.controls.append(self.control)
        self.pages.clear()

    def page(self, browser="", user="", **more):
        page = Page(browser, user, **more)
        self.pages.append(page)
        return page, who_asks(page.request, self.main.shared["accounts"])

    def display(self):
        return self.page(address="127.0.0.1", host="localhost")

    def plays(self, who):
        """This device has begun the game that runs."""
        game, self.main.state.game = self.main.state.game, chess.Board()
        self.main.state.game_started = False
        self.assertTrue(self.control.allows(who, "new_game"))
        self.main.state.game, self.main.state.game_started = game, True
        self.time += 10

    async def wait(self, seconds, step=1.0):
        while seconds > 0:
            self.time += min(step, seconds)
            seconds -= step
            await self.control.look()

    async def settle(self):
        # Also those of before the last begin(): they still write into the folder that is removed at the end.
        for control in self.controls:
            while control._tasks:
                await asyncio.gather(*control._tasks)
                await asyncio.sleep(0)  # a task leaves the set only when the loop runs again

    # ------------------------------------------------------------------ on the screen

    async def test_only_the_device_that_plays_controls(self):
        _, mine = self.page("p")
        _, other = self.page("q")
        self.plays(mine)
        for action in ("move", "take_back", "resign_game", "clockbutton", "new_game", "load_game", "set_position", "command"):
            self.assertTrue(self.control.allows(mine, action), action)
            self.assertFalse(self.control.allows(other, action), action)
        self.assertEqual((False, True), (self.control.watches(mine), self.control.watches(other)))

    async def test_the_page_of_who_plays_on_the_screen_speaks(self):
        self.begin(moves="")
        page, mine = self.page("p", A)
        _, other = self.page("q")
        _, display = self.display()
        everybody = (mine, other, display)
        self.assertEqual([False] * 3, [self.control.speaks(who) for who in everybody])  # nobody plays yet
        self.assertTrue(self.control.allows(mine, "new_game"))
        self.assertEqual([True, False, False], [self.control.speaks(who) for who in everybody])
        await self.control.look()
        self.assertTrue(page.said[-1]["msg"]["speaks"])
        self.begin()
        self.plays(mine)
        self.main.state.game_declared = True  # the result has to be heard
        self.assertEqual([True, False, False], [self.control.speaks(who) for who in everybody])
        self.main.online = True  # Lichess
        self.assertFalse(self.control.speaks(mine))
        self.main.online = False
        with patch.object(module, "trainer_on", lambda main: True):
            self.assertFalse(self.control.speaks(mine))
        self.assertFalse(self.control.speaks(Who(mine.device)))  # signed out, and the game is that of the user
        self.main.board_type = EBoard.DGT
        self.assertFalse(self.control.speaks(mine))

    async def test_the_chess_computer_is_silent_for_the_page_of_who_plays_only(self):
        page, mine = self.page("p")
        watching, other = self.page("q")
        at_display, display = self.display()
        self.plays(mine)
        self.assertEqual([True, False, False], [self.control.page_speaks(one) for one in (page, watching, at_display)])
        self.plays(other)  # the first device is asleep and has not heard of it
        self.assertEqual([False, True, False], [self.control.page_speaks(one) for one in (page, watching, at_display)])
        self.plays(display)
        self.assertEqual([False] * 3, [self.control.page_speaks(one) for one in (page, watching, at_display)])

    async def test_nobody_else_speaks_while_the_display_plays(self):
        _, other = self.page("q")
        _, display = self.display()
        self.plays(display)
        self.assertEqual([False, False], [self.control.speaks(who) for who in (other, display)])

    async def test_without_a_game_everybody_may_begin(self):
        self.begin(moves="")
        _, one = self.page("p")
        _, two = self.page("q")
        self.assertFalse(self.control.watches(one) or self.control.watches(two))
        self.assertTrue(self.control.allows(one, "settings"))
        self.assertIsNone(self.control.owner)
        self.assertTrue(self.control.allows(two, "move"))
        self.assertEqual(two, self.control.owner)
        self.assertFalse(self.control.allows(one, "move"))  # two moves in the same moment: the first one counts
        self.time += module.CLAIM_FOR
        self.assertFalse(self.control.watches(one))  # nothing came of it

    async def test_a_game_that_nobody_has_begun_belongs_to_who_goes_on_first(self):
        _, one = self.page("p")
        _, two = self.page("q")
        self.assertTrue(self.control.allows(one, "move"))
        self.assertFalse(self.control.allows(two, "move"))

    async def test_a_reload_is_the_same_device(self):
        _, mine = self.page("p", A)
        self.plays(mine)
        self.pages.clear()
        await self.wait(600)
        _, again = self.page("p", A, address="10.0.0.9")  # another network
        self.assertFalse(self.control.watches(again))
        _, tab = self.page("p", A)
        self.assertFalse(self.control.watches(tab))

    async def test_the_same_address_is_not_the_same_device(self):
        _, mine = self.page("p")
        _, other = self.page("q")  # both behind one router
        self.plays(mine)
        self.assertTrue(self.control.watches(other))

    async def test_nobody_gets_the_game_of_a_user(self):
        page, anna = self.page("p", A)
        self.plays(anna)
        for browser, user in (("q", ""), ("r", B), ("s", ADMIN)):
            asking, who = self.page(browser, user)
            self.assertEqual("own", self.control.offer(who), user)
            self.assertEqual("", await self.control.ask(who))
            await self.control.look()
            self.assertEqual("own", page.said[-1]["msg"]["asked"]["kind"])
            self.assertFalse(self.control.allows(who, "move"))
            await self.control.answer(anna, "no")
            self.assertEqual(["refused"], asking.news())
            self.assertEqual(anna, self.control.owner)

    async def test_the_same_user_goes_on_at_once_elsewhere(self):
        _, phone = self.page("p", A)
        _, tablet = self.page("q", A)
        self.plays(phone)
        self.assertEqual("here", self.control.offer(tablet))
        self.assertEqual("", await self.control.ask(tablet))
        self.assertEqual((True, False), (self.control.watches(phone), self.control.watches(tablet)))
        self.assertEqual("here", self.control.offer(phone))

    async def test_yes_hands_over_the_game_of_a_guest(self):
        page, guest = self.page("p")
        asking, ben = self.page("q", B)
        self.plays(guest)
        self.assertEqual("", await self.control.ask(ben))
        await self.control.look()
        self.assertEqual({"left": 60, "kind": "take", "name": "Ben"}, page.said[-1]["msg"]["asked"])
        self.assertEqual({"left": 60}, asking.said[-1]["msg"]["asking"])
        self.assertEqual("", await self.control.answer(guest, "yes"))
        self.assertEqual(ben, self.control.owner)
        self.assertEqual(["granted"], asking.news())
        self.assertEqual("Ben", self.main.state.player)
        self.assertEqual("own", self.control.offer(guest))  # it is the game of Ben now
        self.assertEqual([], self.main.events)  # and goes on as it was

    async def test_without_an_answer_the_time_decides(self):
        _, guest = self.page("p")
        asking, other = self.page("q")
        self.plays(guest)
        await self.control.ask(other)
        await self.wait(module.ANSWER_ON_SCREEN - 1)
        self.assertEqual(guest, self.control.owner)
        await self.wait(1)
        self.assertEqual(other, self.control.owner)
        self.assertEqual(["granted"], asking.news())

    async def test_the_time_runs_out_although_who_plays_is_gone(self):
        page, guest = self.page("p")
        _, other = self.page("q")
        self.plays(guest)
        self.pages.remove(page)
        await self.control.ask(other)
        await self.wait(module.ANSWER_ON_SCREEN)
        self.assertEqual(other, self.control.owner)

    async def test_the_pages_say_how_long_it_takes(self):
        """In words: "one minute", "five minutes" (control.js)."""
        self.assertEqual((60, 300), (module.ANSWER_ON_SCREEN, module.ANSWER_AT_BOARD))

    async def test_who_asks_and_goes_away_gets_nothing(self):
        _, guest = self.page("p")
        page, other = self.page("q")
        self.plays(guest)
        await self.control.ask(other)
        self.pages.remove(page)
        await self.wait(module.AWAY_FOR - 1)
        self.pages.append(page)  # a reload
        await self.wait(5)
        self.assertIsNotNone(self.control.request)
        self.pages.remove(page)
        await self.wait(module.AWAY_FOR + 1)
        self.assertIsNone(self.control.request)
        await self.wait(60)
        self.assertEqual(guest, self.control.owner)

    async def test_a_move_says_that_somebody_is_there(self):
        _, guest = self.page("p")
        asking, other = self.page("q")
        self.plays(guest)
        await self.control.ask(other)
        self.control.allows(guest, "move")
        self.assertIsNone(self.control.request)
        self.assertEqual(["still_there"], asking.news())
        self.assertEqual("wait", await self.control.ask(other))
        _, third = self.page("r")
        self.assertEqual("", await self.control.ask(third))  # only who was refused has to wait
        self.assertEqual("busy", await self.control.ask(other))
        self.control.cancel(third)
        self.time += module.ASK_AGAIN
        self.assertEqual("", await self.control.ask(other))

    async def test_do_not_ask_again(self):
        _, guest = self.page("p")
        asking, other = self.page("q")
        _, third = self.page("r")
        self.plays(guest)
        await self.control.ask(other)
        await self.control.answer(guest, "never")
        self.assertEqual(["quiet"], asking.news())
        self.assertEqual("quiet", await self.control.ask(third))
        await self.wait(module.QUIET_FOR - 1, 5)
        self.assertEqual("quiet", self.control.status(third)["why_not"])
        self.control.allows(guest, "move")
        await self.wait(module.QUIET_FOR - 1, 5)
        self.assertEqual("quiet", await self.control.ask(third))
        await self.wait(2)  # nobody has played for so long
        self.assertEqual("", await self.control.ask(third))

    async def test_only_who_plays_answers(self):
        _, guest = self.page("p")
        _, other = self.page("q")
        _, third = self.page("r")
        self.plays(guest)
        await self.control.ask(other)
        for who in (other, third):
            self.assertEqual("not_now", await self.control.answer(who, "yes"))
        self.control.cancel(third)
        self.assertIsNotNone(self.control.request)
        self.control.cancel(other)
        self.assertIsNone(self.control.request)

    async def test_a_request_ends_with_the_game(self):
        _, guest = self.page("p")
        asking, other = self.page("q")
        self.plays(guest)
        await self.control.ask(other)
        self.main.state.game_declared = True
        await self.control.look()
        self.assertIsNone(self.control.request)
        self.assertEqual(["over"], asking.news())
        self.assertFalse(self.control.watches(other))

    async def test_a_guest_who_signs_in_keeps_the_game(self):
        page, guest = self.page("p")
        _, other = self.page("q")
        self.plays(guest)
        page.request = request("p", A)
        await self.control.look()
        await self.settle()
        self.assertEqual(Who(guest.device, A), self.control.owner)
        self.assertEqual("Anna", self.main.state.player)
        self.assertEqual("own", self.control.offer(other))

    async def test_who_signs_out_leaves_the_game_to_the_user(self):
        page, anna = self.page("p", A)
        self.plays(anna)
        page.request = request("p")
        out = who_asks(page.request, self.main.shared["accounts"])
        self.assertFalse(self.control.allows(out, "move"))
        page.request = request("p", B)
        self.assertFalse(self.control.allows(who_asks(page.request, self.main.shared["accounts"]), "move"))
        _, tablet = self.page("q", A)
        self.assertEqual("here", self.control.offer(tablet))

    async def test_somebody_else_in_the_account_does_not_get_the_game(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        self.control.let_go(A)  # another password was set at the display
        _, stranger = self.page("q", A)
        self.assertEqual("take", self.control.offer(stranger))  # asks, as for the game of a guest
        self.assertFalse(self.control.watches(Who(anna.device)))

    async def test_programs_without_a_cookie(self):
        _, one = self.page(address="192.168.1.5")
        _, two = self.page(address="192.168.1.6")
        self.assertEqual(one, self.page(address="192.168.1.5")[1])
        self.plays(one)
        self.assertTrue(self.control.watches(two))

    async def test_a_program_that_signs_in_for_some_commands_only(self):
        address = "192.168.1.5"  # the MCP server: its moves come without its name, a change of the time with it
        for begun in (True, False):
            _, without = self.page(address=address)
            _, with_name = self.page(user=A, address=address)
            self.control.owner = None
            self.plays(without)
            if not begun:
                self.control.owner = None  # nobody knows who began this game
            self.assertTrue(self.control.allows(with_name, "new_time"))
            await self.settle()
            self.assertEqual(Who(without.device), self.control.owner)
            self.assertTrue(self.control.allows(without, "move"))

    async def test_a_game_that_rests_keeps_its_owner(self):
        for rests in ("trainer", "ponder"):
            for kind in (EBoard.NOEBOARD, EBoard.DGT):
                with self.subTest(rests=rests, kind=kind), patch.object(module, "trainer_on", lambda main: self.lesson):
                    self.lesson = False
                    self.begin(kind)
                    _, anna = self.page("p", A)
                    _, guest = self.page("q")
                    _, third = self.page("r")
                    self.plays(anna)
                    await self.control.look()
                    self.lesson = rests == "trainer"
                    self.main.state.interaction_mode = Mode.NORMAL if self.lesson else Mode.PONDER
                    for action in (*module.BEGINS, "resign_game"):  # most are refused somewhere else, or are analysis
                        self.assertTrue(self.control.allows(guest, action))
                        self.assertFalse(self.control.watches(third) or self.control.watches(anna))  # no waiting
                    await self.control.look()
                    self.assertNotIn("parked", self.control.status(guest))
                    self.lesson, self.main.state.interaction_mode = False, Mode.NORMAL
                    await self.wait(40)
                    self.assertEqual(anna, self.control.owner)
                    self.assertEqual((False, True), (self.control.watches(anna), self.control.watches(guest)))

    async def test_another_game_during_the_analysis(self):
        for how in ("new", "loaded", "none"):
            with self.subTest(how=how):
                self.begin()
                _, anna = self.page("p", A)
                _, guest = self.page("q")
                self.plays(anna)
                await self.control.look()
                self.main.state.interaction_mode = Mode.ANALYSIS
                await self.control.look()
                self.assertTrue(self.control.allows(guest, "load_game" if how == "loaded" else "new_game"))
                if how == "new":
                    self.main.state.game_generation += 1
                elif how == "loaded":
                    self.main.state.loaded_pgn_game = object()
                await self.control.look()
                self.main.state.interaction_mode = Mode.NORMAL
                await self.control.look()
                self.assertEqual(anna if how == "none" else guest, self.control.owner)

    async def test_an_analysis_without_a_game_is_nobodys(self):
        _, anna = self.page("p", A)
        _, guest = self.page("q")
        self.plays(anna)
        self.main.state.game_declared = True
        await self.control.look()
        self.main.state.interaction_mode = Mode.ANALYSIS
        await self.control.look()
        self.main.state.interaction_mode, self.main.state.game_declared = Mode.NORMAL, False
        self.assertFalse(self.control.watches(guest) or self.control.watches(anna))

    async def test_only_who_played_goes_on_with_a_game_that_is_over(self):
        for begins in ("", "new_game", "set_position"):
            with self.subTest(begins=begins):
                self.begin()
                _, anna = self.page("p", A)
                _, guest = self.page("q")
                self.plays(anna)
                self.main.state.game_declared = True
                await self.control.look()
                if begins:  # but it does not come, for example because the position is not possible
                    self.assertTrue(self.control.allows(guest, begins))
                for action in module.GOES_ON:
                    self.assertFalse(self.control.allows(guest, action), action)
                self.time += module.CLAIM_FOR
                self.assertTrue(self.control.allows(anna, "take_back"))
                self.main.state.game_declared = False
                await self.control.look()
                await self.settle()
                self.assertEqual(anna, self.control.owner)
                self.assertEqual("", self.main.state.player)  # untouched
                self.assertTrue(self.control.watches(guest))

    async def test_another_game_after_one_that_is_over(self):
        _, anna = self.page("p", A)
        _, guest = self.page("q")
        self.plays(anna)
        self.main.state.game_declared = True
        self.assertTrue(self.control.allows(guest, "new_game"))
        self.main.state.game, self.main.state.game_declared = chess.Board(), False
        await self.control.look()
        self.main.state.game.push_uci("e2e4")
        await self.control.look()
        self.main.state.game_declared = True
        self.assertFalse(self.control.allows(anna, "take_back"))
        self.assertTrue(self.control.allows(guest, "take_back"))

    async def test_the_keys_at_the_board_last_until_the_next_game(self):
        self.begin(EBoard.DGT)
        _, mine = self.page("p")
        _, other = self.page("q")
        _, third = self.page("r")
        self.plays(mine)
        await self.control.ask(other)
        await self.control.answer(mine, "yes")
        self.main.state.game_declared = True
        self.assertFalse(self.control.allows(third, "take_back"))
        self.assertTrue(self.control.allows(other, "take_back"))
        self.main.state.game_declared = False
        self.assertEqual(mine, self.control.owner)
        self.assertFalse(self.control.watches(other) or self.control.watches(mine))

    async def test_the_name_of_who_begins_without_new_game(self):
        for browser, user, name in (("q", B, "Ben"), ("q", "", "")):
            self.begin(moves="")
            self.main.state.player = "Anna"  # she was the last one
            _, who = self.page(browser, user)
            self.assertTrue(self.control.allows(who, "move"))
            await self.control.look()
            self.assertEqual("Anna", self.main.state.player)  # nothing has come of it yet
            self.main.state.game.push_uci("e2e4")
            await self.control.look()
            self.assertEqual(name, self.main.state.player)
            self.assertEqual(name, self.main.messages[-1].player)
        self.begin(moves="")
        self.main.state.player = "Anna"  # lent, because only her page is open
        self.control.allows(self.display()[1], "move")
        self.main.state.game.push_uci("e2e4")
        await self.control.look()
        self.assertEqual("Anna", self.main.state.player)

    async def test_signing_in_after_the_game(self):
        page, guest = self.page("p")
        self.plays(guest)
        self.main.state.game_declared = True
        page.request = request("p", A)
        self.control.who(page.request)
        await self.control.look()
        await self.settle()
        self.assertEqual("", self.main.state.player)  # it is saved already, with the name it had
        self.main.state.game_declared = False
        await self.control.look()
        self.assertEqual("Anna", self.main.state.player)

    async def test_two_windows_of_one_browser(self):
        first, guest = self.page("p")
        self.plays(guest)
        await self.control.look()
        second, anna = self.page("p", A)  # signs in there
        await self.control.look()
        await self.settle()
        self.assertEqual(anna, self.control.owner)
        self.assertFalse(first.said[-1]["msg"]["watches"])
        self.pages.remove(second)
        await self.control.look()
        self.assertEqual(anna, self.control._who(first))
        self.main.shared["accounts"].signed_out.add(A)
        await self.control.look()
        self.assertEqual((Who(guest.device), {}), (self.control._who(first), self.control._logins))
        self.assertTrue(first.said[-1]["msg"]["watches"])

    async def test_a_command_tells_who_has_signed_in(self):
        page, guest = self.page("p")
        self.plays(guest)
        await self.control.look()
        self.assertEqual(Who(guest.device, A), self.control.who(request("p", A)))
        self.assertEqual(Who(guest.device, A), self.control._who(page))

    async def test_other_ways_to_use_the_board_have_their_own_rules(self):
        _, mine = self.page("p")
        _, other = self.page("q")
        self.plays(mine)
        self.main.online = True
        self.assertTrue(self.control.allows(other, "resign_game"))  # lichess/web.py decides
        self.main.online = False
        self.main.state.interaction_mode = Mode.PONDER
        self.assertTrue(self.control.allows(other, "move"))

    # ---------------------------------------------------- a game that is ended for somebody

    async def test_the_game_of_a_user_who_is_away_is_saved_and_ended(self):
        page, anna = self.page("p", A)
        asking, other = self.page("q")
        self.plays(anna)
        self.main.state.play_mode = PlayMode.USER_BLACK
        self.pages.remove(page)
        await self.control.ask(other)
        await self.wait(module.ANSWER_ON_SCREEN)
        saved = next(message for message in self.main.messages if isinstance(message, Message.SAVE_GAME))
        self.assertEqual(f"interrupted_{A}.pgn", saved.pgn_filename)
        self.assertEqual(["e2e4", "e7e5"], [move.uci() for move in saved.game.move_stack])
        self.main.state.stop_clock.assert_awaited()
        self.assertEqual(1, len([event for event in self.main.events if isinstance(event, Event.NEW_GAME)]))
        self.assertEqual(["begin"], asking.news())
        before = asking.said[asking.said.index({"event": "ControlNews", "msg": "begin"}) - 1]
        self.assertFalse(before["msg"]["watches"])  # the page knows that it may begin before it is told to
        self.assertFalse(self.control.runs())
        self.assertIsNone(self.control.owner)
        # nobody else gets there first, and Anna's game is not theirs
        third = self.page("r")[1]
        self.assertEqual((True, False), (self.control.watches(third), self.control.watches(other)))
        self.assertNotIn("parked", self.control.status(third))
        self.assertEqual([], self.control.status(other)["parked"])
        self.assertTrue(self.control.allows(other, "new_game"))
        self.assertEqual(other, self.control.owner)
        # Anna comes back
        self.main.state.game_declared = True
        self.pages.append(page)
        self.time += module.RESERVED_FOR
        self.assertEqual([A], [one["kennung"] for one in self.control.status(anna)["parked"]])
        self.main.state.game_declared = False
        self.assertEqual("", await self.control.command(anna, {"do": "resume"}, ""))
        self.assertEqual((anna, "Anna"), (self.control.owner, self.main.state.player))
        self.assertEqual(PlayMode.USER_BLACK, self.main.state.play_mode)
        self.assertEqual([], self.control.status(anna).get("parked", []))
        self.assertFalse(Path(f"games/interrupted_{A}.pgn").exists())

    async def test_the_pages_know_while_the_game_is_saved(self):
        page, anna = self.page("p", A)
        _, guest = self.page("q")
        self.plays(anna)
        await self.control.ask(guest)
        await self.control.look()
        self.assertIn("asked", page.said[-1]["msg"])
        saved = []
        with patch.object(self.control, "_park", AsyncMock(side_effect=lambda _kennung: saved.append(page.said[-1]["msg"]))):
            await self.control.answer(anna, "yes")
        self.assertEqual([(False, True, False)], [(at["runs"], at["watches"], "asked" in at) for at in saved])

    async def test_it_was_the_turn_of_the_engine(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        await self.control._park(A)
        self.main.state.game = chess.Board()
        self.main.state.game_started = False
        self.assertEqual("", await self.control.command(anna, {"do": "resume"}, ""))
        self.assertEqual(PlayMode.USER_WHITE, self.main.state.play_mode)  # she had White
        self.assertEqual(["EVT_READ_GAME", "EVT_SWITCH_SIDES"], [type(event).__name__ for event in self.main.events])

    async def test_nobody_goes_on_with_the_game_of_somebody_else(self):
        _, anna = self.page("p", A)
        _, ben = self.page("q", B)
        _, display = self.display()
        self.plays(anna)
        await self.control._park(A)
        self.main.state.game = chess.Board()
        self.main.state.game_started = False
        self.assertEqual("not_read", await self.control.command(ben, {"do": "resume", "kennung": A, "password": "right"}, ""))
        self.assertEqual("", await self.control.command(ben, {"do": "drop", "kennung": A}, ""))
        self.assertIn(A, self.control._parked)
        with self.assertRaises(AccountError):
            await self.control.command(display, {"do": "resume", "kennung": A, "password": "wrong"}, "")
        for what in ("../../etc/passwd", "", B):
            self.assertEqual("not_read", await self.control.command(display, {"do": "resume", "kennung": what}, ""))
        self.assertEqual("", await self.control.command(display, {"do": "resume", "kennung": A, "password": "right"}, ""))
        self.assertEqual(Who(DISPLAY, A), self.control.owner)

    async def test_a_saved_game_that_cannot_be_read(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        await self.control._park(A)
        self.main.state.game, self.main.state.game_started = chess.Board(), False
        self.main.reads = False
        self.assertEqual("not_read", await self.control.command(anna, {"do": "resume"}, ""))
        self.assertIsNone(self.control.owner)
        self.assertIn(A, self.control._parked)
        self.assertEqual("", await self.control.command(anna, {"do": "drop"}, ""))
        self.assertEqual([], list(Path("games").iterdir()))

    async def test_a_game_that_cannot_be_saved_ends_all_the_same(self):
        _, anna = self.page("p", A)
        asking, other = self.page("q")
        self.plays(anna)
        self.main.saves = False
        with patch.object(module, "SAVED_WITHIN", 0.2), self.assertLogs("gamecontrol", "ERROR"):
            await self.control.ask(other)
            await self.control.answer(anna, "yes")
        self.assertEqual(["begin"], asking.news())
        self.assertEqual({}, self.control._parked)

    async def test_nobody_goes_on_while_somebody_plays(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        await self.control._park(A)
        self.assertEqual("not_now", await self.control.command(anna, {"do": "resume"}, ""))

    # ---------------------------------------------------------------------- the display

    async def test_the_same_user_at_the_display(self):
        _, anna = self.page("p", A)
        _, display = self.display()
        self.plays(anna)
        self.assertEqual("own", self.control.offer(display))  # nobody has signed in there
        with self.assertRaises(AccountError):
            await self.control.command(display, {"do": "mine", "password": "wrong"}, "127.0.0.1")
        self.assertEqual(anna, self.control.owner)
        self.assertEqual("", await self.control.command(display, {"do": "mine", "password": "right"}, "127.0.0.1"))
        self.assertEqual(Who(DISPLAY, A), self.control.owner)
        self.assertFalse(self.control.watches(display))
        self.assertEqual("here", self.control.offer(anna))  # and back

    async def test_another_device_cannot_use_the_way_of_the_display(self):
        _, anna = self.page("p", A)
        _, ben = self.page("q", B)
        self.plays(anna)
        self.assertEqual("not_now", await self.control.command(ben, {"do": "mine", "password": "right"}, ""))

    async def test_somebody_else_at_the_display_asks(self):
        page, anna = self.page("p", A)
        _, display = self.display()
        self.plays(anna)
        self.assertFalse(self.control.allows(display, "move"))
        self.assertEqual("", await self.control.ask(display))
        await self.control.look()
        self.assertEqual("own", page.said[-1]["msg"]["asked"]["kind"])

    async def test_a_game_of_the_display_is_that_of_a_guest(self):
        _, display = self.display()
        _, ben = self.page("q", B)
        self.plays(display)
        self.assertEqual("take", self.control.offer(ben))
        self.assertEqual("display", self.control.status(ben)["where"])

    # ---------------------------------------------------------------------- on a board

    async def test_who_has_the_keys_at_a_board(self):
        self.begin(EBoard.DGT)
        _, anna = self.page("p", A)
        _, tablet = self.page("q", A)
        _, ben = self.page("r", B)
        _, display = self.display()
        self.plays(anna)
        self.assertEqual([False, False, False, True], [self.control.watches(who) for who in (anna, tablet, display, ben)])
        self.assertEqual("own", self.control.offer(ben))

    async def test_who_only_opens_the_page_does_not_get_the_game_of_a_guest(self):
        self.begin(EBoard.DGT)
        _, guest = self.page("p")
        _, ben = self.page("r", B)
        self.plays(guest)
        self.main.presence.lent = B
        self.assertTrue(self.control.begun_elsewhere())
        self.assertEqual((True, "take"), (self.control.watches(ben), self.control.offer(ben)))
        _, display = self.display()
        self.plays(display)  # nobody knows who that is, and the name may be right
        self.assertFalse(self.control.begun_elsewhere())
        self.assertFalse(self.control.watches(ben))

    async def test_the_menu_of_the_clock_comes_back(self):
        self.begin(EBoard.DGT)
        _, mine = self.page("p")
        _, other = self.page("q")
        self.plays(mine)
        for menu, pending, wanted in ((True, None, True), (True, "a move", False), (False, None, False)):
            self.main.menu, self.main.state.done_computer_fen, self.main.messages = menu, pending, []
            await self.control._say_at_board()
            self.assertEqual(wanted, isinstance(self.main.messages[-1], Message.EXIT_MENU))

    async def test_a_game_that_was_begun_on_the_board(self):
        self.begin(EBoard.DGT)
        _, anna = self.page("p", A)
        _, guest = self.page("q")
        _, display = self.display()
        self.control.new_game(from_page=False, was_over=True)
        self.assertEqual([True, True, False], [self.control.watches(who) for who in (anna, guest, display)])
        self.assertEqual(("board", "take"), (self.control.status(guest)["where"], self.control.offer(guest)))
        self.main.presence.lent = A  # the name in the game is hers (presence.py)
        self.assertFalse(self.control.watches(anna))

    async def test_a_guest_at_the_board_gives_the_keys_only(self):
        self.begin(EBoard.DGT)
        _, mine = self.page("p")
        _, other = self.page("q")
        self.plays(mine)
        self.assertEqual("", await self.control.ask(other))
        self.assertIn("K20_control_ask", [message.text_string for message in self.main.messages])
        await self.control.answer(mine, "yes")
        self.assertEqual((False, False), (self.control.watches(mine), self.control.watches(other)))
        self.assertEqual(mine, self.control.owner)
        # the next game has nothing to do with it
        self.control.new_game(from_page=False, was_over=True)
        self.assertEqual((True, True), (self.control.watches(mine), self.control.watches(other)))

    async def test_a_piece_answers_at_the_board(self):
        self.begin(EBoard.DGT)
        _, mine = self.page("p")
        asking, other = self.page("q")
        self.plays(mine)
        await self.control.look()
        await self.control.ask(other)
        await self.wait(module.ANSWER_AT_BOARD - 2, 5)
        self.assertIsNotNone(self.control.request)
        asks = [message for message in self.main.messages if getattr(message, "text_string", "") == "K20_control_ask"]
        self.assertEqual(2, len(asks))  # at once, and again a minute before the end
        self.main.pieces = chess.Board().board_fen()
        await self.wait(1)
        self.assertIsNone(self.control.request)
        self.assertEqual(["still_there"], asking.news())

    async def test_nobody_at_the_board_answers(self):
        self.begin(EBoard.DGT)
        _, anna = self.page("p", A)
        asking, other = self.page("q")
        self.plays(anna)
        await self.control.look()
        await self.control.ask(other)
        await self.wait(module.ANSWER_AT_BOARD, 5)
        self.assertEqual(["begin"], asking.news())
        self.assertIn(A, self.control._parked)

    async def test_from_the_board_to_the_screen(self):
        self.begin(EBoard.DGT)
        _, anna = self.page("p", A)
        _, tablet = self.page("q", A)
        _, display = self.display()
        self.plays(anna)
        self.assertTrue(self.control.allows(tablet, "screen_play"))
        self.main.board_type = EBoard.NOEBOARD
        await self.control.look()
        self.assertEqual([True, False, True], [self.control.watches(who) for who in (anna, tablet, display)])

    async def test_the_display_takes_the_game_of_a_user_to_the_screen(self):
        self.begin(EBoard.DGT)
        _, anna = self.page("p", A)
        _, display = self.display()
        self.plays(anna)
        self.control.allows(display, "screen_play")
        self.main.board_type = EBoard.NOEBOARD
        await self.control.look()
        self.assertEqual(Who(DISPLAY, A), self.control.owner)
        self.assertEqual("here", self.control.offer(anna))

    # -------------------------------------------------------------------------- restart

    async def test_after_a_restart(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        await self.control._park(A)
        await self.settle()
        kept = (self.folder / "data" / "control.json").read_text(encoding="utf-8")
        away = Who("", B)  # Ben, on whatever device
        for file, name, own, whose in (
            ("last_game.pgn", "Anna", "Player", anna),
            ("last_game.pgn", "Ben", "Player", away),  # a power cut: the last game that was saved is an earlier one
            ("last_game.pgn", "Player", "Player", None),
            ("last_game.pgn", "Ben", "Ben", None),  # the name of picochess.ini, which guests have as well
            ("", "Anna", "Player", None),  # a new game
        ):
            await self.settle()
            self.begin()
            (self.folder / "data" / "control.json").write_text(kept, encoding="utf-8")
            self.main.shared["system_info"] = {"own_name": own}
            self.main.state.loaded_pgn_game = types.SimpleNamespace(headers={"White": name, "Black": "Stub"})
            await self.control._load()
            self.assertIn(A, self.control._parked)
            self.main.state.loaded_pgn_filename = file
            await self.control.look()
            self.assertEqual(whose, self.control.owner, name)

    async def test_a_guest_goes_on_after_a_restart(self):
        _, guest = self.page("p")
        self.plays(guest)
        await self.settle()
        self.begin()
        await self.control._load()
        self.main.state.loaded_pgn_filename = "last_game.pgn"
        await self.control.look()
        self.assertEqual(guest, self.control.owner)

    async def test_no_name_and_no_cookie_in_the_file(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        await self.settle()
        text = (self.folder / "data" / "control.json").read_text(encoding="utf-8")
        self.assertNotIn("Anna", text)
        self.assertNotIn(VALUE["p"], text)
        self.assertEqual(0o600, (self.folder / "data" / "control.json").stat().st_mode & 0o777)

    async def test_a_file_that_is_not_right(self):
        (self.folder / "data").mkdir()
        file = self.folder / "data" / "control.json"
        for text in ("", "[]", "{", '{"version": 1}', '{"version": 2, "owner": 5}', '{"version": 1, "owner": 7, "interrupted": {}}',
                     '{"version": 1, "owner": null, "interrupted": {"../x": {"side": "black"}}}'):  # fmt: skip
            file.write_text(text, encoding="utf-8")
            await self.control._load()
            self.assertEqual((None, {}), (self.control._before, self.control._parked), text)
        file.write_text(json.dumps({"version": 1, "owner": None, "interrupted": {A: {"side": "black"}}}), encoding="utf-8")
        await self.control._load()
        self.assertEqual({}, self.control._parked)  # the game itself is gone

    async def test_a_user_who_was_deleted(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        await self.control._park(A)
        await self.control.went(A, False)
        self.assertEqual(Who(anna.device), self.control.owner)
        self.assertIn(A, self.control._parked)  # can come back out of the bin
        await self.control.went(A, True)
        self.assertEqual([], list(Path("games").iterdir()))

    async def test_an_error_does_not_end_picochess(self):
        with patch.object(self.control, "look", AsyncMock(side_effect=ValueError)), patch.object(module, "LOOK_EVERY", 0):
            with self.assertLogs("gamecontrol", "ERROR") as logged:
                task = asyncio.create_task(self.control.run())
                while self.control.look.await_count < 3:
                    await asyncio.sleep(0.001)
                task.cancel()
        self.assertEqual(1, len(logged.output))  # and not four times a second

    # ------------------------------------------------------------- who may set the voice

    async def test_who_plays_on_the_screen_sets_the_voice(self):
        page, guest = self.page("p")
        _, other = self.page("q")
        _, anna = self.page("r", A)
        self.assertEqual([False] * 3, [self.control.plays(who) for who in (guest, other, anna)])  # nobody knows whose game it is
        self.plays(guest)
        self.assertEqual([True, False, False], [self.control.plays(who) for who in (guest, other, anna)])
        await self.control.look()
        self.assertTrue(page.said[-1]["msg"]["voice"])
        await self.control.ask(other)
        await self.control.answer(guest, "yes")
        self.assertEqual([False, True, False], [self.control.plays(who) for who in (guest, other, anna)])

    async def test_without_a_running_game_nobody_sets_the_voice(self):
        state = self.main.state
        _, guest = self.page("p")
        self.plays(guest)
        game = state.game

        def over():
            state.game_declared = True

        def not_begun():
            state.game, state.game_started = chess.Board(), False

        for change in (over, not_begun):
            change()
            self.assertFalse(self.control.plays(guest), change.__name__)
            state.game, state.game_started, state.game_declared = game, True, False
        for mode in (Mode.PONDER, Mode.ANALYSIS, Mode.KIBITZ, Mode.OBSERVE, Mode.REMOTE, Mode.PGNREPLAY):
            state.interaction_mode = mode
            self.assertFalse(self.control.plays(guest), mode)
        state.interaction_mode = Mode.NORMAL
        self.assertTrue(self.control.plays(guest))
        self.main.appboard = object()
        self.assertFalse(self.control.plays(guest))
        self.main.appboard = None
        for what in ("gamecontrol.trainer_on", "twoplayers.host.two_players_have_pieces"):
            with patch(what, lambda main: True):
                self.assertFalse(self.control.plays(guest), what)
        self.control._ending = True  # the game is being saved for its user
        self.assertFalse(self.control.plays(guest))

    async def test_a_user_who_has_signed_out_sets_no_voice(self):
        _, anna = self.page("p", A)
        self.plays(anna)
        self.assertTrue(self.control.sets_voice(request("p", A)))
        self.assertFalse(self.control.sets_voice(request("p")))
        self.assertFalse(self.control.sets_voice(request("p", B)))

    async def test_at_a_board_the_voice_belongs_to_the_devices_with_the_keys(self):
        self.begin(EBoard.DGT)
        _, guest = self.page("p")
        _, other = self.page("q")
        _, anna = self.page("r", A)
        _, annas_phone = self.page("s", A)
        everybody = (guest, other, anna, annas_phone)
        self.assertEqual([False] * 4, [self.control.plays(who) for who in everybody])  # begun on the board
        self.plays(guest)
        self.assertEqual([True, False, False, False], [self.control.plays(who) for who in everybody])
        await self.control.ask(other)
        await self.control.answer(guest, "yes")
        self.assertEqual([True, True, False, False], [self.control.plays(who) for who in everybody])
        self.begin(EBoard.DGT)
        self.plays(anna)
        self.assertEqual([False, False, True, True], [self.control.plays(who) for who in everybody])
        self.begin(EBoard.DGT)
        self.main.presence.lent = A  # her name stands in a game that was begun on the board
        self.assertEqual([False, False, True, True], [self.control.plays(who) for who in everybody])

    async def test_on_lichess_the_user_whose_account_plays_sets_the_voice(self):
        _, guest = self.page("p")
        _, anna = self.page("q", A)
        _, ben = self.page("r", B)
        self.plays(guest)
        self.main.online = True
        self.main.lichess = types.SimpleNamespace(enabled=True, game_in_progress=True)
        self.main.shared["lichess_links"] = links = types.SimpleNamespace(playing=A)
        self.assertEqual([False, True, False], [self.control.plays(who) for who in (guest, anna, ben)])
        self.main.lichess.game_in_progress = False  # on, but no game
        self.assertFalse(self.control.plays(anna))
        self.main.lichess.game_in_progress = True
        for nobody in ("", "-"):  # the account is gone
            links.playing = nobody
            self.assertEqual([False] * 3, [self.control.plays(who) for who in (guest, anna, ben)])

    async def test_a_page_is_told_only_what_is_new(self):
        page, guest = self.page("p")
        _, other = self.page("q")
        self.plays(guest)
        await self.control.ask(other)
        await self.wait(5)
        self.assertEqual(1, len(page.said))  # the page counts down by itself


class ServerTest(AsyncHTTPTestCase):
    """The gate and the routes."""

    def get_app(self):
        self.main = Main()
        self.control = Control(self.main, Path(tempfile.gettempdir()) / "nowhere", lambda: 5.0)
        self.control._save = lambda: None
        self.shared = self.main.shared
        self.shared["control"] = self.control
        for patched in (
            patch.object(module, "trainer_on", lambda main: False),
            patch("twoplayers.host.two_players_have_pieces", lambda main: False),
            patch.object(module.ModeInfo, "get_game_ending", lambda: "*"),
            patch.object(Control, "_pages", lambda _self: []),
            patch.object(module, "is_here", lambda request: False),
        ):
            patched.start()
            self.addCleanup(patched.stop)
        shared = self.shared

        class Channel(RequestHandler):
            def prepare(self):
                module.remember_device(self)

            def get(self):
                self.finish("a page")

            def post(self):
                if module.may_control(self, shared, self.get_argument("action")):
                    self.finish("done")

        routes = module.handlers(RequestHandler, shared, lambda request: "Origin" in request.headers)
        guard = types.SimpleNamespace(admin=lambda handler: True)
        upload = (r"/upload-pgn", UploadHandler, {"shared": shared})
        return Application([(r"/", Channel), upload, *routes], guard=guard)

    def post(self, path, body, browser="", **headers):
        if browser:
            headers["Cookie"] = f"{COOKIE}={VALUE[browser]}"
        return self.fetch(path, method="POST", body=body, headers=headers)

    def test_the_gate(self):
        self.assertEqual(200, self.post("/", "action=move", "p").code)
        refused = self.post("/", "action=move", "q")
        self.assertEqual((403, "other"), (refused.code, refused.headers[HEADER]))
        answer = json.loads(refused.body)
        self.assertEqual((False, "gesteuert"), (answer["success"], answer["grund"]))
        self.assertTrue(answer["text"])

    def test_a_game_that_is_over(self):
        self.assertEqual(200, self.post("/", "action=move", "p").code)
        self.main.state.game_declared = True
        refused = self.post("/", "action=take_back", "q")
        self.assertEqual((403, "over"), (refused.code, refused.headers[HEADER]))
        self.assertNotIn("playing", json.loads(refused.body)["text"])

    def test_an_upload_takes_the_place_of_the_game(self):
        self.assertEqual(200, self.post("/", "action=move", "p").code)
        part = '--x\r\nContent-Disposition: form-data; name="file"; filename="a.pgn"\r\n\r\n1. e4 *\r\n--x--\r\n'
        kind = {"Content-Type": "multipart/form-data; boundary=x", "Accept": "text/html"}
        with tempfile.TemporaryDirectory() as folder, patch.object(upload_pgn, "UPLOAD_BASE_DIR", folder):
            (Path(folder) / "uploads").mkdir()
            with patch.object(upload_pgn.Observable, "fire", AsyncMock()) as fired:
                refused = self.post("/upload-pgn", part, "q", **kind)
                self.assertEqual(403, refused.code)
                self.assertIn("text/html", refused.headers["Content-Type"])
                self.assertIn(b'<a href="/">', refused.body)
                self.assertEqual([], list((Path(folder) / "uploads").iterdir()))
                fired.assert_not_awaited()
                self.assertEqual(200, self.post("/upload-pgn", part, "p", **kind).code)
                fired.assert_awaited_once()

    def test_the_cookie(self):
        answer = self.fetch("/", headers={"Accept": "text/html"})
        cookie = answer.headers["Set-Cookie"]
        self.assertRegex(cookie, rf"{COOKIE}=[A-Za-z0-9_-]{{32}};")
        self.assertIn("HttpOnly", cookie)
        kept = self.fetch("/", headers={"Accept": "text/html", "Cookie": f"{COOKIE}={VALUE['p']}"})
        self.assertIn(VALUE["p"], kept.headers["Set-Cookie"])
        strange = self.fetch("/", headers={"Accept": "text/html", "Cookie": f"{COOKIE}=x"})
        self.assertNotIn(f"{COOKIE}=x;", strange.headers["Set-Cookie"])

    def test_the_routes(self):
        self.assertEqual(200, self.post("/", "action=move", "p").code)
        status = json.loads(self.fetch("/control/status", headers={"Cookie": f"{COOKIE}={VALUE['q']}"}).body)
        self.assertEqual((True, "take"), (status["watches"], status["offer"]))
        asked = json.loads(self.post("/control/action", "do=ask", "q").body)
        self.assertEqual((True, {"left": 60}), (asked["success"], asked["status"]["asking"]))
        self.assertEqual(403, self.post("/control/action", "do=yes", "p", Origin="http://elsewhere").code)
        self.assertEqual("not_now", json.loads(self.post("/control/action", "do=nonsense", "p").body)["error"])
        self.shared["control"] = None
        self.assertEqual(503, self.fetch("/control/status").code)


class WordsTest(unittest.TestCase):
    def test_six_languages(self):
        for key, words in control_texts.WORDS.items():
            self.assertEqual(len(LANGUAGES), len(words), key)
            self.assertTrue(all(words), key)
            fields = {frozenset(re.findall(r"{\w+}", text)) for text in words}
            self.assertEqual(1, len(fields), key)

    def test_the_pages_have_them(self):
        for language in LANGUAGES:
            catalog = get_menu_catalog(language)
            self.assertEqual([], [key for key in control_texts.WORDS if "control." + key not in catalog])

    def test_everything_that_is_said_has_words(self):
        source = (ROOT / "gamecontrol.py").read_text(encoding="utf-8")
        script = (ROOT / "web/picoweb/static/js/control.js").read_text(encoding="utf-8")
        said = set(re.findall(r'return "(\w+)"', source)) | set(re.findall(r'(?:_news\([^"]*|_refuse\()"(\w+)"', source))
        said |= set(re.findall(r"[( ]t\('(\w+)'[,)]", script)) | {"watch_device", "watch_display", "watch_board"}
        said -= {"here", "take", "own"}  # offers, which are keys
        self.assertGreater(len(said), 20)
        self.assertEqual(set(), said - control_texts.WORDS.keys())


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_script(self):
        run = subprocess.run(
            ["node", str(ROOT / "tests/control_test.js"), str(ROOT / "web/picoweb/static/js/control.js")],
            capture_output=True, text=True, timeout=60, check=False,
        )  # fmt: skip
        self.assertEqual((0, ""), (run.returncode, run.stderr))


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge
    from upstream, put it back; do not change this test."""

    def test_the_hooks(self):
        for name, texts in {
            "picochess.py": ("install_control(my_main)",),
            "server.py": (
                "if action in LICHESS_PLAYERS_ONLY and not may_control(self, self.shared, action):",
                'if action == "on" and not may_start(self, self.shared):',
                "remember_device(self)",
                '(r"/upload-pgn", UploadHandler, {"shared": shared})',
                "handlers.extend(control_handlers(ServerRequestHandler, shared, _request_from_another_site))",
            ),
            "lichess/web.py": ('if action == "on" and not may_start(self, shared):',),
            "trainer/web.py": ("if not trainer.on and not may_start(self, shared):",),
            "upload_pgn.py": ('if not may_control(self, self.shared, "load_game"):',),
            "presence.py": ("if self._begun_elsewhere():", "and not self._begun_elsewhere() else"),
            "gamekeys.py": ("control.new_game(from_page=",),
            "accounts/service.py": ("self.control.let_go(kennung)", "await self.control.went(kennung, for_good)"),
            "picotalker.py": ('"K20_control_"',),
            "web/picoweb/static/js/app.js": (
                "if (window.PicoControl.watches()) { return false; }",
                "window.PicoControl.news(data.msg);",
                "window.PicoControl.say(data.msg);",
            ),
            "web/picoweb/static/js/game-keys.js": ("if (window.PicoControl.watches()) { return true; }",),
            "web/picoweb/templates/clock.html": (
                "/static/js/control.js", "/static/css/control.css", "window.PicoControl.setWords(menuCatalog)",
            ),
        }.items():  # fmt: skip
            source = (ROOT / name).read_text(encoding="utf-8")
            for text in texts:
                self.assertIn(text, source, name)


if __name__ == "__main__":
    unittest.main()
