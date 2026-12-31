# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# License: GPL-3.0-or-later (see LICENSE)
"""Fork: a speaker who is gone does not silence PicoChess, and the menus show the speakers that are there."""

import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import speakers
from picotalker import PicoTalker
from web.menu_translate import SUPPORTED_LANGUAGES, get_menu_catalog

REPO = Path(__file__).resolve().parents[1]


class InFolder(unittest.TestCase):
    """A program folder with a few speakers."""

    THERE: tuple[str, ...] = ("en/al", "en/beeper", "en/clara", "de/thorsten", "fr/marie")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        for speaker in self.THERE:
            self.add(speaker, "ok", "check")
        Path("voices-example.ini").write_text((REPO / "voices-example.ini").read_text(encoding="utf-8"), encoding="utf-8")

    @staticmethod
    def add(speaker: str, *clips: str) -> None:
        folder = Path("talker", "voices", speaker)
        folder.mkdir(parents=True, exist_ok=True)
        for clip in clips:
            (folder / f"{clip}.ogg").write_bytes(b"OggS")

    @staticmethod
    def spoken(voice: str, *parts: str) -> list[str]:
        async def run():
            talker = PicoTalker(voice, 1.0, asyncio.Queue())
            await talker.talk([f"{part}.ogg" for part in parts])
            return [talker.sound_queue.get_nowait() for _ in range(talker.sound_queue.qsize())]

        return asyncio.run(run())


class NeverSilentTest(InFolder):
    def test_the_chosen_speaker_speaks(self):
        self.assertEqual(["talker/voices/en/al/ok.ogg"], self.spoken("en:al", "ok"))

    def test_the_free_speaker_of_the_language_stands_in(self):
        self.assertEqual(["talker/voices/en/clara/ok.ogg"], self.spoken("en:christina", "ok"))
        self.assertEqual(["talker/voices/de/thorsten/ok.ogg"], self.spoken("de:christina", "ok"))

    def test_any_speaker_of_the_language_comes_before_another_language(self):
        self.assertEqual("fr/marie", speakers.choose("fr", "christina"))

    def test_english_when_nobody_speaks_the_language(self):
        self.assertEqual("en/clara", speakers.choose("es", "christina"))

    def test_an_empty_folder_is_no_speaker(self):
        self.add("en/empty")
        self.assertEqual("en/clara", speakers.choose("en", "empty"))
        self.assertNotIn("empty", speakers.names("en"))

    def test_who_wants_no_speech_gets_none(self):
        self.assertEqual([], self.spoken("en:mute", "ok"))
        self.assertEqual([], self.spoken("None", "ok"))
        for clip in Path("talker/voices/en/beeper").iterdir():
            clip.unlink()
        self.assertEqual([], self.spoken("en:beeper", "ok"))

    def test_a_setting_without_a_language_still_speaks(self):
        self.assertEqual(["talker/voices/en/al/ok.ogg"], self.spoken("al", "ok"))
        self.assertEqual(["talker/voices/en/clara/ok.ogg"], self.spoken("nonsense", "ok"))

    def test_a_name_never_leads_out_of_the_folder(self):
        self.assertEqual("en/clara", speakers.choose("en", "../de/thorsten"))
        self.assertEqual("en/clara", speakers.choose("..", "voices"))

    def test_nothing_there_at_all(self):
        with patch.object(speakers, "VOICES", Path("nowhere")):
            self.assertIsNone(speakers.choose("en", "al"))
            self.assertEqual("en:al", speakers.resolve("en:al"))
            self.assertEqual([], self.spoken("en:al", "ok"))
            self.assertEqual([], speakers.menu().keys())

    def test_an_announcement_the_speaker_does_not_have(self):
        self.add("en/clara", "position_setup")
        self.assertEqual(["talker/voices/en/clara/position_setup.ogg"], self.spoken("en:al", "position_setup"))
        self.assertEqual([], self.spoken("en:beeper", "position_setup"))
        self.assertEqual([], self.spoken("fr:marie", "position_setup"))
        # one voice for one announcement: a missing part is left out, as before
        self.assertEqual(["talker/voices/en/al/ok.ogg"], self.spoken("en:al", "position_setup", "ok"))

    def test_settings_name_who_really_speaks(self):
        self.assertEqual("en:clara", speakers.resolve("en:christina"))
        for nobody in (None, "", "None", "mute"):
            self.assertEqual(nobody, speakers.resolve(nobody))

        import server

        self.assertEqual(("en", "clara"), server._speaking_voice({"computer-voice": "en:gone"}, "computer-voice"))
        self.assertEqual(("", "mute"), server._speaking_voice({}, "user-voice"))


class ClockMenuTest(InFolder):
    def test_an_old_list_is_completed_and_cleared(self):
        Path("talker/voices/voices.ini").write_text(
            "[de]\n[[thorsten]]\nsmall = thors\nmedium = T\nlarge = T\n"
            "[en]\n[[christina]]\nsmall = c\nmedium = c\nlarge = c\n[[al]]\nsmall = Al!\nmedium = Al!\nlarge = Al!\n"
            "[xx]\n[[al]]\nsmall = c\nmedium = c\nlarge = c\n", encoding="utf-8")
        menu = speakers.menu()
        self.assertEqual(["de", "en", "fr"], menu.keys())  # the order of the user first
        self.assertEqual(["al", "clara"], menu["en"].keys())
        self.assertEqual("Al!", menu["en"]["al"]["small"])
        self.assertEqual("Clara", menu["en"]["clara"]["large"])

    def test_without_or_with_a_broken_list(self):
        for content in (None, "[en\nnonsense", "en = al\n[de]\nthorsten = 1"):
            if content:
                Path("talker/voices/voices.ini").write_text(content, encoding="utf-8")
            with self.subTest(content):
                menu = speakers.menu()
                self.assertEqual({"en", "de", "fr"}, set(menu.keys()))
                self.assertEqual("Thorsten", menu["de"]["thorsten"]["large"])

    def test_names_of_added_speakers_fit_the_clocks(self):
        self.add("en/a_very_long_näme", "ok")
        entry = speakers.menu()["en"]["a_very_long_näme"]
        for size, most in (("small", 6), ("medium", 8), ("large", 11)):
            self.assertLessEqual(len(entry[size]), most)
            self.assertTrue(entry[size].isascii())


class AddedByTheUserTest(InFolder):
    def test_only_speakers_that_are_not_ours(self):
        self.add("en/uncle", "ok")
        self.assertEqual(["uncle"], speakers.added("en"))
        self.assertEqual([], speakers.added("de"))

    def test_a_broken_list_of_licences_does_no_harm(self):
        with patch.object(speakers.licenses, "components", side_effect=ValueError):
            self.assertEqual([], speakers.added("en"))

    def test_the_note_is_there_in_all_languages(self):
        notes = {language: get_menu_catalog(language).get("system.voices_added") for language in SUPPORTED_LANGUAGES}
        self.assertEqual(6, len(set(notes.values())), json.dumps(notes))
        for note in notes.values():
            self.assertTrue(note and note.startswith("* "))


class RepositoryTest(unittest.TestCase):
    """What is delivered, and the hooks in the files of the original program."""

    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(REPO)

    def test_a_free_speaker_is_the_default(self):
        for ini in REPO.glob("picochess.ini.example-*"):
            with self.subTest(ini.name):
                self.assertRegex(ini.read_text(encoding="utf-8"), r"(?m)^computer-voice = en:clara$")
        for language, name in speakers.FREE.items():
            self.assertEqual(name, speakers.choose(language, "nobody").split("/")[1])

    def test_every_speaker_of_the_repository_is_known(self):
        # speakers that somebody has added to a working copy do not matter here
        for language, name in [*speakers.FREE.items(), ("en", "kristin")]:
            self.assertNotIn(name, speakers.added(language))
        self.assertNotIn("beeper", speakers.added("en"))

    def test_hooks(self):
        for file, *hooks in (
            ("picotalker.py", r"speakers\.choose\(localisation_id, voice_name\)", r"self\._folder_for\(parts, "),
            ("dgt/menu.py", r"voices_conf = speakers\.menu\(\)", r"speakers\.resolve\(user_voice\)",
             r"speakers\.resolve\(comp_voice\)"),
            ("server.py", r"speakers\.names\(lang\)", r"speakers\.added\(lang\)",
             r'_speaking_voice\(config, "computer-voice"\)', r'_speaking_voice\(config, "user-voice"\)'),
            ("web/picoweb/templates/clock.html", r"system\.voices_added", r"spName\.textContent"),
        ):
            text = (REPO / file).read_text(encoding="utf-8")
            for hook in hooks:
                self.assertTrue(re.search(hook, text), f"{file}: {hook}")


if __name__ == "__main__":
    unittest.main()
