# Copyright (C) 2027 riegertbb-cmd and PicoChess contributors.
# This file is part of PicoChess and is licensed under the GNU General Public
# License, version 3 or (at your option) any later version. See LICENSE.

"""Several recordings of the same words: takes.py and what the talker makes of it."""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chess

from movespeech import Style
from picotalker import PicoTalker, PicoTalkerDisplay
from takes import Takes, is_further_take

ROOT = Path(__file__).resolve().parents[1]


class TakesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def add(self, *names):
        for name in names:
            Path(self.folder, name).touch()

    def heard(self, name="check.ogg", times=60):
        takes = Takes()
        return [takes.pick(f"{self.folder}/{name}").rpartition("/")[2] for _ in range(times)]

    def test_one_recording_stays_as_it_is(self):
        self.add("check.ogg", "checkmate.ogg", "checkmate.2.ogg", "check_small.ogg", "check-2.ogg")
        self.assertEqual({"check.ogg"}, set(self.heard()))

    def test_all_are_heard_and_none_twice_in_a_row(self):
        self.add("check.ogg", "check.2.ogg", "check.3.ogg", "check.12.ogg")
        heard = self.heard(times=200)
        self.assertEqual({"check.ogg", "check.2.ogg", "check.3.ogg", "check.12.ogg"}, set(heard))
        self.assertTrue(all(one != other for one, other in zip(heard, heard[1:])))

    def test_two_take_turns(self):
        self.add("on-f-3.ogg", "on-f-3.2.ogg")
        heard = self.heard("on-f-3.ogg")
        self.assertEqual(1, len(set(heard[::2])))
        self.assertEqual(1, len(set(heard[1::2])))

    def test_new_files_count_at_once(self):
        takes = Takes()
        file = f"{self.folder}/check.ogg"
        self.add("check.ogg")
        self.assertEqual(file, takes.pick(file))
        self.add("check.2.ogg")
        os.utime(self.folder, ns=(1, 1))  # a coarse clock of the file system would hide the change in a test this fast
        self.assertEqual(2, len({takes.pick(file) for _ in range(2)}))
        Path(self.folder, "check.2.ogg").unlink()
        os.utime(self.folder, ns=(2, 2))
        self.assertEqual({file}, {takes.pick(file) for _ in range(4)})

    def test_a_folder_that_is_gone(self):
        self.assertEqual("nowhere/check.ogg", Takes().pick("nowhere/check.ogg"))

    def test_no_clip_of_a_speaker_is_taken_for_another_recording(self):
        for folder in Path(ROOT, "talker").rglob("*"):
            if folder.is_dir():
                names = {path.name for path in folder.glob("*.ogg")}
                for name in filter(is_further_take, names):
                    self.assertIn(name.rsplit(".", 2)[0] + ".ogg", names, folder)


class TalkerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.speaker = Path(folder.name, "de", "somebody")
        self.speaker.mkdir(parents=True)
        for name in ("check", "check.2", "castlekingside", "castlekingside_small", "castlekingside_small.2"):
            (self.speaker / f"{name}.ogg").touch()
        for name in ("queen-takes-the-rook", "on-f-3", "on-f-3.2", "f_uwin1", "f_uwin1.2", "f_uwin2"):
            (self.speaker / f"{name}.ogg").touch()
        with patch("picotalker.speakers.choose", return_value="de/thorsten"):
            self.talker = PicoTalker("de:somebody", 1.0, asyncio.Queue())
        self.talker.voice_path = str(self.speaker)
        self.talker.joined_clips = self.talker._find_joined_clips()
        for name, value in (("takes", Takes()), ("style", Style()), ("variant", "")):
            change = patch.object(PicoTalker, name, value)
            change.start()
            self.addCleanup(change.stop)

    async def said(self, sounds):
        self.assertTrue(await self.talker.talk(sounds))
        heard = []
        while not self.talker.sound_queue.empty():
            part = self.talker.sound_queue.get_nowait()
            heard.append(tuple(Path(one).stem for one in part) if isinstance(part, tuple) else Path(part).stem)
        return heard

    async def test_a_word_and_a_variant(self):
        self.assertEqual({"check", "check.2"}, {(await self.said(["check.ogg"]))[0] for _ in range(2)})
        PicoTalker.variant = "small"
        said = {(await self.said(["castlekingside.ogg"]))[0] for _ in range(2)}
        self.assertEqual({"castlekingside_small", "castlekingside_small.2"}, said)

    async def test_the_parts_of_a_sentence(self):
        game = chess.Board("4k3/8/8/8/8/5r2/8/3QK3 w - - 0 1")
        game.push_uci("d1f3")
        said = {(await self.said(PicoTalkerDisplay.say_last_move(game)))[0] for _ in range(2)}
        self.assertEqual({("queen-takes-the-rook", "on-f-3"), ("queen-takes-the-rook", "on-f-3.2")}, said)

    async def test_the_remarks_are_counted_without_them(self):
        display = PicoTalkerDisplay.__new__(PicoTalkerDisplay)
        display.computer_picotalker = self.talker
        self.assertEqual(2, display.calc_no_group_comments("f_uwin"))


if __name__ == "__main__":
    unittest.main()
