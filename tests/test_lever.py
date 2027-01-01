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


"""Tests of the lever of the case: from the edges at the pins to the clock."""

import asyncio
import enum
import json
import socket
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from typing import Any, Dict
from unittest import mock

from chessclock import ChessClock, Method, Period, Phase, Side, simple
from chessclock.core import EventKind
from chessclock.service import ClockService
from chessclock.settings import NS_PER_SECOND, ClockSettings
from clockview import lever, lever_check
from clockview.controller import ClockController, Preferences
from clockview.lever import Contacts, LeverError, LeverPins, Pins
from clockview.sounds import Player

ROOT = Path(__file__).resolve().parents[1]
MS = 1_000_000
S = NS_PER_SECOND
W, B = Side.WHITE, Side.BLACK
UP, LEFT, RIGHT, BOTH = (1, 1), (0, 1), (1, 0), (0, 0)


class SilentPlayer(Player):
    def play(self, tone, volume):
        pass


class FakePins:
    """Two pins, moved by the test. A socket stands in for the kernel's file."""

    def __init__(self, levels=UP):
        self.now = list(levels)
        self.waiting = []
        self.lost = False
        self.closed = False
        self.broken = False
        self._near, self._far = socket.socketpair()

    def set(self, levels, moment=None):
        """Move the pins, with one edge for every pin that changes."""
        moment = time.monotonic_ns() if moment is None else moment
        for index, pin in enumerate(lever.PINS):
            if self.now[index] != levels[index]:
                self.now[index] = levels[index]
                self.waiting.append((moment, pin, levels[index]))
                self._far.send(b"x")

    def fileno(self):
        return self._near.fileno()

    def levels(self):
        return tuple(self.now)

    def wait(self, seconds):
        if self.broken:
            raise OSError("gone")
        return bool(self.waiting)

    def edges(self):
        self._near.recv(4096)
        found, self.waiting = self.waiting, []
        lost, self.lost = self.lost, False
        return found, lost

    def close(self):
        self.closed = True
        self._near.close()
        self._far.close()


class ContactsTest(unittest.TestCase):
    def _run(self, start, *steps):
        contacts, presses = Contacts(start), []
        for moment, levels in steps:
            presses.append(contacts.settle(moment * MS) if levels is None else contacts.change(moment * MS, levels))
        return [press and (press[0], press[1] // MS) for press in presses if press]

    def test_a_press_has_the_moment_of_its_edge(self):
        self.assertEqual(self._run(LEFT, (100, UP), (120, RIGHT), (124, None), (125, None)), [("right", 120)])

    def test_a_busy_program_misses_nothing(self):
        # Everything is read long after it happened.
        steps = [(100, UP), (120, RIGHT), (900, UP), (930, LEFT), (5000, None)]
        self.assertEqual(self._run(LEFT, *steps), [("right", 120), ("left", 930)])

    def test_bouncing_is_one_press(self):
        steps = [(100, UP), (120, RIGHT), (121, UP), (122, RIGHT), (123, UP), (124, RIGHT), (140, None), (150, None)]
        self.assertEqual(self._run(LEFT, *steps), [("right", 120)])  # from the first touch

    def test_a_short_pulse_is_no_press(self):
        self.assertEqual(self._run(LEFT, (50, UP), (100, RIGHT), (103, UP), (200, None)), [])
        # Nor does it date the press that follows later.
        steps = [(50, UP), (100, RIGHT), (103, UP), (150, RIGHT), (200, None)]
        self.assertEqual(self._run(LEFT, *steps), [("right", 150)])

    def test_an_end_that_is_let_go_and_falls_back_is_no_press(self):
        self.assertEqual(self._run(LEFT, (100, UP), (300, LEFT), (400, None)), [])

    def test_both_at_once_is_no_press(self):
        self.assertEqual(self._run(LEFT, (100, BOTH), (200, LEFT), (300, None)), [])
        # The other end alone afterwards is one.
        self.assertEqual(self._run(LEFT, (100, BOTH), (200, RIGHT), (300, None)), [("right", 200)])

    def test_where_it_stands_at_the_start(self):
        self.assertEqual(self._run(RIGHT, (100, None)), [])
        # Also when the cable is plugged in later; the next end is a press.
        self.assertEqual(self._run(UP, (100, RIGHT), (200, None)), [])
        self.assertEqual(self._run(UP, (100, RIGHT), (200, LEFT), (300, None)), [("left", 200)])

    def test_in_a_hurry_a_press_counts_at_once_and_only_once(self):
        contacts = Contacts(LEFT)
        self.assertIsNone(contacts.hurry())
        contacts.change(100, UP)
        self.assertIsNone(contacts.hurry())
        contacts.change(200, RIGHT)
        contacts.change(300, UP)  # it bounces just now
        self.assertEqual(contacts.hurry(), ("right", 200))
        contacts.change(400, RIGHT)
        self.assertIsNone(contacts.hurry())
        self.assertIsNone(contacts.settle(900 * MS))
        contacts.change(1000 * MS, LEFT)
        self.assertEqual(contacts.settle(1010 * MS), ("left", 1000 * MS))


class LeverPinsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pins = FakePins(LEFT)
        self.addCleanup(self.pins.close)
        self.presses, self.states = [], []
        self.lever = LeverPins(
            lambda end, moment: self.presses.append((end, moment)),
            lambda: self.states.append(self.lever.state),
            lambda: self.pins,
        )

    async def _until(self, condition):
        for _ in range(500):
            if condition():
                return
            await asyncio.sleep(0.002)
        self.fail("it did not happen")

    async def test_from_the_edge_to_the_press(self):
        self.lever.start()
        self.assertEqual(self.states, ["left"])
        self.pins.set(UP)
        await self._until(lambda: self.lever.state == "middle")
        before = time.monotonic_ns()
        self.pins.set(RIGHT, before)
        await self._until(lambda: self.lever.state == "right")
        self.assertEqual(self.presses, [("right", before)])
        self.lever.stop()
        self.assertTrue(self.pins.closed)
        self.assertEqual(self.lever.state, "off")

    async def test_an_edge_that_waits_comes_before_the_end_of_the_time(self):
        self.lever.start()
        now = time.monotonic_ns()
        self.pins.set(RIGHT, now - 20 * MS)
        self.pins.set(LEFT, now - 18 * MS)
        self.lever._read()
        self.assertEqual(self.presses, [])
        self.lever.stop()

    async def test_after_lost_edges_the_pins_are_read(self):
        self.lever.start()
        self.pins.set(UP)
        self.pins.now = [1, 0]  # its edge was lost
        self.pins.lost = True
        with self.assertLogs(lever.logger, "WARNING"):
            await self._until(lambda: self.presses)
        self.assertEqual([end for end, _ in self.presses], ["right"])
        self.lever.stop()

    async def test_edges_without_end_do_not_hold_picochess(self):
        moment = time.monotonic_ns()

        def edges():
            nonlocal moment
            moment += 1000
            return [(moment, 5, moment // 1000 % 2)] * 20, True

        self.pins.wait, self.pins.edges = lambda seconds: True, edges
        with self.assertLogs(lever.logger, "WARNING") as log:
            self.lever.start()
            self.pins._far.send(b"x")
            rounds = 0
            while self.lever.state != "noise":
                await asyncio.sleep(0)  # the loop gets its turn
                rounds += 1
                self.assertLess(rounds, 1000)
        self.assertGreater(rounds, 5)
        self.assertEqual(len(log.output), 2)  # one about missing edges, one about giving up
        self.assertTrue(self.pins.closed)
        self.assertEqual(self.presses, [])

    def _wired(self, levels=LEFT):
        """The lever with a clock that the test turns."""
        self.now = 10**9
        pins = self.pins = FakePins(levels)
        self.addCleanup(pins.close)
        self.lever._open, self.lever._now_ns = (lambda: pins), (lambda: self.now)
        self.lever.start()
        self.states.clear()

    def _wave(self, *steps, times=1):
        for _ in range(times):
            for levels, ms in steps:
                self.pins.set(levels, self.now)
                self.lever._read()
                end = self.now + int(ms * MS)
                while self.now < end:
                    self.now = min(end, self.now + 2 * MS)
                    self.lever._read()

    async def test_a_signal_that_never_holds_is_reported(self):
        self._wired()
        with self.assertLogs(lever.logger, "WARNING") as log:
            self._wave((RIGHT, 3), (LEFT, 3), times=150)
            self.assertEqual(self.states, [])  # 0.9 s could still be a contact that bounces
            self._wave((RIGHT, 3), (LEFT, 3), times=500)
        self.assertEqual((self.states, self.presses, len(log.output)), (["shaky"], [], 1))
        self._wave((LEFT, 1990))
        self.assertEqual(self.lever.state, "shaky")
        self._wave((LEFT, 20))
        self.assertEqual(self.states, ["shaky", "left"])
        self._wave((UP, 30), (RIGHT, 50))
        self.assertEqual([end for end, _ in self.presses], ["right"])  # and it works again
        self.lever.stop()

    async def test_hum_of_the_mains_is_reported_and_does_not_flood_the_pages(self):
        self._wired(UP)
        with self.assertLogs(lever.logger, "WARNING"):
            self._wave((LEFT, 10), (UP, 10), times=250)
        self.assertLessEqual(len(self.states), lever.MANY_POSITIONS + 1)
        self.assertEqual((self.states[-1], self.states.count("shaky")), ("shaky", 1))
        self.assertLessEqual(len(self.presses), 1)
        self.lever.stop()

    async def test_the_quickest_players_are_no_disturbance(self):
        self._wired()
        self._wave((UP, 30), (RIGHT, 70), (UP, 30), (LEFT, 70), times=25)  # ten presses in a second
        self.assertNotIn("shaky", self.states)
        self.assertEqual(len(self.presses), 50)
        self.lever.stop()

    async def test_many_reads_are_finished_in_the_next_round(self):
        self.lever.start()
        self.pins.set(RIGHT)
        waiting = iter([True] * lever.READS + [False] * 1000)
        self.pins.wait = lambda seconds: next(waiting)
        real = self.pins.edges
        self.pins.edges = lambda: real() if self.pins.waiting else ([], False)
        self.lever._read()
        self.assertEqual(self.presses, [])
        self.assertEqual(next(waiting), False)  # it stopped at the limit
        await self._until(lambda: self.presses)
        self.lever.stop()

    async def test_a_file_that_breaks_ends_the_reading(self):
        self.lever.start()
        self.pins.broken = True
        self.pins.set(RIGHT)
        with self.assertLogs(lever.logger, "ERROR") as log:
            await self._until(lambda: self.lever.state == "failed")
            await asyncio.sleep(0.05)
        self.assertEqual(len(log.output), 1)
        self.assertTrue(self.pins.closed)

    async def test_a_press_that_fails_does_not_end_the_reading(self):
        self.lever._pressed = mock.Mock(side_effect=RuntimeError)
        self.lever.start()
        with self.assertLogs(lever.logger, "ERROR"):
            self.pins.set(RIGHT)
            await self._until(lambda: self.lever.state == "right")
            self.pins.set(LEFT)
            await self._until(lambda: self.lever.state == "left")
        self.assertEqual(self.lever._pressed.call_count, 2)
        self.lever.stop()

    async def test_switched_off_by_a_press(self):
        self.lever._pressed = lambda end, moment: self.lever.stop()
        self.lever.start()
        self.pins.set(RIGHT)
        await self._until(lambda: self.lever.state == "off")
        await asyncio.sleep(0.02)
        self.assertEqual(self.lever.state, "off")

    async def test_nothing_that_goes_wrong_reaches_picochess(self):
        for error, state in ((LeverError("busy", "x"), "busy"), (RuntimeError("x"), "failed")):
            broken = LeverPins(self.fail, lambda: None, mock.Mock(side_effect=error))
            with self.assertLogs(lever.logger, "WARNING"):
                broken.start()
            self.assertEqual(broken.state, state)
            broken.stop()
            self.assertEqual(broken.state, "off")


class FakeChip:
    """A chip of the library gpiod."""

    labels: Dict[str, Any] = {}

    def __init__(self, path):
        self.found = self.labels[path]
        if isinstance(self.found, OSError):
            raise self.found

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        return None

    def get_info(self):
        return types.SimpleNamespace(label=self.found if isinstance(self.found, str) else self.found[0])

    def request_lines(self, config, consumer, event_buffer_size):
        if not isinstance(self.found, str):
            raise self.found[1]
        return (config, consumer)


class OpenTest(unittest.TestCase):
    def _open(self, chips):
        FakeChip.labels = chips
        line = types.ModuleType("gpiod.line")
        for name, members in (
            ("Bias", "PULL_UP PULL_DOWN"),
            ("Clock", "MONOTONIC REALTIME"),
            ("Direction", "INPUT OUTPUT"),
            ("Edge", "BOTH RISING"),
        ):
            setattr(line, name, enum.Enum(name, members))
        library = types.ModuleType("gpiod")
        library.line, library.Chip, library.LineSettings = line, FakeChip, dict
        with (
            mock.patch.dict(sys.modules, {"gpiod": library, "gpiod.line": line}),
            mock.patch.object(lever.glob, "glob", lambda pattern: list(chips)),
        ):
            return Pins.open()

    def _state(self, chips):
        with self.assertRaises(LeverError) as raised:
            self._open(chips)
        return raised.exception.state

    def test_the_chip_of_the_header_is_found(self):
        for label in ("pinctrl-bcm2835", "pinctrl-bcm2711", "pinctrl-rp1"):
            pins = self._open({"/dev/gpiochip1": "raspberrypi-exp-gpio", "/dev/gpiochip0": label})
            self.assertEqual(list(pins._request[0]), [(5, 6)])
            settings = pins._request[0][(5, 6)]
            names = {"direction": "INPUT", "edge_detection": "BOTH", "bias": "PULL_UP", "event_clock": "MONOTONIC"}
            self.assertEqual({key: value.name for key, value in settings.items()}, names)

    def test_what_can_be_wrong(self):
        self.assertEqual(self._state({}), "no_pins")
        self.assertEqual(self._state({"/dev/gpiochip0": "INT34C5:00"}), "no_pins")  # a PC: its lines are not touched
        self.assertEqual(self._state({"/dev/gpiochip0": PermissionError(13, "no")}), "denied")
        self.assertEqual(self._state({"/dev/gpiochip0": ("pinctrl-rp1", OSError(16, "busy"))}), "busy")
        self.assertEqual(self._state({"/dev/gpiochip0": ("pinctrl-rp1", OSError(5, "io"))}), "failed")

    def test_without_the_library(self):
        with mock.patch.dict(sys.modules, {"gpiod": None}), self.assertRaises(LeverError) as raised:
            Pins.open()
        self.assertEqual(raised.exception.state, "no_library")

    def test_the_library_is_asked_for_where_it_exists_ready_made(self):
        lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        wanted = [line for line in lines if line.startswith("gpiod==")]
        self.assertEqual(len(wanted), 1)
        self.assertIn('platform_machine in "aarch64 x86_64"', wanted[0])


class KernelTest(unittest.TestCase):
    """What ``Pins`` makes of the answers of the library."""

    def test_edges_and_levels(self):
        rising, falling = object(), object()

        def event(number, kind, pin):
            types_ = types.SimpleNamespace(RISING_EDGE=rising, FALLING_EDGE=falling)
            return types.SimpleNamespace(
                global_seqno=number, event_type=kind, line_offset=pin, timestamp_ns=number * 10, Type=types_
            )

        request = mock.Mock()
        pins = Pins(request)
        request.read_edge_events.return_value = [event(1, falling, 5), event(2, rising, 6)]
        self.assertEqual(pins.edges(), ([(10, 5, 0), (20, 6, 1)], False))
        request.read_edge_events.return_value = [event(4, rising, 5)]
        self.assertEqual(pins.edges(), ([(40, 5, 1)], True))
        request.read_edge_events.return_value = [event(5, falling, 5)]
        self.assertFalse(pins.edges()[1])
        request.get_values.return_value = [types.SimpleNamespace(value=1), types.SimpleNamespace(value=0)]
        self.assertEqual(pins.levels(), (1, 0))
        request.get_values.assert_called_with([5, 6])


class ControllerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000 * S
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name) / "view.json"
        self.seen = []

    def _controller(self, settings=None, page=True):
        service = ClockService(ChessClock(settings or simple(Method.TIME, 300)), now_ns=lambda: self.now)
        preferences = Preferences(self.file)
        preferences.load()
        controller = ClockController(service, preferences, SilentPlayer(), "de", SilentPlayer())
        if page:
            controller.subscribe(self.seen.append)
        return controller

    async def test_the_first_press_starts_the_other_clock_then_each_press_changes(self):
        for first, other in (("left", "right"), ("right", "left")):
            controller = self._controller()
            controller.rocker(first, self.now)
            view = controller.view()
            self.assertEqual(view["phase"], "running")
            self.assertTrue(view["sides"][other]["to_move"])
            self.assertEqual(view["sides"][other]["color"], "white")
            for end in (other, first) * 3:
                self.now += 10 * S
                controller.rocker(end, self.now)
                self.assertFalse(controller.view()["sides"][end]["to_move"])
            snapshot = controller.service.snapshot()
            self.assertEqual([snapshot.side(side).main_ns for side in (W, B)], [270 * S, 270 * S])
            await controller.close()

    async def test_different_times_stay_at_their_seats(self):
        settings = ClockSettings((Period(Method.TIME, (60, 300)),))  # White 1 minute, Black 5
        for end, times in (("right", ("1:00", "5:00")), ("left", ("1:00", "5:00"))):
            controller = self._controller(settings)
            controller.preferences.white_left = True
            controller.rocker(end, self.now)
            sides = controller.view()["sides"]
            self.assertEqual((sides["left"]["time"], sides["right"]["time"]), times)
            self.assertFalse(sides[end]["to_move"])
            self.assertEqual(sides[end]["color"], "black")
            await controller.close()

    async def test_a_late_press_takes_no_time(self):
        controller = self._controller()
        controller.rocker("right", self.now)
        moment = self.now + 10 * S
        self.now = moment + 3 * S  # PicoChess was busy
        controller.rocker("left", moment)
        snapshot = controller.service.snapshot()
        self.assertEqual((snapshot.side(W).used_ns, snapshot.side(B).used_ns), (10 * S, 3 * S))
        await controller.close()

    def _with_pins(self, controller, levels):
        """The lever of ``controller`` on pins whose edges carry the test's time."""
        pins = FakePins(levels)
        self.addCleanup(pins.close)
        controller.lever_pins._open = lambda: pins
        controller.lever_pins._now_ns = lambda: self.now
        controller.lever_pins.start()
        return pins

    async def test_a_press_just_before_a_pause_is_a_move_with_its_bonus(self):
        controller = self._controller(simple(Method.FISCHER, 60, bonus=2))
        pins = self._with_pins(controller, LEFT)
        controller.command({"cmd": "start"})  # White at the left
        pins.set(RIGHT, self.now)  # the lever fits the clock now
        self.now += 10 * S
        pins.set(LEFT, self.now)
        self.now += 1 * MS
        controller.command({"cmd": "pause"})
        snapshot = controller.service.snapshot()
        self.assertEqual((snapshot.phase, snapshot.turn, snapshot.side(W).moves), (Phase.PAUSED, B, 1))
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(B).used_ns), (54 * S, 1 * MS))
        # Moved in the pause and continued at once: no move, but the other side.
        self.now += 1 * S
        pins.set(RIGHT, self.now)
        self.now += 1 * MS
        controller.command({"cmd": "resume"})
        self.now += 100 * MS
        controller.lever_pins.catch_up()
        snapshot = controller.service.snapshot()
        self.assertEqual((snapshot.phase, snapshot.turn, snapshot.side(B).moves), (Phase.RUNNING, W, 0))
        await controller.close()

    async def test_a_press_just_before_zero_is_in_time_and_one_after_is_not(self):
        for late, phase, left in ((-1, Phase.RUNNING, 1 * MS), (1, Phase.FROZEN, 0)):
            controller = self._controller(simple(Method.FISCHER, 60, bonus=0))
            controller.preferences.white_left = True
            pins = self._with_pins(controller, RIGHT)
            controller.command({"cmd": "start"})
            self.now += 60 * S + late * MS
            pins.set(LEFT, self.now)
            self.now += 3 * MS  # not held for 5 ms yet, and the flag is due
            controller.service.run()
            await asyncio.sleep(0.01)
            snapshot = controller.service.snapshot()
            self.assertEqual((snapshot.phase, snapshot.side(W).main_ns), (phase, left))
            await controller.close()

    async def test_the_start_has_the_moment_of_the_press_too(self):
        for end in ("left", "right"):
            settings = ClockSettings((Period(Method.TIME, (60, 300)),))
            controller = self._controller(settings)
            moment = self.now + 1 * S
            self.now = moment + 40 * MS
            controller.rocker(end, moment)
            self.assertEqual(self._used(controller), 40 * MS)
            await controller.close()

    @staticmethod
    def _used(controller):
        return controller.service.snapshot().side(W).used_ns

    async def test_it_starts_no_game_while_the_hands_are_being_set(self):
        controller = self._controller()
        page = self.seen.append  # not the same object, but equal: as for the page
        controller.hands_being_set(page, True)
        controller.rocker("left", self.now)
        self.assertEqual(controller.view()["phase"], "idle")
        controller.hands_being_set(page, False)
        controller.rocker("right", self.now)
        self.assertTrue(controller.view()["sides"]["left"]["to_move"])
        # In the game and in a pause it works as ever.
        controller.hands_being_set(page, True)
        self.now += 1 * S
        controller.rocker("left", self.now)
        self.assertTrue(controller.view()["sides"]["right"]["to_move"])
        controller.command({"cmd": "pause"})
        controller.rocker("right", self.now)
        self.assertTrue(controller.view()["sides"]["left"]["to_move"])
        await controller.close()

    async def test_the_pages_say_why_the_lever_does_nothing(self):
        controller = self._controller()
        other = []
        controller.subscribe(other.append)
        page = self.seen.append
        controller.rocker("left", self.now)
        self.assertFalse(other[-1]["lever_waits"])
        controller.command({"cmd": "again"})
        controller.hands_being_set(page, True)
        self.assertFalse(other[-1]["lever_waits"])  # nobody has pressed it
        controller.rocker("left", self.now)
        self.assertTrue(other[-1]["lever_waits"])
        controller.hands_being_set(page, True)  # a second later
        self.assertTrue(other[-1]["lever_waits"])
        controller.hands_being_set(page, False)
        self.assertFalse(other[-1]["lever_waits"])
        controller.hands_being_set(page, True)
        self.assertFalse(other[-1]["lever_waits"])
        controller.rocker("left", self.now)
        controller.command({"cmd": "start"})  # on another page
        self.assertFalse(other[-1]["lever_waits"])
        await controller.close()

    async def test_the_notice_goes_when_the_page_falls_silent(self):
        controller = ClockController(ClockService(ChessClock(simple(Method.TIME, 60))))
        states = []
        controller.subscribe(states.append)
        with mock.patch("clockview.controller.SETTING_NS", 50 * MS):
            controller.hands_being_set(states.append, True)
        controller.run()
        controller.rocker("left", time.monotonic_ns())
        self.assertTrue(states[-1]["lever_waits"])
        await asyncio.sleep(0.3)
        self.assertFalse(states[-1]["lever_waits"])
        await controller.close()

    async def test_a_page_that_is_gone_or_silent_does_not_hold_the_lever(self):
        for gone in (True, False):
            controller = self._controller()
            page = lambda state: None  # noqa: E731
            controller.subscribe(page)
            controller.hands_being_set(page, True)
            if gone:
                controller.unsubscribe(page)
                controller.hands_being_set(page, True)  # too late
            else:
                self.now += 3 * S
            controller.rocker("left", self.now)
            self.assertEqual(controller.view()["phase"], "running")
            await controller.close()

    async def test_a_press_just_before_the_hands_are_set_starts_the_game(self):
        controller = self._controller()
        pins = self._with_pins(controller, LEFT)
        pins.set(RIGHT, self.now)
        self.now += 1 * MS
        controller.hands_being_set(self.seen.append, True)
        self.assertEqual(controller.view()["phase"], "running")
        await controller.close()

    async def test_a_short_touch_during_the_report_of_a_page_starts_no_game(self):
        for setting in (False, True):
            controller = self._controller()
            pins = self._with_pins(controller, LEFT)
            page = self.seen.append
            controller.hands_being_set(page, setting)
            pins.set(UP, self.now)
            self.now += 20 * MS
            pins.set(RIGHT, self.now)
            self.now += 1 * MS
            controller.hands_being_set(page, setting)  # as every second
            self.now += 1 * MS
            pins.set(UP, self.now)
            self.now += 18 * MS
            pins.set(LEFT, self.now)
            self.now += 10 * MS
            controller.lever_pins._read()
            controller.hands_being_set(page, setting)
            self.assertEqual(controller.view()["phase"], "idle")
            controller.hands_being_set(page, False)
            pins.set(RIGHT, self.now)  # and the next real press counts
            self.now += 10 * MS
            controller.lever_pins._read()
            self.assertTrue(controller.view()["sides"]["left"]["to_move"])
            await controller.close()

    async def test_in_a_pause_it_chooses_who_is_on_the_move(self):
        controller = self._controller()
        controller.rocker("right", self.now)
        controller.command({"cmd": "pause"})
        controller.rocker("left", self.now)
        snapshot = controller.service.snapshot()
        self.assertEqual((snapshot.phase, snapshot.turn, snapshot.side(W).moves), (Phase.PAUSED, B, 0))
        controller.rocker("right", self.now)
        self.assertEqual(controller.service.snapshot().turn, W)
        controller.command({"cmd": "resume"})
        self.assertTrue(controller.view()["sides"]["left"]["to_move"])
        await controller.close()

    async def test_a_clock_that_nobody_sees_is_not_started(self):
        controller = self._controller(page=False)
        controller.rocker("right", self.now)
        self.assertIs(controller.service.snapshot().phase, Phase.IDLE)
        controller.command({"cmd": "start"})
        controller.rocker("left", self.now)  # but one that runs is worked
        self.assertIs(controller.service.snapshot().turn, B)
        controller.command({"cmd": "pause"})
        controller.rocker("right", self.now)
        self.assertIs(controller.service.snapshot().turn, B)
        await controller.close()

    async def test_a_press_out_of_turn_or_after_the_end_changes_nothing(self):
        controller = self._controller(simple(Method.FISCHER, 60, bonus=1))
        controller.rocker("right", self.now)
        controller.rocker("right", self.now)
        self.assertIs(controller.service.snapshot().turn, W)
        self.now += 100 * S
        controller.rocker("left", self.now)
        self.assertIs(controller.service.snapshot().phase, Phase.FROZEN)
        self.assertIs(controller.service.snapshot().turn, W)
        await controller.close()

    async def test_switched_on_and_remembered(self):
        pins = FakePins(RIGHT)
        self.addCleanup(pins.close)
        controller = self._controller()
        self.assertEqual(controller.view()["lever"], "off")
        controller.lever_pins._open = lambda: pins
        controller.command({"cmd": "lever", "on": True})
        self.assertEqual(self.seen[-1]["lever"], "right")
        await controller.close()
        self.assertTrue(pins.closed)
        self.assertTrue(json.loads(self.file.read_text())["lever"])

        pins = FakePins(LEFT)
        self.addCleanup(pins.close)
        controller = self._controller()
        controller.lever_pins._open = lambda: pins
        controller.run()
        self.assertEqual(controller.view()["lever"], "left")
        controller.command({"cmd": "lever", "on": False})
        self.assertEqual(self.seen[-1]["lever"], "off")
        await controller.close()
        self.assertNotIn("lever", json.loads(self.file.read_text()))

    async def test_a_computer_without_pins_keeps_the_clock(self):
        controller = self._controller()
        controller.lever_pins._open = mock.Mock(side_effect=LeverError("no_pins", "x"))
        with self.assertLogs(lever.logger, "WARNING"):
            controller.command({"cmd": "lever", "on": True})
        self.assertEqual(self.seen[-1]["lever"], "no_pins")
        controller.command({"cmd": "start"})
        self.assertEqual(self.seen[-1]["phase"], "running")
        for wrong in ({"cmd": "lever"}, {"cmd": "lever", "on": 1}):
            with self.assertRaises(ValueError):
                controller.command(wrong)
        await controller.close()

    async def test_a_real_loop_from_the_pin_to_the_clock(self):
        pins = FakePins(LEFT)
        self.addCleanup(pins.close)
        service = ClockService(ChessClock(simple(Method.TIME, 300)))
        controller = ClockController(service, Preferences(self.file), SilentPlayer(), "de")
        controller.lever_pins._open = lambda: pins
        controller.preferences.lever = True
        controller.subscribe(self.seen.append)
        controller.run()
        events = []
        service.subscribe(lambda event, _snapshot: events.append(event))
        moments = [time.monotonic_ns()]
        pins.set(RIGHT, moments[0])
        await asyncio.sleep(0.03)
        for levels in (LEFT, RIGHT, LEFT):
            moments.append(time.monotonic_ns())
            pins.set(levels, moments[-1])
            time.sleep(0.02)  # the loop is held up
            await asyncio.sleep(0.02)
        snapshot = service.snapshot()
        self.assertEqual((snapshot.side(W).moves, snapshot.side(B).moves), (2, 1))
        presses = [event for event in events if event.kind is EventKind.PRESSED]
        # The 20 ms are not in it, only what passes between two looks at the time.
        self.assertAlmostEqual(presses[1].data["used_ns"], moments[2] - moments[1], delta=5 * MS)
        await controller.close()


class PageTest(unittest.TestCase):
    def test_every_state_has_its_words(self):
        page = (ROOT / "clockview/chessclock.html").read_text(encoding="utf-8")
        for state in ("left", "right", lever.MIDDLE, lever.FAULT, lever.NO_PINS, lever.NO_LIBRARY, lever.DENIED,
                      lever.BUSY, lever.NOISE, lever.SHAKY, lever.FAILED, "on", "off"):  # fmt: skip
            self.assertEqual(page.count(f" l_{state}: '"), 2, state)


class CheckTest(unittest.TestCase):
    def _check(self, start, *steps, language="de"):
        said = []
        check = lever_check.Check(start, language, said.append)
        check.begin(0)
        for moment, levels in steps:
            if levels is None:
                check.rest(moment * MS)
            else:
                check.edge(moment * MS, levels)
        return said, check.summary()

    def test_a_lever_that_works(self):
        said, summary = self._check(LEFT, (1000, UP), (1030, RIGHT), (1031, UP), (1032, RIGHT), (1040, None))
        self.assertEqual(len(said), 3)
        self.assertIn("LINKS ist unten", said[0])
        self.assertIn("RECHTS ist unten   Druck 1, 30 ms nach", said[2])
        self.assertIn("links 0, rechts 1.  Beide zugleich: 0.  Kurze Impulse unter 5 ms: 2.", summary[0])
        self.assertEqual(summary[1], "Beide Sensoren melden sich.")

    def test_what_is_wrong(self):
        self.assertIn("Es kam nichts an", self._check(UP)[1][1])
        self.assertIn("Nur der rechte", self._check(UP, (10, RIGHT), (20, None))[1][1])
        self.assertIn("Kurzschluss", self._check(BOTH)[1][1])
        said, summary = self._check(LEFT, (10, BOTH), (30, None), language="en")
        self.assertIn("FAULT", said[-1])
        self.assertIn("short circuit", summary[1])

    def test_both_languages_say_the_same_things(self):
        self.assertEqual(set(lever_check.TEXT["de"]), set(lever_check.TEXT["en"]))

    def test_the_program(self):
        pins = FakePins(LEFT)
        with mock.patch.object(Pins, "open", lambda: pins), mock.patch("builtins.print") as said:
            pins.wait = mock.Mock(side_effect=KeyboardInterrupt)
            self.assertEqual(lever_check.main(["de"]), 0)
        self.assertTrue(pins.closed)
        self.assertIn("LINKS", str(said.mock_calls))
        with mock.patch.object(Pins, "open", mock.Mock(side_effect=LeverError("busy", "x"))):
            with mock.patch("builtins.print") as said:
                self.assertEqual(lever_check.main(["de"]), 1)
        self.assertIn("Zuerst die Wippe", str(said.mock_calls))


if __name__ == "__main__":
    unittest.main()
