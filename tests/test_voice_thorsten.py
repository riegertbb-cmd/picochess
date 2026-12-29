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
        joined = make_voice.joined_texts(self.texts)
        self.assertEqual(820, len(joined))
        self.assertEqual({*self.texts, *joined, make_voice.TONE_CLIP}, clips)

    def test_whole_moves_are_built_from_the_words_of_the_table(self):
        joined = make_voice.joined_texts({**self.texts, "knight": "[und,] Ross!", "3": "Drei. *1.3"})
        self.assertEqual("Ross, {F} Drei.", joined["knight-f-3"])
        self.assertEqual("Ross schlägt {F} Drei.", joined["knight-takes-f-3"])
        self.assertEqual("{Eh}-Bauer schlägt {D*1.5} fünf.", joined["e-takes-d-5"])
        # "G" and "D" sound alike: "G" is harder and long, "D" is short
        self.assertEqual("Dame schlägt {[[ ɡʰˈeː ]]*3.2} sieben.", joined["queen-takes-g-7"])
        self.assertEqual("{[[ ɡʰˈeː ]]*3.2}-Bauer schlägt {F} fünf.", joined["g-takes-f-5"])
        self.assertEqual("Umwandlung in Dame.", joined["promote-queen"])
        self.assertEqual("König, {Hah} zwei.", joined["king-h-2"])
        self.assertEqual("König schlägt {Hah} zwei.", joined["king-takes-h-2"])
        self.assertNotIn("e-takes-g-5", joined)
        self.assertNotIn("pawn-e-4", joined)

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


class JoinedClipTest(unittest.TestCase):
    """PicoTalker plays one clip for a whole move when the speaker has it."""

    def _talker(self, voice):
        import picotalker

        return picotalker.PicoTalker("de:" + voice, 1.0, asyncio.Queue())

    def _spoken(self, voice, parts):
        talker = self._talker(voice)
        asyncio.run(talker.talk(parts))
        spoken = []
        while not talker.sound_queue.empty():
            spoken.append(Path(talker.sound_queue.get_nowait()).name)
        return spoken

    def setUp(self):
        import os

        self._cwd = os.getcwd()
        os.chdir(REPO)  # voice paths are relative to the program folder
        self.addCleanup(os.chdir, self._cwd)

    def test_a_move_is_one_clip(self):
        self.assertEqual(["knight-f-3.ogg"], self._spoken("thorsten", ["knight.ogg", "f.ogg", "3.ogg"]))
        self.assertEqual(["e-4.ogg"], self._spoken("thorsten", ["e.ogg", "4.ogg"]))

    def test_capture_check_and_promotion(self):
        self.assertEqual(
            ["queen-takes-d-8.ogg", "check.ogg"],
            self._spoken("thorsten", ["queen.ogg", "takes.ogg", "d.ogg", "8.ogg", "check.ogg"]),
        )
        self.assertEqual(
            ["e-takes-d-8.ogg", "promote-queen.ogg"],
            self._spoken("thorsten", ["e.ogg", "takes.ogg", "d.ogg", "8.ogg", "promote.ogg", "queen.ogg"]),
        )

    def test_a_move_that_names_the_start_keeps_its_parts(self):
        self.assertEqual(
            ["knight.ogg", "b.ogg", "d-7.ogg"], self._spoken("thorsten", ["knight.ogg", "b.ogg", "d.ogg", "7.ogg"])
        )

    def test_tutor_parts_use_the_same_joined_clips(self):
        self.assertEqual(
            ["picotutor_hintmove.ogg", "knight-takes-f-7.ogg"],
            self._spoken("thorsten", ["picotutor_hintmove.ogg", "t_knight.ogg", "t_takes.ogg", "t_f.ogg", "t_7.ogg"]),
        )

    def test_other_speakers_keep_their_parts(self):
        parts = ["knight.ogg", "f.ogg", "3.ogg"]
        self.assertEqual(parts, self._spoken("christina", parts))
        self.assertEqual(set(), self._talker("christina").joined_clips)


class CastlingVariantTest(unittest.TestCase):
    """The setting castling-voice chooses between "Rochade" and "Roschade"."""

    def setUp(self):
        import os

        import picotalker

        self.picotalker = picotalker
        cwd = os.getcwd()
        os.chdir(REPO)  # voice paths are relative to the program folder
        self.addCleanup(os.chdir, cwd)
        self.addCleanup(setattr, picotalker.PicoTalker, "variant", picotalker.PicoTalker.variant)

    def _spoken(self, voice, parts):
        talker = self.picotalker.PicoTalker("de:" + voice, 1.0, asyncio.Queue())
        asyncio.run(talker.talk(parts))
        spoken = []
        while not talker.sound_queue.empty():
            spoken.append(Path(talker.sound_queue.get_nowait()).name)
        return spoken

    def test_the_default_is_rochade(self):
        self.assertIn(self.picotalker.PicoTalker.variant, ("", "rochade"))
        self.assertEqual(["castlekingside.ogg"], self._spoken("thorsten", ["castlekingside.ogg"]))
        self.picotalker.PicoTalker.variant = "rochade"
        self.assertEqual(["castlequeenside.ogg"], self._spoken("thorsten", ["castlequeenside.ogg"]))

    def test_roschade_is_spoken_when_chosen(self):
        self.picotalker.PicoTalker.variant = "roschade"
        self.assertEqual(
            ["castlekingside_roschade.ogg", "check.ogg"], self._spoken("thorsten", ["castlekingside.ogg", "check.ogg"])
        )
        self.assertEqual(["t_castlequeenside_roschade.ogg"], self._spoken("thorsten", ["t_castlequeenside.ogg"]))
        # whole moves are not affected
        self.assertEqual(["knight-f-3.ogg"], self._spoken("thorsten", ["knight.ogg", "f.ogg", "3.ogg"]))

    def test_a_speaker_without_the_clip_keeps_its_own(self):
        self.picotalker.PicoTalker.variant = "roschade"
        self.assertEqual(["castlekingside.ogg"], self._spoken("christina", ["castlekingside.ogg"]))

    def test_a_speaker_that_is_not_there_says_nothing(self):
        self.picotalker.PicoTalker.variant = "roschade"
        talker = self.picotalker.PicoTalker("de:nobody", 1.0, asyncio.Queue())
        self.assertEqual(set(), talker.joined_clips)  # and not what lies in the program folder
        self.assertEqual(["castlekingside.ogg"], talker.with_variant(["castlekingside.ogg"]))
        self.assertFalse(asyncio.run(talker.talk(["castlekingside.ogg"])))

    def test_the_setting_is_offered_with_rochade_as_default(self):
        configuration = (REPO / "configuration.py").read_text(encoding="utf-8")
        self.assertIn('"--castling-voice"', configuration)
        self.assertIn('choices=["rochade", "roschade"]', configuration)
        self.assertIn('default="rochade"', configuration)
        self.assertIn("args.castling_voice", (REPO / "picochess.py").read_text(encoding="utf-8"))

    def test_both_pronunciations_are_stressed_on_the_second_syllable(self):
        texts = make_voice.read_texts(VOICE / "texts.txt")
        for name in ("castlekingside", "castlequeenside", "t_castlekingside", "t_castlequeenside"):
            self.assertIn("rɔxˈɑːdə", texts[name])
            self.assertIn("rɔʃˈɑːdə", texts[name + "_roschade"])


class LongerLetterTest(unittest.TestCase):
    """The letter of the square is spoken longer inside a fluent sentence."""

    class _Voice:
        """Speaks like the speech program, one sound per letter."""

        class config:
            phoneme_id_map = {"^": [1], "$": [2], "_": [0], " ": [3], **{c: [ord(c)] for c in "abcdefghx-."}}

        def phonemize(self, text):
            return [list(text.lower())]

    def test_only_the_sounds_in_curly_brackets_are_longer(self):
        ids, lengths = make_voice.sound_lengths(self._Voice(), "ab {ce} f.", 1.7)
        self.assertEqual(len(ids), len(lengths))
        longer = [chr(sound) for sound, length in zip(ids, lengths) if length == 1.7 and sound != 0]
        self.assertEqual(["c", "e"], longer)
        self.assertEqual([1, 0, ord("a"), 0], ids[:4])
        self.assertEqual(2, ids[-1])
        self.assertEqual({1.0, 1.7}, set(lengths))

    def test_two_parts_and_a_part_at_the_start(self):
        ids, lengths = make_voice.sound_lengths(self._Voice(), "{c}-bx {f} a.", 2.0)
        longer = [chr(sound) for sound, length in zip(ids, lengths) if length == 2.0 and sound != 0]
        self.assertEqual(["c", "f"], longer)

    def test_the_breath_of_h_is_held_longer_than_its_vowel(self):
        # "Hah" and "A" sound alike: the breath tells them apart
        ids, lengths = make_voice.sound_lengths(self._Voice(), "x {ha} e.", 2.4)
        self.assertEqual(5.0, lengths[ids.index(ord("h"))])
        self.assertEqual(2.4, lengths[ids.index(ord("a"))])
        _ids, plain = make_voice.sound_lengths(self._Voice(), "x ha e.", 2.4)
        self.assertEqual({1.0}, set(plain))

    def test_a_plosive_keeps_its_length(self):
        # a held "d" is heard as "g": only the vowel of "De" is spoken longer
        ids, lengths = make_voice.sound_lengths(self._Voice(), "x {de} a.", 2.4)
        self.assertEqual(["e"], [chr(sound) for sound, length in zip(ids, lengths) if length == 2.4 and sound != 0])
        self.assertEqual(1.0, lengths[ids.index(ord("d"))])
        self.assertEqual(1.0, lengths[ids.index(ord("d")) + 1])  # and the pad after it

    def test_a_part_may_have_a_length_of_its_own(self):
        ids, lengths = make_voice.sound_lengths(self._Voice(), "{c*3.2}-bx {fe*1.5} a.", 2.4)
        self.assertEqual(3.2, lengths[ids.index(ord("c"))])
        self.assertEqual(1.5, lengths[ids.index(ord("f"))])
        self.assertEqual(1.5, lengths[ids.index(ord("e"))])
        self.assertEqual(1.0, lengths[ids.index(ord("a"))])
        self.assertEqual("c-bx fe a.", make_voice.without_brackets("{c*3.2}-bx {fe*1.5} a."))

    def test_a_text_without_brackets_keeps_its_lengths(self):
        _ids, lengths = make_voice.sound_lengths(self._Voice(), "ab cd.", 1.7)
        self.assertEqual({1.0}, set(lengths))

    def test_the_letter_of_every_whole_move_is_marked(self):
        joined = make_voice.joined_texts(make_voice.read_texts(VOICE / "texts.txt"))
        for name, text in joined.items():
            marked = text.count("{")
            if name.startswith("promote-"):
                self.assertEqual(0, marked, name)
            elif len(name.split("-")) == 4 and name.split("-")[1] == "takes" and len(name.split("-")[0]) == 1:
                self.assertEqual(2, marked, name)  # the pawn's file and the square
            else:
                self.assertEqual(1, marked, name)
        self.assertGreater(make_voice.LETTER_LENGTH, 1.0)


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

    def test_the_lead_in_is_cut_at_its_pause(self):
        import numpy

        rate = 22050
        word = 0.5 * numpy.sin(numpy.arange(rate // 4) / 4.0)
        first = 0.5 * numpy.sin(numpy.arange(rate // 2) / 6.0)
        second = 0.5 * numpy.sin(numpy.arange(rate // 5) / 7.0)
        pause, later_pause = numpy.zeros(rate // 12), numpy.zeros(rate // 6)
        # silence, lead-in, pause, speech with a later and longer pause in it (as before a "t" or "d")
        spoken = numpy.concatenate([numpy.zeros(6000), word, pause, first, later_pause, second, numpy.zeros(2000)])
        kept = make_voice.after_lead_in(spoken, rate)
        expected = len(first) + len(later_pause) + len(second) + 2000
        self.assertLess(abs(len(kept) - expected), rate * 0.03)
        with self.assertRaises(ValueError):
            make_voice.after_lead_in(numpy.concatenate([numpy.zeros(6000), word, first]), rate)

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

    def test_the_speaker_of_the_own_moves_does_it_when_there_is_no_other(self):
        talker = self._talker(str(VOICE))
        talker.user_picotalker, talker.computer_picotalker = talker.computer_picotalker, None
        self._show(talker, "K20_lichess_challenge")
        talker.talk.assert_awaited_once_with(["lichess_challenge.ogg"])

    def test_other_texts_and_a_switched_off_voice_say_nothing(self):
        talker = self._talker(str(VOICE))
        self._show(talker, "K20_okpico")
        talker.talk.assert_not_awaited()
        silent = self._talker(None)
        self._show(silent, "K20_lichess_challenge")
        silent.talk.assert_not_awaited()
        silent.computer_picotalker = None  # no speaker at all
        self._show(silent, "K20_lichess_challenge")
        silent.talk.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
