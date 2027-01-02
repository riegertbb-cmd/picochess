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

"""The sound of the web page: the page itself, who gets the clips, and where PicoChess speaks."""

import asyncio
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tornado.websocket import WebSocketClosedError

from dgt.api import Message
from dgt.util import Voice
from picotalker import PicoTalkerDisplay
from server import SPEAKS_BY_ITSELF_FOR, EventHandler
from web.menu_translate import SUPPORTED_LANGUAGES, get_menu_catalog
from web.sound_texts import SOUND_TEXTS

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "web/picoweb/static/js/page-sound.js"


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script(self):
        words = json.dumps({language: get_menu_catalog(language) for language in ("en", "de")})
        done = subprocess.run(
            ["node", str(ROOT / "tests/page_sound_test.js"), str(SCRIPT), words],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual((0, ""), (done.returncode, done.stderr))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_what_has_to_be_known_is_shown_where_nobody_hears_it(self):
        script = ROOT / "web/picoweb/static/js/game-notice.js"
        command = ["node", str(ROOT / "tests/game_notice_test.js"), str(script), json.dumps({"de": get_menu_catalog("de")})]
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual((0, ""), (done.returncode, done.stderr))

    def test_every_language_has_every_word(self):
        self.assertEqual(set(SUPPORTED_LANGUAGES), set(SOUND_TEXTS))
        for language, texts in SOUND_TEXTS.items():
            self.assertEqual(set(SOUND_TEXTS["en"]), set(texts), language)

    def test_the_hooks_in_the_page(self):
        app = (ROOT / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        for hook in ("connected(ws)", "info(data.msg)", "clip(data.audio)", "sayMove(move, "):
            self.assertIn(f"window.PicoSound.{hook}", app)
        self.assertNotIn("speechSynthesis", app)  # two voices at once otherwise
        self.assertLess(page.index("/page-sound.js"), page.index("/js/app.js"))
        self.assertIn('onclick="PicoSound.toggle()"', page)


class ClientsTest(unittest.TestCase):
    def setUp(self):
        clients = patch.object(EventHandler, "clients", set())
        clients.start()
        self.addCleanup(clients.stop)

    def client(self, *messages, shared=None):
        client = EventHandler.__new__(EventHandler)
        client.initialize({} if shared is None else shared)
        client.write_message = Mock()
        for message in messages:
            client.on_message(message)
        EventHandler.clients.add(client)
        return client

    def test_only_pages_with_their_sound_on_get_the_clips(self):
        silent = self.client()
        odd = self.client("no json", "[]", '{"sound": 1}', "3")
        self.assertFalse(EventHandler.has_sound_clients())
        gone = self.client('{"sound": true}')
        gone.write_message.side_effect = WebSocketClosedError
        speaks = self.client('{"sound": true}')
        off_again = self.client('{"sound": true}', '{"sound": false}')
        self.assertTrue(EventHandler.has_sound_clients())
        EventHandler.write_sound({"event": "WebAudio"})
        speaks.write_message.assert_called_once_with({"event": "WebAudio"})
        for client in (silent, odd, off_again):
            client.write_message.assert_not_called()

    @staticmethod
    def playing(pages):
        """What every page knows of: gamecontrol.py, for which the game is played on these pages."""
        return {"control": Mock(page_speaks=lambda client: client in pages)}

    def test_a_page_that_speaks_by_itself_silences_the_chess_computer(self):
        plays = []
        shared = self.playing(plays)
        self.client('{"sound": true}', shared=shared)
        page = self.client('{"sound": false, "by_itself": true}', shared=shared)
        plays.append(page)
        self.assertFalse(EventHandler.page_speaks_by_itself())
        page.on_message('{"sound": true, "by_itself": true}')
        self.assertTrue(EventHandler.page_speaks_by_itself())
        page.on_message('{"sound": true}')
        self.assertFalse(EventHandler.page_speaks_by_itself())

    def test_only_the_page_of_who_plays_silences_the_chess_computer(self):
        message = '{"sound": true, "by_itself": true}'
        watches = self.client(message, shared=self.playing([]))  # any page in the network can say so
        self.client(message)  # PicoChess is starting: nobody knows yet who plays
        self.assertFalse(EventHandler.page_speaks_by_itself())
        played = {"control": Mock()}
        played["control"].page_speaks.return_value = True
        page = self.client(message, shared=played)
        self.assertTrue(EventHandler.page_speaks_by_itself())
        played["control"].page_speaks.return_value = False  # the game has gone to another device, this page is asleep
        self.assertFalse(EventHandler.page_speaks_by_itself())
        self.assertTrue(page.sound and watches.sound)  # they are sent the clips all the same

    def test_a_page_that_says_it_no_more_is_asleep_or_gone(self):
        with patch("server.time.monotonic", return_value=100.0):
            page = self.client('{"sound": true, "by_itself": true}')
            page.shared = self.playing([page])
            self.assertTrue(EventHandler.page_speaks_by_itself())
        with patch("server.time.monotonic", return_value=100.0 + SPEAKS_BY_ITSELF_FOR):
            self.assertTrue(EventHandler.page_speaks_by_itself())
        with patch("server.time.monotonic", return_value=100.5 + SPEAKS_BY_ITSELF_FOR):
            self.assertFalse(EventHandler.page_speaks_by_itself())
            page.on_message('{"sound": true, "by_itself": true}')
            self.assertTrue(EventHandler.page_speaks_by_itself())

    def test_a_page_that_is_asleep_is_not_waited_for_when_only_pages_speak(self):
        """With "Only phone/PC speaks" the chess computer is silent while a page speaks, not while one is asleep."""
        with patch("server.time.monotonic", return_value=100.0):
            asleep = self.client('{"sound": true, "by_itself": true}')
            self.assertTrue(EventHandler.has_sound_clients())
        with patch("server.time.monotonic", return_value=100.5 + SPEAKS_BY_ITSELF_FOR):
            self.assertFalse(EventHandler.has_sound_clients())
            chosen = self.client('{"sound": true}')
            EventHandler.write_sound({"event": "WebAudio"})
            asleep.write_message.assert_not_called()  # or it would say all of it when it wakes up
            chosen.write_message.assert_called_once()
        with patch("server.time.monotonic", return_value=9999.0):
            self.assertTrue(EventHandler.has_sound_clients())  # what was switched on need not say so again

    def test_the_hooks_for_it(self):
        main = (ROOT / "picochess.py").read_text(encoding="utf-8")
        self.assertIn("and not EventHandler.page_speaks_by_itself()", main)
        control = (ROOT / "web/picoweb/static/js/control.js").read_text(encoding="utf-8")
        self.assertIn("window.PicoSound.playedHere(Boolean(status.speaks));", control)


class RoutingTest(unittest.IsolatedAsyncioTestCase):
    async def play(self, page_speaks, here_too):
        talker = PicoTalkerDisplay.__new__(PicoTalkerDisplay)
        talker.common_queue = asyncio.Queue()
        talker.speed_factor = 1.0
        talker.use_native_audio = False
        talker.web_audio_backend_remote = True
        talker.web_audio_should_emit = lambda: page_speaks
        talker.speak_here_too = lambda: here_too
        talker.web_audio_emitter = Mock()
        talker.pico3_sound_player = Mock()
        clip = "talker/voices/de/thorsten/checkmate.ogg"
        for sound in (clip, None):
            await talker.common_queue.put(sound)
        await talker.sound_player()
        return talker.web_audio_emitter.called, talker.pico3_sound_player.called

    async def test_who_speaks(self):
        self.assertEqual((False, True), await self.play(page_speaks=False, here_too=True))
        self.assertEqual((False, True), await self.play(page_speaks=False, here_too=False))
        self.assertEqual((True, True), await self.play(page_speaks=True, here_too=True))
        self.assertEqual((True, False), await self.play(page_speaks=True, here_too=False))

    async def test_the_pages_hear_whether_there_is_a_speaker(self):
        told = []
        talker = PicoTalkerDisplay(
            None, "de:thorsten", 0, "sox", Mock(), True, None, None, False, 0, False, 0, None,
            asyncio.get_running_loop(), "", None, lambda: told.append(talker.has_voice()),
        )  # fmt: skip
        self.assertTrue(talker.has_voice())
        consumer = asyncio.create_task(talker.message_consumer())
        with patch.object(talker, "pico3_sound_player"):
            await talker.msg_queue.put(Message.SET_VOICE(type=Voice.COMP, lang="de", speaker="mute", speed=2))
            await talker.msg_queue.put(Message.SET_VOICE(type=Voice.USER, lang="de", speaker="thorsten", speed=2))
            for _ in range(100):
                if len(told) == 2:
                    break
                await asyncio.sleep(0.01)
            consumer.cancel()
            await talker.exit_or_reboot_cleanups()
        self.assertEqual([False, True], told)


if __name__ == "__main__":
    unittest.main()
