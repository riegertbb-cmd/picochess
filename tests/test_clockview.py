# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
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

"""Tests of the chess clock on the display: what it shows, its commands, tones, lever and page."""

import asyncio
import json
import os
import struct
import shutil
import subprocess
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import chess
import tornado.httpclient
import tornado.testing
import tornado.web
import tornado.websocket

from appliance import web as appliance_web
from chessclock.core import ChessClock, Phase
from chessclock.presets import preset
from chessclock.service import ClockService
from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Period, Side, simple
from clockview import make_sounds, sounds
from clockview.controller import PLAYING, ClockController, Preferences
from clockview.rocker import Rocker
from clockview.sounds import Player, Ticker, Warnings
from clockview.view import dial_seconds, display_wait_ns, format_overtime, format_time, side_at, suits_analog, view_of
from clockview.web import handlers
from twoplayers.feed import Feed
from twoplayers.table import Host
from web.menu_translate import SUPPORTED_LANGUAGES, get_menu_source_map

ROOT = Path(__file__).resolve().parents[1]
S = NS_PER_SECOND
TENTH = S // 10
W, B = Side.WHITE, Side.BLACK
#: Factory settings of the look of the clock.
FACE = {"face": "digital", "gong": "gong3", "digits": False, "tick": True, "red": True, "tick_delay": 100}
FACE.update(board="write", remind=False)
H = 3600


class FakePlayer(Player):
    def __init__(self):
        super().__init__()
        self.played = []

    def play(self, tone, volume):
        self.played.append(tone)


class FormatTest(unittest.TestCase):
    def test_times(self):
        cases = {
            0: "0:00",
            1: "0.1",
            TENTH: "0.1",
            9 * S + 4 * TENTH: "9.4",
            9 * S + 9 * TENTH: "9.9",
            9 * S + 9 * TENTH + 1: "0:10",
            10 * S: "0:10",
            10 * S + 1: "0:11",
            180 * S: "3:00",
            3599 * S + 1: "1:00:00",
            3600 * S: "1:00:00",
            7385 * S: "2:03:05",
        }
        for ns, text in cases.items():
            self.assertEqual(format_time(ns), text, ns)
        self.assertEqual(format_overtime(72 * S + 5), "+1:12")

    def test_the_wait_ends_exactly_when_the_text_changes(self):
        """Walk a clock down and compare: before the wait ends the text is the
        same, at its end it may change, and it never changes unannounced."""
        for settings in (simple(Method.TIME, 12), ClockSettings((Period(Method.US_DELAY, 3, 2),), freeze=False)):
            clock = ChessClock(settings)
            clock.start(0)
            now = 0
            for _ in range(300):
                before = view_of(clock.snapshot(now), True, "en")["sides"]
                wait = display_wait_ns(clock.snapshot(now))
                self.assertGreater(wait, 0)
                self.assertEqual(view_of(clock.snapshot(now + wait - 1), True, "en")["sides"], before, now)
                now += wait
                if now > 20 * S:
                    break

    def test_no_wait_while_the_clock_stands(self):
        self.assertIsNone(display_wait_ns(ChessClock(simple(Method.TIME, 60)).snapshot(0)))

    def test_positions(self):
        self.assertEqual((side_at("left", True), side_at("right", True)), (W, B))
        self.assertEqual((side_at("left", False), side_at("right", False)), (B, W))
        with self.assertRaises(ValueError):
            side_at("middle", True)


class ViewTest(unittest.TestCase):
    def test_flags_periods_and_delay(self):
        clock = ChessClock(ClockSettings((Period(Method.TIME, 10), Period(Method.US_DELAY, 5, 3)), freeze=False))
        clock.start(0)
        view = view_of(clock.snapshot(12 * S), True, "de")
        left = view["sides"]["left"]
        self.assertEqual((left["flag"], left["period"], left["time"], left["delay"]), ("period", "2/2", "5.0", "1.0"))
        later = view_of(clock.snapshot(600 * S), True, "de")["sides"]["left"]
        self.assertEqual((later["flag"], later["expired"], later["time"]), ("fallen", True, "0:00"))
        self.assertTrue(later["over"].startswith("+"))

    def test_the_period_flag_goes_after_five_minutes(self):
        clock = ChessClock(ClockSettings((Period(Method.TIME, 10), Period(Method.TIME, 3600))))
        clock.start(0)
        self.assertEqual(view_of(clock.snapshot(309 * S), True, "en")["sides"]["left"]["flag"], "period")
        self.assertEqual(view_of(clock.snapshot(310 * S), True, "en")["sides"]["left"]["flag"], "")


class RockerTest(unittest.TestCase):
    def test_presses(self):
        rocker = Rocker()
        self.assertIsNone(rocker.levels(0, 1))  # where it stands at the start
        self.assertEqual(rocker.levels(1, 0), "right")
        self.assertIsNone(rocker.levels(1, 1))  # on its way
        self.assertIsNone(rocker.levels(1, 0))  # trembling is not a second press
        self.assertIsNone(rocker.levels(0, 0))  # a fault
        self.assertEqual(rocker.levels(0, 1), "left")

    def test_the_first_end_is_no_press_after_a_middle_position_either(self):
        rocker = Rocker()
        self.assertIsNone(rocker.levels(1, 1))
        self.assertIsNone(rocker.levels(0, 1))  # the cable was plugged in
        self.assertEqual(rocker.levels(1, 0), "right")


class WarningsTest(unittest.TestCase):
    def setUp(self):
        self.clock = ChessClock(simple(Method.TIME, 20))
        self.clock.start(0)
        self.warnings = Warnings()

    def _walk(self, moments, generation=0):
        return [self.warnings.check(self.clock.snapshot(int(m * S)), generation) for m in moments]

    def test_the_tones_of_the_dgt_3000(self):
        self.assertEqual(
            self._walk([0, 9.9, 10.001, 14.9, 15.001, 16.001, 17.001, 18.001, 19.001, 19.5]),
            [None, None, "warn", None, "tick", "tick", "tick", "tick", "tick", None],
        )

    def test_a_late_wake_up_sounds_once(self):
        self.assertEqual(self._walk([0, 18.5, 18.6]), [None, "tick", None])

    def test_what_was_passed_before_the_move_is_not_made_up_for(self):
        self.assertEqual(self._walk([17, 17.5, 18.001]), [None, None, "tick"])

    def test_a_correction_starts_anew(self):
        self._walk([0, 9])
        self.clock.pause(11 * S)
        self.clock.add_time(11 * S, W, -3 * S)
        self.clock.resume(12 * S)
        self.assertEqual(self._walk([12, 13.001], generation=1), [None, "tick"])

    def test_the_wait(self):
        self.assertEqual(Warnings.wait_ns(self.clock.snapshot(0)), 10 * S)
        self.assertEqual(Warnings.wait_ns(self.clock.snapshot(int(10.5 * S))), int(4.5 * S))
        self.assertIsNone(Warnings.wait_ns(self.clock.snapshot(int(19.5 * S))))
        self.clock.pause(1)
        self.assertIsNone(Warnings.wait_ns(self.clock.snapshot(2)))


class ControllerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000 * S
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.player = FakePlayer()

    def _controller(self, settings=None):
        service = ClockService(ChessClock(settings or simple(Method.FISCHER, 180, bonus=2)), now_ns=lambda: self.now)
        preferences = Preferences(Path(self.folder.name) / "view.json")
        return ClockController(service, preferences, self.player, "de")

    def _side(self, controller, side):
        return controller.service.snapshot().side(side)

    async def test_the_player_who_taps_first_is_black(self):
        controller = self._controller()
        controller.command({"cmd": "tap", "at": "left"})
        self.assertFalse(controller.preferences.white_left)
        snapshot = controller.service.snapshot()
        self.assertEqual((snapshot.phase, snapshot.turn), (Phase.RUNNING, W))
        self.assertEqual(controller.view()["sides"]["right"]["color"], "white")
        self.now += 10 * S
        controller.command({"cmd": "tap", "at": "left"})  # not on the move
        self.assertEqual(controller.service.snapshot().turn, W)
        controller.command({"cmd": "tap", "at": "right"})
        self.assertEqual(controller.service.snapshot().turn, B)
        await controller.close()

    async def test_with_different_times_the_colours_stay(self):
        controller = self._controller()
        controller.command({"cmd": "own", "method": "time", "white": 1, "black": 5})
        controller.command({"cmd": "tap", "at": "left"})
        self.assertTrue(controller.preferences.white_left)
        self.assertEqual(controller.service.snapshot().turn, W)
        self.assertEqual(self._side(controller, B).main_ns, 300 * S)
        await controller.close()

    async def test_a_press_that_was_on_its_way_is_given_back(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        self.now += 10 * S
        controller.command({"cmd": "tap", "at": "left", "age_ms": 200})
        self.assertEqual(self._side(controller, W).used_ns, 10 * S - 200_000_000)
        self.now += 10 * S
        controller.command({"cmd": "tap", "at": "right", "age_ms": 1e99})  # no more than half a second
        self.assertEqual(self._side(controller, B).used_ns, 10 * S + 200_000_000 - 500_000_000)
        await controller.close()

    async def test_pause_corrections_and_new_game(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        controller.command({"cmd": "swap"})  # not while it runs
        self.assertTrue(controller.preferences.white_left)
        self.assertTrue(controller.in_use())
        controller.command({"cmd": "pause"})
        controller.command({"cmd": "time", "at": "right", "seconds": 60})
        controller.command({"cmd": "moves", "at": "left", "step": 1})
        controller.command({"cmd": "moves", "at": "right", "step": -1})
        controller.command({"cmd": "turn", "at": "right"})
        self.assertEqual(self._side(controller, B).main_ns, 242 * S)
        self.assertEqual((self._side(controller, W).moves, self._side(controller, B).moves), (1, 0))
        self.assertEqual(controller.service.snapshot().turn, B)
        controller.command({"cmd": "resume"})
        controller.command({"cmd": "again"})
        self.assertEqual(controller.service.snapshot().phase, Phase.IDLE)
        self.assertFalse(controller.in_use())
        controller.command({"cmd": "preset", "key": "dgt-10"})
        self.assertEqual(controller.service.snapshot().settings, preset("dgt-10").settings)
        controller.command({"cmd": "swap"})
        self.assertFalse(controller.preferences.white_left)
        await controller.close()

    async def test_nonsense_is_refused_and_changes_nothing(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        controller.command({"cmd": "pause"})
        before = controller.service.clock.to_dict(self.now)
        for message in (
            None, [], "start", {}, {"cmd": 1}, {"cmd": "tell"}, {"cmd": "_do_start"}, {"cmd": "tap"},
            {"cmd": "tap", "at": "up"}, {"cmd": "tap", "at": "left", "age_ms": "1"},
            {"cmd": "tap", "at": "left", "age_ms": float("nan")}, {"cmd": "preset", "key": "x"},
            {"cmd": "preset", "key": []}, {"cmd": "own", "method": "x", "white": 1, "black": 1},
            {"cmd": "own", "method": "time", "white": 0, "black": 1},
            {"cmd": "own", "method": "time", "white": 1.5, "black": 1},
            {"cmd": "time", "at": "left", "seconds": 10**12}, {"cmd": "time", "at": "left", "seconds": True},
            {"cmd": "moves", "at": "left", "step": 2}, {"cmd": "sound", "mode": "loud"},
            {"cmd": "volume", "level": 4},
        ):  # fmt: skip
            with self.assertRaises(ValueError, msg=repr(message)):
                controller.command(message)
        self.assertEqual(controller.service.clock.to_dict(self.now), before)
        await controller.close()

    async def test_the_tones_follow_the_setting(self):
        settings = ClockSettings((Period(Method.TIME, 20), Period(Method.TIME, 20)), freeze=False)
        for mode, expected in (("off", []), ("flag", ["end"]), ("dgt", ["end", "end"])):
            self.player.played = []
            controller = self._controller(settings)
            controller.command({"cmd": "sound", "mode": mode})
            controller.command({"cmd": "start"})
            self.now += 21 * S  # the first period ends at 0.00
            controller.service._tell(controller.service.clock.poll(self.now))
            self.now += 40 * S  # the flag of White falls
            controller.service._tell(controller.service.clock.poll(self.now))
            self.assertEqual(self.player.played, expected, mode)
            await controller.close()

    async def test_warnings_sound_in_the_dgt_setting_only(self):
        for mode, expected in (("flag", []), ("dgt", ["warn"])):
            self.player.played = []
            controller = self._controller(simple(Method.TIME, 20))
            controller.command({"cmd": "sound", "mode": mode})
            controller.command({"cmd": "start"})
            controller._warn(controller.service.snapshot())
            self.now += 11 * S
            controller._warn(controller.service.snapshot())
            self.assertEqual(self.player.played, expected, mode)
            await controller.close()

    async def test_views_are_told_of_changes_and_of_the_running_time(self):
        service = ClockService(ChessClock(simple(Method.TIME, 3)))  # real time
        controller = ClockController(service, player=self.player)
        seen = []
        controller.subscribe(lambda state: seen.append((state["phase"], state["sides"]["left"]["time"])))
        controller.run()
        controller.command({"cmd": "start"})
        await asyncio.sleep(0.35)
        self.assertEqual(seen[:3], [("idle", "3.0"), ("running", "3.0"), ("running", "2.9")])
        count = len(seen)
        controller.command({"cmd": "pause"})
        await asyncio.sleep(0.3)
        self.assertEqual(len(seen), count + 1)  # nothing while it stands
        await controller.close()

    async def test_a_view_that_fails_does_not_stop_the_others(self):
        controller = self._controller()
        seen = []

        def broken(state):
            raise RuntimeError("broken")

        with self.assertLogs("clockview.controller", "ERROR"):
            controller.subscribe(broken)
            controller.subscribe(seen.append)
            controller.command({"cmd": "start"})
        self.assertEqual(seen[-1]["phase"], "running")
        controller.unsubscribe(broken)
        await controller.close()

    async def test_clock_and_view_settings_survive_a_restart(self):
        controller = ClockController.create(self.folder.name, "en")
        controller.command({"cmd": "tap", "at": "left"})
        controller.command({"cmd": "sound", "mode": "dgt"})
        controller.command({"cmd": "volume", "level": 3})
        await controller.close()
        again = ClockController.create(self.folder.name, "xx")
        self.assertEqual(again.language, "en")
        self.assertEqual(again.preferences.to_dict(), {"white_left": False, "sound": "dgt", "volume": 3, **FACE})
        self.assertEqual(again.service.snapshot().phase, Phase.PAUSED)
        self.assertTrue(again.view()["restored"])
        self.assertFalse(again.in_use())  # a game of before must not hold back updates for ever
        await again.close()

    async def test_a_clock_left_running_after_the_flag_does_not_hold_back_updates_for_ever(self):
        controller = self._controller(ClockSettings((Period(Method.TIME, 60),), freeze=False))
        controller.command({"cmd": "start"})
        self.now += 60 * S + 29 * 60 * S  # the players may still be there
        self.assertTrue(controller.in_use())
        self.now += 2 * 60 * S
        self.assertFalse(controller.in_use())
        controller.command({"cmd": "tap", "at": "left"})  # they are: the clock of Black runs
        self.assertTrue(controller.in_use())
        await controller.close()

    async def test_a_forgotten_pause_does_not_hold_back_updates_for_ever(self):
        controller = self._controller(simple(Method.TIME, 7200))
        controller.command({"cmd": "start"})
        self.now += 5400 * S  # a long think is a game
        self.assertTrue(controller.in_use())
        controller.command({"cmd": "pause"})
        self.now += 29 * 60 * S
        self.assertTrue(controller.in_use())
        controller.command({"cmd": "time", "at": "left", "seconds": 60})  # somebody is there
        self.now += 29 * 60 * S
        self.assertTrue(controller.in_use())
        self.now += 2 * 60 * S
        self.assertFalse(controller.in_use())
        await controller.close()

    async def test_a_tap_that_comes_late_does_not_count_for_the_next_move(self):
        controller = self._controller()
        seen = controller.view()["sides"]["left"]["seen"]
        controller.command({"cmd": "tap", "at": "right", "seen": controller.view()["sides"]["right"]["seen"]})
        controller.command({"cmd": "tap", "at": "left", "seen": seen})  # both tapped before the start
        self.assertEqual((controller.service.snapshot().turn, self._side(controller, W).moves), (W, 0))
        seen = controller.view()["sides"]["left"]["seen"]
        controller.command({"cmd": "tap", "at": "left", "seen": seen})
        # The answer may come before the page has drawn the move of the opponent.
        controller.command({"cmd": "tap", "at": "right", "seen": controller.view()["sides"]["right"]["seen"]})
        controller.command({"cmd": "tap", "at": "left", "seen": seen})  # the second tap of a double one
        self.assertEqual((controller.service.snapshot().turn, self._side(controller, W).moves), (W, 1))
        controller.command({"cmd": "tap", "at": "left", "seen": controller.view()["sides"]["left"]["seen"]})
        self.assertEqual((controller.service.snapshot().turn, self._side(controller, W).moves), (B, 2))
        await controller.close()

    async def test_a_press_of_the_opponent_does_not_make_a_tap_old(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        seen = controller.view()["sides"]["right"]["seen"]
        controller.command({"cmd": "tap", "at": "left"})
        controller.command({"cmd": "tap", "at": "right", "seen": seen})
        self.assertEqual(self._side(controller, B).moves, 1)
        await controller.close()

    async def test_many_changes_of_the_settings_are_written_together(self):
        controller = self._controller()
        written = []
        write = controller.preferences._write
        controller.preferences._write = lambda text: (written.append(text), write(text))
        for level in (1, 2, 3) * 50:
            controller.command({"cmd": "volume", "level": level})
        await controller.close()
        self.assertLessEqual(len(written), 2)
        again = Preferences(controller.preferences.path)
        again.load()
        self.assertEqual(again.volume, 3)

    async def test_a_refused_command_does_not_silence_a_tone(self):
        controller = self._controller(simple(Method.TIME, 20))
        controller.command({"cmd": "sound", "mode": "dgt"})
        controller.command({"cmd": "start"})
        controller._warn(controller.service.snapshot())
        self.now += 11 * S
        controller.command({"cmd": "resume"})  # it runs already
        controller._warn(controller.service.snapshot())
        self.assertEqual(self.player.played, ["warn"])
        await controller.close()

    async def test_unusable_view_settings_are_left_out(self):
        path = Path(self.folder.name) / "view.json"
        for text in (
            "",
            "[]",
            "{}",
            '{"white_left": 1, "sound": "off", "volume": 1}',
            '{"white_left": false, "sound": "off", "volume": 9}',
        ):
            path.write_text(text, encoding="utf-8")
            preferences = Preferences(path)
            with self.assertLogs("clockview.controller", "WARNING"):
                preferences.load()
            self.assertEqual(preferences.to_dict(), {"white_left": True, "sound": "flag", "volume": 2, **FACE}, text)

    async def test_the_choices(self):
        groups = self._controller().choices()
        self.assertEqual([group["name"] for group in groups], ["Blitz", "Schnellschach", "Turnier"])
        for item in (item for group in groups for item in group["presets"]):
            self.assertEqual(preset(item["key"]).dgt_number, item["dgt"])


class BoardTest(unittest.IsolatedAsyncioTestCase):
    """The electronic board works the clock (the rest is in test_twoplayers.py)."""

    START = chess.STARTING_BOARD_FEN
    AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"

    def setUp(self):
        self.now = 1000 * S
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        feed = Feed(lambda: self.now)
        patcher = patch("clockview.controller.board_feed", feed)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.feed = feed

        class Board(Host):
            why = ""

            def why_not(self):
                return self.why

            def placement(self):
                return feed.last()[0]

        self.host = Board()
        self.controller = self._controller()

    def _controller(self):
        controller = ClockController.create(self.folder.name, "de")
        controller.service._now_ns = lambda: self.now
        controller.player = FakePlayer()
        controller.table.host = self.host
        controller.service.reset(simple(Method.TIME, 300))
        controller.table.set_mode("switch")
        return controller

    def _shows(self, placement):
        self.feed.note(placement)
        self.now += S
        self.controller.table.takes_position(placement)

    def _turn(self):
        return self.controller.service.snapshot().turn

    async def test_a_game_with_board_taps_and_lever(self):
        controller = self.controller
        self._shows(self.START)
        views = []
        controller.subscribe(views.append)
        controller.command({"cmd": "start"})
        self.assertEqual(controller.view()["game"]["stage"], "playing")
        self.now += 2 * S
        controller.command({"cmd": "tap", "at": "left"})  # nothing has moved on the board
        self.assertEqual(self._turn(), W)
        self._shows(self.AFTER_E4)
        self.assertEqual(self._turn(), B)
        self.assertEqual(controller.service.snapshot().side(W).used_ns, 2 * S)  # the board took a second
        self.assertEqual(views[-1]["game"]["last"], ["e4"])
        # A press out of habit, of the player who has just moved, does nothing.
        controller.command({"cmd": "tap", "at": "left"})
        controller.rocker("left", self.now)
        self.assertEqual(self._turn(), B)
        # The lever without a move, twice: the clock goes on by hand.
        controller.rocker("right", self.now)
        self.assertEqual(self._turn(), B)
        self.now += 2 * S
        controller.table.look()
        self.assertEqual(controller.view()["game"]["notice"], "no_move")
        controller.rocker("right", self.now)
        self.assertEqual(self._turn(), W)
        self.assertTrue(controller.view()["game"]["by_hand"])
        controller.command({"cmd": "tap", "at": "left"})
        self.assertEqual(self._turn(), B)
        await controller.close()

    async def test_commands(self):
        controller = self.controller
        self._shows(self.START)
        controller.command({"cmd": "start"})
        self._shows(self.AFTER_E4)
        controller.command({"cmd": "names", "white": "Anna", "black": "Bert"})
        for wrong in (
            {"cmd": "board", "mode": "on"},
            {"cmd": "board"},
            {"cmd": "remind", "on": 1},
            {"cmd": "remind"},
            {"cmd": "names", "white": "Anna"},
            {"cmd": "names", "white": 3, "black": ""},
            {"cmd": "result", "result": "2-0"},
            {"cmd": "result", "result": []},
            {"cmd": "result"},
            {"cmd": "promote", "piece": "k"},
            {"cmd": "promote", "piece": None},
        ):
            with self.assertRaises(ValueError, msg=str(wrong)):
                controller.command(wrong)
        self.assertEqual(controller.service.snapshot().phase, Phase.RUNNING)
        controller.command({"cmd": "result", "result": "0-1"})
        state = controller.view()
        self.assertEqual((state["phase"], state["game"]["result"], state["game"]["white"]), ("paused", "0-1", "Anna"))
        self.assertEqual(state["game"]["moves"], ["e4"])
        controller.command({"cmd": "show"})
        controller.command({"cmd": "board", "mode": "write"})
        await controller.close()
        self.assertEqual(ClockController.create(self.folder.name, "de").view()["game"]["mode"], "write")
        self.assertIn("1. e4", (Path(self.folder.name) / "games" / "last_clock_game.pgn").read_text())
        self.assertFalse(PLAYING & {"board", "remind", "names", "result", "show"})

    async def test_which_commands_count_a_move_that_does_not_stand_long_yet(self):
        """Only those that stop the clock. A piece may be on its way when somebody sets the volume."""
        for command, counts in (
            ({"cmd": "volume", "level": 3}, False),
            ({"cmd": "sound", "mode": "never"}, False),
            ({"cmd": "names", "white": "Anna", "black": "Bert"}, False),
            ({"cmd": "tap", "at": "right"}, False),
            ({"cmd": "tap", "at": "left"}, False),
            ({"cmd": "result", "result": "3-0"}, False),
            ({"cmd": "board", "mode": "often"}, False),
            ({"cmd": "board", "mode": "switch"}, False),
            ({"cmd": "pause"}, True),
            ({"cmd": "result", "result": "1-0"}, True),
            ({"cmd": "board", "mode": "off"}, True),
        ):
            self.controller.command({"cmd": "again"})
            self.controller.command({"cmd": "board", "mode": "switch"})
            self._shows(self.START)
            self.controller.command({"cmd": "start"})
            self.now += 2 * S
            self.feed.note(self.AFTER_E4)
            self.now += S // 10
            try:
                self.controller.command(command)
            except ValueError:
                pass
            self.assertEqual(self.controller.table.game is not None and len(self.controller.table.game), counts, command)
            self.assertEqual(self._turn(), B if counts else W, command)
        await self.controller.close()

    async def test_without_a_board_nothing_changes(self):
        self.host.why = "no_board"
        self.controller.command({"cmd": "start"})
        self.controller.command({"cmd": "tap", "at": "left"})
        self.assertEqual(self._turn(), B)
        self.assertEqual(self.controller.view()["game"]["board"], "none")
        for command in ({"cmd": "names", "white": "A", "black": "B"}, {"cmd": "result", "result": "1-0"}):
            self.controller.command(command)
        self.controller.command({"cmd": "promote", "piece": "q"})
        self.assertEqual(self.controller.service.snapshot().phase, Phase.RUNNING)
        await self.controller.close()
        self.assertFalse((Path(self.folder.name) / "games").exists())

    async def test_an_unknown_setting(self):
        path = Path(self.folder.name) / "chessclock-view.json"
        preferences = Preferences(path)
        path.write_text(json.dumps({**preferences.to_dict(), "board": "often"}), encoding="utf-8")
        with self.assertLogs("clockview.controller", "WARNING"):
            preferences.load()
        self.assertEqual(preferences.board, "write")

    async def test_from_the_factory_the_players_press_the_clock(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        controller = ClockController.create(folder.name, "de")
        game = controller.view()["game"]
        self.assertEqual((controller.table.mode, game["mode"], game["remind"]), ("write", "write", False))
        controller.command({"cmd": "board", "mode": "switch"})
        controller.command({"cmd": "remind", "on": True})
        await controller.close()
        game = ClockController.create(folder.name, "de").view()["game"]
        self.assertEqual((game["mode"], game["remind"]), ("switch", True))


class PlayerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.log = os.path.join(self.folder.name, "log")

    def _program(self, name, body):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"#!/bin/sh\necho {name} $* >> {self.log}\n{body}\n")
        os.chmod(path, 0o755)
        return path

    async def _play(self, *commands):
        player = Player(commands)
        player.play("end", 1)
        await asyncio.wait(list(player._running))
        with open(self.log, encoding="utf-8") as handle:
            return handle.read().splitlines()

    async def test_sox_with_the_volume(self):
        lines = await self._play((self._program("play", "exit 0"), True), ("/nowhere", False))
        self.assertEqual(lines, [f"play -q {sounds.FOLDER / 'end.wav'} vol 0.2"])

    async def test_alsa_when_sox_is_missing_or_fails(self):
        other = self._program("aplay", "exit 0")
        for first in ("/nowhere/play", self._program("play", "exit 1")):
            lines = await self._play((first, True), (other, False))
            self.assertEqual(lines[-1], f"aplay -q {sounds.FOLDER / 'end.wav'}")

    async def test_a_player_that_hangs_is_stopped(self):
        """The other program is not asked: it would sound after the moment."""
        other = self._program("aplay", "exit 0")
        with patch.object(sounds, "PLAY_TIMEOUT", 0.2):
            with self.assertLogs("clockview.sounds", "WARNING"):
                lines = await asyncio.wait_for(
                    self._play((self._program("play", "exec sleep 30"), True), (other, False)), 5
                )
        self.assertEqual(len(lines), 1, lines)

    async def test_there_are_never_many_players(self):
        player = Player(((self._program("play", "exec sleep 30"), True),))
        for _ in range(300):
            player.play("tick", 1)
        self.assertEqual(len(player._running), sounds.MAX_AT_ONCE)
        await asyncio.sleep(0.2)
        for _ in range(300):
            player.play("end", 1)  # always sounds, and alone
        await asyncio.sleep(0.3)
        self.assertEqual(len(player._running), 1)
        with open(self.log, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        self.assertEqual([line.split("/")[-1].split(".")[0] for line in lines], ["tick"] * sounds.MAX_AT_ONCE + ["end"])
        await asyncio.wait_for(player.close(), 5)

    async def test_close_stops_what_plays(self):
        player = Player(((self._program("play", "exec sleep 30"), True),))
        player.play("end", 1)
        await asyncio.sleep(0.2)
        await asyncio.wait_for(player.close(), 5)
        self.assertFalse(player._running)


class DialTest(unittest.TestCase):
    """Where the hands of the classic clock stand."""

    def _dials(self, clock, ns):
        snapshot = clock.snapshot(ns)
        return tuple(dial_seconds(snapshot.settings, side, snapshot.side(side)) for side in Side)

    def test_which_settings_the_hands_can_show(self):
        for number in (1, 2, 3, 4, 5, 6, 7, 8, 9):
            self.assertTrue(suits_analog(preset(f"dgt-{number:02d}").settings), number)
        # A bonus or a delay.
        for number in (10, 13, 15, 22, 24):
            self.assertFalse(suits_analog(preset(f"dgt-{number:02d}").settings), number)
        self.assertFalse(suits_analog(ClockSettings((Period(Method.TIME, H, moves=40), Period(Method.TIME, H)))))

    def test_the_time_is_up_at_six(self):
        clock = ChessClock(simple(Method.TIME, (5 * 60, 90 * 60)))
        self.assertEqual(self._dials(clock, 0), (6 * H - 5 * 60, int(4.5 * H)))  # 5:55 and 4:30
        clock.start(0)
        self.assertEqual(self._dials(clock, 5 * 60 * S - 1)[0], 6 * H - 1)  # not yet 6 o'clock
        self.assertEqual(self._dials(clock, 5 * 60 * S)[0], 6 * H)

    def test_the_hands_go_on_after_the_flag(self):
        clock = ChessClock(simple(Method.TIME, 60))
        clock.start(0)
        self.assertEqual(self._dials(clock, 135 * S)[0], 6 * H + 75)

    def test_a_further_period_does_not_move_the_hands(self):
        clock = ChessClock(preset("dgt-07").settings)  # 2 h + 1 h
        clock.start(0)
        clock.press(30 * 60 * S, W)
        black_before = self._dials(clock, 30 * 60 * S)[1]
        clock.press(30 * 60 * S, B)
        end_of_white = 30 * 60 * S + 90 * 60 * S  # White has used 2 h
        self.assertEqual(self._dials(clock, end_of_white - S), (6 * H - 1, black_before))
        self.assertEqual(self._dials(clock, end_of_white), (6 * H, black_before))
        self.assertEqual(self._dials(clock, end_of_white + 60 * S), (6 * H + 60, black_before))
        self.assertEqual(self._dials(clock, end_of_white + H * S)[0], 7 * H)  # the next control

    def test_the_rest_of_a_period_turns_the_hands_back(self):
        clock = ChessClock(preset("dgt-08").settings)  # 2 h + 1 h + 30 min
        clock.start(0)
        first = 2 * H * S
        self.assertEqual(self._dials(clock, first - S)[0], 6 * H - 1)
        self.assertEqual(self._dials(clock, first)[0], 6 * H)  # the next hour is added: the hands stay
        self.assertEqual(self._dials(clock, first + H * S - S)[0], 7 * H - 1)
        self.assertEqual(self._dials(clock, first + H * S)[0], 7 * H - 1800)  # half an hour: turned back
        self.assertEqual(self._dials(clock, first + H * S + 1800 * S)[0], 7 * H)

        clock = ChessClock(preset("dgt-06").settings)  # 2 h + 30 min
        clock.start(0)
        self.assertEqual(self._dials(clock, first)[0], 6 * H - 1800)
        self.assertEqual(self._dials(clock, first + 1800 * S)[0], 6 * H)


class TickFileTest(unittest.TestCase):
    @staticmethod
    def _channels(name):
        with wave.open(str(sounds.FOLDER / f"{name}.wav")) as handle:
            channels, rate = handle.getnchannels(), handle.getframerate()
            data = handle.readframes(handle.getnframes())
        values = struct.unpack(f"<{len(data) // 2}h", data)
        return rate, [values[channel::channels] for channel in range(channels)]

    def test_each_tick_sounds_on_one_side_and_is_much_quieter_than_the_gong(self):
        gong = max(abs(value) for value in self._channels("gong3")[1][0])
        loud = []
        for level, factor in enumerate(sounds.VOLUMES, start=1):
            for number in range(1, len(make_sounds.STROKES) + 1):
                rate, (left, silent_right) = self._channels(f"tick-left-{number}-{level}")
                _, (silent_left, right) = self._channels(f"tick-right-{number}-{level}")
                self.assertEqual(rate, 48000)
                self.assertEqual((max(silent_right), max(silent_left)), (0, 0))
                self.assertEqual(left, right)
                self.assertLess(max(map(abs, left)), gong * factor / 4)  # the gong is played with the same factor
            loud.append(max(map(abs, left)))
        self.assertEqual(loud, sorted(set(loud)))  # the volume setting reaches the tick

    def test_the_files_are_those_of_the_script(self):
        names = []
        for number in range(1, len(make_sounds.STROKES) + 1):
            values = make_sounds.stroke(number)
            for name, channel in make_sounds.TICK_NAMES.items():
                for level, factor in enumerate(sounds.VOLUMES, start=1):
                    names.append(f"{name}-{number}-{level}")
                    made = make_sounds.clock_tick(values, channel, factor)
                    made = struct.unpack(f"<{len(made) // 2}h", made)
                    _, (left, right) = self._channels(names[-1])
                    self.assertEqual((len(left), len(right)), (len(made) // 2,) * 2)
                    for file, script in ((left, made[::2]), (right, made[1::2])):
                        # Another computer may round the last digit in another way.
                        self.assertLessEqual(max(abs(a - b) for a, b in zip(file, script)), 1, names[-1])
        self.assertEqual(sorted(names), sorted(path.stem for path in sounds.FOLDER.glob("tick-*.wav")))

    def test_the_strokes_differ_and_are_short(self):
        strokes = [make_sounds.stroke(number) for number in (1, 2, 3, 4)]
        self.assertEqual(len({tuple(values) for values in strokes}), 4)
        for values in strokes:
            after = int(make_sounds.TICK_RATE * 0.06)  # from here on only a faint ring of the case is left
            self.assertLess(max(abs(value) for index, value in enumerate(values) if index > after), 0.05)


class TickerTest(unittest.TestCase):
    def test_the_file_of_the_chosen_volume_is_played_unchanged(self):
        with patch.object(Player, "play") as play:
            for volume in (0, 1, 2, 3):
                ticker = Ticker()
                ticker._running.add("the tick before")  # type: ignore  # its program still runs
                ticker.play("tick-left", volume)
        self.assertEqual([call.args for call in play.call_args_list],
                         [("tick-left-1", 3), ("tick-left-1", 3), ("tick-left-2", 3), ("tick-left-3", 3)])  # fmt: skip


class HungPlayerTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_player_that_hangs_every_time_is_reported_once(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        script = Path(folder.name) / "hang"
        script.write_text("#!/bin/sh\nexec sleep 30\n", encoding="utf-8")
        script.chmod(0o755)
        player = Player(((str(script), False),))
        with patch.object(sounds, "PLAY_TIMEOUT", 0.05), self.assertLogs("clockview.sounds", "WARNING") as logs:
            for _ in range(3):
                player.play("tick-left-1-1", 1)
                await asyncio.wait(list(player._running))
        self.assertEqual(len(logs.records), 1)


class AnalogPageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script_of_the_clock_with_hands(self):
        folder = Path(__file__).parent
        page = folder.parent / "clockview" / "analog.html"
        dial = folder.parent / "web" / "picoweb" / "static" / "js" / "clock-dial.js"
        run = subprocess.run(
            ["node", str(folder / "analog_page_test.js"), str(page), str(dial)], capture_output=True, text=True, timeout=60
        )
        self.assertEqual(run.returncode, 0, run.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_a_new_connection_says_at_once_that_the_hands_are_being_set(self):
        folder = Path(__file__).parent
        page = folder.parent / "clockview" / "chessclock.html"
        run = subprocess.run(
            ["node", str(folder / "clock_page_test.js"), str(page)], capture_output=True, text=True, timeout=60
        )
        self.assertEqual(run.returncode, 0, run.stderr)


class AnalogControllerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000 * S
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.player = FakePlayer()

    def _controller(self, settings=None, face="analog"):
        service = ClockService(ChessClock(settings or simple(Method.TIME, 60)), now_ns=lambda: self.now)
        controller = ClockController(service, Preferences(Path(self.folder.name) / "view.json"), self.player, "de")
        controller.command({"cmd": "face", "face": face})
        return controller

    def _times(self, controller):
        return tuple(side.main_ns // S for side in controller.service.snapshot().sides)

    async def test_with_a_bonus_the_clock_is_digital(self):
        controller = self._controller(preset("dgt-10").settings)
        self.assertEqual((controller.view()["face"], controller.view()["face_chosen"]), ("digital", "analog"))
        controller.command({"cmd": "preset", "key": "dgt-01"})
        self.assertEqual(controller.view()["face"], "analog")
        await controller.close()

    async def test_setting_the_hands_before_the_start(self):
        controller = self._controller()
        controller.command({"cmd": "hands", "at": "left", "minutes": 90})
        self.assertEqual(self._times(controller), (90 * 60, 60))
        controller.command({"cmd": "hands", "at": "right", "minutes": 5})
        self.assertEqual(self._times(controller), (90 * 60, 5 * 60))
        controller.command({"cmd": "equal", "at": "right"})
        self.assertEqual(self._times(controller), (5 * 60, 5 * 60))
        controller.command({"cmd": "hands", "at": "right", "minutes": 30, "both": True})
        self.assertEqual(self._times(controller), (30 * 60, 30 * 60))
        self.assertEqual(controller.service.snapshot().phase, Phase.IDLE)
        await controller.close()

    async def test_a_touch_that_changes_nothing_keeps_the_further_periods(self):
        controller = self._controller(preset("dgt-07").settings)
        controller.command({"cmd": "hands", "at": "left", "minutes": 120})
        controller.command({"cmd": "equal", "at": "left"})
        self.assertEqual(controller.service.snapshot().settings, preset("dgt-07").settings)
        controller.command({"cmd": "hands", "at": "left", "minutes": 119})
        self.assertEqual(len(controller.service.snapshot().settings.periods), 1)
        await controller.close()

    async def test_the_hands_are_locked_while_the_clock_runs(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        self.now += 10 * S
        for message in ({"cmd": "hands", "at": "left", "minutes": 5}, {"cmd": "equal", "at": "left"}):
            controller.command(message)
        self.assertEqual(self._times(controller), (50, 60))
        controller.command({"cmd": "pause"})
        controller.command({"cmd": "hands", "at": "right", "minutes": 3})
        self.assertEqual(self._times(controller), (50, 180))
        controller.command({"cmd": "equal", "at": "left"})
        self.assertEqual(self._times(controller), (50, 50))
        await controller.close()

    async def test_time_takes_a_fallen_flag_back(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        self.now += 90 * S
        controller.command({"cmd": "pause"})
        self.assertEqual(controller.view()["sides"]["left"]["flag"], "fallen")
        controller.command({"cmd": "hands", "at": "left", "minutes": 2})
        self.assertEqual(controller.view()["sides"]["left"]["flag"], "")
        await controller.close()

    async def test_a_change_by_minutes_is_exactly_that(self):
        controller = self._controller(simple(Method.TIME, 5 * 60))
        controller.command({"cmd": "hands", "at": "left", "by": 1})  # before the start
        self.assertEqual(self._times(controller), (6 * 60, 5 * 60))
        controller.command({"cmd": "start"})
        self.now += 90 * S + S // 2  # 4:29.5 left
        controller.command({"cmd": "pause"})

        def left():
            return controller.service.snapshot().sides[Side.WHITE].main_ns

        before = 6 * 60 * S - (90 * S + S // 2)
        controller.command({"cmd": "hands", "at": "left", "by": 1})
        self.assertEqual(left(), before + 60 * S)
        controller.command({"cmd": "hands", "at": "left", "by": -1})
        controller.command({"cmd": "hands", "at": "left", "by": -1})  # two quick taps both count
        self.assertEqual(left(), before - 60 * S)
        controller.command({"cmd": "hands", "at": "left", "by": -600})  # down to one minute
        self.assertEqual(left(), 60 * S)
        controller.command({"cmd": "hands", "at": "left", "by": 600})
        self.assertEqual(left(), 600 * 60 * S)
        controller.command({"cmd": "time", "at": "left", "seconds": 90})  # beyond the hands' limit
        controller.command({"cmd": "hands", "at": "left", "by": 1})
        self.assertEqual(left(), (600 * 60 + 90) * S)  # "+1" does not take time away
        controller.command({"cmd": "time", "at": "left", "seconds": -3600})
        for message in ({"cmd": "hands", "at": "left", "by": 1.0}, {"cmd": "hands", "at": "left", "by": 601},
                        {"cmd": "hands", "at": "left", "by": 1, "both": True},
                        {"cmd": "hands", "at": "left", "by": 1, "minutes": 1}):  # fmt: skip
            with self.assertRaises(ValueError, msg=repr(message)):
                controller.command(message)
        await controller.close()

    async def test_after_the_flag_the_change_counts_from_zero(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        self.now += 21 * 60 * S  # twenty minutes over
        controller.command({"cmd": "pause"})
        side = controller.view()["sides"]["left"]
        self.assertEqual((side["dial"], side["over_s"], side["left_s"]), (6 * H + 1200, 1200, 0))
        controller.command({"cmd": "hands", "at": "left", "by": 25})
        side = controller.view()["sides"]["left"]
        self.assertEqual((side["dial"], side["over_s"], side["flag"]), (6 * H - 25 * 60, 0, ""))
        await controller.close()

    async def test_a_time_that_is_up_is_not_handed_on(self):
        controller = self._controller()
        controller.command({"cmd": "start"})
        self.now += 90 * S
        controller.command({"cmd": "pause"})
        controller.command({"cmd": "equal", "at": "left"})
        self.assertEqual(self._times(controller), (0, 60))
        await controller.close()

    async def test_the_hands_leave_a_setting_without_hands_alone(self):
        controller = self._controller(preset("dgt-10").settings)  # chosen on another device meanwhile
        for message in ({"cmd": "hands", "at": "left", "minutes": 7}, {"cmd": "hands", "at": "left", "by": 1}):
            controller.command(message)
        self.assertEqual(controller.service.snapshot().settings, preset("dgt-10").settings)
        await controller.close()

    async def test_the_list_says_which_times_the_hands_can_show(self):
        controller = self._controller()
        items = [item for group in controller.choices() for item in group["presets"]]
        self.assertEqual({item["key"] for item in items if item["analog"]},
                         {f"dgt-{number:02d}" for number in range(1, 10)}
                         | {f"pico-time-{minutes}" for minutes in (1, 3, 15, 30, 90)})  # fmt: skip
        for item in items:
            self.assertEqual(item["analog"], suits_analog(preset(item["key"]).settings), item["key"])
        await controller.close()

    async def test_listen_gives_the_tone_of_the_clock_on_the_display(self):
        controller = self._controller()
        controller.command({"cmd": "try_sound"})
        controller.command({"cmd": "face", "face": "digital"})
        controller.command({"cmd": "try_sound"})
        controller.command({"cmd": "face", "face": "analog"})
        controller.command({"cmd": "gong", "mode": "off"})
        controller.command({"cmd": "try_sound"})
        self.assertEqual(self.player.played, ["gong3", "end", "end"])
        await controller.close()

    async def test_hands_without_figures_are_sent_once_a_second(self):
        clock = ChessClock(simple(Method.TIME, 8))
        clock.start(0)
        snapshot = clock.snapshot(S // 4)
        self.assertEqual(display_wait_ns(snapshot), S // 20)  # to the next tenth
        self.assertEqual(display_wait_ns(snapshot, tenths=False), 3 * S // 4)

    async def test_the_lever_of_the_case_works_the_clock_with_hands(self):
        """The same presses give the same clock, whichever look is on the
        display."""
        runs = []
        for face in ("analog", "digital"):
            self.now = 1000 * S
            controller = self._controller(simple(Method.TIME, 60), face)
            rocker = Rocker()
            seen = []

            def flip(left, right):
                position = rocker.levels(left, right)
                if position is not None:
                    controller.lever(position)
                snapshot = controller.service.snapshot()
                seen.append((snapshot.phase, snapshot.turn, self._times(controller),
                             controller.preferences.white_left))  # fmt: skip

            flip(0, 1)  # where the lever rests when PicoChess starts: not a press
            self.assertEqual(seen[-1][0], Phase.IDLE)
            flip(1, 0)  # the right end goes down: that player is Black, White's clock runs
            self.assertEqual(seen[-1][:2], (Phase.RUNNING, Side.WHITE))
            self.assertTrue(controller.preferences.white_left)  # White sits on the left
            self.now += 10 * S
            flip(0, 1)  # White has moved
            self.assertEqual((seen[-1][1], seen[-1][2]), (Side.BLACK, (50, 60)))
            self.now += 5 * S
            flip(1, 0)
            self.assertEqual((seen[-1][1], seen[-1][2]), (Side.WHITE, (50, 55)))
            controller.command({"cmd": "pause"})
            self.now += 30 * S
            flip(0, 1)  # nothing happens in a pause
            self.assertEqual((seen[-1][0], seen[-1][2]), (Phase.PAUSED, (50, 55)))
            controller.command({"cmd": "resume"})
            self.now += 51 * S  # White's time is up
            controller.service._tell(controller.service.clock.poll(self.now))
            flip(1, 0)
            self.assertEqual(controller.view()["sides"]["left"]["flag"], "fallen")
            runs.append(seen)
            await controller.close()
        self.assertEqual(runs[0], runs[1])

    async def test_the_gong_and_no_warnings(self):
        controller = self._controller()
        controller.command({"cmd": "sound", "mode": "dgt"})  # of the digital clock only
        controller.command({"cmd": "gong", "mode": "gong2"})
        controller.run()
        controller.command({"cmd": "start"})
        for seconds in (50, 5, 3, 2, 2, 1, 60):
            self.now += seconds * S
            controller.service._tell(controller.service.clock.poll(self.now))
            controller._warn(controller.service.snapshot())
        self.assertEqual(self.player.played, ["gong2"])
        controller.command({"cmd": "tap", "at": "left"})
        self.now += 61 * S  # the second flag: no gong
        controller.service._tell(controller.service.clock.poll(self.now))
        self.assertEqual(self.player.played, ["gong2"])
        await controller.close()

    def _to(self, controller, seconds):
        self.now += int(seconds * S)
        controller.service._tell(controller.service.clock.poll(self.now))
        controller._tick(controller.service.snapshot())

    async def test_a_control_is_no_end_no_gong_and_no_red(self):
        controller = self._controller(ClockSettings((Period(Method.TIME, 60), Period(Method.TIME, 120))))
        controller.command({"cmd": "start"})
        self._to(controller, 61)
        self.assertEqual(self.player.played, [])
        self.assertEqual(controller.view()["sides"]["left"]["flag"], "period")  # and the clock runs on
        self.assertEqual(controller.view()["phase"], "running")
        ticker = controller.ticker = FakePlayer()
        self._to(controller, 1)
        self._to(controller, 1)
        self.assertEqual(ticker.played, ["tick-left-3", "tick-left-4"])  # it goes on ticking after a control
        self._to(controller, 118)
        self.assertEqual(self.player.played, ["gong3"])  # now the time is up
        self.assertEqual(controller.view()["sides"]["left"]["flag"], "fallen")
        await controller.close()

    async def test_the_gong_can_be_switched_off(self):
        controller = self._controller()
        controller.command({"cmd": "gong", "mode": "off"})
        controller.command({"cmd": "start"})
        self._to(controller, 61)
        self.assertEqual(self.player.played, [])
        await controller.close()

    async def test_a_tick_each_second_from_the_side_of_the_running_clock(self):
        ticker = FakePlayer()
        controller = self._controller()
        controller.ticker = ticker
        controller.command({"cmd": "start"})  # white runs, on the left
        self._to(controller, 0)
        self.assertEqual(ticker.played, [])
        for _ in range(3):
            self._to(controller, 1)
            self._to(controller, 0)  # woken twice within one second: one tick
        self.assertEqual(ticker.played, ["tick-left-2", "tick-left-3", "tick-left-4"])
        controller.command({"cmd": "tap", "at": "left"})
        self._to(controller, 0)
        self._to(controller, 1)
        self.assertEqual(ticker.played[3:], ["tick-right-2"])
        controller.command({"cmd": "pause"})
        self._to(controller, 5)
        self.assertEqual(len(ticker.played), 4)
        controller.command({"cmd": "resume"})
        self._to(controller, 0)
        self._to(controller, 100)  # the time is up: the gong, and no tick any more
        self._to(controller, 1)
        self.assertEqual((len(ticker.played), self.player.played), (4, ["gong3"]))
        await controller.close()

    async def test_fast_changes_keep_the_started_second_of_each_side(self):
        ticker = FakePlayer()
        controller = self._controller()
        controller.ticker = ticker
        controller.command({"cmd": "start"})
        self._to(controller, 0)

        def press(at):
            controller.command({"cmd": "tap", "at": at})
            self._to(controller, 0)

        self._to(controller, 0.7)  # white has used 0.7 s
        press("left")
        self._to(controller, 0.7)  # black as well
        press("right")
        self._to(controller, 0.299)
        self.assertEqual(ticker.played, [])  # no tick at a change, and none before a second is full
        self._to(controller, 0.001)
        self.assertEqual(ticker.played, ["tick-left-2"])
        press("left")
        self._to(controller, 0.299)
        self.assertEqual(len(ticker.played), 1)
        self._to(controller, 0.001)
        self.assertEqual(ticker.played, ["tick-left-2", "tick-right-2"])
        sides = controller.service.snapshot().sides
        self.assertEqual([side.main_ns for side in sides], [59 * S, 59 * S])  # nothing was rounded away
        # A tap counts from the moment of the touch: that fills the second of the other side at once.
        self._to(controller, 0.99)  # black has 10 ms left of this second
        press("right")
        self.assertEqual(len(ticker.played), 2)
        self.now += 50 * S // 1000
        controller.command({"cmd": "tap", "at": "left", "age_ms": 20})
        self._to(controller, 0)
        self.assertEqual(ticker.played[2:], ["tick-right-3"])
        del ticker.played[2:]
        # Away and back again before the clock was looked at: no tick for a second of before.
        self._to(controller, 0.5)
        controller.command({"cmd": "tap", "at": "right"})
        controller.command({"cmd": "tap", "at": "left"})
        self._to(controller, 0)
        self.assertEqual(len(ticker.played), 2)
        await controller.close()

    async def test_the_delay_of_the_star_is_set_and_kept(self):
        controller = self._controller()
        self.assertEqual(controller.view()["tick_delay"], 100)
        controller.command({"cmd": "tick_delay", "ms": 180})
        for wrong in (-1, 301, 1.5, "100", True):
            with self.assertRaises(ValueError, msg=repr(wrong)):
                controller.command({"cmd": "tick_delay", "ms": wrong})
        self.assertNotIn("tick_delay", PLAYING)
        await controller.close()
        preferences = Preferences(Path(self.folder.name) / "view.json")
        preferences.load()
        self.assertEqual(preferences.tick_delay, 180)

    async def test_the_tick_goes_to_the_seat_and_can_be_switched_off(self):
        ticker = FakePlayer()
        controller = self._controller()
        controller.ticker = ticker
        controller.preferences.white_left = False  # white sits on the right
        controller.command({"cmd": "start"})
        self._to(controller, 0)
        self._to(controller, 1)
        controller.command({"cmd": "tick", "on": False})
        self._to(controller, 1)
        self.assertEqual(ticker.played, ["tick-right-2"])
        controller.command({"cmd": "tick", "on": True})
        controller.command({"cmd": "face", "face": "digital"})
        self._to(controller, 1)
        self._to(controller, 1)
        self.assertEqual(ticker.played, ["tick-right-2"])  # the digital clock does not tick
        await controller.close()

    async def test_the_running_clock_ticks_by_itself(self):
        ticker = FakePlayer()
        service = ClockService(ChessClock(simple(Method.TIME, 60)))
        preferences = Preferences(Path(self.folder.name) / "view.json")
        controller = ClockController(service, preferences, self.player, "de", ticker)
        controller.command({"cmd": "face", "face": "analog"})
        controller.run()
        controller.command({"cmd": "start"})
        await asyncio.sleep(2.4)
        controller.command({"cmd": "pause"})
        self.assertIn(len(ticker.played), (2, 3))
        await controller.close()

    async def test_the_look_is_kept_and_nonsense_refused(self):
        controller = self._controller()
        controller.command({"cmd": "digits", "on": True})
        controller.command({"cmd": "tick", "on": False})
        controller.command({"cmd": "red", "on": False})
        controller.command({"cmd": "gong", "mode": "gong3"})
        controller.command({"cmd": "try_sound", "tone": "gong1"})
        controller.command({"cmd": "try_sound", "tone": "gong2"})  # takes the place of the first
        self.assertEqual(self.player.played, ["gong1", "gong2"])
        for message in (
            {"cmd": "face", "face": "sand"}, {"cmd": "gong", "mode": True}, {"cmd": "digits", "on": 1}, {"cmd": "tick", "on": "0"},
            {"cmd": "red", "on": None},
            {"cmd": "try_sound", "tone": "../x"},
            {"cmd": "hands", "at": "left", "minutes": 0}, {"cmd": "hands", "at": "left", "minutes": 601},
            {"cmd": "hands", "at": "left", "minutes": 1.5}, {"cmd": "hands", "at": "up", "minutes": 1},
            {"cmd": "hands", "at": "left", "minutes": 1, "both": 1}, {"cmd": "equal"},
        ):  # fmt: skip
            with self.assertRaises(ValueError, msg=repr(message)):
                controller.command(message)
        await controller.close()
        preferences = Preferences(Path(self.folder.name) / "view.json")
        preferences.load()
        self.assertEqual((preferences.face, preferences.gong, preferences.digits), ("analog", "gong3", True))
        self.assertEqual((preferences.tick, preferences.red), (False, False))

    async def test_a_file_of_before_keeps_its_settings(self):
        path = Path(self.folder.name) / "old.json"
        path.write_text('{"white_left": false, "sound": "dgt", "volume": 1}', encoding="utf-8")
        preferences = Preferences(path)
        preferences.load()
        self.assertEqual(preferences.to_dict(), {"white_left": False, "sound": "dgt", "volume": 1, **FACE})

    async def test_these_commands_need_the_password_from_other_devices(self):
        self.assertFalse(PLAYING & {"hands", "equal", "face", "gong", "digits", "tick", "red", "tick_delay"})


class SoundFilesTest(unittest.TestCase):
    def test_the_files_are_what_the_script_makes(self):
        for name, (frequency, seconds) in make_sounds.TONES.items():
            with wave.open(str(sounds.FOLDER / f"{name}.wav"), "rb") as handle:
                self.assertEqual((handle.getnchannels(), handle.getsampwidth(), handle.getframerate()), (1, 2, 22050))
                frames = handle.readframes(handle.getnframes())
            made = make_sounds.samples(frequency, seconds)
            self.assertEqual(len(frames), len(made))
            pairs = zip(struct.iter_unpack("<h", frames), struct.iter_unpack("<h", made))
            self.assertTrue(all(abs(a[0] - b[0]) <= 1 for a, b in pairs), name)

    def test_the_gongs_are_what_the_script_makes(self):
        self.assertEqual(tuple(make_sounds.GONG_TONES), sounds.GONGS)
        for name, base in make_sounds.GONG_TONES.items():
            with wave.open(str(sounds.FOLDER / f"{name}.wav"), "rb") as handle:
                self.assertEqual((handle.getnchannels(), handle.getsampwidth(), handle.getframerate()), (1, 2, 22050))
                frames = handle.readframes(handle.getnframes())
            made = make_sounds.gong(base)
            self.assertEqual(len(frames), len(made))
            pairs = zip(struct.iter_unpack("<h", frames), struct.iter_unpack("<h", made))
            self.assertTrue(all(abs(a[0] - b[0]) <= 1 for a, b in pairs), name)
            self.assertLess(make_sounds.GONG_SECONDS, sounds.PLAY_TIMEOUT)

    def test_every_tone_that_is_played_has_a_file(self):
        for name in {tone for _, tone in sounds.WARNINGS} | set(sounds.END_TONES):
            self.assertTrue((sounds.FOLDER / f"{name}.wav").is_file(), name)


class PageTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.shared = {}
        self.may = True
        self.foreign = False

        def allowed(handler, realm):
            if not self.may:
                handler.set_status(401)
                handler.finish()
            return self.may

        with patch("clockview.web.PING_EVERY", 0.2), patch("clockview.web.PONG_WITHIN", 0.1):
            routes = handlers(tornado.web.RequestHandler, self.shared, allowed, lambda request: self.foreign)
        return tornado.web.Application(routes)

    def _command(self, message):
        return self.fetch("/chessclock/command", method="POST", body=json.dumps(message)).code

    def _add_clock(self):
        service = ClockService(ChessClock(simple(Method.TIME, 60)))
        self.shared["chess_clock"] = ClockController(service, player=FakePlayer(), language="de")
        return self.shared["chess_clock"]

    def test_without_a_clock_there_is_no_page(self):
        answer = self.fetch("/chessclock")
        self.assertEqual(answer.code, 503)
        self.assertIn(b'<a href="/">', answer.body)  # the display has no button to go back with
        self.assertEqual(self._command({"cmd": "again"}), 503)

    def test_the_page(self):
        self._add_clock()
        answer = self.fetch("/chessclock")
        self.assertEqual(answer.code, 200)
        self.assertIn(b'<html lang="de">', answer.body)
        self.assertIn(b"</body>", answer.body)  # where the appliance puts its script
        self.assertIn(b'"dgt-10"', answer.body)
        self.assertIn(b"function AnalogClock(", answer.body)  # the included part

    def test_the_look_adds_one_style_sheet_after_the_own_rules(self):
        self._add_clock()
        self.shared["web-look"] = "classic"
        self.assertNotIn(b"ivory-", self.fetch("/chessclock").body)
        for look in (None, "", "ivory", "old"):
            self.shared["web-look"] = look
            page = self.fetch("/chessclock").body.decode()
            head = page[: page.index("</head>")]
            self.assertGreater(head.index("/static/css/ivory-clock.css?v="), head.rindex("</style>"))

    def test_the_edge_of_a_field_stays_a_press_of_the_clock(self):
        # Without a rule for being pressed, browsers move a touch at the edge onto the key beside it: "Pause".
        page = (ROOT / "clockview/chessclock.html").read_text(encoding="utf-8")
        self.assertRegex(page, r"\.field:active, #wood \.half:active \{ [^ }]")

    def test_the_sheets_end_above_the_keyboard_of_the_appliance(self):
        page = (ROOT / "clockview/chessclock.html").read_text(encoding="utf-8")
        self.assertRegex(page, r"\.sheet \{ position: fixed; inset: 0 0 var\(--pa-keys, 0px\);")
        script = (ROOT / "appliance/appliance.js").read_text(encoding="utf-8")
        self.assertIn("setProperty('--pa-keys', keys.offsetHeight + 'px')", script)
        self.assertIn("removeProperty('--pa-keys')", script)

    def _connect(self, origin=None):
        url = f"ws://127.0.0.1:{self.get_http_port()}/chessclock/ws"
        headers = {"Origin": origin} if origin else {}
        return tornado.websocket.websocket_connect(tornado.httpclient.HTTPRequest(url, headers=headers))

    @tornado.testing.gen_test
    async def test_the_channel(self):
        clock = self._add_clock()
        socket = await self._connect(f"http://127.0.0.1:{self.get_http_port()}")
        self.assertEqual(json.loads(await socket.read_message())["phase"], "idle")
        with self.assertLogs("clockview.web", "WARNING"):
            socket.write_message("not json")
            socket.write_message("[" * 3000)
            socket.write_message(json.dumps({"cmd": "start"}))
            self.assertEqual(json.loads(await socket.read_message())["phase"], "running")
        socket.close()
        for _ in range(100):
            if not clock._views:
                break
            await asyncio.sleep(0.01)
        self.assertFalse(clock._views)
        await clock.close()

    def test_what_is_more_than_playing_needs_the_password(self):
        clock = self._add_clock()
        self.assertEqual(self._command({"cmd": "volume", "level": 3}), 200)
        self.assertEqual(clock.preferences.volume, 3)
        self.assertEqual(self._command({"cmd": "volume", "level": 9}), 400)
        self.assertEqual(self._command("x" * 5000), 400)
        self.may = False
        self.assertEqual(self._command({"cmd": "volume", "level": 1}), 401)
        self.may, self.foreign = True, True
        self.assertEqual(self._command({"cmd": "volume", "level": 1}), 403)
        self.assertEqual(clock.preferences.volume, 3)

    @tornado.testing.gen_test
    async def test_the_channel_takes_the_commands_of_playing_only(self):
        clock = self._add_clock()
        socket = await self._connect()
        await socket.read_message()
        with self.assertLogs("clockview.web", "WARNING") as logs:
            names = {name[4:] for name in dir(clock) if name.startswith("_do_")}
            self.assertLess(PLAYING, names)
            for name in sorted(names - PLAYING) * 3:
                await socket.write_message(json.dumps({"cmd": name, "level": 3, "mode": "off", "key": "dgt-10"}))
            await socket.write_message(json.dumps({"cmd": "start"}))
            state = json.loads(await socket.read_message())
        self.assertEqual((state["phase"], state["volume"], state["setting"]), ("running", 2, "Blitz 1 min"))
        self.assertEqual(len(logs.output), 3)  # and the log is not flooded
        await socket.write_message("x" * 5000)
        while await socket.read_message() is not None:  # too long: closed
            pass
        await clock.close()

    @tornado.testing.gen_test
    async def test_a_page_that_is_gone_is_forgotten(self):
        """Nothing is sent while the clock stands, so nobody would notice."""
        clock = self._add_clock()
        reader, writer = await asyncio.open_connection("127.0.0.1", self.get_http_port())
        writer.write(
            b"GET /chessclock/ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        await reader.readuntil(b"\r\n\r\n")
        self.assertEqual(len(clock._views), 1)
        kinds = []
        while 0x88 not in kinds:  # it does not answer the pings (0x89), and the connection is closed (0x88)
            kind, length = await reader.readexactly(2)
            if length == 126:
                length = int.from_bytes(await reader.readexactly(2), "big")
            await reader.readexactly(length)
            kinds.append(kind)
        self.assertEqual(kinds, [0x81, 0x89, 0x88])
        writer.close()
        for _ in range(300):
            if not clock._views:
                break
            await asyncio.sleep(0.01)
        self.assertFalse(clock._views)
        await clock.close()

    @tornado.testing.gen_test
    async def test_a_page_can_ask_whether_the_connection_lives(self):
        """Nothing is sent while the clock stands, so a page could not tell a
        dead connection from a quiet one."""
        clock = self._add_clock()
        socket = await self._connect()
        first = await socket.read_message()
        for _ in range(2):
            socket.write_message(json.dumps({"cmd": "here"}))
            self.assertEqual(await socket.read_message(), first)  # the same text: the page draws nothing anew
        # It also says whether the hands are being set on it, and the lever then starts no game.
        for setting, phase in ((True, "idle"), (False, "running")):
            socket.write_message(json.dumps({"cmd": "here", "setting": setting}))
            self.assertEqual(await socket.read_message(), first)
            clock.rocker("left", clock.service.now_ns())
            self.assertEqual(clock.view()["phase"], phase)
            if setting:  # the page says why nothing happened, until the hands are set
                self.assertTrue(json.loads(await socket.read_message())["lever_waits"])
                clock.hands_being_set(next(iter(clock._setting)), False)
                self.assertEqual(await socket.read_message(), first)
        socket.close()
        await clock.close()

    def test_the_language_follows_the_menu(self):
        self._add_clock()
        self.shared["dgttranslate"] = types.SimpleNamespace(language="en")
        self.assertIn(b'<html lang="en">', self.fetch("/chessclock").body)
        self.assertEqual(self.shared["chess_clock"].view()["setting"], "Blitz 1 min")
        self.assertIn(b'"Rapid"', self.fetch("/chessclock").body)
        self.shared["dgttranslate"].language = "de"
        self.assertIn(b'"Schnellschach"', self.fetch("/chessclock").body)

    @tornado.testing.gen_test
    async def test_a_page_of_another_web_site_is_refused(self):
        self._add_clock()
        with self.assertRaises(tornado.httpclient.HTTPClientError) as refused:
            await self._connect("http://evil.example")
        self.assertEqual(refused.exception.code, 403)


class HooksTest(unittest.TestCase):
    """The few lines in other files that bring the clock into PicoChess."""

    def _has(self, name, *texts):
        source = (ROOT / name).read_text(encoding="utf-8")
        for text in texts:
            self.assertIn(text, source, name)

    def test_hooks(self):
        self._has(
            "server.py", "chess_clock_handlers(ServerRequestHandler, shared, _require_auth_if_remote, _request_from"
        )
        self._has("picochess.py", 'shared["chess_clock"] = chess_clock', "await chess_clock.close()")
        self._has("web/picoweb/templates/clock.html", "window.location.href = '/chessclock'")
        self._has(".gitignore", "chessclock.json", "chessclock-view.json")

    def test_the_menu_entries_are_translated(self):
        for label in ("Chess Clock", "Chess clock for two players"):
            self._has("web/picoweb/templates/clock.html", label)
            for language in SUPPORTED_LANGUAGES:
                translated = get_menu_source_map(language)[label]
                self.assertEqual(translated == label, language == "en", language)

    def test_no_update_during_a_game_on_the_clock(self):
        clock = types.SimpleNamespace(in_use=lambda: True)
        self.assertTrue(appliance_web.chess_clock_in_use({"chess_clock": clock}))
        self.assertFalse(appliance_web.chess_clock_in_use({}))
        self.assertFalse(appliance_web.chess_clock_in_use(None))
        self._has("appliance/web.py", "or chess_clock_in_use(main.shared)")


if __name__ == "__main__":
    unittest.main()
