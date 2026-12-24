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

"""The German speaker "thorsten" and the spoken Lichess notices."""

import asyncio
import importlib.util
import re
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from configobj import ConfigObj  # type: ignore

from dgt.api import Message
from lichess.texts import NOTICE_TEXT_IDS
from picotalker import PicoTalkerDisplay

REPO = Path(__file__).resolve().parent.parent
VOICE = REPO / "talker" / "voices" / "de" / "thorsten"
# sounds of the "beeper" speaker, and comment clips that only some speakers have
NOT_SPOKEN = {"button_click", "computer_move", "confirm", "new_game", "picotutor", "player_move"}

_spec = importlib.util.spec_from_file_location("make_voice", REPO / "build" / "make_voice.py")
assert _spec and _spec.loader
make_voice = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_voice)


class ThorstenVoiceTest(unittest.TestCase):
    def setUp(self):
        self.texts = make_voice.read_texts(VOICE / "texts.txt")

    def test_every_clip_the_talker_asks_for_has_a_text(self):
        source = (REPO / "picotalker.py").read_text(encoding="utf-8")
        wanted = set(re.findall(r'"([A-Za-z0-9_]+)\.ogg"', source)) - NOT_SPOKEN - {make_voice.TONE_CLIP}
        self.assertEqual(set(), wanted - set(self.texts))

    def test_every_lichess_notice_has_a_text(self):
        self.assertEqual(set(), set(NOTICE_TEXT_IDS.values()) - set(self.texts))

    def test_every_text_has_its_clip(self):
        clips = {path.stem for path in VOICE.glob("*.ogg")}
        self.assertEqual({*self.texts, make_voice.TONE_CLIP}, clips)

    def test_clips_are_ogg_vorbis_with_a_loudness_tag(self):
        for path in VOICE.glob("*.ogg"):
            data = path.read_bytes()
            self.assertTrue(data.startswith(b"OggS"), path.name)
            self.assertIn(b"\x01vorbis", data[:64], path.name)
            self.assertIsNotNone(PicoTalkerDisplay._read_replaygain_track_gain(str(path)), path.name)
            self.assertLess(len(data), 120_000, path.name)

    def test_the_speaker_is_offered_in_the_clock_menu(self):
        voices = ConfigObj(str(REPO / "voices-example.ini"))
        self.assertIn("thorsten", voices["de"])

    def test_the_folder_names_its_source_and_licence(self):
        readme = (VOICE / "README.md").read_text(encoding="utf-8")
        for word in ("GPL-3.0-or-later", "CC0", "MODEL_CARD", "Thorsten"):
            self.assertIn(word, readme)


class TextTableTest(unittest.TestCase):
    def _read(self, content):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "texts.txt"
            path.write_text(content, encoding="utf-8")
            return make_voice.read_texts(path)

    def test_comments_and_blank_lines_are_skipped(self):
        self.assertEqual({"a": "Ah", "t_1": "eins = 1"}, self._read("# squares\n\na = Ah\nt_1 = eins = 1\n"))

    def test_a_broken_or_repeated_line_is_refused(self):
        for content in ("a\n", "a =\n", "= Ah\n", "a = Ah\na = Beh\n"):
            with self.assertRaises(ValueError):
                self._read(content)

    def test_speech_is_trimmed_and_levelled(self):
        import numpy

        speech = 0.02 * numpy.sin(numpy.arange(4000) / 5.0)
        audio = make_voice.trim_and_level(numpy.concatenate([numpy.zeros(1000), speech, numpy.zeros(1000)]))
        self.assertLessEqual(len(audio), 4000)
        self.assertGreater(len(audio), 3900)
        rms_db = 20 * numpy.log10(numpy.sqrt(numpy.mean(audio**2)))
        self.assertAlmostEqual(make_voice.TARGET_RMS_DB, rms_db, places=1)
        with self.assertRaises(ValueError):
            make_voice.trim_and_level(numpy.zeros(1000))

    def test_lead_in_and_speed_marks_are_read(self):
        self.assertEqual(("und,", "D!"), make_voice.split_lead_in("[und,] D!"))
        self.assertEqual(("", "Schach"), make_voice.split_lead_in("Schach"))
        with self.assertRaises(ValueError):
            make_voice.split_lead_in("[und,] Piko, Tschess.")
        self.assertEqual(("Acht.", 1.3), make_voice.split_speed("Acht. *1.3"))
        self.assertEqual(("Schach", 1.0), make_voice.split_speed("Schach"))

    def test_the_lead_in_is_cut_at_the_pause(self):
        import numpy

        rate = 22050
        word = 0.5 * numpy.sin(numpy.arange(rate // 4) / 4.0)
        letter = 0.5 * numpy.sin(numpy.arange(rate // 5) / 6.0)
        spoken = numpy.concatenate([numpy.zeros(2000), word, numpy.zeros(rate // 8), letter, numpy.zeros(2000)])
        kept = make_voice.after_last_pause(spoken, rate)
        self.assertLess(abs(len(kept) - len(letter) - 2000), rate * 0.03)
        with self.assertRaises(ValueError):
            make_voice.after_last_pause(numpy.concatenate([word, letter]), rate)

    def test_a_voice_without_model_card_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "voice.onnx"
            model.write_bytes(b"")
            with unittest.mock.patch("sys.argv", ["make_voice.py", "--model", str(model), "--voice", str(VOICE)]):
                self.assertEqual(2, make_voice.main())


class SpokenLichessNoticeTest(unittest.TestCase):
    def _talker(self, voice_path):
        talker = Mock()
        talker.computer_picotalker = Mock(voice_path=voice_path)
        talker.user_picotalker = None
        talker.talk = AsyncMock()
        talker.talk_if_recorded = lambda clip: PicoTalkerDisplay.talk_if_recorded(talker, clip)
        return talker

    def _show(self, talker, text):
        asyncio.run(PicoTalkerDisplay.process_picotalker_messages(talker, Message.SHOW_TEXT(text_string=text)))

    def test_a_notice_is_spoken_by_a_speaker_that_has_the_clip(self):
        talker = self._talker(str(VOICE))
        self._show(talker, "K20_lichess_challenge")
        talker.talk.assert_awaited_once_with(["lichess_challenge.ogg"])

    def test_other_speakers_stay_silent(self):
        talker = self._talker(str(REPO / "talker" / "voices" / "de" / "christina"))
        self._show(talker, "K20_lichess_challenge")
        talker.talk.assert_not_awaited()

    def test_other_texts_and_a_switched_off_voice_say_nothing(self):
        talker = self._talker(str(VOICE))
        self._show(talker, "K20_okpico")
        talker.talk.assert_not_awaited()
        silent = self._talker("")
        self._show(silent, "K20_lichess_challenge")
        silent.talk.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
