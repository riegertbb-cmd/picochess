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

"""Tests of the chess clock (package ``chessclock``)."""

import ast
import asyncio
import copy
import json
import os
import random
import tempfile
import time
import unittest

from chessclock import (
    ChessClock,
    ClockSettings,
    EventKind,
    Method,
    NS_PER_SECOND,
    Period,
    Phase,
    Side,
    simple,
)
from chessclock import presets
from chessclock.core import MAX_COUNTED_MOVES, MAX_NS, STATE_VERSION
from chessclock.service import ClockService
from chessclock.store import ClockStore
from tests.chessclock_reference import TICKS, TickClock

S = NS_PER_SECOND
MIN = 60 * S
W, B = Side.WHITE, Side.BLACK


def kinds(events):
    return [event.kind for event in events]


def times(clock, now):
    """Main times of both sides in nanoseconds."""
    snapshot = clock.snapshot(now)
    return snapshot.sides[0].main_ns, snapshot.sides[1].main_ns


class SettingsTest(unittest.TestCase):
    def test_one_value_counts_for_both_sides(self):
        period = Period(Method.FISCHER, 180, 2)
        self.assertEqual(period.time, (180, 180))
        self.assertEqual(period.bonus, (2, 2))

    def test_sides_can_differ(self):
        period = Period(Method.FISCHER, (300, 180), (3, 5))
        self.assertEqual(period.swapped().time, (180, 300))
        self.assertEqual(period.swapped().bonus, (5, 3))

    def test_what_is_refused(self):
        bad = [
            lambda: Period(Method.TIME, 300, 2),  # TIME has no bonus
            lambda: Period(Method.TIME, -1),
            lambda: Period(Method.TIME, 1.5),
            lambda: Period(Method.TIME, True),
            lambda: Period(Method.TIME, (1, 2, 3)),
            lambda: Period(Method.TIME, "300"),
            lambda: Period(Method.TIME, 100 * 3600),
            lambda: Period("time", 300),
            lambda: Period(Method.FISCHER, 300, 2, moves=-1),
            lambda: Period(Method.FISCHER, 300, 2, moves=1000),
            lambda: ClockSettings(()),
            lambda: ClockSettings((Period(Method.TIME, 300),) * 9),
            lambda: ClockSettings((Period(Method.TIME, 300, moves=40),)),  # last period ends by moves
            lambda: ClockSettings((Period(Method.TIME, (300, 0)),)),  # Black without time
            lambda: ClockSettings((Period(Method.TIME, 300),), freeze="yes"),
            lambda: ClockSettings((Period(Method.TIME, 300),), name=5),
            lambda: ClockSettings(("period",)),
            lambda: simple(Method.TIME),
        ]
        for number, make in enumerate(bad):
            with self.assertRaises(ValueError, msg=f"case {number}"):
                make()

    def test_what_is_allowed_at_the_limits(self):
        from chessclock.settings import MAX_MOVES, MAX_PERIODS, MAX_SECONDS

        self.assertEqual((MAX_MOVES, MAX_PERIODS, MAX_SECONDS), (999, 8, 359999))
        ClockSettings((Period(Method.FISCHER, MAX_SECONDS, MAX_SECONDS, moves=MAX_MOVES), Period(Method.TIME, 0)))
        ClockSettings((Period(Method.TIME, 300),) * MAX_PERIODS)
        for wrong in ((1.5, 2), (2, 1.5), (True, 2), (2, False), ("1", 2), (None, 2), MAX_SECONDS + 1):
            with self.assertRaises(ValueError, msg=repr(wrong)):
                Period(Method.FISCHER, wrong, 1)
            with self.assertRaises(ValueError, msg=repr(wrong)):
                Period(Method.FISCHER, 300, wrong)
        for wrong in (True, 1.0, "1", None):
            with self.assertRaises(ValueError, msg=repr(wrong)):
                Period(Method.FISCHER, 300, 2, moves=wrong)

    def test_bonus_and_moves_may_be_missing_in_written_settings(self):
        settings = ClockSettings.from_dict({"periods": [{"method": "time", "time": [300, 180]}]})
        self.assertEqual(settings.periods, (Period(Method.TIME, (300, 180), (0, 0), 0),))
        self.assertIs(settings.freeze, False)
        self.assertEqual(settings.name, "")

    def test_a_delay_alone_is_a_time(self):
        ClockSettings((Period(Method.DELAY, 0, 10),))

    def test_freeze_as_the_dgt_3000_ships_it(self):
        expected = {Method.TIME: False, Method.FISCHER: True, Method.DELAY: True, Method.US_DELAY: False}
        for method, freeze in expected.items():
            bonus = 0 if method is Method.TIME else 5
            self.assertIs(simple(method, 300, bonus=bonus).freeze, freeze, method)
        self.assertIs(simple(Method.TIME, 300, freeze=True).freeze, True)
        self.assertIs(simple(Method.FISCHER, 300, bonus=2, freeze=False).freeze, False)

    def test_settings_survive_being_written_down(self):
        settings = ClockSettings(
            (Period(Method.TIME, (7200, 3600), moves=40), Period(Method.US_DELAY, 900, (5, 10))),
            freeze=True,
            name="Vorgabe",
        )
        again = ClockSettings.from_dict(json.loads(json.dumps(settings.to_dict())))
        self.assertEqual(again, settings)
        self.assertEqual(settings.swapped().swapped(), settings)

    def test_written_settings_are_checked(self):
        good = simple(Method.FISCHER, 180, bonus=2).to_dict()
        for change in (
            lambda d: d.pop("periods"),
            lambda d: d.update(periods="x"),
            lambda d: d.update(periods=[]),
            lambda d: d["periods"][0].pop("method"),
            lambda d: d["periods"][0].update(method="sandglass"),
            lambda d: d["periods"][0].update(time=[1]),
            lambda d: d["periods"][0].update(time=None),
            lambda d: d["periods"][0].update(moves="4"),
            lambda d: d.update(periods=[7]),
        ):
            data = copy.deepcopy(good)
            change(data)
            with self.assertRaises(ValueError):
                ClockSettings.from_dict(data)
        with self.assertRaises(ValueError):
            ClockSettings.from_dict([])


class TimeTest(unittest.TestCase):
    """TIME: the time only runs down."""

    def test_only_the_side_to_move_loses_time(self):
        clock = ChessClock(simple(Method.TIME, 300))
        self.assertEqual(clock.phase, Phase.IDLE)
        self.assertEqual(times(clock, 50 * S), (300 * S, 300 * S))  # not started: nothing runs
        self.assertEqual(kinds(clock.start(100 * S)), [EventKind.STARTED])
        self.assertEqual(times(clock, 107 * S), (293 * S, 300 * S))
        events = clock.press(110 * S, W)
        self.assertEqual(kinds(events), [EventKind.PRESSED])
        self.assertEqual(events[0].data, {"move": 1, "used_ns": 10 * S})
        self.assertEqual(times(clock, 113 * S), (290 * S, 297 * S))
        snapshot = clock.snapshot(113 * S)
        self.assertEqual(snapshot.running, B)
        self.assertEqual(snapshot.next_event_in_ns, 297 * S)
        self.assertEqual(clock.next_event_ns(), 110 * S + 300 * S)

    def test_reading_changes_nothing(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        for moment in (5 * S, 400 * S, 1, 299 * S):
            clock.snapshot(moment)
            clock.to_dict(moment)
        # A press at 10 s still counts as made at 10 s.
        clock.press(10 * S, W)
        self.assertEqual(times(clock, 10 * S), (290 * S, 300 * S))

    def test_a_press_out_of_turn_changes_nothing(self):
        clock = ChessClock(simple(Method.TIME, 300))
        self.assertEqual(kinds(clock.press(0, W)), [EventKind.IGNORED])  # not started
        clock.start(0)
        events = clock.press(4 * S, B)
        self.assertEqual(kinds(events), [EventKind.IGNORED])
        self.assertEqual(events[0].data["reason"], "not on the move")
        self.assertEqual(times(clock, 6 * S), (294 * S, 300 * S))
        self.assertEqual(clock.snapshot(6 * S).side(B).moves, 0)

    def test_the_other_side_can_begin(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0, first=B)
        self.assertEqual(times(clock, 5 * S), (300 * S, 295 * S))
        clock = ChessClock(simple(Method.TIME, 300), first=B)
        self.assertEqual(clock.snapshot(0).turn, B)
        self.assertEqual(clock.set_turn(0, W), [])
        clock.start(0)
        self.assertEqual(clock.snapshot(0).running, W)
        self.assertEqual(kinds(clock.set_turn(1, B)), [EventKind.IGNORED])
        self.assertEqual(clock.corrections, [])  # choosing who begins corrects nothing

    def test_time_is_up_at_zero_and_not_before(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        snapshot = clock.snapshot(300 * S - 1)
        self.assertEqual(snapshot.side(W).main_ns, 1)
        self.assertIsNone(snapshot.flag)
        snapshot = clock.snapshot(300 * S)
        self.assertEqual(snapshot.side(W).main_ns, 0)
        self.assertEqual(snapshot.flag, W)
        self.assertTrue(snapshot.side(W).expired)

    def test_a_press_one_nanosecond_before_zero_is_in_time(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        self.assertEqual(kinds(clock.press(300 * S - 1, W)), [EventKind.PRESSED])
        snapshot = clock.snapshot(300 * S)
        self.assertIsNone(snapshot.flag)
        self.assertEqual(snapshot.side(W).main_ns, 1)

    def test_a_press_at_the_moment_of_zero_is_too_late(self):
        clock = ChessClock(simple(Method.TIME, 300))  # TIME: no freeze
        clock.start(0)
        events = clock.press(300 * S, W)
        self.assertEqual(kinds(events), [EventKind.FLAG, EventKind.PRESSED])
        self.assertEqual(events[0].at_ns, 300 * S)
        self.assertEqual(events[0].data, {"first": True, "period": 0})
        snapshot = clock.snapshot(300 * S)
        self.assertEqual(snapshot.flag, W)
        self.assertEqual(snapshot.running, B)  # without freeze the game can go on

    def test_the_flag_falls_at_its_moment_however_late_one_looks(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(7)
        events = clock.poll(100000 * S)
        self.assertEqual(kinds(events), [EventKind.FLAG])
        self.assertEqual(events[0].at_ns, 7 + 300 * S)
        self.assertEqual(clock.poll(100001 * S), [])  # told once only

    def test_without_freeze_the_game_goes_on_and_overtime_is_counted(self):
        clock = ChessClock(simple(Method.TIME, 60))
        clock.start(0)
        clock.poll(70 * S)
        snapshot = clock.snapshot(70 * S)
        self.assertEqual(snapshot.phase, Phase.RUNNING)
        self.assertEqual(snapshot.side(W).overtime_ns, 10 * S)
        self.assertIsNone(snapshot.next_event_in_ns)
        clock.press(75 * S, W)
        self.assertEqual(times(clock, 80 * S), (0, 55 * S))
        clock.press(80 * S, B)
        clock.press(90 * S, W)  # White is on the move for 10 more seconds
        snapshot = clock.snapshot(90 * S)
        self.assertEqual(snapshot.side(W).overtime_ns, 25 * S)
        self.assertEqual(snapshot.side(W).main_ns, 0)
        self.assertEqual(snapshot.side(W).moves, 2)

    def test_the_second_side_gets_no_flag(self):
        clock = ChessClock(simple(Method.TIME, 60))
        clock.start(0)
        clock.press(70 * S, W)  # White's flag fell at 60 s
        events = clock.poll(200 * S)
        self.assertEqual(kinds(events), [EventKind.FLAG])
        self.assertEqual(events[0].side, B)
        self.assertEqual(events[0].at_ns, 130 * S)
        self.assertEqual(events[0].data["first"], False)
        snapshot = clock.snapshot(200 * S)
        self.assertEqual(snapshot.flag, W)
        self.assertTrue(snapshot.side(B).expired)
        self.assertEqual(snapshot.side(B).overtime_ns, 70 * S)

    def test_next_period_for_both_when_one_reaches_zero(self):
        clock = ChessClock(presets.dgt_preset(6).settings)  # 2 h + 30 min
        clock.start(0)
        clock.press(3600 * S, W)  # White used 1 h
        events = clock.poll(3600 * S + 7200 * S + 5 * S)  # Black used 2 h and 5 s
        self.assertEqual(kinds(events), [EventKind.PERIOD, EventKind.PERIOD])
        self.assertEqual([event.side for event in events], [B, W])
        self.assertTrue(all(event.at_ns == 3 * 3600 * S for event in events))
        snapshot = clock.snapshot(3 * 3600 * S + 5 * S)
        self.assertEqual(snapshot.side(W).main_ns, (3600 + 1800) * S)
        self.assertEqual(snapshot.side(B).main_ns, 1800 * S - 5 * S)
        self.assertEqual((snapshot.side(W).period, snapshot.side(B).period), (1, 1))
        self.assertEqual(snapshot.period_flag, (B, 0))
        self.assertEqual(snapshot.period_flag_age_ns, 5 * S)
        self.assertIsNone(snapshot.flag)

    def test_three_periods_then_the_flag(self):
        clock = ChessClock(simple(Method.TIME, 10, 5, 3))
        clock.start(0)
        events = clock.poll(1000 * S)
        self.assertEqual(
            [(event.kind, event.side, event.at_ns // S) for event in events],
            [
                (EventKind.PERIOD, W, 10),
                (EventKind.PERIOD, B, 10),
                (EventKind.PERIOD, W, 15),
                (EventKind.PERIOD, B, 15),
                (EventKind.FLAG, W, 18),
            ],
        )
        snapshot = clock.snapshot(1000 * S)
        self.assertEqual(snapshot.side(B).main_ns, 18 * S)
        self.assertEqual(snapshot.period_flag, (W, 1))
        self.assertEqual(snapshot.flag, W)

    def test_different_times_for_the_sides(self):
        clock = ChessClock(presets.handicap(300, 180))
        clock.start(0)
        clock.press(10 * S, W)
        self.assertEqual(times(clock, 20 * S), (290 * S, 170 * S))
        swapped = ChessClock(presets.handicap(300, 180).swapped())
        self.assertEqual(times(swapped, 0), (180 * S, 300 * S))


class FischerTest(unittest.TestCase):
    def test_the_bonus_comes_with_every_move_and_the_first(self):
        clock = ChessClock(presets.dgt_preset(10).settings)  # 3 min + 2 s
        self.assertEqual(times(clock, 0), (182 * S, 182 * S))
        clock.start(0)
        clock.press(1 * S, W)
        self.assertEqual(times(clock, 1 * S), (183 * S, 182 * S))  # saved one second
        clock.press(11 * S, B)
        self.assertEqual(times(clock, 11 * S), (183 * S, 174 * S))

    def test_freeze_is_on_and_stops_everything(self):
        clock = ChessClock(presets.dgt_preset(10).settings)
        clock.start(0)
        events = clock.poll(500 * S)
        self.assertEqual(kinds(events), [EventKind.FLAG, EventKind.FROZEN])
        self.assertEqual(events[1].at_ns, 182 * S)
        self.assertEqual(clock.phase, Phase.FROZEN)
        for command in (
            lambda: clock.press(501 * S, W),
            lambda: clock.press(501 * S, B),
            lambda: clock.pause(501 * S),
            lambda: clock.resume(501 * S),
            lambda: clock.start(501 * S),
        ):
            self.assertEqual(kinds(command()), [EventKind.IGNORED])
        snapshot = clock.snapshot(900 * S)
        self.assertEqual(snapshot.side(W).overtime_ns, 0)
        self.assertEqual(snapshot.side(B).main_ns, 182 * S)
        self.assertEqual(snapshot.side(W).moves, 0)

    def test_a_press_at_the_frozen_moment_does_not_count(self):
        clock = ChessClock(presets.dgt_preset(10).settings)
        clock.start(0)
        events = clock.press(182 * S, W)
        self.assertEqual(kinds(events), [EventKind.FLAG, EventKind.FROZEN, EventKind.IGNORED])
        self.assertEqual(clock.snapshot(182 * S).side(W).moves, 0)

    def test_no_bonus_after_the_flag(self):
        clock = ChessClock(simple(Method.FISCHER, 10, bonus=5, freeze=False))
        clock.start(0)
        clock.press(20 * S, W)  # flag fell at 15 s
        clock.press(21 * S, B)
        snapshot = clock.snapshot(21 * S)
        self.assertEqual(snapshot.side(W).main_ns, 0)
        self.assertEqual(snapshot.side(B).main_ns, (15 - 1 + 5) * S)

    def test_periods_at_zero_bring_no_second_bonus(self):
        clock = ChessClock(presets.dgt_preset(13).settings)  # 1 h 30 + 30 min, 30 s per move
        clock.start(0)
        clock.poll(5430 * S)  # White uses all of 1:30:30
        snapshot = clock.snapshot(5430 * S)
        self.assertEqual(snapshot.side(W).main_ns, 1800 * S)
        self.assertEqual(snapshot.side(B).main_ns, (5430 + 1800) * S)
        clock.press(5431 * S, W)
        self.assertEqual(clock.snapshot(5431 * S).side(W).main_ns, (1799 + 30) * S)

    def test_period_after_a_number_of_moves_for_each_side_alone(self):
        settings = ClockSettings((Period(Method.FISCHER, 5400, 30, moves=40), Period(Method.FISCHER, 1800, 30)))
        clock = ChessClock(settings)
        clock.start(0)
        now = 0
        for move in range(1, 41):
            now += 10 * S
            events = clock.press(now, W)
            if move < 40:
                self.assertEqual(kinds(events), [EventKind.PRESSED])
                now += 20 * S
                clock.press(now, B)
        self.assertEqual(kinds(events), [EventKind.PRESSED, EventKind.PERIOD])
        self.assertEqual(events[1].data, {"period": 1, "by": "moves"})
        snapshot = clock.snapshot(now)
        # 40 moves of 10 s, the bonus 41 times: for 40 moves and for the 41st.
        self.assertEqual(snapshot.side(W).main_ns, (5400 - 400 + 41 * 30 + 1800) * S)
        self.assertEqual((snapshot.side(W).period, snapshot.side(W).period_moves), (1, 0))
        self.assertEqual((snapshot.side(B).period, snapshot.side(B).period_moves), (0, 39))
        self.assertEqual(snapshot.side(B).main_ns, (5400 - 39 * 20 + 40 * 30) * S)
        self.assertEqual(snapshot.side(W).moves, 40)

    def test_zero_before_the_moves_are_made_is_the_end(self):
        settings = ClockSettings((Period(Method.TIME, 60, moves=40), Period(Method.TIME, 60)), freeze=True)
        clock = ChessClock(settings)
        clock.start(0)
        events = clock.poll(100 * S)
        self.assertEqual(kinds(events), [EventKind.FLAG, EventKind.FROZEN])
        self.assertEqual(events[0].data, {"first": True, "period": 0})
        self.assertEqual(clock.snapshot(100 * S).side(W).period, 0)

    def test_a_period_at_zero_does_not_touch_a_side_in_another_period(self):
        settings = ClockSettings(
            (Period(Method.TIME, 100, moves=1), Period(Method.TIME, 50), Period(Method.TIME, 20))
        )
        clock = ChessClock(settings)
        clock.start(0)
        clock.press(10 * S, W)  # White is in period 1 with 140 s, Black in period 0
        clock.press(20 * S, B)  # Black is in period 1 with 140 s as well
        clock.pause(20 * S)
        clock.set_period(20 * S, B, 0)  # put Black back: the two differ now
        clock.resume(20 * S)
        events = clock.poll(160 * S)  # White reaches zero in period 1
        self.assertEqual([(event.kind, event.side) for event in events], [(EventKind.PERIOD, W)])
        snapshot = clock.snapshot(160 * S)
        self.assertEqual((snapshot.side(W).period, snapshot.side(B).period), (2, 0))
        self.assertEqual(snapshot.side(B).main_ns, 140 * S)


class DelayTest(unittest.TestCase):
    def test_a_fast_move_costs_nothing_and_saves_nothing(self):
        for method in (Method.DELAY, Method.US_DELAY):
            clock = ChessClock(simple(method, 300, bonus=10))
            snapshot = clock.snapshot(0)
            self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (300 * S, 10 * S))
            self.assertEqual(snapshot.side(W).display_ns, 310 * S)
            self.assertEqual(snapshot.side(B).delay_ns, 0)
            clock.start(0)
            snapshot = clock.snapshot(4 * S)
            self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (300 * S, 6 * S))
            clock.press(4 * S, W)
            snapshot = clock.snapshot(4 * S)
            self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (300 * S, 0))
            self.assertEqual((snapshot.side(B).main_ns, snapshot.side(B).delay_ns), (300 * S, 10 * S))

    def test_a_slow_move_costs_what_goes_beyond_the_delay(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))
        clock.start(0)
        snapshot = clock.snapshot(10 * S)  # the delay is used up exactly
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (300 * S, 0))
        snapshot = clock.snapshot(10 * S + 1)
        self.assertEqual(snapshot.side(W).main_ns, 300 * S - 1)
        clock.press(25 * S, W)
        self.assertEqual(times(clock, 25 * S), (285 * S, 300 * S))

    def test_the_flag_falls_after_delay_and_main_time(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))  # freeze on
        clock.start(0)
        self.assertEqual(clock.next_event_ns(), 310 * S)
        self.assertIsNone(clock.snapshot(310 * S - 1).flag)
        events = clock.poll(310 * S)
        self.assertEqual(kinds(events), [EventKind.FLAG, EventKind.FROZEN])

    def test_a_pause_keeps_the_rest_of_the_delay(self):
        clock = ChessClock(simple(Method.US_DELAY, 300, bonus=10))
        clock.start(0)
        clock.pause(4 * S)
        self.assertEqual(clock.snapshot(1000 * S).side(W).delay_ns, 6 * S)
        clock.resume(1000 * S)
        snapshot = clock.snapshot(1009 * S)
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (297 * S, 0))

    def test_delay_and_us_delay_count_the_same(self):
        rng = random.Random(5)
        clocks = [
            ChessClock(simple(method, 60, 30, bonus=5, freeze=False)) for method in (Method.DELAY, Method.US_DELAY)
        ]
        now = 0
        for clock in clocks:
            clock.start(0)
        for _ in range(300):
            now += rng.randrange(0, 9 * S)
            side = clocks[0].snapshot(now).turn
            for clock in clocks:
                clock.press(now, side)
            first, second = (clock.snapshot(now) for clock in clocks)
            self.assertEqual(first.sides, second.sides)
            self.assertEqual(first.flag, second.flag)


class MixedMethodsTest(unittest.TestCase):
    """Own settings may change the method from period to period."""

    def test_time_then_fischer_at_zero(self):
        settings = ClockSettings((Period(Method.TIME, 60), Period(Method.FISCHER, 30, 5)), freeze=False)
        clock = ChessClock(settings)
        clock.start(0)
        clock.poll(60 * S)
        # Both enter the Fischer period and get the bonus of their next move.
        self.assertEqual(times(clock, 60 * S), (35 * S, 95 * S))
        clock.press(61 * S, W)
        self.assertEqual(times(clock, 61 * S), (39 * S, 95 * S))

    def test_time_then_delay_at_zero(self):
        settings = ClockSettings((Period(Method.TIME, 60), Period(Method.DELAY, 30, 5)), freeze=False)
        clock = ChessClock(settings)
        clock.start(0)
        snapshot = clock.snapshot(62 * S)
        # The move under way gets the delay of the new period.
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (30 * S, 3 * S))
        self.assertEqual((snapshot.side(B).main_ns, snapshot.side(B).delay_ns), (90 * S, 0))
        clock.press(62 * S, W)
        self.assertEqual(clock.snapshot(62 * S).side(B).delay_ns, 5 * S)

    def test_fischer_then_time_by_moves(self):
        settings = ClockSettings((Period(Method.FISCHER, 60, 5, moves=2), Period(Method.TIME, 30)))
        clock = ChessClock(settings)
        clock.start(0)
        clock.press(1 * S, W)
        clock.press(2 * S, B)
        clock.press(3 * S, W)  # second move: on into the TIME period, no bonus
        self.assertEqual(clock.snapshot(3 * S).side(W).main_ns, (65 - 1 + 5 - 1 + 30) * S)

    def test_delay_with_two_periods_keeps_the_used_up_delay(self):
        clock = ChessClock(presets.dgt_preset(17).settings)  # 2 h + 15 min, 30 s delay
        clock.start(0)
        snapshot = clock.snapshot(7230 * S)
        white = snapshot.side(W)
        self.assertEqual((white.period, white.main_ns, white.delay_ns), (1, 900 * S, 0))


class PauseAndCorrectionTest(unittest.TestCase):
    def test_no_time_passes_in_a_pause(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        self.assertEqual(kinds(clock.pause(10 * S)), [EventKind.PAUSED])
        self.assertEqual(kinds(clock.pause(11 * S)), [EventKind.IGNORED])
        self.assertEqual(kinds(clock.press(12 * S, W)), [EventKind.IGNORED])
        self.assertEqual(times(clock, 5000 * S), (290 * S, 300 * S))
        self.assertEqual(kinds(clock.resume(5000 * S)), [EventKind.RESUMED])
        self.assertEqual(kinds(clock.resume(5000 * S)), [EventKind.IGNORED])
        self.assertEqual(times(clock, 5001 * S), (289 * S, 300 * S))
        self.assertEqual(clock.snapshot(5001 * S).side(W).move_used_ns, 11 * S)

    def test_a_pause_at_the_moment_of_zero_comes_after_the_flag(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        self.assertEqual(kinds(clock.pause(300 * S)), [EventKind.FLAG, EventKind.PAUSED])

    def test_corrections_need_a_pause(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        for command in (
            lambda: clock.set_time(1 * S, W, 5 * S),
            lambda: clock.add_time(1 * S, W, 5 * S),
            lambda: clock.set_moves(1 * S, W, 5),
            lambda: clock.set_period(1 * S, W, 0),
            lambda: clock.set_turn(1 * S, B),
        ):
            self.assertEqual(kinds(command()), [EventKind.IGNORED])
        self.assertEqual(times(clock, 2 * S), (298 * S, 300 * S))
        self.assertEqual(clock.corrections, [])

    def test_times_can_be_set_and_are_written_down(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        clock.pause(10 * S)
        events = clock.set_time(20 * S, B, 123 * S + 400)
        self.assertEqual(kinds(events), [EventKind.ADJUSTED])
        self.assertEqual(kinds(clock.add_time(21 * S, W, 2 * MIN)), [EventKind.ADJUSTED])
        self.assertEqual(clock.add_time(21 * S, W, 0), [])
        clock.add_time(22 * S, B, -1000 * S)  # never below zero
        self.assertEqual(times(clock, 30 * S), (410 * S, 0))
        self.assertEqual(
            clock.corrections,
            [
                {"side": "black", "what": "main_ns", "before": 300 * S, "after": 123 * S + 400},
                {"side": "white", "what": "main_ns", "before": 290 * S, "after": 410 * S},
                {"side": "black", "what": "main_ns", "before": 123 * S + 400, "after": 0},
            ],
        )
        clock.resume(30 * S)
        self.assertEqual(times(clock, 40 * S), (400 * S, 0))

    def test_a_time_set_to_zero_is_up_as_soon_as_it_runs(self):
        clock = ChessClock(simple(Method.TIME, 300, freeze=True))
        clock.start(0)
        clock.pause(10 * S)
        clock.set_time(10 * S, W, 0)
        self.assertIsNone(clock.snapshot(11 * S).flag)
        clock.resume(20 * S)
        self.assertEqual(clock.next_event_ns(), 20 * S)
        self.assertEqual(kinds(clock.poll(20 * S)), [EventKind.FLAG, EventKind.FROZEN])

    def test_time_given_back_takes_the_flag_back(self):
        clock = ChessClock(simple(Method.FISCHER, 60, bonus=0))  # freeze on
        clock.start(0)
        clock.poll(100 * S)
        self.assertEqual(clock.phase, Phase.FROZEN)
        clock.add_time(100 * S, B, 5 * S)  # the other side: still frozen
        self.assertEqual(clock.phase, Phase.FROZEN)
        clock.add_time(101 * S, W, 60 * S)
        snapshot = clock.snapshot(101 * S)
        self.assertEqual(snapshot.phase, Phase.PAUSED)
        self.assertIsNone(snapshot.flag)
        self.assertFalse(snapshot.side(W).expired)
        clock.resume(110 * S)
        clock.press(120 * S, W)
        self.assertEqual(times(clock, 120 * S), (50 * S, 65 * S))

    def test_the_flag_goes_to_the_other_side_if_its_time_is_up_too(self):
        clock = ChessClock(simple(Method.TIME, 60))
        clock.start(0)
        clock.press(70 * S, W)
        clock.pause(140 * S)  # both are over
        self.assertEqual(clock.snapshot(140 * S).flag, W)
        clock.add_time(140 * S, W, 60 * S)
        snapshot = clock.snapshot(140 * S)
        self.assertEqual(snapshot.flag, B)
        self.assertEqual(snapshot.side(W).overtime_ns, 0)
        clock.add_time(140 * S, B, 60 * S)
        self.assertIsNone(clock.snapshot(140 * S).flag)

    def test_moves_and_period_can_be_set(self):
        settings = ClockSettings((Period(Method.TIME, 600, moves=5), Period(Method.TIME, 300)))
        clock = ChessClock(settings)
        clock.start(0)
        for step in range(3):
            clock.press((2 * step + 1) * S, W)
            clock.press((2 * step + 2) * S, B)
        clock.pause(6 * S)
        clock.set_moves(6 * S, W, 4)  # one press was missed
        snapshot = clock.snapshot(6 * S)
        self.assertEqual((snapshot.side(W).moves, snapshot.side(W).period_moves), (4, 4))
        clock.resume(6 * S)
        events = clock.press(7 * S, W)  # the fifth move ends the period
        self.assertEqual(kinds(events), [EventKind.PRESSED, EventKind.PERIOD])
        clock.pause(7 * S)
        clock.set_period(7 * S, W, 0)
        snapshot = clock.snapshot(7 * S)
        self.assertEqual((snapshot.side(W).period, snapshot.side(W).period_moves), (0, 0))
        self.assertEqual(snapshot.side(W).main_ns, (600 - 4 + 300) * S)  # the time stays
        self.assertEqual([entry["what"] for entry in clock.corrections], ["moves", "period"])
        with self.assertRaises(ValueError):
            clock.set_period(7 * S, W, 2)
        with self.assertRaises(ValueError):
            clock.set_moves(7 * S, W, -1)
        with self.assertRaises(ValueError):
            clock.set_time(7 * S, W, -1)
        with self.assertRaises(ValueError):
            clock.set_time(7 * S, W, MAX_NS + 1)
        for wrong in (1.5, "1", True, None):
            with self.assertRaises(ValueError, msg=repr(wrong)):
                clock.set_time(7 * S, W, wrong)
            with self.assertRaises(ValueError, msg=repr(wrong)):
                clock.add_time(7 * S, W, wrong)
            with self.assertRaises(ValueError, msg=repr(wrong)):
                clock.set_moves(7 * S, W, wrong)
            with self.assertRaises(ValueError, msg=repr(wrong)):
                clock.set_period(7 * S, W, wrong)
        with self.assertRaises(ValueError):
            clock.set_time(7 * S, W, 5 * S, delay_ns=1.5)
        with self.assertRaises(ValueError):
            clock.set_moves(7 * S, W, MAX_COUNTED_MOVES + 1)
        with self.assertRaises(ValueError):
            clock.set_period(7 * S, W, -1)
        with self.assertRaises(ValueError):
            clock.reset(8 * S, settings="blitz")
        with self.assertRaises(ValueError):
            ChessClock("blitz")
        self.assertEqual([entry["what"] for entry in clock.corrections], ["moves", "period"])  # nothing was changed

    def test_the_rest_of_a_delay_can_be_set_within_its_limit(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))
        clock.start(0)
        clock.pause(4 * S)
        clock.set_time(4 * S, W, 200 * S, delay_ns=9 * S)
        snapshot = clock.snapshot(4 * S)
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (200 * S, 9 * S))
        with self.assertRaises(ValueError):
            clock.set_time(4 * S, W, 200 * S, delay_ns=11 * S)
        with self.assertRaises(ValueError):
            clock.set_time(4 * S, B, 200 * S, delay_ns=1)  # Black is not on the move

    def test_the_move_can_be_given_to_the_other_side(self):
        """A press was forgotten: the arbiter stops the clock and puts it right."""
        clock = ChessClock(simple(Method.FISCHER, 300, bonus=5))
        clock.start(0)
        clock.pause(20 * S)
        events = clock.set_turn(21 * S, B)
        self.assertEqual(kinds(events), [EventKind.ADJUSTED])
        self.assertEqual(clock.set_turn(21 * S, B), [])
        snapshot = clock.snapshot(21 * S)
        self.assertEqual(snapshot.turn, B)
        self.assertEqual(snapshot.side(W).moves, 0)  # no move counted
        self.assertEqual(snapshot.side(W).main_ns, 285 * S)  # and no bonus
        self.assertEqual(clock.corrections, [{"side": "black", "what": "turn", "before": "white", "after": "black"}])
        clock.resume(30 * S)
        self.assertEqual(times(clock, 40 * S), (285 * S, 295 * S))

    def test_a_move_given_to_the_other_side_starts_with_its_delay(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))
        clock.start(0)
        clock.pause(4 * S)
        clock.set_turn(4 * S, B)
        snapshot = clock.snapshot(4 * S)
        self.assertEqual((snapshot.side(W).delay_ns, snapshot.side(B).delay_ns), (0, 10 * S))
        self.assertEqual(snapshot.side(B).move_used_ns, 0)
        clock.set_turn(5 * S, W)
        self.assertEqual(clock.snapshot(5 * S).side(W).delay_ns, 10 * S)

    def test_the_limits_of_a_correction_are_allowed(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))
        clock.start(0)
        clock.pause(4 * S)
        clock.set_time(4 * S, W, MAX_NS, delay_ns=10 * S)
        clock.set_time(4 * S, B, 0, delay_ns=0)
        clock.set_moves(4 * S, W, MAX_COUNTED_MOVES)
        snapshot = clock.snapshot(4 * S)
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (MAX_NS, 10 * S))
        self.assertEqual((snapshot.side(B).main_ns, snapshot.side(W).moves), (0, MAX_COUNTED_MOVES))
        clock.add_time(4 * S, W, 5 * S)  # no further than the largest time
        self.assertEqual(clock.snapshot(4 * S).side(W).main_ns, MAX_NS)

    def test_one_nanosecond_takes_the_flag_back(self):
        clock = ChessClock(simple(Method.TIME, 60, freeze=True))
        clock.start(0)
        clock.poll(60 * S)
        clock.set_time(61 * S, W, 0)  # still nothing
        self.assertEqual(clock.phase, Phase.FROZEN)
        clock.set_time(61 * S, W, 1)
        self.assertEqual(clock.phase, Phase.PAUSED)
        self.assertIsNone(clock.snapshot(61 * S).flag)

    def test_a_delay_alone_takes_the_flag_back(self):
        clock = ChessClock(simple(Method.DELAY, 60, bonus=5))
        clock.start(0)
        clock.poll(65 * S)
        self.assertEqual(clock.phase, Phase.FROZEN)
        clock.set_time(66 * S, W, 0, delay_ns=3 * S)
        snapshot = clock.snapshot(66 * S)
        self.assertEqual((snapshot.phase, snapshot.flag, snapshot.side(W).expired), (Phase.PAUSED, None, False))
        clock.resume(70 * S)
        self.assertEqual(kinds(clock.poll(73 * S)), [EventKind.FLAG, EventKind.FROZEN])

    def test_a_time_never_grows_beyond_the_largest(self):
        clock = ChessClock(simple(Method.FISCHER, 99 * 3600 + 3599, bonus=50, freeze=False))
        clock.start(0)
        clock.press(10 * S, W)  # 10 s used, 50 s bonus
        self.assertEqual(clock.snapshot(10 * S).side(W).main_ns, MAX_NS)
        periods = ClockSettings((Period(Method.TIME, 1), Period(Method.TIME, 99 * 3600 + 3599)))
        clock = ChessClock(periods)
        clock.start(0)
        clock.poll(1 * S)
        self.assertEqual(clock.snapshot(1 * S).side(B).main_ns, MAX_NS)

    def test_only_a_running_clock_has_something_coming(self):
        clock = ChessClock(simple(Method.FISCHER, 60, bonus=1))
        self.assertIsNone(clock.next_event_ns())
        self.assertIsNone(clock.snapshot(0).next_event_in_ns)
        clock.start(5 * S)
        self.assertEqual(clock.next_event_ns(), 66 * S)
        clock.pause(10 * S)
        self.assertIsNone(clock.next_event_ns())
        clock.resume(20 * S)
        self.assertEqual(clock.next_event_ns(), 76 * S)
        clock.poll(100 * S)
        self.assertEqual(clock.phase, Phase.FROZEN)
        self.assertIsNone(clock.next_event_ns())

    def test_only_a_delay_period_has_a_delay_to_set(self):
        clock = ChessClock(simple(Method.FISCHER, 300, bonus=10))
        clock.start(0)
        clock.pause(4 * S)
        with self.assertRaises(ValueError):
            clock.set_time(4 * S, W, 200 * S, delay_ns=1)
        clock.set_time(4 * S, W, 200 * S, delay_ns=0)

    def test_starting_with_the_side_already_chosen_keeps_what_was_set(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))
        clock.set_time(0, W, 100 * S, delay_ns=3 * S)
        clock.start(0, first=W)
        snapshot = clock.snapshot(0)
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).delay_ns), (100 * S, 3 * S))

    def test_times_can_be_set_before_the_start(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.set_time(0, B, 180 * S)
        clock.start(0, first=B)
        self.assertEqual(times(clock, 10 * S), (300 * S, 170 * S))

    def test_the_same_time_once_more(self):
        clock = ChessClock(presets.dgt_preset(10).settings)
        clock.start(0)
        clock.press(5 * S, W)
        clock.pause(6 * S)
        clock.add_time(6 * S, W, MIN)
        self.assertEqual(kinds(clock.reset(7 * S)), [EventKind.RESET])
        snapshot = clock.snapshot(8 * S)
        self.assertEqual(snapshot.phase, Phase.IDLE)
        self.assertEqual(snapshot.sides[0], snapshot.sides[1])
        self.assertEqual(snapshot.side(W).main_ns, 182 * S)
        self.assertEqual((snapshot.side(W).moves, snapshot.side(W).used_ns), (0, 0))
        self.assertEqual(clock.corrections, [])
        clock.reset(9 * S, presets.dgt_preset(1).settings, first=B)
        self.assertEqual(clock.snapshot(9 * S).turn, B)
        self.assertEqual(times(clock, 9 * S), (300 * S, 300 * S))


class SidesTest(unittest.TestCase):
    def test_colours_of_python_chess_are_converted_on_purpose_only(self):
        """chess.WHITE is True and would count as side number 1, Black."""
        self.assertIs(Side.from_chess(True), W)
        self.assertIs(Side.from_chess(False), B)
        self.assertIs(W.chess_color, True)
        self.assertIs(B.chess_color, False)
        self.assertIs(W.other, B)
        self.assertIs(B.other, W)
        for wrong in (True, False, 0, 1, "white", None):
            with self.assertRaises(ValueError, msg=repr(wrong)):
                ChessClock(simple(Method.TIME, 300), first=wrong)
            clock = ChessClock(simple(Method.TIME, 300))
            if wrong is not None:
                with self.assertRaises(ValueError, msg=repr(wrong)):
                    clock.start(0, first=wrong)
                with self.assertRaises(ValueError, msg=repr(wrong)):
                    clock.reset(0, first=wrong)
            clock.start(0)
            with self.assertRaises(ValueError, msg=repr(wrong)):
                clock.press(S, wrong)
            clock.pause(2 * S)
            for command in (
                lambda: clock.set_turn(3 * S, wrong),
                lambda: clock.set_time(3 * S, wrong, S),
                lambda: clock.add_time(3 * S, wrong, S),
                lambda: clock.set_moves(3 * S, wrong, 1),
                lambda: clock.set_period(3 * S, wrong, 0),
            ):
                with self.assertRaises(ValueError, msg=repr(wrong)):
                    command()
            self.assertEqual(clock.snapshot(3 * S).turn, W)
            self.assertEqual(clock.corrections, [])


class MomentsTest(unittest.TestCase):
    def test_a_moment_has_to_be_a_whole_number(self):
        clock = ChessClock(simple(Method.TIME, 300))
        for moment in (1.0, "1", None, True):
            with self.assertRaises(ValueError):
                clock.start(moment)

    def test_time_never_goes_back(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(100 * S)
        clock.press(110 * S, W)
        clock.press(105 * S, B)  # counts as made at 110 s
        self.assertEqual(times(clock, 110 * S), (290 * S, 300 * S))
        self.assertEqual(clock.snapshot(50 * S).side(W).main_ns, 290 * S)
        self.assertEqual(clock.snapshot(110 * S).turn, W)

    def test_an_earlier_moment_counts_as_the_last_one(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(100 * S)
        clock.pause(110 * S)
        events = clock.resume(105 * S)
        self.assertEqual(events[0].at_ns, 110 * S)
        self.assertEqual(times(clock, 115 * S), (285 * S, 300 * S))
        events = clock.press(90 * S, W)
        self.assertEqual(events[0].at_ns, 110 * S)
        self.assertEqual(times(clock, 115 * S), (290 * S, 295 * S))

    def test_every_command_moves_the_last_moment_on(self):
        settings = ClockSettings((Period(Method.TIME, 300), Period(Method.TIME, 300)))
        commands = [
            lambda clock, now: clock.set_time(now, W, 100 * S),
            lambda clock, now: clock.set_time(now, W, 290 * S),  # no change
            lambda clock, now: clock.add_time(now, B, S),
            lambda clock, now: clock.set_moves(now, W, 3),
            lambda clock, now: clock.set_moves(now, W, 0),  # no change
            lambda clock, now: clock.set_period(now, B, 1),
            lambda clock, now: clock.set_period(now, B, 0),  # no change
            lambda clock, now: clock.set_turn(now, B),
            lambda clock, now: clock.set_turn(now, W),  # no change
            lambda clock, now: clock.poll(now),
        ]
        for number, command in enumerate(commands):
            clock = ChessClock(settings)
            clock.start(0)
            clock.pause(10 * S)
            command(clock, 200 * S)
            self.assertEqual(clock.resume(100 * S)[0].at_ns, 200 * S, number)
        clock = ChessClock(settings)
        clock.set_turn(200 * S, B)
        self.assertEqual(clock.start(100 * S)[0].at_ns, 200 * S)
        clock.reset(300 * S)
        self.assertEqual(clock.start(100 * S)[0].at_ns, 300 * S)

    def test_a_press_can_count_from_an_earlier_moment(self):
        """A board that needed 2 s to be sure of the move gives them back."""
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        clock.snapshot(12 * S)  # a view looks at the clock meanwhile
        clock.press(10 * S, W)  # noticed at 12 s, made at 10 s
        self.assertEqual(times(clock, 12 * S), (290 * S, 298 * S))

    def test_time_given_back_can_save_from_the_flag(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        self.assertEqual(clock.snapshot(301 * S).flag, W)  # as it looks at 301 s
        self.assertEqual(kinds(clock.press(299 * S, W)), [EventKind.PRESSED])
        self.assertIsNone(clock.snapshot(301 * S).flag)

    def test_but_not_once_the_flag_was_told(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        self.assertEqual(kinds(clock.poll(301 * S)), [EventKind.FLAG])
        clock.press(299 * S, W)
        self.assertEqual(clock.snapshot(301 * S).flag, W)


class RetractTest(unittest.TestCase):
    """A press that was none, of a board that took a piece on its way for moved."""

    def _clock(self, method=Method.FISCHER, seconds=60, bonus=5, **more):
        clock = ChessClock(simple(method, seconds, bonus=bonus, **more))
        clock.start(0)
        return clock

    def test_the_clock_is_as_if_nothing_had_been_pressed(self):
        pressed, never = self._clock(), self._clock()
        pressed.press(10 * S, W)
        events = pressed.retract(12 * S)
        self.assertEqual([(event.kind, event.side) for event in events], [(EventKind.RETRACTED, W)])
        self.assertEqual(pressed.snapshot(12 * S), never.snapshot(12 * S))
        # The real press may carry a moment that lies before the taking back.
        pressed.press(11 * S, W)
        never.press(11 * S, W)
        self.assertEqual(pressed.to_dict(20 * S), never.to_dict(20 * S))
        self.assertEqual(pressed.snapshot(20 * S).side(W).main_ns, (65 - 11 + 5) * S)

    def test_only_the_last_press_and_only_at_once(self):
        def ignored(clock, now=9 * S):
            before = clock.to_dict(now)
            self.assertEqual([event.kind for event in clock.retract(now)], [EventKind.IGNORED])
            self.assertEqual(clock.to_dict(now), before)

        ignored(ChessClock(simple(Method.TIME, 60)))
        ignored(self._clock())
        clock = self._clock()
        clock.press(1 * S, W)
        clock.retract(2 * S)
        ignored(clock)
        clock.press(3 * S, W)
        clock.pause(4 * S)
        ignored(clock)
        clock.resume(5 * S)
        ignored(clock)
        clock.press(6 * S, B)
        clock.reset(7 * S)
        clock.start(8 * S)
        ignored(clock)

    def test_a_press_out_of_turn_changes_nothing(self):
        clock = self._clock()
        clock.press(1 * S, W)
        clock.press(2 * S, W)
        clock.poll(3 * S)
        self.assertEqual(clock.retract(4 * S)[0].kind, EventKind.RETRACTED)
        self.assertEqual(clock.snapshot(4 * S).side(W).main_ns, 61 * S)

    def test_not_after_a_flag_that_was_told(self):
        clock = self._clock(Method.TIME, 10, 0)
        clock.press(1 * S, W)
        self.assertEqual([event.kind for event in clock.poll(12 * S)], [EventKind.FLAG])
        self.assertEqual(clock.retract(12 * S)[0].kind, EventKind.IGNORED)

    def test_the_time_of_the_side_that_pressed_can_run_out(self):
        clock = self._clock(Method.TIME, 10, 0)
        clock.press(9 * S, W)
        clock.retract(11 * S)
        events = clock.poll(11 * S)
        self.assertEqual([(event.kind, event.side, event.at_ns) for event in events], [(EventKind.FLAG, W, 10 * S)])

    def test_a_restart_keeps_nothing_to_take_back(self):
        clock = self._clock()
        clock.press(1 * S, W)
        again = ChessClock.from_dict(clock.to_dict(2 * S))
        again.resume(3 * S)
        self.assertEqual(again.retract(4 * S)[0].kind, EventKind.IGNORED)


class LongRunTest(unittest.TestCase):
    """Hours and many presses must not cost or bring one nanosecond."""

    def test_time_adds_up_exactly_over_hours(self):
        rng = random.Random(2026)
        clock = ChessClock(simple(Method.TIME, 99 * 3600))
        start = now = rng.randrange(10**15)
        clock.start(now)
        used = [0, 0]
        for _ in range(40000):
            step = rng.randrange(1, 12 * S)
            now += step
            side = clock.snapshot(now).turn
            if rng.random() < 0.2:
                clock.poll(now - rng.randrange(0, step))  # somebody looks in between
            clock.press(now, side)
            used[side] += step
        snapshot = clock.snapshot(now)
        total = 99 * 3600 * S
        self.assertGreater(now - start, 60 * 3600 * S)  # more than 60 hours passed
        self.assertEqual(snapshot.side(W).main_ns, total - used[W])
        self.assertEqual(snapshot.side(B).main_ns, total - used[B])
        self.assertEqual(snapshot.side(W).used_ns + snapshot.side(B).used_ns, now - start)
        self.assertEqual(snapshot.side(B).moves, MAX_COUNTED_MOVES)
        self.assertEqual(snapshot.side(W).moves, MAX_COUNTED_MOVES)  # the counter stops, the clock not

    def test_fischer_adds_up_exactly(self):
        rng = random.Random(7)
        clock = ChessClock(simple(Method.FISCHER, 3600, bonus=30))
        now = 5
        clock.start(now)
        used = [0, 0]
        presses = [0, 0]
        for _ in range(3000):
            step = rng.randrange(1, 40 * S)
            now += step
            side = clock.snapshot(now).turn
            clock.press(now, side)
            used[side] += step
            presses[side] += 1
        snapshot = clock.snapshot(now)
        self.assertIsNone(snapshot.flag)
        for side in Side:
            self.assertEqual(snapshot.side(side).main_ns, (3600 + 30) * S + presses[side] * 30 * S - used[side])

    def test_pauses_cost_nothing(self):
        rng = random.Random(11)
        clock = ChessClock(simple(Method.TIME, 3600))
        now = 0
        clock.start(now)
        running = 0
        for _ in range(5000):
            step = rng.randrange(1, S)
            now += step
            running += step
            clock.pause(now)
            now += rng.randrange(0, 100 * S)
            clock.resume(now)
        self.assertEqual(clock.snapshot(now).side(W).main_ns, 3600 * S - running)

    def test_looking_often_or_never_gives_the_same(self):
        for seed in range(30):
            rng = random.Random(seed)
            settings = _random_settings(rng)
            watched, alone = ChessClock(settings), ChessClock(settings)
            told_watched, told_alone = [], []
            now = 0
            watched.start(0)
            alone.start(0)
            for _ in range(60):
                step = rng.randrange(0, 8 * S)
                for part in sorted(rng.randrange(0, step + 1) for _ in range(3)):
                    told_watched += watched.poll(now + part)
                    watched.snapshot(now + part + rng.randrange(0, 20 * S))
                now += step
                side = rng.choice(list(Side))
                told_watched += watched.press(now, side)
                told_alone += alone.press(now, side)
            told_watched += watched.poll(now + 1000 * S)
            told_alone += alone.poll(now + 1000 * S)
            self.assertEqual(told_watched, told_alone, seed)
            self.assertEqual(watched.snapshot(now + 1000 * S), alone.snapshot(now + 1000 * S), seed)


def _random_settings(rng):
    periods = []
    count = rng.randrange(1, 4)
    for index in range(count):
        method = rng.choice(list(Method))
        bonus = 0 if method is Method.TIME else (rng.randrange(0, 5), rng.randrange(0, 5))
        time = (rng.randrange(0, 25), rng.randrange(0, 25))
        if index == 0:
            time = (time[0] + 1, time[1] + 1)
        moves = 0 if index == count - 1 else rng.choice([0, 0, 1, 2, 3, 5])
        periods.append(Period(method, time, bonus, moves))
    return ClockSettings(tuple(periods), freeze=rng.choice([True, False]))


class AgainstTheTickClockTest(unittest.TestCase):
    """Random games on the real clock and on the slow one of the tests."""

    TICK = S // TICKS

    def _same(self, clock, reference, now, trail):
        snapshot = clock.snapshot(now)
        reference.look()
        self.assertEqual(snapshot.phase.value, reference.phase, trail)
        self.assertEqual(int(snapshot.turn), reference.turn, trail)
        for side in Side:
            mine = snapshot.side(side)
            self.assertEqual(mine.main_ns, reference.main[side] * self.TICK, trail)
            self.assertEqual(mine.delay_ns, reference.delay[side] * self.TICK, trail)
            self.assertEqual(mine.period, reference.period[side], trail)
            self.assertEqual(mine.moves, reference.moves[side], trail)
            self.assertEqual(mine.period_moves, reference.period_moves[side], trail)
            self.assertEqual(mine.expired, reference.expired[side], trail)
            self.assertEqual(mine.overtime_ns, reference.overtime[side] * self.TICK, trail)
            self.assertEqual(mine.used_ns, reference.used[side] * self.TICK, trail)
        self.assertEqual(None if snapshot.flag is None else int(snapshot.flag), reference.flag, trail)
        self.assertEqual(
            None if snapshot.period_flag is None else (int(snapshot.period_flag[0]), snapshot.period_flag[1]),
            reference.period_flag,
            trail,
        )
        self.assertEqual(snapshot.period_flag_age_ns, reference.period_flag_age * self.TICK, trail)

    def _game(self, seed, steps):
        rng = random.Random(seed)
        settings = _random_settings(rng)
        first = rng.choice(list(Side))
        clock = ChessClock(settings, first)
        reference = TickClock(settings, int(first))
        trail = [f"seed {seed}", settings.to_dict(), f"first {int(first)}"]
        flags = []
        ticks = 0

        def told(events):
            flags.extend((event.at_ns, int(event.side)) for event in events if event.kind is EventKind.FLAG)

        for _ in range(steps):
            for _ in range(rng.choice([0, 0, 1, 2, 3, 7, 20, 60])):
                reference.tick()
                ticks += 1
            now = ticks * self.TICK
            action = rng.choice(
                ["turn"] * 8
                + ["other", "pause", "resume", "resume", "start", "start", "poll", "look"]
                + ["time", "add", "moves", "period", "side", "restart", "wrong", "wrong"]
                + ["retract", "retract"]
            )
            trail.append((ticks, action))
            turn = clock.snapshot(now).turn
            if action == "turn":
                told(clock.press(now, turn))
                reference.press(int(turn))
            elif action == "retract":
                told(clock.retract(now))
                reference.retract()
            elif action == "other":
                told(clock.press(now, turn.other))
                reference.press(int(turn.other))
            elif action == "pause":
                told(clock.pause(now))
                reference.pause()
            elif action == "resume":
                told(clock.resume(now))
                reference.resume()
            elif action == "start":
                side = rng.choice([None, W, B])
                told(clock.start(now, side))
                reference.start(None if side is None else int(side))
            elif action == "poll":
                told(clock.poll(now))
                reference.settle()
            elif action == "look":
                clock.snapshot(now + rng.randrange(0, 50) * self.TICK)
            elif action == "time":
                side, amount = rng.choice(list(Side)), rng.choice([0, 0, 1, 5, 40])
                trail.append((int(side), amount))
                told(clock.set_time(now, side, amount * self.TICK))
                reference.set_time(int(side), amount)
            elif action == "add":
                side, amount = rng.choice(list(Side)), rng.choice([-8, -1, 1, 8])
                trail.append((int(side), amount))
                before = reference.main[int(side)]
                told(clock.add_time(now, side, amount * self.TICK))
                reference.set_time(int(side), max(0, before + amount))
            elif action == "moves":
                side, amount = rng.choice(list(Side)), rng.randrange(0, 8)
                trail.append((int(side), amount))
                told(clock.set_moves(now, side, amount))
                reference.set_moves(int(side), amount)
            elif action == "period":
                side, number = rng.choice(list(Side)), rng.randrange(0, len(settings.periods))
                trail.append((int(side), number))
                told(clock.set_period(now, side, number))
                reference.set_period(int(side), number)
            elif action == "side":
                side = rng.choice(list(Side))
                trail.append(int(side))
                told(clock.set_turn(now, side))
                reference.set_turn(int(side))
            elif action == "restart":
                # Power cut: what was saved comes back, paused.
                told(clock.poll(now))
                clock = ChessClock.from_dict(json.loads(json.dumps(clock.to_dict(now))))
                reference.pause_as_after_restart()
            elif action == "wrong":
                # A command with a value that cannot be: nothing may change,
                # and a flag that fell unseen must still be told afterwards.
                what, command = rng.choice(_wrong_commands(clock, now, rng.choice(list(Side))))
                trail.append(what)
                before = _all_of(clock, now)
                try:
                    events = command()
                except ValueError:
                    self.assertEqual(_all_of(clock, now), before, trail)
                else:
                    self.assertEqual(events[-1].kind, EventKind.IGNORED, trail)
                    told(events)
                    if what != "start of a number":  # a start that is ignored does not look at the time
                        reference.settle()
            self._same(clock, reference, now, trail)
            # Whatever state the clock is in, it can be saved and read.
            ChessClock.from_dict(clock.to_dict(now))
        told(clock.poll(ticks * self.TICK))
        self.assertEqual(flags, [(tick * self.TICK, side) for tick, side in reference.flags_fell_at], trail)

    def test_random_games(self):
        for seed in range(400):
            self._game(seed, 120)

    def test_long_random_games(self):
        for seed in range(1000, 1010):
            self._game(seed, 1500)


def _all_of(clock, now):
    """Everything a command could have changed."""
    return (
        clock.to_dict(now),
        clock.phase,
        clock.next_event_ns(),
        clock.corrections,
        clock.settings,
        clock._last_ns,
        None if clock._before is None else {name: getattr(clock._before, name) for name in clock._before.__slots__},
        clock.snapshot(now),
    )


def _wrong_commands(clock, now, side):
    """Commands with a value that cannot be, each with what is wrong."""
    count = len(clock.settings.periods)
    other = simple(Method.FISCHER, 77, bonus=7)
    return [
        ("main below 0", lambda: clock.set_time(now, side, -1)),
        ("main too large", lambda: clock.set_time(now, side, MAX_NS + 1)),
        ("main not whole", lambda: clock.set_time(now, side, 1.5)),
        ("main missing", lambda: clock.set_time(now, side, None)),
        ("delay too long", lambda: clock.set_time(now, side, 9 * S, delay_ns=MAX_NS)),
        ("delay below 0", lambda: clock.set_time(now, side, 9 * S, delay_ns=-1)),
        ("delay not whole", lambda: clock.set_time(now, side, 9 * S, delay_ns=True)),
        ("add not whole", lambda: clock.add_time(now, side, 0.5)),
        ("moves below 0", lambda: clock.set_moves(now, side, -1)),
        ("moves too many", lambda: clock.set_moves(now, side, MAX_COUNTED_MOVES + 1)),
        ("moves not whole", lambda: clock.set_moves(now, side, "3")),
        ("period too high", lambda: clock.set_period(now, side, count)),
        ("period below 0", lambda: clock.set_period(now, side, -1)),
        ("period not whole", lambda: clock.set_period(now, side, False)),
        ("press of a colour", lambda: clock.press(now, True)),
        ("turn of a number", lambda: clock.set_turn(now, 1)),
        ("start of a number", lambda: clock.start(now, 0)),
        ("new game for a number", lambda: clock.reset(now, first=1)),
        ("new setting for a number", lambda: clock.reset(now, other, first=1)),
        ("new game without a setting", lambda: clock.reset(now, "blitz")),
        ("pause at no moment", lambda: clock.pause(1.0)),
        ("time for no side", lambda: clock.set_time(now, 0, 9 * S)),
    ]


class RefusedCommandsTest(unittest.TestCase):
    """A command that is refused with an error changes nothing at all."""

    def test_a_refused_delay_leaves_the_main_time(self):
        clock = ChessClock(simple(Method.FISCHER, 10))
        clock.start(0)
        clock.poll(10 * S)  # the flag, frozen
        with self.assertRaises(ValueError):
            clock.set_time(11 * S, W, 60 * S, delay_ns=5 * S)  # FISCHER has no delay
        snapshot = clock.snapshot(11 * S)
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(W).expired), (0, True))
        self.assertEqual((snapshot.phase, snapshot.flag), (Phase.FROZEN, W))
        self.assertEqual(clock.corrections, [])
        again = ChessClock.from_dict(clock.to_dict(11 * S))  # and it can still be saved and read
        self.assertEqual(again.snapshot(0).flag, W)

    def test_a_refused_delay_leaves_a_main_time_that_differs(self):
        clock = ChessClock(simple(Method.DELAY, 300, bonus=10))
        clock.start(0)
        clock.pause(4 * S)
        before = _all_of(clock, 4 * S)
        with self.assertRaises(ValueError):
            clock.set_time(5 * S, W, 200 * S, delay_ns=11 * S)  # one second more than the delay
        with self.assertRaises(ValueError):
            clock.set_time(5 * S, B, 200 * S, delay_ns=1)  # Black is not on the move
        self.assertEqual(_all_of(clock, 4 * S), before)
        self.assertEqual(times(clock, 5 * S), (300 * S, 300 * S))

    def test_a_refused_correction_does_not_lose_the_flag(self):
        for wrong in (
            lambda clock: clock.set_moves(20 * S, W, -1),
            lambda clock: clock.set_period(20 * S, W, 5),
            lambda clock: clock.set_time(20 * S, W, -1),
            lambda clock: clock.set_time(20 * S, W, 5 * S, delay_ns=S),
            lambda clock: clock.add_time(20 * S, W, "x"),
        ):
            clock = ChessClock(simple(Method.FISCHER, 10))
            clock.start(0)
            with self.assertRaises(ValueError):
                wrong(clock)  # nobody has looked at the clock since the flag fell
            events = clock.poll(21 * S)
            self.assertEqual(kinds(events), [EventKind.FLAG, EventKind.FROZEN])
            self.assertEqual([event.at_ns for event in events], [10 * S, 10 * S])
            self.assertEqual(clock.poll(22 * S), [])

    def _clocks(self):
        """Clocks in every state a command can meet, with the present moment."""
        delay = ClockSettings(
            (Period(Method.DELAY, 30, 5, moves=2), Period(Method.FISCHER, 30, 3), Period(Method.TIME, 9))
        )
        idle = ChessClock(delay)
        yield "idle", idle, 0
        running = ChessClock(delay)
        running.start(0)
        running.press(3 * S, W)
        yield "running", running, 7 * S
        unseen = ChessClock(simple(Method.DELAY, 10, bonus=2))
        unseen.start(0)
        yield "flag not seen yet", unseen, 15 * S
        through = ChessClock(simple(Method.TIME, 10, 20, freeze=False))
        through.start(0)
        yield "period and flag not seen yet", through, 45 * S
        paused = ChessClock(delay)
        paused.start(0)
        paused.press(3 * S, W)
        paused.pause(5 * S)
        paused.set_moves(6 * S, B, 4)
        yield "paused", paused, 8 * S
        frozen = ChessClock(simple(Method.FISCHER, 10, bonus=1))
        frozen.start(0)
        frozen.poll(12 * S)
        yield "frozen", frozen, 13 * S
        restored = ChessClock.from_dict(running.to_dict(7 * S))
        yield "restored", restored, 0

    def test_every_refused_command_changes_nothing(self):
        refused = 0
        for state, _, _ in self._clocks():
            for index in range(len(_wrong_commands(ChessClock(simple(Method.TIME, 1)), 0, W))):
                for side in Side:
                    # A clock of its own for every case, and a twin that is left alone.
                    clock, now = next((c, n) for name, c, n in self._clocks() if name == state)
                    twin = next(c for name, c, _ in self._clocks() if name == state)
                    what, command = _wrong_commands(clock, now, side)[index]
                    before = _all_of(clock, now)
                    try:
                        events = command()
                    except ValueError:
                        refused += 1
                        self.assertEqual(_all_of(clock, now), before, (state, what))
                    else:
                        # A command that does not fit the state is ignored before
                        # its value is looked at. Nothing gets lost with it either.
                        self.assertEqual(events[-1].kind, EventKind.IGNORED, (state, what))
                        self.assertEqual(events[:-1] + clock.poll(now), twin.poll(now), (state, what))
                    # From here on both clocks have to go the same way.
                    told = [
                        [
                            each.poll(now + S),
                            each.pause(now + 2 * S),
                            each.resume(now + 3 * S),
                            each.press(now + 4 * S, each.snapshot(now + 4 * S).turn),
                            each.poll(now + 900 * S),
                        ]
                        for each in (clock, twin)
                    ]
                    self.assertEqual(told[0], told[1], (state, what))
                    self.assertEqual(clock.snapshot(now + 901 * S), twin.snapshot(now + 901 * S), (state, what))
                    self.assertEqual(clock.to_dict(now + 901 * S), twin.to_dict(now + 901 * S), (state, what))
        self.assertGreater(refused, 280)

    def test_a_clock_that_was_set_has_used_nothing(self):
        for first in Side:
            clock = ChessClock(simple(Method.DELAY, 300, bonus=5), first)
            for now in (0, 50 * S):  # it does not run yet
                snapshot = clock.snapshot(now)
                for side in Side:
                    mine = snapshot.side(side)
                    self.assertEqual((mine.used_ns, mine.move_used_ns, mine.overtime_ns), (0, 0, 0))
                    self.assertEqual((mine.moves, mine.period_moves, mine.period), (0, 0, 0))
                    self.assertEqual((mine.main_ns, mine.delay_ns), (300 * S, 5 * S if side is first else 0))
                self.assertEqual((snapshot.phase, snapshot.flag, snapshot.period_flag), (Phase.IDLE, None, None))
                self.assertEqual((snapshot.period_flag_age_ns, snapshot.next_event_in_ns), (0, None))

    def test_a_new_game_for_no_side_keeps_the_setting(self):
        three = ClockSettings((Period(Method.TIME, 10), Period(Method.TIME, 10), Period(Method.TIME, 10)))
        clock = ChessClock(three)
        clock.start(0)
        clock.pause(25 * S)  # both sides are in the third period
        with self.assertRaises(ValueError):
            clock.reset(26 * S, simple(Method.TIME, 300), first=1)
        self.assertIs(clock.settings, three)
        snapshot = clock.snapshot(26 * S)  # a setting with one period would have no third
        self.assertEqual((snapshot.side(W).period, snapshot.side(W).main_ns), (2, 5 * S))
        clock.reset(26 * S, simple(Method.TIME, 300), first=B)
        self.assertEqual((clock.snapshot(26 * S).turn, times(clock, 26 * S)), (B, (300 * S, 300 * S)))

    def test_the_largest_times_can_be_started_saved_and_read(self):
        most = 100 * 3600 - 1
        for settings in (
            simple(Method.FISCHER, most, bonus=1),
            simple(Method.FISCHER, most, bonus=most),
            simple(Method.US_DELAY, most, bonus=most),
            simple(Method.TIME, most, most),
            ClockSettings((Period(Method.FISCHER, most, most, moves=1), Period(Method.FISCHER, most, most))),
        ):
            clock = ChessClock(settings)
            self.assertLessEqual(max(times(clock, 0)), MAX_NS)
            ChessClock.from_dict(clock.to_dict(0))
            clock.start(0)
            clock.press(S, W)
            clock.press(2 * S, B)
            self.assertLessEqual(max(times(clock, 3 * S)), MAX_NS)
            again = ChessClock.from_dict(json.loads(json.dumps(clock.to_dict(3 * S))))
            self.assertEqual(again.snapshot(0).sides, clock.snapshot(3 * S).sides)
        clock = ChessClock(simple(Method.FISCHER, most, bonus=1))
        self.assertEqual(times(clock, 0), (MAX_NS, MAX_NS))  # 100 hours less one nanosecond

    def test_a_move_counter_corrected_there_and_back_ends_the_period_as_before(self):
        settings = ClockSettings(
            (Period(Method.TIME, 600, moves=1), Period(Method.TIME, 600, moves=3), Period(Method.TIME, 600))
        )
        clock = ChessClock(settings)
        clock.start(0)
        clock.press(1 * S, W)  # White is in the second period, which ends with move 4
        clock.pause(2 * S)
        clock.set_moves(2 * S, W, 0)
        self.assertEqual(clock.snapshot(2 * S).side(W).period_moves, -1)
        again = ChessClock.from_dict(json.loads(json.dumps(clock.to_dict(2 * S))))
        self.assertEqual(again.snapshot(0).side(W).period_moves, -1)
        clock.set_moves(2 * S, W, 1)
        self.assertEqual(clock.snapshot(2 * S).side(W).period_moves, 0)
        clock.resume(2 * S)
        now = 2 * S
        entered = []
        for _ in range(3):
            now += S
            clock.press(now, B)
            now += S
            entered.append(EventKind.PERIOD in kinds(clock.press(now, W)))
        self.assertEqual(entered, [False, False, True])  # with move 4, as without the correction
        self.assertEqual(clock.snapshot(now).side(W).moves, 4)

    def test_moves_corrected_past_the_end_of_a_period_count_for_the_next_one(self):
        settings = ClockSettings(
            (Period(Method.TIME, 600, moves=2), Period(Method.TIME, 600, moves=2), Period(Method.TIME, 600))
        )
        clock = ChessClock(settings)
        clock.start(0)
        clock.press(1 * S, W)
        clock.pause(2 * S)
        clock.set_moves(2 * S, W, 2)  # a press was forgotten
        clock.set_turn(2 * S, W)
        clock.resume(2 * S)
        clock.press(3 * S, W)
        side = clock.snapshot(3 * S).side(W)
        self.assertEqual((side.moves, side.period, side.period_moves), (3, 1, 1))
        clock.press(4 * S, B)
        clock.press(5 * S, W)  # move 4 ends the second period
        side = clock.snapshot(5 * S).side(W)
        self.assertEqual((side.moves, side.period, side.period_moves), (4, 2, 0))

    def test_moves_corrected_past_two_periods_enter_both(self):
        settings = ClockSettings(
            (Period(Method.TIME, 600, moves=2), Period(Method.TIME, 60, moves=2), Period(Method.TIME, 30))
        )
        clock = ChessClock(settings)
        clock.start(0)
        clock.pause(0)
        clock.set_moves(0, W, 6)
        clock.resume(0)
        events = clock.press(0, W)
        self.assertEqual([e.data["period"] for e in events if e.kind is EventKind.PERIOD], [1, 2])
        side = clock.snapshot(0).side(W)
        self.assertEqual((side.period, side.period_moves, side.main_ns), (2, 3, 690 * S))
        self.assertEqual(ChessClock.from_dict(clock.to_dict(0)).snapshot(0).side(W).period, 2)

    def test_a_move_counter_corrected_downwards_moves_the_end_of_the_period_along(self):
        settings = ClockSettings(
            (Period(Method.TIME, 600, moves=1), Period(Method.TIME, 600, moves=3), Period(Method.TIME, 600))
        )
        clock = ChessClock(settings)
        clock.start(0)
        clock.press(1 * S, W)
        clock.pause(2 * S)
        clock.set_moves(2 * S, W, 0)  # the press did not count: White has made no move
        clock.set_turn(2 * S, W)
        clock.resume(2 * S)
        now = 2 * S
        entered = []
        for _ in range(4):
            now += S
            entered.append(EventKind.PERIOD in kinds(clock.press(now, W)))
            now += S
            clock.press(now, B)
        self.assertEqual(entered, [False, False, False, True])  # still with move 4 of the game


class ForViewsTest(unittest.TestCase):
    """What a view gets has to go through JSON as it is."""

    def test_a_snapshot_in_plain_values(self):
        clock = ChessClock(ClockSettings((Period(Method.TIME, 10), Period(Method.US_DELAY, 60, 5))))
        self.assertEqual(clock.snapshot(0).to_dict()["running"], None)
        clock.start(0)
        clock.poll(12 * S)
        clock.press(13 * S, W)
        plain = json.loads(json.dumps(clock.snapshot(14 * S).to_dict()))
        self.assertEqual(plain["phase"], "running")
        self.assertEqual(plain["turn"], "black")
        self.assertEqual(plain["running"], "black")
        self.assertIsNone(plain["flag"])
        self.assertEqual(plain["period_flag"], {"side": "white", "period": 0})
        self.assertEqual(plain["period_flag_age_ns"], 4 * S)
        self.assertEqual(plain["next_event_in_ns"], 74 * S)
        self.assertIs(plain["restored"], False)
        self.assertEqual(
            plain["sides"]["black"],
            {
                "main_ns": 70 * S,
                "delay_ns": 4 * S,
                "display_ns": 74 * S,
                "period": 1,
                "method": "us-delay",
                "moves": 0,
                "period_moves": 0,
                "expired": False,
                "overtime_ns": 0,
                "used_ns": 1 * S,
                "move_used_ns": 1 * S,
            },
        )
        self.assertEqual(plain["sides"]["white"]["main_ns"], 60 * S)  # the 3 s came out of the delay
        self.assertEqual(plain["sides"]["white"]["moves"], 1)
        clock.poll(500 * S)
        plain = clock.snapshot(500 * S).to_dict()
        self.assertEqual((plain["flag"], plain["running"], plain["next_event_in_ns"]), ("black", "black", None))
        self.assertIs(plain["sides"]["black"]["expired"], True)

    def test_events_in_plain_values(self):
        clock = ChessClock(simple(Method.TIME, 10, 5))
        clock.start(0)
        events = clock.poll(10 * S) + clock.press(11 * S, W) + clock.press(12 * S, W) + clock.pause(13 * S)
        plain = json.loads(json.dumps([event.to_dict() for event in events]))
        entered = {"period": 1, "by": "zero", "reached_zero": "white", "moves": 0}
        self.assertEqual(
            plain,
            [
                {"kind": "period", "side": "white", "data": entered},
                {"kind": "period", "side": "black", "data": entered},
                {"kind": "pressed", "side": "white", "data": {"move": 1, "used_ns": 11 * S}},
                {"kind": "ignored", "side": "white", "data": {"reason": "not on the move"}},
                {"kind": "paused", "side": "black", "data": {}},
            ],
        )
        self.assertEqual(clock.reset(14 * S)[0].to_dict(), {"kind": "reset", "side": None, "data": {}})


class SavedStateTest(unittest.TestCase):
    def _played(self):
        settings = ClockSettings(
            (Period(Method.DELAY, (600, 500), (5, 7), moves=2), Period(Method.FISCHER, 300, 3)), name="x"
        )
        clock = ChessClock(settings)
        clock.start(0)
        clock.press(8 * S, W)
        clock.press(20 * S, B)
        clock.pause(21 * S)
        clock.add_time(21 * S, B, MIN)
        clock.resume(21 * S)
        return clock

    def test_a_running_clock_comes_back_paused_with_the_same_times(self):
        clock = self._played()
        before = clock.snapshot(23 * S + 17)
        saved = json.loads(json.dumps(clock.to_dict(23 * S + 17)))
        again = ChessClock.from_dict(saved)
        after = again.snapshot(5)  # the new system clock starts low
        self.assertEqual(before.phase, Phase.RUNNING)
        self.assertEqual(after.phase, Phase.PAUSED)
        self.assertTrue(after.restored)
        self.assertEqual(after.sides, before.sides)
        self.assertEqual(after.turn, before.turn)
        self.assertEqual(again.settings, clock.settings)
        self.assertEqual(again.corrections, clock.corrections)
        self.assertEqual(again.snapshot(10**12).sides, before.sides)  # and waits
        self.assertEqual(kinds(again.resume(7)), [EventKind.RESUMED])
        self.assertFalse(again.snapshot(7).restored)
        self.assertEqual(again.snapshot(7 + S).side(W).delay_ns, before.side(W).delay_ns - S)

    def test_saving_changes_nothing(self):
        clock = self._played()
        clock.to_dict(500 * S)
        clock.press(22 * S, W)
        self.assertEqual(clock.snapshot(22 * S).side(W).moves, 2)

    def test_every_phase_comes_back_as_it_should(self):
        idle = ChessClock(simple(Method.TIME, 300))
        self.assertEqual(ChessClock.from_dict(idle.to_dict(0)).snapshot(0), idle.snapshot(0))
        frozen = ChessClock(simple(Method.FISCHER, 10, bonus=1))
        frozen.start(0)
        again = ChessClock.from_dict(frozen.to_dict(100 * S))  # the flag fell unseen
        self.assertEqual(again.phase, Phase.FROZEN)
        self.assertEqual(again.snapshot(0).flag, W)
        self.assertFalse(again.snapshot(0).restored)
        paused = self._played()
        paused.pause(30 * S)
        again = ChessClock.from_dict(paused.to_dict(30 * S))
        self.assertEqual(again.snapshot(0).sides, paused.snapshot(30 * S).sides)
        self.assertEqual(again.phase, Phase.PAUSED)

    def test_a_new_game_on_a_restored_clock_is_no_longer_restored(self):
        again = ChessClock.from_dict(self._played().to_dict(23 * S))
        self.assertTrue(again.snapshot(0).restored)
        again.reset(1)
        self.assertFalse(again.snapshot(1).restored)

    def test_what_is_not_a_saved_clock_is_refused(self):
        good = self._played().to_dict(23 * S)
        self.assertEqual(good["version"], STATE_VERSION)
        ChessClock.from_dict(copy.deepcopy(good))
        for key in good:
            data = copy.deepcopy(good)
            del data[key]
            with self.assertRaises(ValueError, msg=key):
                ChessClock.from_dict(data)
            for junk in ("x", -1, 1.5, [1], [1, 2, 3], {"a": 1}, [True, "b"], 10**30, [-1, -1]):
                data = copy.deepcopy(good)
                if data[key] == junk:
                    continue
                data[key] = junk
                try:
                    ChessClock.from_dict(data)
                except ValueError:
                    continue
                # What is accepted has to be a usable clock.
                again = ChessClock.from_dict(data)
                again.resume(0)
                again.snapshot(10 * S)
                json.dumps(again.to_dict(10 * S))
        for other in (None, [], "clock", 5):
            with self.assertRaises(ValueError):
                ChessClock.from_dict(other)

    def test_states_that_cannot_be_are_refused(self):
        good = self._played().to_dict(23 * S)
        for change in (
            {"expired": [True, False]},  # time up without a flag
            {"flag": 0},  # flag without time up
            {"phase": "frozen"},
            {"delay": [0, 8 * S]},  # longer than the delay of the setting
            {"delay": [1, 1]},  # a delay for the side that is not on the move
            {"period": [0, 2]},
            {"turn": 2},
            {"version": 99},
            {"main": [MAX_NS + 1, 0]},
            {"main": [-1, 0]},
            {"moves": [0, -1]},
            {"moves": [MAX_COUNTED_MOVES + 1, 0]},
            {"period_moves": [-MAX_COUNTED_MOVES - 1, 0]},
            {"period_moves": [good["moves"][0] + 1, 0]},  # more moves in the period than in the game
            {"used": [-1, 0]},
            {"overtime": [0, -5]},
            {"period_flag_age": -1},
            {"period": [-1, 0]},
            {"expired": [False]},
            {"expired": [0, 0]},
            {"expired": [False, False, False]},
            {"period_flag": [0, 5]},
            {"period_flag": [0, 1]},  # the last period cannot have ended at 0.00
            {"period_flag": [0, 2]},
            {"moves": [True, 0]},
            {"main": [600 * S, False]},
            {"expired": [True, False], "flag": 0, "main": [1, 500 * S], "delay": [0, 0]},
            {"expired": [True, False], "flag": 0, "main": [0, 500 * S], "delay": [2 * S, 0], "period": [0, 0]},
            {"period_flag": [2, 0]},
            {"period_flag": [0]},
            {"corrections": [1]},
            {"corrections": {}},
            {"turn": True},
        ):
            data = copy.deepcopy(good)
            data.update(change)
            with self.assertRaises(ValueError, msg=str(change)):
                ChessClock.from_dict(data)

    def test_a_period_flag_is_kept(self):
        clock = ChessClock(simple(Method.TIME, 10, 60))
        clock.start(0)
        again = ChessClock.from_dict(json.loads(json.dumps(clock.to_dict(15 * S))))
        snapshot = again.snapshot(0)
        self.assertEqual((snapshot.period_flag, snapshot.period_flag_age_ns), ((W, 0), 5 * S))

    def test_a_time_that_is_up_is_kept(self):
        clock = ChessClock(simple(Method.TIME, 10))
        clock.start(0)
        clock.press(15 * S, W)
        again = ChessClock.from_dict(json.loads(json.dumps(clock.to_dict(30 * S))))
        snapshot = again.snapshot(0)
        self.assertEqual((snapshot.flag, snapshot.side(W).expired, snapshot.side(B).expired), (W, True, True))
        self.assertEqual((snapshot.side(W).overtime_ns, snapshot.side(B).overtime_ns), (5 * S, 5 * S))

    def test_the_file_is_replaced_as_a_whole(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ClockStore(os.path.join(folder, "clock.json"))
            self.assertIsNone(store.load())
            clock = self._played()
            store.save(clock.to_dict(23 * S))
            store.save(clock.to_dict(24 * S))
            self.assertEqual(os.listdir(folder), ["clock.json"])
            again = store.load()
            self.assertEqual(again.snapshot(0).sides, clock.snapshot(24 * S).sides)
            store.clear()
            store.clear()
            self.assertIsNone(store.load())

    def test_a_failed_save_leaves_the_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ClockStore(os.path.join(folder, "clock.json"))
            clock = self._played()
            store.save(clock.to_dict(23 * S))
            with self.assertRaises(TypeError):
                store.save({"version": object()})
            self.assertEqual(os.listdir(folder), ["clock.json"])
            self.assertEqual(store.load().snapshot(0).sides, clock.snapshot(23 * S).sides)

    def test_the_state_is_forced_onto_the_disk(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "clock.json")
            before = os.umask(0)
            self.addCleanup(os.umask, before)
            sizes = []

            def checked(descriptor):
                sizes.append(os.fstat(descriptor).st_size)
                return real_fsync(descriptor)

            real_fsync = os.fsync
            with mock.patch("os.fsync", side_effect=checked) as fsync, mock.patch("os.close", wraps=os.close) as close:
                with mock.patch("os.replace", wraps=os.replace) as replace:
                    ClockStore(path).save(self._played().to_dict(23 * S))
            os.umask(before)
            replace.assert_called_once_with(path + ".new", path)
            self.assertEqual(sizes[0], os.path.getsize(path))  # all of it was written before
            if os.name == "posix":
                self.assertEqual(fsync.call_count, 2)  # the file, then its folder
                self.assertEqual(close.call_count, 1)  # the folder is closed again
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)
            else:
                self.assertGreaterEqual(fsync.call_count, 1)

    def test_a_write_that_fails_half_way_leaves_nothing_behind(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            store = ClockStore(os.path.join(folder, "clock.json"))
            clock = self._played()
            store.save(clock.to_dict(23 * S))
            with mock.patch("os.replace", side_effect=OSError("no space")):
                with self.assertRaises(OSError):
                    store.save(clock.to_dict(24 * S))
            self.assertEqual(os.listdir(folder), ["clock.json"])
            self.assertEqual(store.load().snapshot(0).sides, clock.snapshot(23 * S).sides)

    def test_a_folder_that_cannot_be_opened_is_no_error(self):
        """Not every system lets a folder be forced onto the disk."""
        from unittest import mock

        real_open = os.open

        def no_folders(path, flags, *more, **kwargs):
            if os.path.isdir(path):
                raise PermissionError(path)
            return real_open(path, flags, *more, **kwargs)

        with tempfile.TemporaryDirectory() as folder:
            store = ClockStore(os.path.join(folder, "clock.json"))
            with mock.patch("os.open", side_effect=no_folders):
                store.save(self._played().to_dict(23 * S))
            self.assertIsNotNone(store.load())
            with mock.patch("os.fsync", side_effect=[None, OSError("not here")]):
                store.save(self._played().to_dict(24 * S))
            self.assertIsNotNone(store.load())

    def test_only_a_file_of_a_sensible_size_is_read(self):
        from chessclock.store import MAX_FILE_BYTES

        text = json.dumps(self._played().to_dict(23 * S))
        for size, usable in ((MAX_FILE_BYTES, True), (MAX_FILE_BYTES + 1, False)):
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "clock.json")
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text + " " * (size - len(text)))
                self.assertEqual(os.path.getsize(path), size)
                if usable:
                    self.assertIsNotNone(ClockStore(path).load())
                else:
                    with self.assertLogs("chessclock.store", level="WARNING"):
                        self.assertIsNone(ClockStore(path).load())

    def test_a_damaged_file_is_set_aside(self):
        for content in (b"", b"{", b"[1,2]", b'{"version":1}', b"\xff\xfe\x00", b"null", b"[" * 100000):
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "clock.json")
                with open(path, "wb") as handle:
                    handle.write(content)
                with self.assertLogs("chessclock.store", level="WARNING"):
                    self.assertIsNone(ClockStore(path).load(), content[:20])
                self.assertEqual(os.listdir(folder), ["clock.json.bad"])


CRASHING_PROGRAM = """
import asyncio, sys
from chessclock import ChessClock, Method, Side, simple
from chessclock.service import ClockService
from chessclock.store import ClockStore

async def main():
    clock = ChessClock(simple(Method.FISCHER, 300, bonus=1))
    service = ClockService(clock, ClockStore(sys.argv[1]), save_every=0.01, save_not_before=0.0)
    service.run()
    service.start()
    side = Side.WHITE
    while True:
        await asyncio.sleep(0.003)
        service.press(side)
        side = side.other

asyncio.run(main())
"""


class CrashTest(unittest.TestCase):
    """A program that is killed while it saves again and again."""

    @staticmethod
    def _saved_moves(path: str) -> int:
        """Return how many moves the file holds that the running program writes, -1 without one."""
        if not os.path.exists(path):
            return -1
        clock = ClockStore(path).load()
        if clock is None:
            return -1
        snapshot = clock.snapshot(0)
        return snapshot.side(W).moves + snapshot.side(B).moves

    def test_the_saved_clock_is_whole_whenever_the_program_dies(self):
        import subprocess
        import sys

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for wait in (0.25, 0.31, 0.4):
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "clock.json")
                process = subprocess.Popen([sys.executable, "-c", CRASHING_PROGRAM, path], cwd=root)
                try:
                    # a slow disk may need longer for the first saves than the program for its moves
                    deadline = time.monotonic() + 20
                    while self._saved_moves(path) <= 5 and time.monotonic() < deadline:
                        time.sleep(0.01)
                    time.sleep(wait)
                    self.assertIsNone(process.poll(), "the program ended by itself")
                finally:
                    process.kill()  # at once, without a chance to tidy up
                    process.wait()
                clock = ClockStore(path).load()
                self.assertIsNotNone(clock, os.listdir(folder))
                snapshot = clock.snapshot(0)
                self.assertEqual(snapshot.phase, Phase.PAUSED)
                self.assertTrue(snapshot.restored)
                moves = snapshot.side(W).moves + snapshot.side(B).moves
                self.assertGreater(moves, 5)
                # Fischer: every press brought one second, and nothing else changed a time.
                on_clocks = snapshot.side(W).main_ns + snapshot.side(B).main_ns
                used = snapshot.side(W).used_ns + snapshot.side(B).used_ns
                self.assertEqual(on_clocks, 2 * 301 * S + moves * S - used)
                self.assertNotIn("clock.json.bad", os.listdir(folder))


class ServiceTest(unittest.IsolatedAsyncioTestCase):
    """The service with a clock of the tests that is moved by hand."""

    def setUp(self):
        self.now = 1000 * S
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = ClockStore(os.path.join(self.folder.name, "clock.json"))
        self.heard = []

    def _service(self, settings, **options):
        options.setdefault("save_not_before", 0.0)
        service = ClockService(ChessClock(settings), self.store, now_ns=lambda: self.now, **options)
        service.subscribe(lambda event, snapshot: self.heard.append((event, snapshot)))
        return service

    async def _settle(self, service, rounds=20, wait_for_save=True):
        """Let the watcher do what is due at the moment of the tests. A save
        that it starts is waited for: how long a thread and a disk take is
        not for a test to guess (one run on GitHub read the file too early)."""
        for _ in range(rounds):
            service._wake.set()
            await asyncio.sleep(0.005)
            saving = service._saving
            if wait_for_save and saving is not None and not saving.done():
                await asyncio.wait([saving], timeout=10)

    async def test_commands_reach_listeners_and_the_file(self):
        service = self._service(simple(Method.TIME, 300))
        service.run()
        service.start()
        self.now += 10 * S
        service.press(W)
        await self._settle(service)
        self.assertEqual(kinds(event for event, _ in self.heard), [EventKind.STARTED, EventKind.PRESSED])
        self.assertEqual(self.heard[1][1].side(W).main_ns, 290 * S)
        self.now += 5 * S
        await service.close()
        saved = self.store.load()
        self.assertEqual(saved.snapshot(0).side(B).main_ns, 295 * S)
        self.assertEqual(saved.phase, Phase.PAUSED)

    async def test_the_flag_is_told_with_its_moment(self):
        service = self._service(simple(Method.TIME, 300))
        service.run()
        service.start()
        started = self.now
        self.now += 300 * S + 123456  # the service wakes up a little late
        await self._settle(service)
        flags = [event for event, _ in self.heard if event.kind is EventKind.FLAG]
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].at_ns, started + 300 * S)
        await service.close()

    async def test_it_wakes_up_by_itself_when_the_time_is_up(self):

        clock = ChessClock(ClockSettings((Period(Method.DELAY, 0, 1),), freeze=False))
        service = ClockService(clock, None)
        service.subscribe(lambda event, snapshot: self.heard.append((event, time.monotonic_ns())))
        service.run()
        service.start()
        await asyncio.sleep(1.3)
        flags = [(event, at) for event, at in self.heard if event.kind is EventKind.FLAG]
        self.assertEqual(len(flags), 1)
        event, heard_at = flags[0]
        self.assertGreaterEqual(heard_at, event.at_ns)
        self.assertLess(heard_at - event.at_ns, S // 5)
        await service.close()

    async def test_time_given_back_with_a_press(self):
        service = self._service(simple(Method.TIME, 300))
        service.start()
        self.now += 10 * S
        service.press(W, earlier_ns=2 * S)
        snapshot = service.snapshot()
        self.assertEqual((snapshot.side(W).main_ns, snapshot.side(B).main_ns), (292 * S, 298 * S))

    async def test_a_running_clock_is_saved_again_and_again(self):
        service = self._service(simple(Method.TIME, 300), save_every=5.0)
        service.run()
        service.start()
        await self._settle(service)
        first = self.store.load().snapshot(0).side(W).main_ns
        self.now += 4 * S
        await self._settle(service)
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, first)  # not yet
        self.now += 2 * S
        await self._settle(service)
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 294 * S)
        await service.close()

    async def test_the_clock_goes_on_when_the_disk_fails(self):
        service = self._service(simple(Method.TIME, 300), save_every=5.0)
        calls = []

        def failing(state, number=None):
            calls.append(state)
            raise OSError("disk full")

        self.store.save = failing
        service.run()
        with self.assertLogs("chessclock.service", level="WARNING") as logs:
            service.start()
            await self._settle(service)
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(logs.output), 1)
            service.press(W)
            await self._settle(service)
            self.assertEqual(len(calls), 1)  # a disk that refused is not asked all the time
            self.now += 10 * S
            service.press(B)
            await self._settle(service)
            self.assertEqual(len(calls), 2)  # but again later
        self.assertEqual(len(logs.output), 1)  # said once
        self.assertEqual(service.snapshot().side(B).main_ns, 290 * S)
        del self.store.save  # the disk is back
        self.now += 10 * S
        await self._settle(service)
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 290 * S)
        await service.close()

    async def test_a_slow_disk_does_not_make_the_flag_late(self):
        import threading

        service = self._service(simple(Method.TIME, 300))
        release = threading.Event()
        real_save = self.store.save

        def slow(state, number=None):
            release.wait(5)
            real_save(state, number)

        self.store.save = slow
        service.run()
        service.start()
        await self._settle(service, wait_for_save=False)  # the first save hangs in its thread
        self.now += 300 * S
        await self._settle(service, wait_for_save=False)
        self.assertIn(EventKind.FLAG, kinds(event for event, _ in self.heard))
        release.set()
        await service.close()
        self.assertEqual(self.store.load().snapshot(0).flag, W)

    def test_an_older_state_does_not_replace_a_newer_one(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        first, second = self.store.number(), self.store.number()
        self.assertEqual((first, second), (1, 2))
        self.store.save(clock.to_dict(20 * S), second)
        self.store.save(clock.to_dict(10 * S), first)  # its thread came too late
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 280 * S)
        self.store.save(clock.to_dict(15 * S), second)  # the same number again: too late as well
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 280 * S)
        self.store.save(clock.to_dict(30 * S), self.store.number())
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 270 * S)
        self.store.save(clock.to_dict(40 * S))  # without a number: the newest at this moment
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 260 * S)
        self.store.save(clock.to_dict(50 * S))
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 250 * S)
        self.assertEqual(self.store.number(), 6)  # a save without a number took one as well

    def test_a_number_taken_before_a_save_without_one_is_older(self):
        clock = ChessClock(simple(Method.TIME, 300))
        clock.start(0)
        early = self.store.number()
        self.store.save(clock.to_dict(20 * S))
        self.store.save(clock.to_dict(10 * S), early)
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 280 * S)

    async def test_a_second_service_on_the_same_store_is_saved(self):
        # The numbers of the saves must not begin anew with a service: the
        # store would take them for old ones and drop them without a word.
        first = self._service(simple(Method.TIME, 300))
        first.start()
        for _ in range(3):
            self.now += S
            first.press(first.snapshot().turn)
            await first._save()
        await first.close()
        second = ClockService.restore(self.store, simple(Method.TIME, 300), now_ns=lambda: self.now)
        self.assertEqual(second.snapshot().side(W).moves, 2)
        second.resume()
        second.press(B)
        await second.close()
        saved = self.store.load().snapshot(0)
        self.assertEqual((saved.side(W).moves, saved.side(B).moves), (2, 2))

    async def test_a_new_game_on_the_same_store_is_saved(self):
        service = self._service(simple(Method.TIME, 300))
        service.start()
        await service.close()
        other = ClockService(ChessClock(simple(Method.FISCHER, 180, bonus=2)), self.store, now_ns=lambda: self.now)
        await other.close()
        self.assertEqual(self.store.load().settings.periods[0].method, Method.FISCHER)

    async def test_close_right_after_a_command(self):
        # Up to Python 3.11 ``asyncio.wait_for`` kept a cancellation to
        # itself when it arrived together with what it waited for. The
        # watcher then went on and ``close`` waited for it for ever.
        for command in ("pause", "press", "reset", "nothing"):
            service = self._service(simple(Method.TIME, 300))
            service.run()
            service.start()
            await asyncio.sleep(0.02)  # the watcher waits

            async def stop():
                if command == "press":
                    service.press(W)
                elif command != "nothing":
                    getattr(service, command)()
                await service.close()

            task = asyncio.get_running_loop().create_task(stop())
            done, _ = await asyncio.wait([task], timeout=5)
            still = [left for left in asyncio.all_tasks() if left is not asyncio.current_task()]
            for left in still:  # so that a failure does not hold up the other tests
                left.cancel()
            if still:
                await asyncio.wait(still, timeout=5)
            self.assertTrue(done, command)
            self.assertIsNone(task.exception())
            self.assertIsNone(service._task)
            self.assertEqual(still, [], command)

    async def test_close_while_the_watcher_recovers_from_an_error(self):
        service = self._service(simple(Method.TIME, 300))
        service._seconds_to_wait = lambda now: 1 / 0
        with self.assertLogs("chessclock.service", level="ERROR"):
            task = service.run()
            await asyncio.sleep(0.02)
        closing = asyncio.get_running_loop().create_task(service.close())
        done, _ = await asyncio.wait([closing], timeout=5)
        self.assertTrue(done)
        self.assertTrue(task.cancelled())

    def test_the_watcher_does_not_wait_with_wait_for(self):
        """See ``test_close_right_after_a_command``: on Python 3.12 and later
        that test passes with ``wait_for`` as well."""
        from chessclock import service as service_module

        with open(service_module.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        used = [node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)]
        self.assertNotIn("wait_for", used)
        self.assertIn("call_later", used)

    async def test_a_command_of_a_listener_is_told_after_its_cause(self):
        service = self._service(simple(Method.TIME, 300))
        answers = []

        def arbiter(event, snapshot):
            if event.kind is EventKind.PRESSED:
                answers.append(kinds(service.pause()))  # the command gets its answer at once

        early, late = [], []
        service._listeners.insert(0, lambda event, snapshot: early.append((event.kind, snapshot.phase)))
        service._listeners.insert(1, arbiter)
        service.subscribe(lambda event, snapshot: late.append((event.kind, snapshot.phase)))
        service.start()
        self.now += S
        service.press(W)
        expected = [
            (EventKind.STARTED, Phase.RUNNING),
            (EventKind.PRESSED, Phase.RUNNING),
            (EventKind.PAUSED, Phase.PAUSED),
        ]
        self.assertEqual(early, expected)
        self.assertEqual(late, expected)  # not: paused before pressed
        self.assertEqual([(event.kind, snapshot.phase) for event, snapshot in self.heard], expected)
        self.assertEqual(answers, [[EventKind.PAUSED]])
        self.assertFalse(service._telling)
        self.assertEqual(len(service._to_tell), 0)

    async def test_a_listener_that_commands_on_every_event_does_not_hang(self):
        service = self._service(simple(Method.TIME, 300))
        calls = []

        def always(event, snapshot):
            calls.append(event.kind)
            service.pause()

        service.subscribe(always)
        with self.assertLogs("chessclock.service", "ERROR"):
            service.start()
        self.assertEqual(len(calls), 1000)
        # The clock goes on as usual afterwards.
        service.unsubscribe(always)
        self.assertEqual(kinds(service.resume()), [EventKind.RESUMED])
        self.assertEqual(self.heard[-1][0].kind, EventKind.RESUMED)

    async def test_a_command_during_the_last_save_of_close_is_saved(self):
        store = self.store

        def slow_save(state, number=None):
            time.sleep(0.2)
            ClockStore.save(store, state, number)

        store.save = slow_save
        service = self._service(simple(Method.TIME, 300))
        service.start()
        closing = asyncio.get_running_loop().create_task(service.close())
        await asyncio.sleep(0.05)
        service.press(W)
        await closing
        self.assertEqual(store.load().snapshot(0).side(W).moves, 1)

    async def test_a_listener_that_fails_does_not_block_what_is_told_later(self):
        service = self._service(simple(Method.TIME, 300))

        def broken(event, snapshot):
            if event.kind is EventKind.STARTED:
                service.pause()
                raise RuntimeError("view gone")

        service._listeners.insert(0, broken)
        with self.assertLogs("chessclock.service", level="ERROR"):
            service.start()
        self.assertEqual(kinds(event for event, _ in self.heard), [EventKind.STARTED, EventKind.PAUSED])
        service.resume()
        self.assertEqual(self.heard[-1][0].kind, EventKind.RESUMED)

    async def test_waking_up_does_not_shorten_the_time_given_back(self):
        # A board reports a move a moment after it was made. In between the
        # watcher may have woken up, to save or for nothing at all; that must
        # not fix the time of the player for good.
        service = self._service(simple(Method.TIME, 300), save_every=5.0)
        service.run()
        service.start()
        started = self.now
        self.now = started + 15 * S + 20_000_000
        await self._settle(service)  # woken, and the save every 5 s is due
        self.assertEqual(self.store.load().snapshot(0).side(W).main_ns, 285 * S - 20_000_000)
        self.now = started + 15 * S + 200_000_000
        service.press(W, earlier_ns=300_000_000)
        snapshot = service.snapshot()
        self.assertEqual(snapshot.side(W).main_ns, 300 * S - (15 * S - 100_000_000))
        self.assertEqual(snapshot.side(B).main_ns, 300 * S - 300_000_000)
        await service.close()

    async def test_time_is_not_given_back_past_what_the_clock_did(self):
        settings = ClockSettings((Period(Method.TIME, 10), Period(Method.TIME, 60)))
        service = self._service(settings)
        service.run()
        service.start()
        started = self.now
        self.now = started + 10 * S + 50_000_000
        await self._settle(service)  # the period ended at 10 s, and that was told
        self.assertEqual(kinds(event for event, _ in self.heard).count(EventKind.PERIOD), 2)
        self.now = started + 10 * S + 100_000_000
        service.press(W, earlier_ns=S)  # asks for a moment before the end of the period
        snapshot = service.snapshot()
        # Back to the end of the period, not only to the moment the watcher woke up.
        self.assertEqual(snapshot.side(W).main_ns, 60 * S)
        self.assertEqual(snapshot.side(B).main_ns, 70 * S - 100_000_000)
        await service.close()

    async def test_the_watcher_hears_of_a_shorter_wait(self):
        service = self._service(simple(Method.TIME, 10))
        asked = []
        service.before_due = lambda: asked.append(self.now)
        service.grace_ns = 3600 * S
        service.run()
        service.start()
        self.now += 11 * S
        await self._settle(service)
        self.assertEqual((asked, service.held_ns()), ([], 3599 * S))
        service.grace_ns = S // 2
        await self._settle(service)
        self.assertEqual(asked, [self.now])
        self.assertEqual(kinds(event for event, _ in self.heard)[-1], EventKind.FLAG)
        await service.close()

    async def test_a_failing_listener_does_not_stop_the_others(self):
        service = self._service(simple(Method.TIME, 300))

        def broken(event, snapshot):
            raise RuntimeError("view gone")

        service._listeners.insert(0, broken)
        with self.assertLogs("chessclock.service", level="ERROR"):
            service.start()
        self.assertEqual(len(self.heard), 1)
        service.unsubscribe(broken)
        service.unsubscribe(broken)  # twice does no harm
        with self.assertNoLogs("chessclock.service", level="ERROR"):
            service.pause()
        self.assertEqual(len(self.heard), 2)
        service.subscribe(self.heard.append)
        service.subscribe(self.heard.append)  # a listener is told once
        self.assertEqual(len(service._listeners), 2)

    # The tests below let real time pass and do not nudge the service.

    def _real(self, settings, **options):
        """A service on the real clock whose saves are counted."""
        options.setdefault("save_every", 0.05)
        options.setdefault("save_not_before", 0.01)
        service = ClockService(ChessClock(settings), self.store, **options)
        saved = []
        real_save = self.store.save

        def counting(state, number=None):
            real_save(state, number)
            saved.append(state)

        self.store.save = counting
        return service, saved

    async def _until(self, condition, within=10.0):
        """Wait for something that has to come, however slow thread and disk are."""

        end = time.monotonic() + within
        while not condition():
            if time.monotonic() > end:
                self.fail("waited in vain")
            await asyncio.sleep(0.005)

    async def test_a_command_is_saved_soon_without_anybody_asking(self):
        service, saved = self._real(simple(Method.TIME, 300), save_every=60.0)
        service.run()
        await asyncio.sleep(0.05)
        self.assertEqual(saved, [])  # a clock that was only set has nothing to save
        service.start()
        await self._until(lambda: saved)
        await asyncio.sleep(0.1)
        self.assertEqual(len(saved), 1)  # once, not again and again
        service.press(W)
        await self._until(lambda: len(saved) > 1)
        self.assertEqual(saved[-1]["moves"], [1, 0])
        service.press(W)  # refused: nothing to save
        await asyncio.sleep(0.1)
        self.assertEqual(len(saved), 2)
        service.pause()
        await self._until(lambda: len(saved) > 2)
        self.assertEqual(saved[-1]["phase"], "paused")
        await asyncio.sleep(0.1)
        self.assertEqual(len(saved), 3)
        await service.close()
        self.assertEqual(len(saved), 4)  # once more at the end

    async def test_a_clock_whose_time_is_up_is_not_saved_again_and_again(self):
        """Players who leave without a pause must not wear out the card."""
        service = self._service(simple(Method.TIME, 10), save_every=5.0)
        service.run()
        service.start()
        self.now += 11 * S  # without freeze the clock goes on after the flag
        await self._settle(service)
        kept = self.store.load().to_dict(0)
        self.assertEqual(kept["flag"], int(W))
        self.now += 3600 * S
        await self._settle(service)
        self.assertEqual(self.store.load().to_dict(0), kept)
        service.press(W)  # the clock of Black runs, and its time has to be kept
        self.now += 6 * S
        await self._settle(service)
        self.assertEqual(self.store.load().snapshot(0).side(B).main_ns, 4 * S)
        await service.close()

    async def test_a_running_clock_is_saved_at_its_pace_and_a_paused_one_is_not(self):
        service, saved = self._real(simple(Method.TIME, 300), save_every=0.05)

        service.run()
        began = time.monotonic()
        service.start()
        await self._until(lambda: len(saved) >= 6)  # by itself, again and again
        passed = time.monotonic() - began
        count = len(saved)
        self.assertLessEqual(count, passed / 0.05 + 2)  # and not more often than every 0.05 s
        mains = [state["main"][0] for state in saved[:count]]
        self.assertEqual(mains, sorted(mains, reverse=True))
        self.assertLess(mains[-1], mains[0])
        service.pause()
        await self._until(lambda: saved[-1]["phase"] == "paused")
        await asyncio.sleep(0.1)
        count = len(saved)
        await asyncio.sleep(0.3)
        self.assertEqual(len(saved), count)
        task = service.run()
        self.assertIs(service.run(), task)  # one watcher only
        await service.close()
        self.assertTrue(task.done())
        self.assertIsNot(service.run(), task)  # and a new one after the end
        await service.close()

    async def test_what_happens_during_a_save_is_saved_after_it(self):
        import threading

        service, saved = self._real(simple(Method.TIME, 300), save_every=60.0)
        counting = self.store.save
        release = threading.Event()
        inside = []
        most = []

        def slow(state, number=None):
            inside.append(state)
            most.append(len(inside))
            release.wait(5)
            counting(state, number)
            inside.remove(state)

        self.store.save = slow
        service.run()
        service.start()
        await asyncio.sleep(0.05)  # the first save hangs
        service.press(W)
        await asyncio.sleep(0.05)  # a save is due, but the disk is still busy
        service.press(B)
        await asyncio.sleep(0.05)
        self.assertEqual(saved, [])
        # One save at a time: on a disk that hangs they would use up the
        # threads that the board and the voice need as well.
        self.assertEqual(most, [1])
        release.set()
        await self._until(lambda: len(saved) > 1)
        self.assertEqual([state["moves"] for state in saved], [[0, 0], [1, 1]])
        release.clear()
        service.press(W)
        await asyncio.sleep(0.05)
        closing = asyncio.ensure_future(service.close())  # with a save under way
        await asyncio.sleep(0.05)
        self.assertFalse(closing.done())
        release.set()
        await closing
        self.assertEqual(saved[-1]["moves"], [2, 1])
        self.assertEqual(self.store.load().snapshot(0).side(W).moves, 2)
        self.assertEqual(max(most), 1)

    async def test_a_paused_clock_is_saved_again_after_the_disk_refused(self):
        service = ClockService(ChessClock(simple(Method.TIME, 300)), self.store, save_every=0.1, save_not_before=0.01)
        real_save = self.store.save
        refused = []

        def failing(state, number=None):
            refused.append(state)
            raise OSError("disk full")

        self.store.save = failing
        service.run()
        with self.assertLogs("chessclock.service", level="WARNING") as logs:
            service.start()
            service.pause()
            await self._until(lambda: logs.output)
            self.assertEqual(len(logs.output), 1)  # said at the first refusal
            self.assertEqual(len(refused), 1)
            await asyncio.sleep(0.3)
        self.assertGreaterEqual(len(refused), 2)  # asked again, though nothing runs
        self.assertLessEqual(len(refused), 5)  # at the slow pace
        self.assertEqual(len(logs.output), 1)
        self.store.save = real_save
        await self._until(lambda: os.path.exists(self.store.path))
        self.assertEqual(self.store.load().phase, Phase.PAUSED)
        self.store.save = failing
        with self.assertLogs("chessclock.service", level="WARNING") as logs:
            service.resume()
            await self._until(lambda: logs.output)
            await asyncio.sleep(0.05)
        self.assertEqual(len(logs.output), 1)  # a new refusal is said again
        self.store.save = real_save
        await service.close()

    def _count_rounds(self, service):
        """How often the watcher of ``service`` goes round, in a list."""
        rounds = []
        real = service._seconds_to_wait

        def counting(now):
            rounds.append(now)
            return real(now)

        service._seconds_to_wait = counting
        return rounds

    async def test_without_a_file_nothing_is_saved_and_nothing_complained(self):
        service = ClockService(ChessClock(simple(Method.TIME, 300)), None, save_every=0.01, save_not_before=0.0)
        rounds = self._count_rounds(service)
        service.run()
        with self.assertNoLogs("chessclock.service", level="WARNING"):
            service.start()
            service.press(W)
            await asyncio.sleep(0.3)
            self.assertLessEqual(len(rounds), 3)  # it sleeps until the time is up, it does not spin
            await service.close()
        self.assertEqual(os.listdir(self.folder.name), [])

    async def test_a_wake_up_that_is_no_longer_needed_does_not_come(self):
        service = ClockService(ChessClock(ClockSettings((Period(Method.TIME, 1),))), None)
        rounds = self._count_rounds(service)
        service.run()
        await asyncio.sleep(0.05)
        service.start()  # the watcher sets its alarm for the flag in one second
        await asyncio.sleep(0.2)
        service.pause()  # which will not fall now
        await asyncio.sleep(0.05)
        self.assertEqual(len(rounds), 3)
        await asyncio.sleep(1.0)
        self.assertEqual(len(rounds), 3)  # the alarm was taken back
        self.assertEqual(service.snapshot().phase, Phase.PAUSED)
        await service.close()

    async def test_the_watcher_is_one_task_and_gone_after_close(self):
        service = ClockService(ChessClock(simple(Method.TIME, 300)), None)
        task = service.run()
        self.assertIs(service.run(), task)
        await asyncio.sleep(0.01)
        self.assertFalse(task.done())
        await service.close()
        self.assertTrue(task.cancelled())  # at this moment, not a round of the loop later
        again = service.run()
        self.assertIsNot(again, task)
        again.cancel()  # by somebody else
        await asyncio.wait([again])
        third = service.run()
        self.assertIsNot(third, again)
        self.assertFalse(third.done())
        await service.close()

    async def test_the_watcher_survives_an_error(self):
        from chessclock import service as service_module

        service = ClockService(ChessClock(ClockSettings((Period(Method.TIME, 1),))), None)
        service.subscribe(lambda event, snapshot: self.heard.append((event, snapshot)))
        real_poll = service.clock.poll
        calls = []

        def failing_once(now_ns):
            calls.append(now_ns)
            if len(calls) == 1:
                raise RuntimeError("once")
            return real_poll(now_ns)

        service.clock.poll = failing_once
        pause = service_module.RETRY_AFTER_ERROR
        service_module.RETRY_AFTER_ERROR = 0.5
        self.addCleanup(setattr, service_module, "RETRY_AFTER_ERROR", pause)
        self.assertEqual(pause, 1.0)
        with self.assertLogs("chessclock.service", level="ERROR"):
            service.run()
            await asyncio.sleep(0.1)
            self.assertEqual(calls, [])  # nothing is due, so it does not look
            service.start()
            await asyncio.sleep(1.25)  # the time was up after 1 s
            self.assertEqual(len(calls), 1)  # it waits before it goes on
            await asyncio.sleep(0.6)
        self.assertEqual(len(calls), 2)  # and does not spin
        self.assertIn(EventKind.FLAG, kinds(event for event, _ in self.heard))
        await service.close()

    async def test_a_flag_is_held_back_for_a_move_that_is_not_reported_yet(self):
        service = self._service(simple(Method.TIME, 300))
        service.grace_ns = S // 2
        service.run()
        service.start()
        started = self.now
        self.now = started + 300 * S - 1
        self.assertIsNone(service.held_ns())
        self.now = started + 300 * S + S // 5
        await self._settle(service)
        self.assertEqual(kinds(event for event, _ in self.heard), [EventKind.STARTED])
        self.assertEqual(service.held_ns(), S // 2 - S // 5)
        shown = service.snapshot().side(W)
        self.assertEqual((shown.main_ns, shown.expired), (1, False))
        service.press(W, earlier_ns=S // 5 + 7)  # made right before the flag
        self.assertIsNone(service.held_ns())
        snapshot = service.snapshot()
        self.assertEqual((snapshot.turn, snapshot.side(W).main_ns, snapshot.side(W).expired), (B, 7, False))
        # Nobody moves: the flag falls a little late, but with its own moment.
        due = service.clock.next_event_ns()
        self.now = due + S // 2 - 1
        await self._settle(service)
        self.assertNotIn(EventKind.FLAG, kinds(event for event, _ in self.heard))
        self.now = due + S // 2
        await self._settle(service)
        flags = [event for event, _ in self.heard if event.kind is EventKind.FLAG]
        self.assertEqual([event.at_ns for event in flags], [due])
        await service.close()

    async def test_a_press_that_was_none(self):
        service = self._service(simple(Method.FISCHER, 300, bonus=3))
        service.start()
        before = service.snapshot().side(W).main_ns
        self.now += 10 * S
        service.press(W)
        self.now += 2 * S
        service.retract()
        snapshot = service.snapshot()
        self.assertEqual((snapshot.turn, snapshot.side(W).main_ns), (W, before - 12 * S))
        self.assertEqual(self.heard[-1][0].kind, EventKind.RETRACTED)

    async def test_restore_takes_the_saved_clock_or_a_new_one(self):
        fresh = ClockService.restore(self.store, simple(Method.TIME, 300))
        self.assertEqual(fresh.snapshot().phase, Phase.IDLE)
        service = self._service(presets.dgt_preset(10).settings)
        service.start()
        self.now += 2 * S
        await service.close()
        back = ClockService.restore(self.store, simple(Method.TIME, 300), now_ns=lambda: 5)
        snapshot = back.snapshot()
        self.assertEqual(snapshot.phase, Phase.PAUSED)
        self.assertTrue(snapshot.restored)
        self.assertEqual(snapshot.side(W).main_ns, 180 * S)
        self.assertEqual(snapshot.settings, presets.dgt_preset(10).settings)


class PresetsTest(unittest.TestCase):
    def test_the_presets_of_the_dgt_3000(self):
        h, m = 3600, 60
        expected = {
            1: ("time", [5 * m], 0),
            2: ("time", [10 * m], 0),
            3: ("time", [25 * m], 0),
            4: ("time", [1 * h], 0),
            5: ("time", [2 * h], 0),
            6: ("time", [2 * h, 30 * m], 0),
            7: ("time", [2 * h, 1 * h], 0),
            8: ("time", [2 * h, 1 * h, 30 * m], 0),
            9: ("time", [2 * h, 1 * h, 1 * h], 0),
            10: ("fischer", [3 * m], 2),
            11: ("fischer", [25 * m], 10),
            12: ("fischer", [90 * m], 30),
            13: ("fischer", [90 * m, 30 * m], 30),
            14: ("fischer", [100 * m, 50 * m, 15 * m], 30),
            15: ("delay", [25 * m], 10),
            16: ("delay", [115 * m], 5),
            17: ("delay", [2 * h, 15 * m], 30),
            18: ("delay", [2 * h, 1 * h, 15 * m], 30),
            22: ("us-delay", [5 * m], 2),
            23: ("us-delay", [25 * m], 5),
            24: ("us-delay", [115 * m, 1 * h], 5),
        }
        self.assertEqual([item.dgt_number for item in presets.DGT_3000_PRESETS], sorted(expected))
        for number, (method, period_times, bonus) in expected.items():
            settings = presets.dgt_preset(number).settings
            self.assertEqual([period.method.value for period in settings.periods], [method] * len(period_times))
            self.assertEqual([period.time for period in settings.periods], [(t, t) for t in period_times])
            self.assertTrue(all(period.bonus == (bonus, bonus) for period in settings.periods))
            self.assertTrue(all(period.moves == 0 for period in settings.periods))
            self.assertIs(settings.freeze, method in ("fischer", "delay"))
        for left_out in (19, 20, 21, 25):
            with self.assertRaises(KeyError):
                presets.dgt_preset(left_out)

    def test_keys_are_unique_and_every_preset_runs(self):
        keys = [item.key for item in presets.ALL_PRESETS]
        self.assertEqual(len(keys), len(set(keys)))
        for item in presets.ALL_PRESETS:
            self.assertIs(presets.preset(item.key), item)
            clock = ChessClock(item.settings)
            clock.start(0)
            clock.press(S, W)
            self.assertIn(item.group, presets.GROUPS)
            for language in ("en", "de", "fr"):
                self.assertTrue(item.label(language))

    def test_groups_and_plain_words(self):
        groups = presets.by_group()
        self.assertEqual(sum(len(members) for members in groups.values()), len(presets.ALL_PRESETS))
        for members in groups.values():
            self.assertGreater(len(members), 5)
            lengths = [presets._game_seconds(item.settings) for item in members]
            self.assertEqual(lengths, sorted(lengths))  # shortest game first
        self.assertEqual(groups["blitz"][0].key, "pico-time-1")
        self.assertEqual(groups["classical"][-1].key, "dgt-09")
        self.assertEqual(presets.dgt_preset(10).group, "blitz")
        self.assertEqual(presets.dgt_preset(2).group, "blitz")
        self.assertEqual(presets.dgt_preset(3).group, "rapid")
        self.assertEqual(presets.dgt_preset(4).group, "classical")
        self.assertEqual(presets.dgt_preset(10).label("de"), "Blitz 3 min + 2 s pro Zug")
        self.assertEqual(presets.dgt_preset(10).label("en"), "Blitz 3 min + 2 s per move")
        self.assertEqual(presets.dgt_preset(14).label("de"), "Turnier 1 h 40, dann 50 min, dann 15 min + 30 s pro Zug")
        self.assertEqual(presets.dgt_preset(24).label("de"), "Turnier 1 h 55, dann 1 h + 5 s Aufschub")
        self.assertEqual(presets.describe(presets.handicap(300, 180), "de"), "Blitz 5 min / 3 min")
        mixed = ClockSettings((Period(Method.TIME, 7200, moves=40), Period(Method.FISCHER, (1800, 900), 30)))
        german = "Turnier 40 Züge 2 h, dann 30 min / 15 min (Zeit, Fischer 30 s)"
        english = "Tournament 40 moves 2 h, then 30 min / 15 min (Time, Fischer 30 s)"
        self.assertEqual(presets.describe(mixed, "de"), german)
        self.assertEqual(presets.describe(mixed, "en"), english)
        two = ClockSettings((Period(Method.FISCHER, 60, 5), Period(Method.FISCHER, 60, (10, 20))))
        self.assertEqual(presets.describe(two), "Blitz 1 min, then 1 min (Fischer 5 s, Fischer 10 s / 20 s)")
        both = ClockSettings((Period(Method.DELAY, 60, 5), Period(Method.US_DELAY, 60, 5)))
        self.assertEqual(presets.describe(both), "Blitz 1 min, then 1 min + 5 s delay")
        self.assertEqual(presets.describe(simple(Method.FISCHER, 300, bonus=0), "de"), "Blitz 5 min")
        unequal = simple(Method.FISCHER, 300, bonus=(2, 3))
        self.assertEqual(presets.describe(unequal), "Blitz 5 min + 2 s / 3 s per move")
        # FIDE: blitz up to 10 minutes, rapid below 60, counted with the bonus of 60 moves.
        self.assertEqual(presets.group_of(simple(Method.TIME, 600)), "blitz")
        self.assertEqual(presets.group_of(simple(Method.TIME, 601)), "rapid")
        self.assertEqual(presets.group_of(simple(Method.FISCHER, 300, bonus=5)), "blitz")
        self.assertEqual(presets.group_of(simple(Method.FISCHER, 301, bonus=5)), "rapid")
        self.assertEqual(presets.group_of(simple(Method.TIME, 3599)), "rapid")
        self.assertEqual(presets.group_of(simple(Method.TIME, 3600)), "classical")
        self.assertEqual(presets.group_of(presets.handicap(300, 3600)), "classical")  # the longer side counts
        self.assertEqual(presets.duration(3605), "1 h 00:05")
        self.assertEqual(presets.duration(5400), "1 h 30")
        self.assertEqual(presets.duration(5415), "1 h 30:15")
        self.assertEqual(presets.duration(150), "2 min 30 s")
        self.assertEqual(presets.duration(45), "45 s")
        self.assertEqual(presets.duration(7200), "2 h")


class IndependenceTest(unittest.TestCase):
    """The clock is a package of its own and needs nothing of PicoChess."""

    def test_only_the_standard_library_is_imported(self):
        allowed = {
            "__future__", "asyncio", "collections", "dataclasses", "enum", "functools", "json", "logging", "os",
            "threading", "time", "typing", "chessclock",
        }  # fmt: skip
        folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "chessclock")
        files = [name for name in os.listdir(folder) if name.endswith(".py")]
        self.assertGreaterEqual(len(files), 6)
        for name in files:
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module or ""]
                else:
                    continue
                for module in modules:
                    self.assertIn(module.split(".")[0], allowed, f"{name} imports {module}")

    def test_time_is_taken_off_in_one_place_only(self):
        """Only ``_advance`` and the corrections may lower a main time."""
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "chessclock", "core.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        lowering = set()
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Sub):
                    lowering.add(function.name)
        self.assertEqual(lowering, {"_advance"})


if __name__ == "__main__":
    unittest.main()
