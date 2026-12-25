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
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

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
from clockview.controller import ClockController, Preferences
from clockview.rocker import Rocker
from clockview.sounds import Player, Warnings
from clockview.view import display_wait_ns, format_overtime, format_time, side_at, view_of
from clockview.web import handlers

ROOT = Path(__file__).resolve().parents[1]
S = NS_PER_SECOND
TENTH = S // 10
W, B = Side.WHITE, Side.BLACK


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

    def test_the_first_press_counts_after_a_middle_position(self):
        rocker = Rocker()
        self.assertIsNone(rocker.levels(1, 1))
        self.assertEqual(rocker.levels(0, 1), "left")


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
        again = ClockController.create(self.folder.name, "fr")
        self.assertEqual(again.language, "en")
        self.assertEqual(again.preferences.to_dict(), {"white_left": False, "sound": "dgt", "volume": 3})
        self.assertEqual(again.service.snapshot().phase, Phase.PAUSED)
        self.assertTrue(again.view()["restored"])
        self.assertFalse(again.in_use())  # a game of before must not hold back updates for ever
        await again.close()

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
            self.assertEqual(preferences.to_dict(), {"white_left": True, "sound": "flag", "volume": 2}, text)

    async def test_the_choices(self):
        groups = self._controller().choices()
        self.assertEqual([group["name"] for group in groups], ["Blitz", "Schnellschach", "Turnier"])
        for item in (item for group in groups for item in group["presets"]):
            self.assertEqual(preset(item["key"]).dgt_number, item["dgt"])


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
        with patch.object(sounds, "PLAY_TIMEOUT", 0.2):
            with self.assertLogs("clockview.sounds", "WARNING"):
                await asyncio.wait_for(self._play((self._program("play", "exec sleep 30"), True)), 5)

    async def test_close_stops_what_plays(self):
        player = Player(((self._program("play", "exec sleep 30"), True),))
        player.play("end", 1)
        await asyncio.sleep(0.2)
        await asyncio.wait_for(player.close(), 5)
        self.assertFalse(player._running)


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

    def test_every_tone_that_is_played_has_a_file(self):
        for name in {tone for _, tone in sounds.WARNINGS} | {"end"}:
            self.assertTrue((sounds.FOLDER / f"{name}.wav").is_file(), name)


class PageTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.shared = {}
        return tornado.web.Application(handlers(tornado.web.RequestHandler, self.shared))

    def _add_clock(self):
        service = ClockService(ChessClock(simple(Method.TIME, 60)))
        self.shared["chess_clock"] = ClockController(service, player=FakePlayer(), language="de")
        return self.shared["chess_clock"]

    def test_without_a_clock_there_is_no_page(self):
        self.assertEqual(self.fetch("/chessclock").code, 503)

    def test_the_page(self):
        self._add_clock()
        answer = self.fetch("/chessclock")
        self.assertEqual(answer.code, 200)
        self.assertIn(b'<html lang="de">', answer.body)
        self.assertIn(b"</body>", answer.body)  # where the appliance puts its script
        self.assertIn(b'"dgt-10"', answer.body)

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
        self._has("server.py", "handlers.extend(chess_clock_handlers(ServerRequestHandler, shared))")
        self._has("picochess.py", 'shared["chess_clock"] = chess_clock', "await chess_clock.close()")
        self._has("web/picoweb/templates/clock.html", "window.location.href = '/chessclock'")
        self._has(".gitignore", "chessclock.json", "chessclock-view.json")

    def test_no_update_during_a_game_on_the_clock(self):
        clock = types.SimpleNamespace(in_use=lambda: True)
        self.assertTrue(appliance_web.chess_clock_in_use({"chess_clock": clock}))
        self.assertFalse(appliance_web.chess_clock_in_use({}))
        self.assertFalse(appliance_web.chess_clock_in_use(None))
        self._has("appliance/web.py", "or chess_clock_in_use(main.shared)")


if __name__ == "__main__":
    unittest.main()
