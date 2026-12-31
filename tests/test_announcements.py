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
import base64
import configparser
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import chess
import tornado.testing
import tornado.web

import server
from announcements import CHOICES, Announcements
from dgt.api import Event, Message
from dgt.util import Beep, Voice
from movespeech import Style
from picotalker import PicoTalker, PicoTalkerDisplay

ROOT = Path(__file__).resolve().parents[1]


DELIVERED = {
    "own_moves": False,
    "pawn": True,
    "captures": "natural",
    "origin": False,
    "castling_name": "short",
    "castling": "rochade",
    "tones": "wood",
    "offered": [],
}


def shared_state(**info) -> dict:
    return {"system_info": dict(info)}


class ChoicesTest(unittest.TestCase):
    def test_as_delivered(self):
        shared = shared_state()
        choices = Announcements(shared)
        self.assertEqual(DELIVERED, shared["system_info"]["announcements"])
        self.assertEqual(("", Style()), (choices.variant, choices.style))
        self.assertFalse(choices.own_move_is_spoken())

    def test_a_change_goes_to_the_file_and_to_the_pages(self):
        shared = shared_state()
        choices = Announcements(shared)
        choices.tell, choices.on_change = Mock(), Mock()
        self.assertEqual(("announce-own-moves", "true"), choices.set("own_moves", "True"))
        self.assertEqual(("castling-voice", "roschade"), choices.set("castling", "roschade"))
        self.assertEqual(["own_moves", "castling"], [call.args[0] for call in choices.on_change.call_args_list])
        expected = {**DELIVERED, "own_moves": True, "castling": "roschade"}
        choices.tell.assert_called_with({"announcements": expected})
        self.assertEqual(expected, shared["system_info"]["announcements"])

    def test_the_same_choice_again_is_no_news(self):
        """The settings page sends every line with each save: the word for castling must not be said each time."""
        choices = Announcements(shared_state(), castling="roschade", own_moves=True)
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
        self.addCleanup(setattr, PicoTalker, "style", PicoTalker.style)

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
        return ["+".join(Path(file).stem for file in call.args) for call in player.call_args_list]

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
                (False, check, ["check"]),
                (False, mate, ["checkmate", "blackwins"]),
                (True, quiet, ["pawn-e-4"]),
                (True, check, ["queen-h-5", "check"]),
            ):
                with self.subTest(kind=kind, own=own, moves=moves):
                    talker = self.talker(Announcements(shared_state(), own_moves=own))
                    self.assertEqual(expected, await self.said(talker, self.message(kind, moves)))

    async def test_the_moves_of_the_engine_are_always_said(self):
        talker = self.talker(Announcements(shared_state()))
        message = Message.COMPUTER_MOVE(
            move=chess.Move.from_uci("e2e4"), ponder=None, game=chess.Board(), wait=False, is_user_move=False
        )
        self.assertEqual(["pawn-e-4"], await self.said(talker, message))

    async def test_a_player_without_a_voice_stays_without_one(self):
        talker = self.talker(Announcements(shared_state(), own_moves=True), user=None)
        self.assertEqual([], await self.said(talker, self.message(Message.USER_MOVE_DONE, "e4 f6 Qh5")))

    async def test_the_word_for_castling_counts_at_once(self):
        choices = Announcements(shared_state(), own_moves=True)
        talker = self.talker(choices)
        choices.set("castling", "roschade")
        castles = self.message(Message.USER_MOVE_DONE, "e4 e5 Nf3 Nf6 Bc4 Bc5 O-O")
        self.assertEqual(["castlekingside_roschade"], await self.said(talker, castles))
        choices.set("castling_name", "small")
        self.assertEqual(["castlekingside_small_roschade"], await self.said(self.talker(choices), castles))
        choices.set("castling", "rochade")
        self.assertEqual(["castlekingside_small"], await self.said(self.talker(choices), castles))

    async def test_what_was_chosen_is_let_hear(self):
        choices = Announcements(shared_state())
        for name, value, expected in (
            ("pawn", "false", ["e-4"]),
            ("pawn", "true", ["pawn-e-4"]),
            ("captures", "brief", ["queen-takes-rook+f-3"]),
            ("captures", "natural", ["queen-takes-the-rook+on-f-3"]),
            ("origin", "true", ["knight-from-g-1+to-f-3"]),
            ("castling_name", "small", ["castlekingside_small"]),
            ("castling", "roschade", ["castlekingside_small_roschade"]),
            ("own_moves", "true", []),
        ):
            choices.set(name, value)
            talker = self.talker(choices, "en:al", "de:thorsten")
            with self.subTest(name=name, value=value), patch.object(talker, "pico3_sound_player") as player:
                await talker.say_example(name)
                await asyncio.sleep(0.05)
                said = ["+".join(Path(file).stem for file in call.args) for call in player.call_args_list]
                self.assertEqual(expected, said)
            await talker.exit_or_reboot_cleanups()

    async def test_which_speaker_offers_a_choice(self):
        choices = Announcements(shared_state())
        wording = ["pawn", "captures", "origin"]
        for user, computer, expected in (
            ("de:thorsten", None, [*wording, "castling_name", "castling"]),
            ("en:al", "de:thorsten", [*wording, "castling_name", "castling"]),
            ("en:al", "de:christina", []),
            (None, None, [*wording, "castling_name"]),  # the voice of the browser
        ):
            talker = self.talker(choices, user, computer)
            self.assertEqual(expected, talker.offered_choices(), (user, computer))
            await talker.exit_or_reboot_cleanups()

    async def test_the_square_on_which_the_king_resigns(self):
        message = Message.RESIGN_SQUARE(square="c6")
        talker = self.talker(Announcements(shared_state()))
        self.assertEqual(["resign-king+on-c-6"], await self.said(talker, message))
        self.assertEqual([], await self.said(self.talker(Announcements(shared_state()), "en:al", "en:al"), message))

    async def test_a_sentence_goes_to_the_pages_as_one_clip(self):
        talker = self.talker(Announcements(shared_state()))
        talker.web_audio_emitter = Mock()
        files = [f"talker/voices/de/thorsten/{name}.ogg" for name in ("queen-takes-the-rook", "on-f-3")]
        with patch("picotalker.subprocess.run") as run:
            run.return_value.stdout = b"OggS both"
            await talker._emit_web_audio(*files)
        self.assertEqual(["sox", *files, "-t", "ogg", "-"], run.call_args.args[0])
        (sent,) = [call.args[0] for call in talker.web_audio_emitter.call_args_list]
        self.assertEqual((b"OggS both", "audio/ogg"), (base64.b64decode(sent["base64"]), sent["mime_type"]))
        talker.web_audio_emitter.reset_mock()
        with patch("picotalker.subprocess.run", side_effect=OSError("no sox")):
            await talker._emit_web_audio(*files)
        self.assertEqual(2, talker.web_audio_emitter.call_count)  # one after the other then
        await talker.exit_or_reboot_cleanups()

    async def test_native_playback_goes_on_with_sox_when_it_fails(self):
        talker = self.talker(Announcements(shared_state()))
        talker.use_native_audio = True
        native = Mock(side_effect=[True, False])
        with patch.object(talker, "native_sound_player", native), patch.object(talker, "pico3_sound_player") as sox:
            await talker.common_queue.put(("a.ogg", "b.ogg", "c.ogg"))
            await asyncio.sleep(0.1)
        sox.assert_called_once_with("b.ogg", "c.ogg")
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
        self.assertEqual("true", self.choices.chosen["own_moves"])

    def test_the_tones_count_at_once(self):
        """The sound comes first, so that the example is heard in it. Nothing is fired when the tones stay on."""
        translate = self.shared["dgttranslate"] = Mock(beep=Beep.OFF)
        translate.set_beep.side_effect = lambda beep: setattr(translate, "beep", beep)
        translate.beep_to_config.side_effect = lambda beep: beep.name.lower()
        fired = []

        async def fire(event):
            fired.append((event, self.choices.chosen["tones"]))

        with (
            patch.object(server, "write_picochess_ini") as write,
            patch.object(server, "_get_picochess_config", return_value={"speed-voice": "4"}),
            patch.object(server.Observable, "fire", fire),
        ):
            for body in ("sample&tones=marimba", "sample&tones=bell", "some", "off", "sample&tones=nonsense"):
                self.assertEqual(200, self.post("action=beep&val=" + body).code)
        self.assertEqual(["marimba", "bell", "bell"], [sound for _, sound in fired])
        self.assertEqual(["beeper", "mute", "beeper"], [event.speaker for event, _ in fired])
        for event, _ in fired:
            self.assertIsInstance(event, Event.SET_VOICE)
            self.assertEqual((Voice.BEEPER, "en", 4), (event.type, event.lang, event.speed))
        sounds = [call.args[1] for call in write.call_args_list if call.args[0] == "beep-sound"]
        self.assertEqual(["marimba", "bell"], sounds)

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
                    chosen = (self.choices.chosen["own_moves"], self.choices.chosen["castling"])
                    self.assertEqual(("true", "roschade") if enabled else ("false", "rochade"), chosen)


class HooksTest(unittest.TestCase):
    def test_the_choice_needs_an_administrator_on_other_devices(self):
        self.assertIn("announcements", server.CHANNEL_REMOTE_AUTH_ACTIONS)

    def test_the_page(self):
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        hooks = ["value:'announce-group'", "'announce-group': {", "action=announcements&name="]
        for hook in hooks + [f"choice:'{name}'" for name in CHOICES if name != "tones"]:
            self.assertIn(hook, page)
        offered = re.findall(r"'beep&val=sample&tones=(\w+)'", page)
        self.assertEqual(CHOICES["tones"][1], tuple(offered))
        app = (ROOT / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        self.assertIn("saymove(lastmove, tmp_board, true)", app)
        self.assertIn("saymove(tmp_move, tmp_board);", app)

    def test_the_settings_files(self):
        for path in ROOT.glob("picochess.ini.example*"):
            parser = configparser.ConfigParser(strict=False, interpolation=None)
            parser.read_string("[all]\n" + path.read_text(encoding="utf-8"))
            for line, values in CHOICES.values():
                written = parser["all"].get(line, values[0]).lower()  # some are only shown, as a comment
                self.assertEqual(values[0], written, (path.name, line))
                self.assertTrue(line + " = " in path.read_text(encoding="utf-8"), (path.name, line))


if __name__ == "__main__":
    unittest.main()
