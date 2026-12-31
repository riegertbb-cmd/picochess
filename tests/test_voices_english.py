# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# License: GPL-3.0-or-later (see LICENSE)
"""Fork: the free English speakers "clara" and "kristin", and the calculated tones."""

import re
import sys
import unittest
from pathlib import Path

from configobj import ConfigObj  # type: ignore

from picotalker import FORK_VOICES, PicoTalkerDisplay

REPO = Path(__file__).resolve().parents[1]
ENGLISH = REPO / "talker" / "voices" / "en"
BEEPER = ENGLISH / "beeper"

sys.path.insert(0, str(REPO / "build"))
try:
    import make_tones  # type: ignore[import-not-found]
    import make_voice  # type: ignore[import-not-found]
finally:
    sys.path.pop(0)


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
        self.assertEqual(820, len(joined))
        self.assertEqual("Knight, {F} three.", joined["knight-f-3"])
        self.assertEqual("Queen takes {[[ ˈeɪ ]]} one.", joined["queen-takes-a-1"])
        self.assertEqual("{E} takes {D} five.", joined["e-takes-d-5"])
        self.assertEqual("Becomes a Queen.", joined["promote-queen"])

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
        self.assertEqual(set(make_tones.TONES), {path.stem for path in BEEPER.glob("*.ogg")})


if __name__ == "__main__":
    unittest.main()
