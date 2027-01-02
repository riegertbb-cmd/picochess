# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# License: GPL-3.0-or-later (see LICENSE)
"""Fork: the announcements of this fork for speakers without clips of their own."""

import asyncio
import types
import unittest
from pathlib import Path

from picotalker import FORK_VOICES, PicoTalkerDisplay

REPO = Path(__file__).resolve().parents[1]
LANGUAGES = ("en", "es", "fr", "it", "nl")


def table(folder: Path) -> set:
    lines = (folder / "texts.txt").read_text(encoding="utf-8").splitlines()
    return {line.split("=")[0].strip() for line in lines if line.startswith(("lichess_", "trainer_", "control_"))}


class ForkVoicesTest(unittest.TestCase):
    def test_every_language_has_everything_that_is_spoken(self):
        wanted = table(REPO / "talker" / "voices" / "de" / "thorsten")
        self.assertEqual(27, len(wanted))
        for language in LANGUAGES:
            folder = REPO / FORK_VOICES / language
            with self.subTest(language):
                self.assertEqual(wanted, table(folder))
                self.assertEqual(wanted, {clip.stem for clip in folder.glob("*.ogg")})

    def test_there_is_no_german_folder(self):
        self.assertFalse((REPO / FORK_VOICES / "de").exists())

    def say(self, speaker: str, clip: str, low_time: bool = False):
        spoken, queued = [], []

        async def talk(sounds):
            spoken.extend(sounds)

        async def run():
            queue = asyncio.Queue()
            talker = types.SimpleNamespace(voice_path=f"talker/voices/{speaker}", sound_queue=queue)
            display = types.SimpleNamespace(computer_picotalker=talker, user_picotalker=None,
                                            low_time=low_time, talk=talk, BEEPER=PicoTalkerDisplay.BEEPER)
            await PicoTalkerDisplay.talk_if_recorded(display, clip)
            while not queue.empty():
                queued.append(queue.get_nowait())

        asyncio.run(run())
        return spoken, queued

    def test_a_speaker_without_the_clip_gets_the_one_of_the_language(self):
        spoken, queued = self.say("fr/christina", "trainer_steht.ogg")
        self.assertEqual([], spoken)
        self.assertEqual([str(Path(FORK_VOICES, "fr", "trainer_steht.ogg"))], queued)

    def test_the_own_clip_of_a_speaker_comes_first(self):
        self.assertEqual((["trainer_steht.ogg"], []), self.say("de/thorsten", "trainer_steht.ogg"))

    def test_german_speakers_without_it_stay_silent(self):
        self.assertEqual(([], []), self.say("de/christina", "trainer_steht.ogg"))

    def test_the_speaker_that_only_beeps_does_not_speak(self):
        self.assertEqual(([], []), self.say("en/beeper", "trainer_steht.ogg"))

    def test_nothing_under_time_pressure(self):
        self.assertEqual(([], []), self.say("nl/henri", "trainer_steht.ogg", low_time=True))

    def test_the_folders_are_no_speakers(self):
        self.assertNotIn("voices", Path(FORK_VOICES).parts[1:])


if __name__ == "__main__":
    unittest.main()
