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


"""The menu Sound > Announcements: announcements.py, what the talker makes of it, and the ways to change it."""

import asyncio
import configparser
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import chess
import tornado.testing
import tornado.web

import server
from announcements import Announcements
from dgt.api import Message
from picotalker import PicoTalker, PicoTalkerDisplay

ROOT = Path(__file__).resolve().parents[1]


def shared_state(**info) -> dict:
    return {"system_info": dict(info)}


class ChoicesTest(unittest.TestCase):
    def test_as_delivered(self):
        shared = shared_state()
        choices = Announcements(shared)
        self.assertEqual(
            {"own_moves": False, "castling": "rochade", "castling_choice": False}, shared["system_info"]["announcements"]
        )
        self.assertFalse(choices.own_move_is_spoken())

    def test_a_change_goes_to_the_file_and_to_the_pages(self):
        shared = shared_state()
        choices = Announcements(shared)
        choices.tell, choices.on_change = Mock(), Mock()
        self.assertEqual(("announce-own-moves", "true"), choices.set("own_moves", "True"))
        self.assertEqual(("castling-voice", "roschade"), choices.set("castling", "roschade"))
        self.assertEqual(["own_moves", "castling"], [call.args[0] for call in choices.on_change.call_args_list])
        expected = {"own_moves": True, "castling": "roschade", "castling_choice": False}
        choices.tell.assert_called_with({"announcements": expected})
        self.assertEqual(expected, shared["system_info"]["announcements"])

    def test_the_same_choice_again_is_no_news(self):
        """The settings page sends every line with each save: the word for castling must not be said each time."""
        choices = Announcements(shared_state(), "roschade", True)
        choices.tell, choices.on_change = Mock(), Mock()
        self.assertEqual(("castling-voice", "roschade"), choices.set("castling", "roschade"))
        self.assertEqual(("announce-own-moves", "true"), choices.set("own_moves", "true"))
        choices.tell.assert_not_called()
        choices.on_change.assert_not_called()

    def test_nonsense_changes_nothing(self):
        choices = Announcements(shared_state())
        choices.tell = Mock()
        for name, value in (("own_moves", "maybe"), ("castling", "true"), ("shared", "x"), ("", "")):
            self.assertIsNone(choices.set(name, value))
        choices.tell.assert_not_called()

    def test_the_moves_of_a_replay_are_nobodys_own(self):
        shared = shared_state(interaction_mode="pgnreplay")
        self.assertTrue(Announcements(shared).own_move_is_spoken())
        shared["system_info"]["interaction_mode"] = "analysis"
        self.assertFalse(Announcements(shared).own_move_is_spoken())


class TalkerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.addCleanup(setattr, PicoTalker, "variant", PicoTalker.variant)

    def talker(self, choices, user="de:thorsten", computer="de:thorsten"):
        return PicoTalkerDisplay(
            user, computer, 0, "sox", Mock(), True, None, None, False, 0, False, 0, None,
            asyncio.get_running_loop(), choices,
        )  # fmt: skip

    async def said(self, talker, *messages):
        with patch.object(talker, "pico3_sound_player") as player:
            consumer = asyncio.create_task(talker.message_consumer())
            for message in messages:
                await talker.msg_queue.put(message)
            for _ in range(20):
                await asyncio.sleep(0.01)
            consumer.cancel()
            await talker.exit_or_reboot_cleanups()
        return [Path(call.args[0]).name for call in player.call_args_list]

    def message(self, kind, moves):
        game = chess.Board()
        for san in moves.split():
            game.push_san(san)
        before = game.copy()
        move = before.pop()
        return kind(move=move, fen=before.fen(), turn=before.turn, game=game)

    async def test_own_moves(self):
        quiet = "e4"
        check = "e4 f6 Qh5"
        mate = "f3 e5 g4 Qh4"
        for kind in (Message.USER_MOVE_DONE, Message.REVIEW_MOVE_DONE):
            for own, moves, expected in (
                (False, quiet, []),
                (False, check, ["check.ogg"]),
                (False, mate, ["checkmate.ogg", "blackwins.ogg"]),
                (True, quiet, ["e-4.ogg"]),
                (True, check, ["queen-h-5.ogg", "check.ogg"]),
            ):
                with self.subTest(kind=kind, own=own, moves=moves):
                    talker = self.talker(Announcements(shared_state(), own_moves=own))
                    self.assertEqual(expected, await self.said(talker, self.message(kind, moves)))

    async def test_the_moves_of_the_engine_are_always_said(self):
        talker = self.talker(Announcements(shared_state()))
        message = Message.COMPUTER_MOVE(
            move=chess.Move.from_uci("e2e4"), ponder=None, game=chess.Board(), wait=False, is_user_move=False
        )
        self.assertEqual(["e-4.ogg"], await self.said(talker, message))

    async def test_a_player_without_a_voice_stays_without_one(self):
        talker = self.talker(Announcements(shared_state(), own_moves=True), user=None)
        self.assertEqual([], await self.said(talker, self.message(Message.USER_MOVE_DONE, "e4 f6 Qh5")))

    async def test_the_word_for_castling_counts_at_once(self):
        choices = Announcements(shared_state(), own_moves=True)
        talker = self.talker(choices)
        choices.set("castling", "roschade")
        castles = self.message(Message.USER_MOVE_DONE, "e4 e5 Nf3 Nf6 Bc4 Bc5 O-O")
        self.assertEqual(["castlekingside_roschade.ogg"], await self.said(talker, castles))
        choices.set("castling", "rochade")
        talker = self.talker(choices)
        with patch.object(talker, "pico3_sound_player") as player:
            await talker.say_castling()
            await asyncio.sleep(0.05)
            await talker.exit_or_reboot_cleanups()
        self.assertEqual("castlekingside.ogg", Path(player.call_args.args[0]).name)

    async def test_who_has_two_words_for_castling(self):
        choices = Announcements(shared_state())
        for user, computer, expected in (
            ("de:thorsten", None, True),
            ("en:al", "de:thorsten", True),
            ("en:al", "de:christina", False),
            (None, None, False),
        ):
            talker = self.talker(choices, user, computer)
            self.assertEqual(expected, talker.has_castling_choice(), (user, computer))
            await talker.exit_or_reboot_cleanups()


class ServerTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.shared = shared_state()
        self.choices = self.shared["announcements"] = Announcements(self.shared)
        return tornado.web.Application(
            [
                (r"/channel", server.ChannelHandler, {"shared": self.shared}),
                (r"/settings/save", server.SettingsSaveHandler, {"shared": self.shared}),
            ]
        )

    def post(self, body, path="/channel"):
        with patch("server._require_auth_if_remote", return_value=True):
            return self.fetch(path, method="POST", body=body)

    def test_the_menu(self):
        with patch.object(server, "write_picochess_ini") as write:
            self.assertEqual(200, self.post("action=announcements&name=own_moves&value=true").code)
            self.assertEqual(200, self.post("action=announcements&name=castling&value=nonsense").code)
        write.assert_called_once_with("announce-own-moves", "true")
        self.assertTrue(self.choices.own_moves)

    def test_the_page_with_the_settings_file(self):
        with tempfile.TemporaryDirectory() as folder:
            ini = Path(folder, "picochess.ini")
            ini.write_text("announce-own-moves = False\n#castling-voice = roschade\n", encoding="utf-8")
            with patch.object(server, "_load_ini_entries", return_value=(str(ini), ini.read_text().splitlines(True), [], [])):
                for enabled in (True, False):
                    entries = [
                        {"key": "announce-own-moves", "value": "True", "enabled": enabled},
                        {"key": "castling-voice", "value": "roschade", "enabled": enabled},
                    ]
                    self.assertEqual(200, self.post(json.dumps({"entries": entries}), "/settings/save").code)
                    chosen = (self.choices.own_moves, self.choices.castling)
                    self.assertEqual((True, "roschade") if enabled else (False, "rochade"), chosen)


class HooksTest(unittest.TestCase):
    def test_the_choice_needs_an_administrator_on_other_devices(self):
        self.assertIn("announcements", server.CHANNEL_REMOTE_AUTH_ACTIONS)

    def test_the_page(self):
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        for hook in ("value:'announce-group'", "'announce-group': {", "action=announcements&name="):
            self.assertIn(hook, page)
        app = (ROOT / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        self.assertIn("saymove(lastmove, tmp_board, true)", app)
        self.assertIn("saymove(tmp_move, tmp_board);", app)

    def test_the_settings_files(self):
        for path in ROOT.glob("picochess.ini.example*"):
            parser = configparser.ConfigParser(strict=False, interpolation=None)
            parser.read_string("[all]\n" + path.read_text(encoding="utf-8"))
            self.assertEqual("False", parser["all"]["announce-own-moves"], path.name)


if __name__ == "__main__":
    unittest.main()
