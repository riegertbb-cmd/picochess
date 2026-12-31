# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# License: GPL-3.0-or-later (see LICENSE)
"""Fork: the free English speakers "clara" and "kristin", and the calculated tones."""

import asyncio
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import chess
from configobj import ConfigObj  # type: ignore

from announcements import CHOICES
from picotalker import FORK_VOICES, PicoTalker, PicoTalkerDisplay

REPO = Path(__file__).resolve().parents[1]
ENGLISH = REPO / "talker" / "voices" / "en"
BEEPER = ENGLISH / "beeper"

sys.path.insert(0, str(REPO / "build"))
try:
    import make_tones  # type: ignore[import-not-found]
    import make_voice  # type: ignore[import-not-found]
finally:
    sys.path.pop(0)


class WeakWordTest(unittest.TestCase):
    """English says "to" in another way when a word follows: the place of the cut is found all the same."""

    class _Voice:
        def phonemize(self, text):
            return [list(re.sub("to$", "tuu", text.lower()))]

    def test_the_end_of_the_weak_word_counts(self):
        sounds = list("nait to ef.")
        self.assertEqual(7, make_voice.after_sounds_of(self._Voice(), sounds, "nait to "))

    def test_another_word_is_an_error(self):
        with self.assertRaises(ValueError):
            make_voice.after_sounds_of(self._Voice(), list("nait at ef."), "nait to ")


class ClaraVoiceTest(unittest.TestCase):
    NAME, RECORDINGS = "clara", "LJ Speech"

    def setUp(self):
        self.folder = ENGLISH / self.NAME
        self.texts = make_voice.read_texts(self.folder / "texts.txt")

    def test_it_says_everything_that_thorsten_says(self):
        german = make_voice.read_texts(REPO / "talker" / "voices" / "de" / "thorsten" / "texts.txt")
        self.assertEqual({name for name in german if not name.endswith("_roschade")}, set(self.texts))

    def test_every_text_has_its_clip(self):
        joined = make_voice.joined_texts(self.texts, "en")
        self.assertEqual({*self.texts, *joined, make_voice.TONE_CLIP}, {path.stem for path in self.folder.glob("*.ogg")})

    def test_whole_moves_in_english(self):
        joined = make_voice.joined_texts(self.texts, "en")
        self.assertEqual(1355, len(joined))
        self.assertEqual("Knight, {F} three.", joined["knight-f-3"])
        self.assertEqual("Pawn, {[[ ˈeɪ ]]} four.", joined["pawn-a-4"])
        self.assertEqual("<Knight from {G} one> to {E} four.", joined["knight-from-g-1"])
        self.assertEqual("<Queen takes the rook> on {E} four.", joined["queen-takes-the-rook"])
        self.assertEqual("<{E} pawn takes knight,> {E} four.", joined["e-pawn-takes-knight"])
        self.assertEqual("Knight takes the pawn <on {F} three.>", joined["on-f-3"])
        self.assertEqual("<To resign, put the king> on {E} four.", joined["resign-king"])
        self.assertEqual("Becomes a Queen.", joined["promote-queen"])

    def test_the_names_and_the_loudness_are_those_of_thorsten(self):
        """movespeech.py asks every speaker for the same clips, and those of one sentence have to be equally loud."""
        german = make_voice.read_texts(REPO / "talker" / "voices" / "de" / "thorsten" / "texts.txt")
        joined = make_voice.joined_texts(self.texts, "en")
        self.assertEqual(set(make_voice.joined_texts(german)), set(joined))
        for name in joined:
            gain = PicoTalkerDisplay._read_replaygain_track_gain(str(self.folder / f"{name}.ogg"))
            self.assertEqual(make_voice.JOINED_GAIN, gain, name)

    def test_a_capture_is_one_sentence(self):
        cwd = os.getcwd()
        os.chdir(REPO)  # voice paths are relative to the program folder
        self.addCleanup(os.chdir, cwd)
        board = chess.Board("4k3/8/8/8/8/5r2/8/3QK3 w - - 0 1")
        board.push_san("Qxf3")
        talker = PicoTalker(f"en:{self.NAME}", 1.0, asyncio.Queue())
        self.assertTrue(asyncio.run(talker.talk(PicoTalkerDisplay.say_last_move(board))))
        self.assertEqual(
            tuple(f"talker/voices/en/{self.NAME}/{clip}.ogg" for clip in ("queen-takes-the-rook", "on-f-3")),
            talker.sound_queue.get_nowait(),
        )

    def test_the_notices_of_this_fork_are_the_same_everywhere(self):
        for name, text in make_voice.read_texts(REPO / FORK_VOICES / "en" / "texts.txt").items():
            self.assertEqual(text, self.texts[name])

    def test_a_phonetic_spelling_is_no_lead_in(self):
        self.assertEqual(("", "[[ ˈeɪ ]]."), make_voice.split_lead_in("[[ ˈeɪ ]]."))
        self.assertEqual(("and,", "[[ ˈeɪ ]]!"), make_voice.split_lead_in("[and,] [[ ˈeɪ ]]!"))

    def test_menu_and_origin(self):
        self.assertIn(self.NAME, ConfigObj(str(REPO / "voices-example.ini"))["en"])
        readme = (self.folder / "README.md").read_text(encoding="utf-8")
        for word in ("GPL-3.0-or-later", "public domain", "MODEL_CARD", self.RECORDINGS, "Trained from scratch"):
            self.assertIn(word, readme)


class KristinVoiceTest(ClaraVoiceTest):
    NAME, RECORDINGS = "kristin", "LibriVox"


class EvenLevelTest(unittest.TestCase):
    RATE = 22050

    def setUp(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy is only needed to make clips")
        time = numpy.arange(self.RATE) / self.RATE
        self.speech = 0.1 * numpy.sin(2 * numpy.pi * 200 * time)

    def test_a_clip_with_a_high_peak_becomes_as_loud_as_the_others(self):
        self.speech[5000:5030] *= 8
        self.assertLess(make_voice.spoken_level(self.speech, self.RATE), -20)
        louder = make_voice.even_level(self.speech, self.RATE)
        self.assertEqual(len(self.speech), len(louder))
        self.assertAlmostEqual(make_voice.EVEN_DB, make_voice.spoken_level(louder, self.RATE), delta=0.3)
        self.assertLessEqual(abs(louder).max(), 10 ** (make_voice.PEAK_LIMIT_DB / 20) + 1e-9)

    def test_a_loud_clip_stays_as_it_is(self):
        loud = self.speech * 2.5
        self.assertIs(loud, make_voice.even_level(loud, self.RATE))


class ClipsTest(unittest.TestCase):
    def test_all_are_ogg_vorbis_with_a_loudness_tag(self):
        for path in [clip for name in ("clara", "kristin", "beeper") for clip in (ENGLISH / name).glob("*.ogg")]:
            data = path.read_bytes()
            self.assertTrue(data.startswith(b"OggS") and b"\x01vorbis" in data[:64], path.name)
            self.assertIsNotNone(PicoTalkerDisplay._read_replaygain_track_gain(str(path)), path.name)
            self.assertLess(len(data), 120_000, path.name)


class TonesTest(unittest.TestCase):
    def test_every_tone_that_is_asked_for_is_calculated(self):
        source = (REPO / "picotalker.py").read_text(encoding="utf-8")
        wanted = set(re.findall(r'talk\(\["(\w+)\.ogg"\], self\.BEEPER\)', source))
        self.assertGreater(len(wanted), 5)
        self.assertEqual(set(), wanted - set(make_tones.TONES))

    def test_every_tone_has_every_sound(self):
        files = {make_tones.file_name(name, sound) for name in make_tones.TONES for sound in make_tones.SOUNDS}
        self.assertEqual(files, {path.name for path in BEEPER.glob("*.ogg")})
        self.assertEqual(make_tones.SOUNDS, CHOICES["tones"][1])

    def test_the_sound_belongs_to_the_tones_only(self):
        said = []
        for speaker in ("en:beeper", "de:thorsten", "en:clara"):
            talker = PicoTalker(speaker, 1.0, asyncio.Queue())
            with patch.object(PicoTalker, "tones", "marimba"), patch.object(PicoTalker, "variant", "roschade"):
                said += talker.with_variant(["new_game.ogg", "castlekingside.ogg"])
        self.assertEqual(["new_game_marimba.ogg", "castlekingside.ogg"], said[:2])
        self.assertEqual(["new_game.ogg", "castlekingside_roschade.ogg"], said[2:4])
        self.assertEqual("new_game.ogg", said[4])


if __name__ == "__main__":
    unittest.main()
