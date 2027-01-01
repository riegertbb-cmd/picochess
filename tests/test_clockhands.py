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

"""The clock with hands on the main page: clockhands.py, the ways to choose it, and the hooks in the original files."""

import configparser
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import chess
import tornado.testing
import tornado.web

import clockhands
import mainloop
import server
from clockhands import FACES, SOUNDS, ClockHands, flag_falls, gong_first
from clockview.sounds import FOLDER, VOLUMES
from dgt.api import DgtApi, Event
from dgt.util import ClockSide

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def shared_state(look="ivory", mode="blitz", gong="off", **info) -> dict:
    preferences = SimpleNamespace(volume=3, gong=gong, tick_delay=120)
    return {
        "web-look": look,
        "chess_clock": SimpleNamespace(preferences=preferences),
        "system_info": {"time_control": {"mode": mode}, "play_mode": "user_white", **info},
    }


def hands(face="hands", sounds="both", **state) -> ClockHands:
    clock = ClockHands(shared_state(**state), face, sounds)
    clock.player, clock.ticker = Mock(), Mock()
    return clock


class ChoicesTest(unittest.TestCase):
    def test_as_delivered(self):
        shared = shared_state()
        clock = ClockHands(shared)
        self.assertEqual(
            {"face": "digits", "sounds": "gong", "tick_delay": 0, "fallen": []}, shared["system_info"]["clock_hands"]
        )
        self.assertFalse(clock.shown())

    def test_a_change_goes_to_the_file_and_to_the_pages(self):
        clock = hands("digits", "gong")
        clock.tell = Mock()
        self.assertEqual(("web-clock", "hands-only"), clock.set("face", "hands-only"))
        self.assertEqual(("web-clock-sounds", "tick"), clock.set("sounds", "Tick"))
        news = {"face": "hands-only", "sounds": "tick", "tick_delay": 120, "fallen": []}
        clock.tell.assert_called_with({"clock_hands": news})
        self.assertEqual(news, clock.shared["system_info"]["clock_hands"])
        clock.tell.reset_mock()
        self.assertEqual(("web-clock-sounds", "tick"), clock.set("sounds", "tick"))
        clock.tell.assert_not_called()

    def test_nonsense_changes_nothing(self):
        clock = hands()
        clock.tell = Mock()
        for name, value in (("face", "tick"), ("sounds", "hands"), ("shared", "x"), ("", "")):
            self.assertIsNone(clock.set(name, value))
        clock.tell.assert_not_called()
        with self.assertLogs("clockhands", "WARNING"):
            self.assertEqual("digits", ClockHands(shared_state(), "sundial").face)

    def test_hands_only_where_the_pages_show_them(self):
        self.assertTrue(hands().shown())
        self.assertFalse(hands("digits").shown())
        self.assertFalse(hands(look="classic").shown())
        for mode in ("fischer", "fixed", ""):
            self.assertFalse(hands(mode=mode).shown(), mode)

    def test_without_a_chess_clock(self):
        shared = shared_state()
        del shared["chess_clock"]
        clock = ClockHands(shared, "hands", "both")
        clock.player, clock.ticker = Mock(), Mock()
        self.assertTrue(clock.ring())
        clock.player.play.assert_called_once_with("gong3", 2)


class SoundsTest(unittest.TestCase):
    def test_the_gong(self):
        for sounds, rings in (("gong", True), ("both", True), ("tick", False), ("off", False)):
            clock = hands(sounds=sounds)
            self.assertEqual(rings, clock.ring(), sounds)
            self.assertEqual(rings, clock.player.play.called, sounds)
        clock = hands(gong="gong1")
        clock.ring()
        clock.player.play.assert_called_once_with("gong1", 3)
        self.assertFalse(hands(mode="fischer").ring())

    def test_the_tick_comes_from_the_side_of_the_clock(self):
        clock = hands()
        for white, player, seat in (
            (True, "user_white", "right"),
            (False, "user_white", "left"),
            (True, "user_black", "left"),
            (False, "user_black", "right"),
        ):
            clock.shared["system_info"]["play_mode"] = player
            clock._ticked = (0.0, None)
            clock.tick(white, 60)
            self.assertTrue(clock.ticker.play.call_args.args[0].startswith(f"tick-{seat}-"), (white, player))
        for sounds in ("gong", "off"):
            silent = hands(sounds=sounds)
            silent.tick(True, 60)
            silent.ticker.play.assert_not_called()

    def test_no_tick_from_the_wrong_side_when_a_new_game_begins(self):
        clock = hands()
        with patch.object(clockhands.time, "monotonic", side_effect=[100.0, 101.0, 102.0, 110.0]):
            clock.tick(True, 60)
            clock.shared["system_info"]["play_mode"] = "user_black"
            clock.tick(True, 59)  # the clock of the last game, which is stopped in this moment
            self.assertEqual(1, clock.ticker.play.call_count)
            clock.tick(True, 58)
            self.assertEqual(2, clock.ticker.play.call_count)
            clock.shared["system_info"]["play_mode"] = "user_white"
            clock.tick(True, 57)  # much later: nothing is running from before
        self.assertEqual(3, clock.ticker.play.call_count)

    def test_a_new_delay_reaches_the_star(self):
        clock = hands()
        clock.shared["chess_clock"].preferences.tick_delay = 200
        clock.tick(True, 60)
        self.assertEqual(200, clock.shared["system_info"]["clock_hands"]["tick_delay"])

    def test_every_sound_has_its_file(self):
        clock = hands()
        for number in range(8):
            clock.tick(number % 2 == 0, 60)
        self.assertTrue((FOLDER / "gong3.wav").is_file())
        for call in clock.ticker.play.call_args_list:
            for level in range(1, len(VOLUMES) + 1):
                self.assertTrue((FOLDER / f"{call.args[0]}-{level}.wav").is_file(), call.args[0])


class TimeIsUpTest(unittest.IsolatedAsyncioTestCase):
    def main(self, clock):
        return SimpleNamespace(
            shared={"clock_hands": clock} if clock else None,
            state=SimpleNamespace(
                game_generation=4,
                time_control=Mock(**{"get_internal_time.return_value": (0, 52)}),
                dgtmenu=Mock(**{"get_flip_board.return_value": False}),
            ),
        )

    async def test_the_flag_falls_and_the_gong_comes_before_the_voice(self):
        clock = hands()
        order = Mock()
        clock.player = order.player
        clock.tell = order.tell
        main = self.main(clock)
        with (
            patch.object(clockhands.DispatchDgt, "fire", AsyncMock(side_effect=order.fire)),
            patch.object(clockhands.asyncio, "sleep", AsyncMock(side_effect=order.sleep)),
            patch.object(clockhands.time, "monotonic", side_effect=[100.0, 100.7]),
        ):
            flag_falls(main, True)  # the clocks are stopped after it
            self.assertTrue(await gong_first(main))
        self.assertEqual(["tell", "player.play", "fire", "sleep"], [call[0] for call in order.mock_calls])
        self.assertEqual(["white"], order.tell.call_args.args[0]["clock_hands"]["fallen"])
        self.assertAlmostEqual(0.8, order.sleep.call_args.args[0])
        message = order.fire.call_args.args[0]
        self.assertEqual(DgtApi.CLOCK_SET, repr(message))
        self.assertEqual((0, 52, {"web"}), (message.time_left, message.time_right, message.devs))

    async def test_digits_change_nothing(self):
        for clock in (None, hands("digits")):
            with (
                patch.object(clockhands.DispatchDgt, "fire", AsyncMock()) as fire,
                patch.object(clockhands.asyncio, "sleep", AsyncMock()) as sleep,
            ):
                flag_falls(self.main(clock), False)
                self.assertTrue(await gong_first(self.main(clock)))
            fire.assert_not_called()
            sleep.assert_not_called()

    async def test_a_new_game_silences_the_voice(self):
        main = self.main(hands())

        async def sleep(_seconds):
            main.state.game_generation += 1

        with (
            patch.object(clockhands.DispatchDgt, "fire", AsyncMock()),
            patch.object(clockhands.asyncio, "sleep", sleep),
        ):
            flag_falls(main, True)
            self.assertFalse(await gong_first(main))

    async def test_the_second_flag_falls_without_a_gong(self):
        clock = hands()
        flag_falls(self.main(clock), True)
        clock.player.reset_mock()
        flag_falls(self.main(clock), False, gong=False)
        clock.player.play.assert_not_called()
        self.assertEqual(["white", "black"], clock.shared["system_info"]["clock_hands"]["fallen"])

    async def test_a_new_time_puts_the_flag_up_again(self):
        clock = hands(sounds="off")
        flag_falls(self.main(clock), True)
        clock.tick(True, 1)  # the clock of the page may be a little behind
        for white in (0, 1, clockhands.SET_ANEW):
            clock.times_set(white, 60)
            self.assertEqual(["white"], clock.fallen, white)
        clock.times_set(clockhands.SET_ANEW + 1, 60)
        self.assertEqual([], clock.shared["system_info"]["clock_hands"]["fallen"])
        flag_falls(self.main(clock), True)
        flag_falls(self.main(clock), False)
        clock.times_set(0, 60)  # each side for itself
        self.assertEqual(["white"], clock.shared["system_info"]["clock_hands"]["fallen"])

    async def test_without_a_gong_the_voice_does_not_wait(self):
        clock = hands(sounds="off")
        with (
            patch.object(clockhands.DispatchDgt, "fire", AsyncMock()) as fire,
            patch.object(clockhands.asyncio, "sleep", AsyncMock()) as sleep,
        ):
            flag_falls(self.main(clock), True)
            self.assertTrue(await gong_first(self.main(clock)))
        fire.assert_awaited_once()  # the page still gets the times as they are
        sleep.assert_not_called()

    async def test_the_main_loop(self):
        """Only a clock that PicoChess decides on; the first flag of a game with the gong, a later one without."""
        for online, reported, expected in ((False, False, [True]), (False, True, [False]), (True, False, [])):
            state = SimpleNamespace(
                position_checkpoint_restore_pending=False, local_timeout_reported=reported, stop_clock=AsyncMock()
            )
            with (
                patch.object(mainloop.ModeInfo, "get_online_mode", return_value=online),
                patch.object(mainloop, "flag_falls") as falls,
                patch.object(mainloop, "gong_first", AsyncMock(return_value=False)) as gong,
            ):
                state.stop_clock.side_effect = lambda: self.assertTrue(falls.called)
                main = object.__new__(mainloop.MainLoop)
                main.state = state
                await main.process_main_events(Event.OUT_OF_TIME(color=chess.BLACK))
            self.assertEqual(expected, [call.kwargs["gong"] for call in falls.call_args_list])
            self.assertTrue(all(call.args[1] is False for call in falls.call_args_list))
            self.assertEqual(not online and not reported, gong.called)


class WebClockTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_new_page_knows_the_times_behind_a_text(self):
        web = server.WebVr.__new__(server.WebVr)
        web.shared, web.side_running, web.clock_show_time = {}, ClockSide.NONE, False
        web.set_clock(3725, 9, {"web"})
        self.assertEqual({"white": "1:02.05", "black": "0:00.09"}, web.shared["system_info"]["clock_times"])

    async def test_a_corrected_time_puts_the_flag_up_at_once(self):
        """Also while the clock stands, and for a player whose clock never runs for a whole second."""
        web = server.WebVr.__new__(server.WebVr)
        clock = hands(sounds="off")
        web.shared, web.side_running, web.clock_show_time = clock.shared, ClockSide.NONE, False
        web.shared["clock_hands"] = clock
        clock.flag_falls(False)
        web.set_clock(300, 0, {"web"})
        self.assertEqual(["black"], clock.fallen)
        web.set_clock(300, 120, {"ser"})  # not for the page
        self.assertEqual(["black"], clock.fallen)
        web.set_clock(300, 120, {"web"})
        self.assertEqual([], clock.shared["system_info"]["clock_hands"]["fallen"])

    async def test_a_running_clock_ticks(self):
        clock = Mock()
        web = server.WebVr.__new__(server.WebVr)
        web.shared = {"clock_hands": clock, "system_info": {}}
        web.virtual_timer = Mock()
        web.clock_show_time = False
        web._runclock_elapsed_carry = 0.0
        for side, left, right, since, expected in (
            (ClockSide.LEFT, 60, 60, 1.01, [True]),
            (ClockSide.RIGHT, 60, 60, 1.01, [False]),
            (ClockSide.NONE, 60, 60, 1.01, []),
            (ClockSide.LEFT, 1, 60, 1.01, []),  # the last second belongs to the gong
            (ClockSide.LEFT, 60, 60, 0.2, []),
        ):
            clock.reset_mock()
            web.side_running, web.l_time, web.r_time = side, left, right
            web._last_runclock_time, web._runclock_elapsed_carry = 1000.0, 0.0
            with (
                patch.object(server.time, "time", return_value=1000.0 + since),
                patch.object(server.DisplayMsg, "show", AsyncMock()),
            ):
                await web._runclock()
            self.assertEqual(expected, [call.args[0] for call in clock.tick.call_args_list], (side, left, since))
            # Every second a page that is opened now gets the times of now.
            known = web.shared["system_info"]["clock_times"]
            self.assertEqual({"white": web.l_time, "black": web.r_time}, {
                name: sum(int(part) * unit for part, unit in zip(re.split("[:.]", text), (3600, 60, 1)))
                for name, text in known.items()
            })  # fmt: skip


class ServerTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.shared = shared_state()
        self.clock = self.shared["clock_hands"] = ClockHands(self.shared)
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
            self.assertEqual(200, self.post("action=clock_hands&name=face&value=hands").code)
            self.assertEqual(200, self.post("action=clock_hands&name=face&value=nonsense").code)
        write.assert_called_once_with("web-clock", "hands")
        self.assertEqual("hands", self.clock.face)

    def test_the_page_with_the_settings_file(self):
        with tempfile.TemporaryDirectory() as folder:
            ini = Path(folder, "picochess.ini")
            ini.write_text("web-clock = digits\n#web-clock-sounds = gong\n", encoding="utf-8")
            loaded = (str(ini), ini.read_text().splitlines(True), [], [])
            with patch.object(server, "_load_ini_entries", return_value=loaded):
                for enabled in (True, False):
                    entries = [
                        {"key": "web-clock", "value": "hands", "enabled": enabled},
                        {"key": "web-clock-sounds", "value": "both", "enabled": enabled},
                    ]
                    self.assertEqual(200, self.post(json.dumps({"entries": entries}), "/settings/save").code)
                    chosen = (self.clock.face, self.clock.sounds)
                    self.assertEqual(("hands", "both") if enabled else ("digits", "gong"), chosen)


class HooksTest(unittest.TestCase):
    """What connects the clock with the files of the original program."""

    def test_the_choice_needs_an_administrator_on_other_devices(self):
        self.assertIn("clock_hands", server.CHANNEL_REMOTE_AUTH_ACTIONS)
        self.assertRegex(read("web/picoweb/static/js/account-strip.js"), r"AGAIN = [^;]*'clock_hands'")

    def test_the_program(self):
        self.assertIn("if await gong_first(self):", read("mainloop.py"))
        program = read("picochess.py")
        self.assertIn("ClockHands(shared, args.web_clock, args.web_clock_sounds)", program)
        self.assertIn('await shared["clock_hands"].close()', program)

    def test_the_menu_offers_every_choice(self):
        page = read("web/picoweb/templates/clock.html")
        settings = read("web/picoweb/templates/settings.html")
        for value in FACES + SOUNDS:
            self.assertRegex(page, rf"\['[^']+', +'{value}'\]", value)
        for hook in ("action=clock_hands&name=face&value=", "action=clock_hands&name=sounds&value="):
            self.assertIn(hook, page)
        for name in ("clock-dial.js", "clock-dial.css"):
            self.assertIn(name, page)
            self.assertIn(name, read("clockview/analog.html"))
        for key in ("web-clock", "web-clock-sounds"):
            self.assertRegex(settings, rf"['\"]{key}['\"]")

    def test_the_settings_files(self):
        for path in ROOT.glob("picochess.ini.example*"):
            text = path.read_text(encoding="utf-8").replace("#web-clock", "web-clock")
            parser = configparser.ConfigParser(strict=False, interpolation=None)
            parser.read_string("[all]\n" + text)
            self.assertEqual("digits", parser["all"]["web-clock"], path.name)
            self.assertEqual("gong", parser["all"]["web-clock-sounds"], path.name)


if __name__ == "__main__":
    unittest.main()
