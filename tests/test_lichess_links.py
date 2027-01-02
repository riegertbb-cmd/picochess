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


"""The Lichess accounts of the users: keeping them, who may play, and the page."""

import asyncio
import json
import logging
import os
import re
import stat
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from urllib.parse import urlencode

from accounts import store
from lichess import page_texts, web
from lichess.http import LichessHttp
from lichess.links import OAUTH, TYPED, Link, LinkError, Links
from lichess.view_texts import ON_BOTH_PAGES, for_lichess_page
from tests import test_accounts
from tests.lichess_fake import TOKEN, FakeLichess

ROOT = Path(__file__).resolve().parent.parent
ADA, BEN = "0000000a", "0000000b"
BENS = "lip_of_ben_for_tests"
BEN_AT_LICHESS = {"id": "benni", "username": "Benni"}


def setUpModule():
    patcher = unittest.mock.patch.object(store, "_COST", 16)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)
    logging.getLogger("tornado.access").setLevel(logging.CRITICAL)
    unittest.addModuleCleanup(logging.getLogger("tornado.access").setLevel, logging.NOTSET)


class LinksTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.folder = self.root / "deep" / "picochess-lichess"
        self.device = self.root / "lichess.token"
        self.fake = FakeLichess()
        await self.fake.start()
        self.addAsyncCleanup(self.fake.stop)
        self.now = 1000.0
        self.links = self.again()

    def again(self) -> Links:
        links = Links(self.folder, self.fake.url, str(self.device), now=lambda: self.now)
        links.load()
        return links

    async def refused(self, reason, awaitable):
        with self.assertRaises(LinkError) as caught:
            await awaitable
        self.assertEqual(reason, str(caught.exception))
        self.assertIn(reason, page_texts.REASONS)

    async def revoked(self):
        """Wait for what was to be told to Lichess."""
        for _ in range(200):
            if not self.links._tasks:
                break
            await asyncio.sleep(0.01)
        return ("DELETE", "/api/token") in self.fake.requests

    async def test_an_account_is_kept_for_its_user_only(self):
        await self.links.connect(ADA, f"  {TOKEN}\n")
        self.assertEqual(Link(TOKEN, "BoardPlayer", TYPED, False), self.links.get(ADA))
        self.assertIsNone(self.links.get(BEN))
        self.assertEqual({ADA: self.links.get(ADA)}, self.again().everybody())
        self.assertEqual(0o700, stat.S_IMODE(self.folder.stat().st_mode))
        self.assertEqual(0o600, stat.S_IMODE((self.folder / f"{ADA}.json").stat().st_mode))
        self.assertEqual([f"{ADA}.json"], os.listdir(self.folder))
        self.assertNotIn(TOKEN, repr(self.links.get(ADA)))

    async def test_what_is_no_usable_token(self):
        self.fake.tokens["lip_bot_account"] = ({"id": "b", "username": "B", "title": "BOT"}, "board:play")
        self.fake.tokens["wrong_scope"] = (BEN_AT_LICHESS, "email:read,board:playing")
        for token, reason in (
            (None, "this is no Lichess token"),
            ("", "this is no Lichess token"),
            ("two words", "this is no Lichess token"),
            ("a,b", "this is no Lichess token"),
            ("lip_unknown", "Lichess does not know this token"),
            ("wrong_scope", "this token may not play on boards"),
            ("lip_bot_account", "bot account"),
        ):
            with self.subTest(token):
                await self.refused(reason, self.links.connect(ADA, token))
        self.fake.force_status["/api/account"] = 500
        with self.assertRaises(LinkError):
            await self.links.connect(ADA, TOKEN)
        await self.fake.stop()
        await self.refused("Lichess does not answer", self.links.connect(ADA, TOKEN))
        self.assertEqual({}, self.links.everybody())
        self.assertFalse(self.folder.exists())

    async def test_who_plays_when_nobody_is_named(self):
        self.assertEqual("", self.links.clock_player())
        self.fake.tokens[BENS] = (BEN_AT_LICHESS, "board:play")
        await self.links.connect(ADA, TOKEN)
        self.assertEqual("", self.links.clock_player())  # not without their word
        await self.links.set_here(ADA, True)
        self.assertEqual(ADA, self.links.clock_player())
        await self.links.connect(BEN, BENS, here=True)
        self.assertEqual("", self.links.clock_player())
        await self.links.note_playing(BEN)
        self.assertEqual(BEN, self.again().clock_player())
        await self.links.set_here(BEN, False)
        self.assertEqual(ADA, self.links.clock_player())
        await self.links.connect(ADA, BENS)
        self.assertTrue(self.links.get(ADA).here)  # another token for the same user changes nothing about that
        await self.refused("no Lichess account is connected", self.links.set_here("0000000c", True))

    async def test_nothing_changes_during_a_game(self):
        await self.links.connect(ADA, TOKEN)
        self.links.playing = ADA
        await self.refused("switch Lichess off first", self.links.connect(ADA, TOKEN))
        await self.refused("switch Lichess off first", self.links.remove(ADA))
        with self.assertRaises(LinkError):
            self.links.begin(ADA, ADA, "http://x/lichess/back")
        await self.links.drop(ADA)  # but a user who is gone has no account any more
        self.assertIsNone(self.links.get(ADA))
        self.links.stopped()
        self.assertEqual("", self.links.playing)
        self.assertFalse(await self.revoked())  # it was typed in

    async def connect_over_the_page(self, kennung):
        back = self.fake.allow(self.links.begin(kennung, kennung, "http://pi/lichess/back"))
        await self.links.finish(kennung, back["state"], back["code"])
        return self.links.get(kennung).token

    async def test_a_game_goes_on_without_its_user_and_then_the_token_goes(self):
        token = await self.connect_over_the_page(ADA)
        self.links.playing = ADA
        await self.links.drop(ADA)  # somebody else has set the password, and could sign in as this user now
        self.assertNotIn(self.links.playing, ("", ADA))
        self.assertFalse(await self.revoked())  # the running game needs it
        self.assertIn(token, self.fake.tokens)
        self.links.stopped()
        self.assertTrue(await self.revoked())
        self.assertNotIn(token, self.fake.tokens)
        self.assertEqual("", self.links.playing)

    async def test_lichess_is_switched_on_while_another_token_is_saved(self):
        token = await self.connect_over_the_page(ADA)
        write = self.links._write

        def slowly(kennung, link):
            write(kennung, link)
            self.links.playing = ADA

        with unittest.mock.patch.object(self.links, "_write", slowly):
            await self.links.connect(ADA, TOKEN)
        self.assertFalse(await self.revoked())
        self.links.stopped()
        self.assertTrue(await self.revoked())
        self.assertNotIn(token, self.fake.tokens)

    async def test_an_address_that_may_get_no_token(self):
        links = Links(self.folder, "http://lichess.example", str(self.device))
        for attempt in (lambda: links.begin(ADA, ADA, "http://pi/lichess/back"), lambda: links._http(TOKEN)):
            with self.assertRaisesRegex(LinkError, "plain http"):
                attempt()
        with self.assertRaisesRegex(LinkError, "plain http"):
            await links.connect(ADA, TOKEN)
        with self.assertLogs("lichess.links", logging.WARNING) as log:
            await links._revoke_token(TOKEN)
        self.assertNotIn(TOKEN, "".join(log.output))

    async def test_a_user_who_goes_while_lichess_is_asked(self):
        async def check(_token):
            await self.links.drop(ADA)
            return "BoardPlayer"

        with unittest.mock.patch.object(self.links, "_check", check):
            await self.refused("choose who plays", self.links.connect(ADA, TOKEN))
        self.assertFalse(self.folder.exists() and os.listdir(self.folder))

    async def test_a_user_who_goes_while_lichess_gives_the_token(self):
        """The same on the way over the page of Lichess, where the token comes first."""
        back = self.fake.allow(self.links.begin(ADA, ADA, "http://pi/lichess/back"))
        request = LichessHttp.request

        async def slowly(http, method, path, *args, **kwargs):
            answer = await request(http, method, path, *args, **kwargs)
            if (method, path) == ("POST", "/api/token"):
                await self.links.drop(ADA)
            return answer

        with unittest.mock.patch.object(LichessHttp, "request", slowly):
            await self.refused("choose who plays", self.links.finish(ADA, back["state"], back["code"]))
        self.assertEqual({}, self.links.everybody())
        self.assertTrue(await self.revoked())
        self.assertEqual({TOKEN}, set(self.fake.tokens))

    async def test_files_that_cannot_be_used(self):
        await self.links.connect(ADA, TOKEN)
        good = (self.folder / f"{ADA}.json").read_text()
        for content in ("", "[]", "{", "[" * 3900, good.replace(TOKEN, "a b"), good.replace('"version": 1', '"version": 2')):
            (self.folder / f"{BEN}.json").write_text(content)
            (self.folder / "zuletzt").write_bytes(b"\xff" * 20)
            with self.assertLogs("lichess.links", logging.WARNING) as log:
                links = self.again()
            self.assertEqual([ADA], list(links.everybody()))
            self.assertNotIn("a b", "".join(log.output))

    async def test_a_full_disk(self):
        with unittest.mock.patch("lichess.links.write_file", side_effect=OSError(28, "No space left")):
            with self.assertLogs("lichess.links", logging.ERROR):
                await self.refused("this could not be saved", self.links.connect(ADA, TOKEN))
        self.assertIsNone(self.links.get(ADA))

    # --- the page of Lichess

    async def test_the_way_over_the_page_of_lichess(self):
        address = self.links.begin(ADA, ADA, "http://pi/lichess/back")
        self.assertTrue(address.startswith(self.fake.url + "/oauth?"))
        self.assertIn("scope=board%3Aplay", address)
        back = self.fake.allow(address, BEN_AT_LICHESS)
        await self.refused("this took too long, please try again", self.links.finish(BEN, back["state"], back["code"]))
        await self.links.finish(ADA, back["state"], back["code"])
        link = self.links.get(ADA)
        self.assertEqual(("Benni", OAUTH, False), (link.account, link.how, link.here))
        await self.refused("this took too long, please try again", self.links.finish(ADA, back["state"], back["code"]))
        await self.links.remove(ADA)
        self.assertTrue(await self.revoked())
        self.assertNotIn(link.token, self.fake.tokens)
        self.assertEqual([], os.listdir(self.folder))

    async def test_a_way_that_leads_nowhere(self):
        back = self.fake.allow(self.links.begin("", ADA, "http://pi/lichess/back"))
        self.now += 901
        await self.refused("this took too long, please try again", self.links.finish("", back["state"], back["code"]))
        back = self.fake.allow(self.links.begin("", ADA, "http://pi/lichess/back"))
        await self.refused("Lichess was not allowed", self.links.finish("", back["state"], "", refused=True))
        back = self.fake.allow(self.links.begin("", ADA, "http://pi/lichess/back"))
        await self.refused("Lichess was not allowed", self.links.finish("", back["state"], "another_code"))
        first = self.fake.allow(self.links.begin("", ADA, "http://pi/lichess/back"))
        self.links.begin("", ADA, "http://pi/lichess/back")  # begun anew
        await self.refused("this took too long, please try again", self.links.finish("", first["state"], first["code"]))
        back = self.fake.allow(self.links.begin(ADA, ADA, "http://pi/lichess/back"))
        await self.links.drop(ADA)  # another password meanwhile
        await self.refused("this took too long, please try again", self.links.finish(ADA, back["state"], back["code"]))
        self.assertEqual({}, self.links.everybody())
        for number in range(200):
            self.links.begin(f"{number:08x}", f"{number:08x}", "http://pi/lichess/back")
        self.assertLessEqual(len(self.links._way), 50)

    async def test_a_typed_token_is_not_taken_from_whoever_else_uses_it(self):
        await self.links.connect(ADA, TOKEN)
        await self.links.remove(ADA)
        self.assertFalse(await self.revoked())
        self.assertIn(TOKEN, self.fake.tokens)

    # --- the token from the time when there was one for all

    async def test_the_token_of_the_device_gets_an_owner(self):
        self.assertFalse(self.links.device_token_waits())
        self.device.write_text(TOKEN + "\n")
        self.assertTrue(self.links.device_token_waits())
        self.assertEqual("", self.links.clock_player())
        self.fake.force_status["/api/account"] = 503
        with self.assertRaises(LinkError):
            await self.links.take_device_token(ADA)
        self.assertTrue(self.device.exists())  # nothing gets lost
        self.fake.force_status.clear()
        await self.links.take_device_token(ADA)
        self.assertFalse(self.device.exists())
        self.assertFalse(self.links.device_token_waits())
        self.assertEqual(ADA, self.links.clock_player())  # the clock and the start go on as before
        self.device.write_text("no token at all")
        self.assertTrue(self.links.device_token_waits())
        await self.refused("the Lichess token file holds no valid token", self.links.take_device_token(ADA))


class WebTest(test_accounts.WebTest):
    """The page as it is asked from the display and from phones, with a Lichess on this computer."""

    def setUp(self):
        super().setUp()
        self.fake = FakeLichess()
        self.fake.tokens[BENS] = (BEN_AT_LICHESS, "board:play")
        self.io_loop.run_sync(self.fake.start)
        self.device = self.folder / "lichess.token"
        self.links = Links(self.folder / "lichess", self.fake.url, str(self.device))
        self.shared["lichess_links"] = self.accounts.links = self.links
        self.fired = unittest.mock.AsyncMock()
        for name in ("lichess.web.Observable.fire", "server.Observable.fire"):
            patcher = unittest.mock.patch(name, self.fired)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.ada = self.set_up()
        self.ben = self.add_ben()
        users = json.loads(self.here("/users/status").body)["users"]
        self.id = {user["name"]: user["kennung"] for user in users}

    def tearDown(self):
        self.io_loop.run_sync(self.fake.stop)
        super().tearDown()

    def tell(self, action, cookie="", here=False, **values):
        body = urlencode({"action": action, **values})
        kind = {"Content_Type": "application/x-www-form-urlencoded"}
        self.fired.reset_mock()
        answer = self.here("/lichess/action", body, **kind) if here else self.ask("/lichess/action", body, cookie=cookie, **kind)
        return answer.code, json.loads(answer.body).get("error", "")

    def account(self, action, cookie="", here=False, **values):
        wish = {"action": action, **values}
        answer = self.here("/lichess/account", wish) if here else self.ask("/lichess/account", wish, cookie=cookie)
        return answer.code, json.loads(answer.body).get("error", "")

    def status(self, cookie="", here=False):
        answer = self.here("/lichess/status") if here else self.ask("/lichess/status", cookie=cookie)
        self.assertNotIn(TOKEN, answer.body.decode())
        return json.loads(answer.body)

    def plays(self, name, state="playing"):
        """Lichess is on for this user."""
        self.links.playing = self.id[name] if name else ""
        self.shared.setdefault("system_info", {})["lichess"] = {
            "enabled": bool(name), "state": state if name else "off", "game": {"opponent": "Zoe"}, "account": "x",
        }

    def test_nothing_without_signing_in(self):
        self.assertEqual("/login?next=%2Flichess", self.ask("/lichess", Accept="text/html").headers["Location"])
        for path, body in (("/lichess/status", None), ("/lichess/action", "action=on"), ("/lichess/account", {"action": "token"})):
            answer = self.ask(path, body)
            self.assertEqual((401, "user"), (answer.code, answer.headers["X-PicoChess-Login"]))
        self.fired.assert_not_awaited()

    def test_each_user_plays_with_the_own_account(self):
        self.assertEqual((409, "no Lichess account is connected"), self.tell("on", self.ben))
        self.assertEqual((200, ""), self.account("token", self.ben, token=BENS, player=self.id["Ada"], password="x"))
        self.assertIsNone(self.links.get(self.id["Ada"]))  # who is signed in counts, not who is named
        self.assertEqual("Benni", self.links.get(self.id["Ben"]).account)
        self.assertEqual((409, "no Lichess account is connected"), self.tell("on", self.ada, player=self.id["Ben"], password="abcd"))
        self.fired.assert_not_awaited()
        self.assertEqual((200, ""), self.tell("on", self.ben))
        self.assertEqual(self.id["Ben"], self.fired.await_args.args[0].player)
        users = self.status(self.ben)["users"]
        self.assertEqual([("Ben", "Benni", False)], [(one["name"], one["account"], one["here"]) for one in users])
        self.assertEqual(["Ada"], [one["name"] for one in self.status(self.ada)["users"]])  # an administrator as well

    def test_at_the_display(self):
        ben = self.id["Ben"]
        self.assertEqual((409, "choose who plays"), self.tell("on", here=True))
        self.assertEqual((409, "choose who plays"), self.tell("on", here=True, player="ffffffff"))
        self.assertEqual((409, "choose who plays"), self.account("token", here=True, token=BENS))
        self.assertEqual((403, "wrong password"), self.account("token", here=True, token=BENS, player=ben))
        self.assertEqual((403, "wrong password"), self.account("token", here=True, token=BENS, player=ben, password="abce"))
        self.assertEqual((200, ""), self.account("token", here=True, token=BENS, player=ben, password="abcd"))
        self.assertEqual((403, "wrong password"), self.tell("on", here=True, player=ben))
        self.assertEqual((200, ""), self.tell("on", here=True, player=ben, password="abcd"))
        self.assertEqual((403, "wrong password"), self.account("here", here=True, on=True, player=ben))
        self.assertEqual((200, ""), self.account("here", self.ben, on=True))
        self.assertEqual((200, ""), self.tell("on", here=True, player=ben))
        self.assertEqual((200, ""), self.tell("on", here=True))
        self.assertEqual(ben, self.fired.await_args.args[0].player)
        self.assertEqual((403, "wrong password"), self.account("remove", here=True, player=ben))  # playing, no more
        status = self.status(here=True)
        self.assertEqual((ben, True, {"Ada", "Ben"}), (status["clock_player"], status["at_device"], {u["name"] for u in status["users"]}))

    def test_guessing_a_password_is_held_up(self):
        for _ in range(8):
            answer = self.here("/lichess/account", {"action": "here", "player": self.id["Ben"], "password": "x"})
        self.assertEqual(429, answer.code)
        self.assertRegex(json.loads(answer.body)["text"], r"\d")

    def test_a_running_game_belongs_to_one(self):
        self.plays("Ben")
        self.assertEqual({"enabled": True, "state": "busy"}, {k: v for k, v in self.status(self.ada).items() if k in ("enabled", "state", "game", "account")})
        self.assertEqual("Zoe", self.status(self.ben)["game"]["opponent"])
        self.assertEqual("Zoe", self.status(here=True)["game"]["opponent"])
        for action in web.ACTIONS:
            if action in ("on", "off"):
                continue
            with self.subTest(action):
                self.assertEqual((403, "somebody else plays on Lichess"), self.tell(action, self.ada))
                self.fired.assert_not_awaited()
                self.assertEqual(200, self.tell(action, self.ben)[0])
                self.assertEqual(200, self.tell(action, here=True)[0])
        self.assertEqual((409, "finish the Lichess game first"), self.tell("off", self.ada))
        self.links._links[self.id["Ada"]] = Link(TOKEN, "BoardPlayer")
        self.assertEqual((409, "somebody else plays on Lichess"), self.tell("on", self.ada))
        self.ask("/login/action", {"action": "out"}, cookie=self.ben)
        self.assertEqual(401, self.tell("resign", self.ben)[0])
        self.assertEqual("playing", self.status(here=True)["state"])  # signing out ends no game
        self.plays("Ben", "idle")
        body = urlencode({"action": "off", "how": "resign"})  # nobody but the player resigns, should a game begin just now
        self.assertEqual(409, self.ask("/lichess/action", body, cookie=self.ada, Content_Type="application/x-www-form-urlencoded").code)
        self.assertEqual((200, ""), self.tell("off", self.ada))  # an administrator
        self.assertTrue(self.status(self.ada)["may_switch_off"])
        self.plays("Ada", "idle")
        ben = self.cookie_of(self.ask("/login/action", {"action": "in", "name": "Ben", "password": "abcd"}))
        self.assertEqual((403, "somebody else plays on Lichess"), self.tell("off", ben))
        self.assertFalse(self.status(ben)["may_switch_off"])

    def test_a_new_password_gives_nobody_the_running_game(self):
        self.assertEqual((200, ""), self.account("token", self.ben, token=BENS))
        self.plays("Ben")
        self.here("/users/action", {"action": "password", "kennung": self.id["Ben"], "password": "anders"})
        ben = self.cookie_of(self.ask("/login/action", {"action": "in", "name": "Ben", "password": "anders"}))
        self.assertEqual("busy", self.status(ben)["state"])
        self.assertEqual((403, "somebody else plays on Lichess"), self.tell("resign", ben))
        body = urlencode({"action": "resign_game"})
        self.assertEqual(403, self.ask("/channel", body, cookie=ben, Content_Type="application/x-www-form-urlencoded").code)
        self.assertEqual((200, ""), self.tell("resign", here=True))  # the game is on the board

    def test_the_main_page_during_a_game(self):
        """A move, a resignation or a button there would count for the account of the player."""
        self.plays("Ben")
        kind = {"Content_Type": "application/x-www-form-urlencoded"}
        for action in ("move", "resign_game", "offer_draw", "clockbutton", "command", "promotion", "take_back"):
            with self.subTest(action):
                body = urlencode({"action": action, "button": "1", "fen": "x", "command": "e2e4", "source": "e2", "target": "e4"})
                self.fired.reset_mock()
                self.assertEqual(401, self.ask("/channel", body, **kind).code)
                self.assertEqual(403, self.ask("/channel", body, cookie=self.ada, **kind).code)
                self.fired.assert_not_awaited()
        self.plays("")
        self.assertNotIn(self.ask("/channel", "action=move&fen=x&source=e2&target=e4", **kind).code, (401, 403))

    def test_without_a_board(self):
        """The page says it at once, and an account can be connected all the same."""
        away = "connect the electronic board first"
        problem = [away]
        self.shared["lichess_board"] = lambda: problem[0]
        self.assertEqual((200, ""), self.account("token", self.ben, token=BENS))
        self.assertEqual(away, self.status(self.ben)["board"])
        for action in ("on", "seek", "challenge_yes"):
            self.assertEqual((409, away), self.tell(action, self.ben))
            self.fired.assert_not_awaited()
        for action in ("off", "resign", "cancel_seek", "challenge_no"):
            self.assertEqual((200, ""), self.tell(action, self.ben))
        problem[0] = ""
        self.assertEqual("", self.status(self.ben)["board"])
        self.assertEqual((200, ""), self.tell("on", self.ben))

    def test_another_web_site(self):
        for origin in ("http://evil.example", "null"):
            answer = self.ask("/lichess/account", {"action": "remove"}, cookie=self.ben, Origin=origin)
            self.assertEqual(403, answer.code)
            answer = self.here("/lichess/action", "action=resign", Origin=origin, Content_Type="application/x-www-form-urlencoded")
            self.assertEqual(403, answer.code)
        self.fired.assert_not_awaited()

    def test_what_is_no_command(self):
        for body in ("", "[]", "{", '{"action": 3}', "[" * 3000, '{"action": "' + "x" * 5000 + '"}'):
            self.assertEqual(400, self.ask("/lichess/account", body, cookie=self.ben).code, body[:20])
        self.assertEqual((400, "unknown command"), self.tell("surrender", self.ben))
        self.assertEqual((400, "unknown command"), self.tell("seek", self.ben, minutes="ten"))
        self.assertEqual((200, ""), self.tell("seek", self.ben, minutes="15", increment="10", rated="true"))
        event = self.fired.await_args.args[0]
        self.assertEqual(("seek", 15, 10, True), (event.action, event.minutes, event.increment, event.rated))

    def test_the_page_of_lichess_and_back(self):
        answer = self.ask("/lichess/account", {"action": "begin"}, cookie=self.ben)
        back = self.fake.allow(json.loads(answer.body)["url"], BEN_AT_LICHESS)
        path = "/lichess/back?" + urlencode(back)
        self.assertTrue(self.ask(path, Accept="text/html").headers["Location"].startswith("/login?next="))
        self.assertIn("said=this+took", self.ask(path, cookie=self.ada).headers["Location"])  # not for another user
        self.assertEqual("/lichess?said=connected", self.ask(path, cookie=self.ben).headers["Location"])
        self.assertEqual("Benni", self.links.get(self.id["Ben"]).account)
        answer = self.ask("/lichess/account", {"action": "begin"}, cookie=self.ada)
        state = self.fake.allow(json.loads(answer.body)["url"])["state"]
        answer = self.ask("/lichess/back?" + urlencode({"state": state, "error": "access_denied"}), cookie=self.ada)
        self.assertEqual("/lichess?said=Lichess+was+not+allowed", answer.headers["Location"])

    def test_the_token_of_the_device(self):
        self.device.write_text(TOKEN)
        self.assertTrue(self.status(self.ada)["device_token"])
        self.assertTrue(self.status(here=True)["device_token"])
        self.assertFalse(self.status(self.ben)["device_token"])
        self.assertEqual((409, "admin_only"), self.account("device", self.ben))
        self.assertTrue(self.device.exists())
        self.assertEqual((200, ""), self.account("device", self.ada))
        self.assertEqual((TOKEN, True), (self.links.get(self.id["Ada"]).token, self.links.get(self.id["Ada"]).here))

    def test_whoever_gets_into_an_account_of_picochess_does_not_get_that_of_lichess(self):
        ben = self.id["Ben"]

        def connected():
            self.assertEqual((200, ""), self.account("token", self.ben, token=BENS))

        connected()
        answer = self.ask("/users/action", {"action": "password", "kennung": ben, "old": "abcd", "password": "neues"}, cookie=self.ben)
        self.assertEqual(200, answer.code, answer.body)
        self.assertIsNotNone(self.links.get(ben))  # the user themselves
        self.assertEqual(200, self.here("/users/action", {"action": "password", "kennung": ben, "password": "anders"}).code)
        self.assertIsNone(self.links.get(ben))  # somebody else
        self.ben = self.cookie_of(self.ask("/login/action", {"action": "in", "name": "Ben", "password": "anders"}))
        connected()
        self.io_loop.run_sync(lambda: self.accounts.went(ben, False))  # into the bin of the trainer
        self.assertIsNone(self.links.get(ben))
        self.assertEqual([], [name for name in os.listdir(self.links.folder) if name.startswith(ben)])

    def test_the_page(self):
        for language in page_texts.LANGUAGES:
            with unittest.mock.patch("lichess.web.appliance.ini_setting", return_value=language):
                answer = self.ask("/lichess", cookie=self.ben)
            page = answer.body.decode()
            self.assertIn(f'<html lang="{language}">', page)
            words = json.loads(re.search(r"window.PicoLichessWords = (.*);</script>", page).group(1))
            self.assertEqual({**page_texts.page(language), **for_lichess_page(language)}, words["page"])
        self.assertEqual("DENY", answer.headers["X-Frame-Options"])
        self.assertEqual("no-store", answer.headers["Cache-Control"])


# only what is new here: the tests of the parent class run in their own file
for _name in dir(test_accounts.WebTest):
    if _name.startswith("test_") and _name not in WebTest.__dict__:
        setattr(WebTest, _name, None)


class TextsTest(unittest.TestCase):
    def test_all_languages_have_all_words(self):
        for key, words in page_texts.PAGE.items():
            self.assertEqual(len(page_texts.LANGUAGES), len(words), key)
            self.assertTrue(all(words), key)
            self.assertEqual({frozenset(re.findall(r"{\w+}", words[0]))}, {frozenset(re.findall(r"{\w+}", word)) for word in words}, key)
        for key, words in page_texts.REASONS.items():
            self.assertEqual(len(page_texts.LANGUAGES) - 1, len(words), key)
            self.assertEqual({key.count("{n}")}, {word.count("{n}") for word in words}, key)

    def test_reasons(self):
        banned = "Banned from playing for 29 minutes. Reason: Too many aborts, unplayed games, or rage quits."
        self.assertIn("29 Minuten", page_texts.reason(banned, "de"))
        self.assertIn("29 minutes", page_texts.reason(banned, "en"))
        self.assertEqual("Something new", page_texts.reason("Something new", "fr"))

    def test_the_page_uses_words_that_exist(self):
        template = (ROOT / "web/picoweb/templates/lichess.html").read_text(encoding="utf-8")
        script = (ROOT / "web/picoweb/static/js/lichess.js").read_text(encoding="utf-8")
        used = set(re.findall(r'data-t="(\w+)"', template)) | set(re.findall(r"\bt\('(\w+)'", script))
        used -= {"s_", "st_", "confirm_"}
        self.assertEqual(set(), used - set(page_texts.PAGE) - set(ON_BOTH_PAGES))
        self.assertEqual(set(), set(ON_BOTH_PAGES) & set(page_texts.PAGE))
        for state in ("off", "connecting", "idle", "seeking", "playing", "error", "busy"):
            self.assertIn("s_" + state, page_texts.PAGE)
        ids = set(re.findall(r'id="([\w-]+)"', template))
        self.assertEqual(set(), set(re.findall(r"(?:byId|show)\('([\w-]+)'", script)) - ids)
        self.assertNotIn("innerHTML", script)


class HooksTest(unittest.TestCase):
    """The few lines in the other files. When one is missing after a merge, put it back."""

    def test_hooks(self):
        for name, hook in (
            ("picochess.py", "install_lichess_links(my_main)"),
            ("picochess.py", "lichess_start_event(my_main,"),
            ("server.py", "may_play_on_lichess(self, self.shared)"),
            ("server.py", "lichess_handlers("),
        ):
            self.assertIn(hook, (ROOT / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
