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

"""Tests for two players on the electronic board beside the chess clock."""

import asyncio
import os
import random
import tempfile
import threading
import types
import unittest
import unittest.mock

import chess
import chess.pgn

from chessclock.core import ChessClock, Phase
from chessclock.service import ClockService
from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Period, Side
from dgt.api import Event, Message
from dgt.util import EBoard, Mode
from lichess.host import LichessHostMixin
from lichess.page_texts import REASONS as LICHESS_REASONS
from twoplayers import follow
from twoplayers.feed import Feed, feed
from twoplayers.follow import Kind
from twoplayers.host import (
    DROPPED,
    PASSED_ON,
    TwoPlayersHost,
    install,
    two_players_hold,
    two_players_let_go,
    two_players_position,
    two_players_take_event,
    two_players_take_message,
)
from twoplayers.record import ClockGame, GameStore, clean_name, time_control
from twoplayers.table import Host, Stage, Table
from uci.engine import FairPlayLock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = chess.STARTING_BOARD_FEN
FISCHER = ClockSettings((Period(Method.FISCHER, (300, 300), (3, 3)),))
SECOND = NS_PER_SECOND


def ways(board, move, rng):
    """The positions that a player's hand makes on the way to a move, the last
    one is the position after it."""
    pieces = chess.BaseBoard(board.board_fen())
    seen = []

    def show():
        seen.append(pieces.board_fen())

    after = board.copy()
    after.push(move)
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        short = board.is_kingside_castling(move)
        corner, inside = chess.square(7 if short else 0, rank), chess.square(5 if short else 3, rank)
        king = [(move.from_square, move.to_square)]
        rook = [(corner, inside)]
        for source, target in king + rook if rng.random() < 0.6 else rook + king:
            piece = pieces.remove_piece_at(source)
            show()
            pieces.set_piece_at(target, piece)
            show()
        return seen
    capture = move.to_square
    if board.is_en_passant(move):
        capture = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
    if board.is_capture(move) and rng.random() < 0.5:
        pieces.remove_piece_at(capture)
        show()
    piece = pieces.remove_piece_at(move.from_square)
    show()
    if pieces.piece_at(capture) and capture == move.to_square and rng.random() < 0.5:
        pieces.remove_piece_at(capture)
        show()
    elif chess.square_distance(move.from_square, move.to_square) > 1 and piece.piece_type != chess.KNIGHT:
        # pushed over the squares between
        for square in sorted(chess.SquareSet.between(move.from_square, move.to_square), reverse=rng.random() < 0.5):
            pieces.set_piece_at(square, piece)
            show()
            pieces.remove_piece_at(square)
    pieces.set_piece_at(move.to_square, piece)
    show()
    if pieces.piece_at(capture) and capture != move.to_square:
        pieces.remove_piece_at(capture)
        show()
    if move.promotion:
        pieces.set_piece_at(move.to_square, chess.Piece(move.promotion, piece.color))
        show()
    assert seen[-1] == after.board_fen()
    return seen


class FollowTest(unittest.TestCase):
    def test_every_legal_move_is_read(self):
        rng = random.Random(1)
        for _ in range(15):
            board = chess.Board()
            while not board.is_game_over() and len(board.move_stack) < 120:
                move = rng.choice(list(board.legal_moves))
                shown = ways(board, move, rng)
                reading = follow.read(board, shown[-1], shown[:-1])
                self.assertEqual(reading, follow.Reading(Kind.MOVES, [move]))
                board.push(move)

    def test_moves_of_which_the_way_was_seen(self):
        rng = random.Random(2)
        for _ in range(12):
            board = chess.Board()
            while not board.is_game_over() and len(board.move_stack) < 100:
                then, shown, moves = board.copy(), [], []
                for _ply in range(rng.randint(2, 4)):
                    if then.is_game_over():
                        break
                    moves.append(rng.choice(list(then.legal_moves)))
                    shown += ways(then, moves[-1], rng)
                    then.push(moves[-1])
                reading = follow.read(board, shown[-1], shown[:-1])
                end = board.copy()
                for move in reading.moves:
                    end.push(move)
                if reading.kind is Kind.MOVES:
                    # Several orders can lead to the same position; none may lead to another.
                    self.assertEqual(end.board_fen(), then.board_fen())
                else:
                    known = [b.board_fen() for b in self.positions(board)]
                    self.assertTrue(
                        shown[-1] in known or reading.kind in (Kind.SAME, Kind.SET_UP, Kind.INSTEAD), reading
                    )
                board = then

    @staticmethod
    def positions(board):
        board = board.copy()
        yield board.copy()
        while board.move_stack:
            board.pop()
            yield board.copy()

    def test_two_moves_of_which_only_the_end_was_seen(self):
        board = chess.Board()
        board.push_san("e4")
        after = board.copy()
        after.push_san("d5")
        after.push_san("exd5")
        self.assertEqual(follow.read(board, after.board_fen(), deep=False).kind, Kind.UNKNOWN)
        self.assertEqual(follow.read(board, after.board_fen()).moves, after.move_stack[-2:])

    def test_back_instead_set_up(self):
        board = chess.Board()
        for san in ("e4", "e5", "Nf3", "Nc6"):
            board.push_san(san)
        earlier = board.copy()
        earlier.pop()
        self.assertEqual(follow.read(board, earlier.board_fen()), follow.Reading(Kind.BACK, back=1))
        earlier.pop()
        self.assertEqual(follow.read(board, earlier.board_fen()), follow.Reading(Kind.BACK, back=2))
        self.assertEqual(follow.read(board, START).kind, Kind.SET_UP)
        other = chess.Board()
        for san in ("e4", "e5", "Nf3", "d6"):
            other.push_san(san)
        self.assertEqual(follow.read(board, other.board_fen()), follow.Reading(Kind.INSTEAD, [other.peek()]))
        board.pop()
        board.push_san("d5")
        self.assertEqual(follow.read(board, other.board_fen()), follow.Reading(Kind.INSTEAD, [other.peek()]))

    def test_nonsense(self):
        for placement in ("", "x", "8/8/8/8/8/8/8/8", "8/8/8"):
            self.assertEqual(follow.read(chess.Board(), placement, ["", "y"]).kind, Kind.UNKNOWN)


class FeedTest(unittest.TestCase):
    def test_since_the_position_appeared(self):
        now = [10]
        feed = Feed(lambda: now[0])
        feed.note(START + " w KQkq - 0 1")
        now[0] = 20
        feed.note(START)
        self.assertEqual(feed.settled(START), 10)
        feed.note("8/8/8/8/8/8/8/8")
        now[0] = 30
        self.assertEqual(feed.settled(START), 10)  # an answer that comes late: something else stands there now
        self.assertEqual(feed.last()[0], "8/8/8/8/8/8/8/8")
        self.assertEqual(feed.at(15), START)
        self.assertEqual([moment for _placement, moment in feed.after(10)], [20])

    def test_a_driver_that_notes_nothing(self):
        now = [10]
        feed = Feed(lambda: now[0])
        self.assertEqual(feed.settled(START), 10)
        now[0] = 20
        self.assertEqual(feed.settled(START), 10)
        self.assertEqual(feed.settled("8/8/8/8/8/8/8/8"), 20)
        now[0] = 30
        self.assertEqual(feed.settled(START), 30)

    def test_squares_of_a_dgt_board(self):
        feed = Feed()
        feed.dgt_square(0, 1)
        self.assertIsNone(feed.last())  # nothing is known of the others yet
        feed.dgt_dump(START)
        feed.dgt_square(52, 0)
        self.assertEqual(feed.last()[0], "rnbqkbnr/pppppppp/8/8/8/8/PPPP1PPP/RNBQKBNR")
        feed.dgt_square(36, 1)
        self.assertEqual(feed.last()[0], "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        feed.dgt_square(64, 1)
        feed.dgt_square(36, 0x0D)  # one of the pieces for a draw or a win
        self.assertEqual(feed.last()[0], "rnbqkbnr/pppppppp/8/8/8/8/PPPP1PPP/RNBQKBNR")


class Loop:
    """A clock on the wall and the timers that hang on it."""

    def __init__(self):
        self.now = 1000 * SECOND
        self.timers = []

    def call_later(self, seconds, job):
        timer = Timer(self.now + round(seconds * SECOND), job)
        self.timers.append(timer)
        return timer


class Timer:
    def __init__(self, when, job):
        self.when, self.job, self.on = when, job, True

    def cancel(self):
        self.on = False


class FakeHost(Host):
    def __init__(self, feed):
        self.feed, self.why, self.calls = feed, "", []

    def why_not(self):
        return self.why

    def placement(self):
        last = self.feed.last()
        return None if last is None else last[0]

    def hold(self):
        self.calls.append("hold")

    def release(self):
        self.calls.append("release")

    def show(self, name):
        self.calls.append(name)

    def promote(self, move):
        self.calls.append(move.uci())


class Players:
    """Two players at a board that needs ``delay`` to be sure of a position."""

    def __init__(self, settings=FISCHER, mode="switch", delay=0.35, turned=False, noted=True, store=None, direct=False):
        self.loop = Loop()
        self.delay, self.turned, self.noted = round(delay * SECOND), turned, noted
        self.feed = Feed(lambda: self.loop.now)
        self.host = FakeHost(self.feed)
        if direct:
            self.feed.heard = lambda: self.table.glimpse()
        self.service = ClockService(ChessClock(settings), now_ns=lambda: self.loop.now)
        self.used = True
        self.table = Table(
            self.service,
            self.feed,
            self.host,
            store,
            in_use=lambda: self.used,
            mode=mode,
            call_later=self.loop.call_later,
        )
        self.service.before_due = self.table.catch_up
        self.board = chess.Board()
        self.shown = START
        self.settling = None
        self.taken = None
        self.rng = random.Random(3)

    @property
    def clock(self):
        return self.service.snapshot()

    def raw(self, placement):
        return placement[::-1] if self.turned else placement

    def show(self, placement):
        """The board shows this from now on."""
        self.shown = placement
        if self.noted:
            self.feed.note(self.raw(placement))
        if self.settling is not None:
            self.settling.cancel()
        self.settling = self.loop.call_later(
            self.delay / SECOND, lambda: setattr(self, "taken", self.table.takes_position(self.raw(placement)))
        )

    def wait(self, seconds):
        end = self.loop.now + round(seconds * SECOND)
        while True:
            due = self.service.clock.next_event_ns()
            moments = [timer.when for timer in self.loop.timers if timer.on]
            if due is not None:
                moments.append(max(self.loop.now, due + self.service.grace_ns))
            if not moments or min(moments) > end:
                break
            self.loop.now = max(self.loop.now, min(moments))
            if due is not None and due + self.service.grace_ns <= self.loop.now:
                self.service.do_due()
                continue
            timer = min((timer for timer in self.loop.timers if timer.on), key=lambda timer: timer.when)
            timer.on = False
            timer.job()
            self.loop.timers = [timer for timer in self.loop.timers if timer.on]
        self.loop.now = end

    def begin(self):
        self.show(START)
        self.wait(1)
        self.service.start()
        return self

    def play(self, *sans, think=2.0, hand=0.1, after=2.0):
        for san in sans:
            self.wait(think)
            move = self.board.parse_san(san)
            for placement in ways(self.board, move, self.rng):
                self.wait(hand)
                self.show(placement)
            self.board.push(move)
            self.wait(after)

    def moves(self):
        return [] if self.table.game is None else list(self.table.game.sans)


def in_loop(test):
    """Run the test in an event loop, which the table needs for its writer."""

    def run(self):
        async def body():
            test(self)

        asyncio.run(body())

    run.__name__ = test.__name__
    return run


class SwitchTest(unittest.TestCase):
    """The board works the clock."""

    @in_loop
    def test_a_move_switches_the_clock_at_its_own_moment(self):
        for delay in (0.0, 0.25, 0.35, 0.8, 2.0):
            players = Players(delay=delay).begin()
            players.play("e4", think=2, hand=0.5, after=3)
            clock = players.clock
            self.assertIs(clock.turn, Side.BLACK, delay)
            # 2 s thought, the hand: lifted, over e3, down on e4
            self.assertEqual(clock.side(Side.WHITE).used_ns, round((2 + 3 * 0.5) * SECOND), delay)
            self.assertEqual(clock.side(Side.BLACK).used_ns, 3 * SECOND)
            self.assertEqual(players.moves(), ["e4"])
            self.assertEqual(players.taken, players.shown)

    @in_loop
    def test_a_board_that_notes_nothing_counts_from_its_report(self):
        players = Players(delay=0.5, noted=False).begin()
        players.play("e4", think=2, hand=0.1, after=3)
        self.assertEqual(players.moves(), ["e4"])
        self.assertEqual(players.clock.side(Side.WHITE).used_ns, round(2.8 * SECOND))

    @in_loop
    def test_whole_games_with_all_kinds_of_boards_and_hands(self):
        """Random games: every move is read, every nanosecond counts for the right player."""
        long = ClockSettings((Period(Method.FISCHER, (7200, 7200), (3, 3)),))
        for seed in range(24):
            rng = random.Random(seed)
            delay, direct = rng.choice([0, 0.05, 0.25, 0.35, 0.5]), seed % 2 == 0
            players = Players(long, delay=delay, turned=rng.random() < 0.5, direct=direct).begin()
            players.rng = rng
            hand, think = rng.choice([0.03, 0.1, 0.3, 0.6]), rng.choice([0.0, 0.3, 3])
            used, last = [0, 0], players.loop.now
            for _ in range(50):
                if players.board.is_game_over():
                    break
                move, side = rng.choice(list(players.board.legal_moves)), Side.from_chess(players.board.turn)
                players.wait(rng.random() * think)
                for placement in ways(players.board, move, rng):
                    players.wait(rng.random() * hand)
                    players.show(placement)
                used[side] += players.loop.now - last
                last = players.loop.now
                players.board.push(move)
                if rng.random() < 0.3:
                    players.wait(2.5)
                    clock = players.clock
                    self.assertEqual(players.moves(), sans(players.board), seed)
                    if clock.phase is Phase.RUNNING:
                        self.assertIs(clock.turn, Side.from_chess(players.board.turn), seed)
                        used_now = list(used)
                        used_now[clock.turn] += players.loop.now - last
                        for side in Side:
                            self.assertAlmostEqual(used_now[side], clock.side(side).used_ns, delta=1000, msg=str(seed))

    @in_loop
    def test_a_move_in_the_last_moment_saves_the_time(self):
        settings = ClockSettings((Period(Method.TIME, (60, 60)),))
        for early, flag in ((0.1, False), (-0.1, True)):
            players = Players(settings, delay=0.25).begin()
            players.wait(60 - early)
            players.show("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
            players.board.push_san("e4")
            players.wait(3)
            white = players.clock.side(Side.WHITE)
            self.assertEqual(white.expired, flag)
            self.assertIs(players.clock.turn, Side.BLACK)
            self.assertEqual(players.moves(), ["e4"])
            if not flag:
                self.assertEqual(white.main_ns, round(early * SECOND))

    @in_loop
    def test_a_flag_that_nobody_prevents_falls_at_its_moment(self):
        players = Players(ClockSettings((Period(Method.TIME, (60, 60)),))).begin()
        players.wait(60.1)
        self.assertFalse(players.clock.side(Side.WHITE).expired)  # held back for a moment
        self.assertGreater(players.service.held_ns(), 0)
        players.wait(0.3)
        self.assertTrue(players.clock.side(Side.WHITE).expired)
        self.assertIsNone(players.service.held_ns())

    @in_loop
    def test_a_change_of_mind_right_after_the_move(self):
        players = Players().begin()
        players.play("e4", "e5", "Nf3", think=2, hand=0, after=1)
        before = players.clock.side(Side.WHITE)
        self.assertEqual(before.moves, 2)
        after_e5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR"
        players.show(after_e5)
        players.wait(1.5)
        clock = players.clock
        self.assertIs(clock.turn, Side.WHITE)
        self.assertEqual(clock.side(Side.WHITE).moves, 1)
        self.assertEqual(players.moves(), ["e4", "e5"])
        # as if White had thought all the time: no bonus for the move that was none
        self.assertEqual(clock.side(Side.WHITE).used_ns, 2 * SECOND + round(5.5 * SECOND))
        self.assertEqual(clock.side(Side.BLACK).used_ns, 3 * SECOND)

    @in_loop
    def test_another_square_for_the_same_piece(self):
        for wait, late in ((1, False), (5, True)):
            players = Players().begin()
            players.play("e4", think=2, hand=0, after=wait)
            players.show("rnbqkbnr/pppppppp/8/8/8/4P3/PPPP1PPP/RNBQKBNR")
            players.wait(2)
            self.assertEqual(players.moves(), ["e3"])
            self.assertIs(players.clock.turn, Side.BLACK)
            used = players.clock.side(Side.WHITE).used_ns
            self.assertEqual(used, (2 if late else 2 + wait) * SECOND)
            self.assertEqual(players.clock.side(Side.WHITE).moves, 1)

    @in_loop
    def test_moves_taken_back_later(self):
        players = Players().begin()
        players.play("e4", "e5", "Nf3", "Nc6", after=5)
        players.board.pop()
        players.show(players.board.board_fen())
        players.wait(0.5)
        self.assertEqual(len(players.moves()), 4)  # it may be on its way only
        players.wait(1)
        clock = players.clock
        self.assertEqual(players.moves(), ["e4", "e5", "Nf3"])
        self.assertIs(clock.phase, Phase.RUNNING)
        self.assertIs(clock.turn, Side.BLACK)
        self.assertEqual([clock.side(side).moves for side in Side], [2, 1])
        for _ in range(3):
            players.board.pop()
        players.show("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(2)
        self.assertEqual(players.moves(), ["e4", "e5"])
        self.assertIs(players.clock.turn, Side.WHITE)

    @in_loop
    def test_a_piece_in_the_air_and_a_wrong_move(self):
        players = Players().begin()
        players.play("e4")
        players.show("rnbqkbnr/pppp1ppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(5)
        self.assertEqual(players.table.notice, "")
        players.wait(2)
        self.assertEqual((players.table.notice, players.table.squares), ("unknown", ["e7"]))
        players.show(players.board.board_fen())
        players.wait(1)
        self.assertEqual(players.table.notice, "")
        self.assertIs(players.clock.turn, Side.BLACK)
        self.assertEqual(players.clock.side(Side.BLACK).used_ns, 10 * SECOND)

    @in_loop
    def test_pieces_set_up_again_while_the_clock_runs(self):
        for order in (1, 2, 3):
            players = Players().begin()
            players.play("e4", "e5", "Nf3", "Nc6", "Bb5", after=4)
            pieces = chess.BaseBoard(players.board.board_fen())
            home = [("b5", "f1"), ("f3", "g1"), ("e4", "e2"), ("c6", "b8"), ("e5", "e7")]
            random.Random(order).shuffle(home)
            for source, target in home:
                piece = pieces.remove_piece_at(chess.parse_square(source))
                players.wait(0.4)
                players.show(pieces.board_fen())
                pieces.set_piece_at(chess.parse_square(target), piece)
                players.wait(0.6)
                players.show(pieces.board_fen())
            players.wait(3)
            self.assertIs(players.clock.phase, Phase.PAUSED, order)
            self.assertEqual(players.table.notice, "set_up")
            self.assertEqual(players.moves(), ["e4", "e5", "Nf3", "Nc6", "Bb5"], order)
            # They put the pieces back and go on.
            players.show(players.board.board_fen())
            players.wait(1)
            players.service.resume()
            players.play("a6")
            self.assertEqual(players.table.notice, "")
            self.assertEqual(players.moves()[-1], "a6")

    @in_loop
    def test_the_clock_runs_on_although_the_pieces_were_set_up(self):
        players = Players().begin()
        players.play("e4", "e5", "Nf3", "Nc6")
        players.show(START)
        players.wait(2)
        self.assertIs(players.clock.phase, Phase.PAUSED)
        players.service.resume()
        players.wait(8)
        self.assertIs(players.clock.phase, Phase.RUNNING)  # not stopped again at once
        self.assertEqual(players.table.notice, "unknown")

    @in_loop
    def test_mate_stops_the_clock_once(self):
        players = Players().begin()
        players.play("f3", "e5", "g4", "Qh4", after=1)
        self.assertIs(players.clock.phase, Phase.RUNNING)
        players.wait(1.5)
        self.assertIs(players.clock.phase, Phase.PAUSED)
        self.assertEqual(players.table.view()["suggest"], "0-1")
        self.assertEqual(players.table.notice, "checkmate")
        self.assertEqual(players.table.game.result, "*")  # the players enter it
        players.service.resume()
        players.wait(5)
        self.assertIs(players.clock.phase, Phase.RUNNING)
        # Taken back, played anew: it is a mate again.
        players.board.pop()
        players.show(players.board.board_fen())
        players.wait(3)
        self.assertEqual(players.table.notice, "")
        players.play("Qh4", after=3)
        self.assertIs(players.clock.phase, Phase.PAUSED)

    @in_loop
    def test_a_queen_pushed_over_a_mate_goes_on(self):
        players = Players().begin()
        players.play("f3", "e5", "g4", "Nc6", "Nh3")
        # over h4, which is no mate here, but over f6 and g5 as well: no pause on the way
        players.play("Qf6", hand=0.5)
        self.assertIs(players.clock.phase, Phase.RUNNING)

    @in_loop
    def test_a_press_by_hand_counts_when_the_move_stands(self):
        players = Players(delay=0.8).begin()
        players.wait(2)
        players.show("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(0.1)
        self.assertTrue(players.table.takes_press(Side.WHITE, players.loop.now))
        players.wait(3)
        self.assertEqual(players.moves(), ["e4"])
        self.assertEqual(players.table.notice, "")
        self.assertEqual(players.clock.side(Side.WHITE).used_ns, 2 * SECOND)
        self.assertEqual(players.clock.side(Side.WHITE).moves, 1)

    @in_loop
    def test_a_press_without_a_move(self):
        players = Players().begin()
        players.wait(2)
        self.assertTrue(players.table.takes_press(Side.WHITE, players.loop.now))
        players.wait(0.9)
        self.assertEqual(players.table.notice, "")
        players.wait(0.3)
        self.assertEqual(players.table.notice, "no_move")
        self.assertIs(players.clock.turn, Side.WHITE)
        self.assertTrue(players.table.takes_press(Side.BLACK, players.loop.now))  # not on the move: nothing
        self.assertFalse(players.table.by_hand)
        # The board is right: the move follows.
        players.play("e4")
        self.assertEqual((players.table.notice, players.moves()), ("", ["e4"]))
        # The board is wrong: pressed again, the clock goes on without it.
        self.assertTrue(players.table.takes_press(Side.BLACK, players.loop.now))
        players.wait(2)
        self.assertFalse(players.table.takes_press(Side.BLACK, players.loop.now))
        self.assertTrue(players.table.by_hand)
        self.assertEqual(players.table.notice, "by_hand")
        players.service.press(Side.BLACK)
        self.assertFalse(players.table.takes_press(Side.WHITE, players.loop.now))
        players.play("e5")
        self.assertEqual(players.moves(), ["e4"])
        self.assertIs(players.clock.turn, Side.WHITE)

    @in_loop
    def test_the_second_press_comes_too_late(self):
        players = Players().begin()
        players.table.takes_press(Side.WHITE, players.loop.now)
        players.wait(12)
        self.assertTrue(players.table.takes_press(Side.WHITE, players.loop.now))
        self.assertFalse(players.table.by_hand)

    @in_loop
    def test_a_move_counts_before_a_pause(self):
        players = Players(delay=0.8).begin()
        players.wait(2)
        players.show("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(0.2)
        players.table.catch_up(stops=True)  # as the command does
        players.service.pause()
        self.assertIs(players.clock.turn, Side.BLACK)
        self.assertEqual(players.moves(), ["e4"])
        self.assertEqual(players.clock.side(Side.WHITE).used_ns, 2 * SECOND)

    @in_loop
    def test_moves_made_in_a_pause_count_from_its_end(self):
        players = Players().begin()
        players.play("e4", after=1)
        players.service.pause()
        players.play("e5", after=5)
        self.assertEqual(players.moves(), ["e4"])
        players.service.resume()
        players.wait(2)
        self.assertEqual(players.moves(), ["e4", "e5"])
        self.assertEqual(players.clock.side(Side.BLACK).used_ns, SECOND)

    @in_loop
    def test_set_up_too_late(self):
        players = Players()
        players.show("8/8/8/8/8/8/8/8")
        players.wait(1)
        players.service.start()
        self.assertEqual((players.table.notice, players.table.stage), ("not_set_up", Stage.OFF))
        self.assertIsNone(players.table.takes_position("8/8/8/8/8/8/8/7K"))
        players.show(START)
        players.wait(1)
        self.assertEqual((players.table.notice, players.table.stage), ("", Stage.PLAYING))
        players.play("e4")
        self.assertEqual(players.moves(), ["e4"])

    @in_loop
    def test_a_clock_without_the_board(self):
        for why, mode, notice in (("no_board", "switch", ""), ("online", "switch", "online"), ("", "off", "")):
            players = Players(mode=mode)
            players.host.why = why
            players.begin()
            self.assertEqual((players.table.stage, players.table.notice), (Stage.OFF, notice))
            self.assertFalse(players.table.takes_press(Side.WHITE, players.loop.now))
            self.assertIsNone(players.table.takes_position(START))
            self.assertEqual(players.host.calls, [])

    @in_loop
    def test_the_players_have_left(self):
        players = Players().begin()
        players.play("e4")
        players.service.pause()
        players.wait(300)
        self.assertIs(players.table.stage, Stage.PLAYING)
        players.used = False
        players.wait(61)
        self.assertIs(players.table.stage, Stage.OVER)
        self.assertEqual(players.host.calls, ["hold", "release"])
        # What stands on the board is not for PicoChess until the pieces are set up.
        self.assertIsNotNone(players.table.takes_position("8/8/8/8/8/8/8/7K"))
        self.assertIsNone(players.table.takes_position(START))
        self.assertIsNone(players.table.takes_position("8/8/8/8/8/8/8/7K"))

    @in_loop
    def test_nobody_keeps_the_board_for_ever(self):
        """The time is up and everybody goes home, whatever the clock does then."""
        for freeze in (True, False):
            for by_hand in (False, True):
                settings = ClockSettings((Period(Method.TIME, (60, 60)),), freeze=freeze)
                players = Players(settings).begin()
                players.play("e4")
                if by_hand:
                    for _ in range(2):
                        players.table.takes_press(Side.BLACK, players.loop.now)
                        players.wait(2)
                    self.assertTrue(players.table.by_hand)
                players.wait(200)
                self.assertTrue(players.clock.side(Side.BLACK).expired)
                self.assertIs(players.table.stage, Stage.PLAYING)
                players.used = False
                players.wait(61)
                self.assertIs(players.table.stage, Stage.OVER, (freeze, by_hand))
                self.assertEqual(players.host.calls[-1], "release")

    # What the review of PR 22 has found.

    START_BD2 = ("e4", "e5", "d3", "d6")

    def _bishop(self, settings, **options):
        """White is on the move and may take the bishop from c1. Returns the
        positions: in the hand, on d2, on g5."""
        players = Players(settings, **options).begin()
        players.play(*self.START_BD2, think=0, hand=0)
        pieces = chess.BaseBoard(players.board.board_fen())
        bishop, seen = pieces.remove_piece_at(chess.C1), []
        seen.append(pieces.board_fen())
        for square in (chess.D2, chess.G5):
            pieces.set_piece_at(square, bishop)
            seen.append(pieces.board_fen())
            pieces.remove_piece_at(square)
        return players, seen

    @in_loop
    def test_a_piece_in_the_hand_saves_no_time(self):
        """White is short of time, touches d2 and keeps the bishop in the hand."""
        for freeze in (True, False):
            settings = ClockSettings((Period(Method.TIME, (60, 60)),), freeze=freeze)
            for before in (0.2, 0.5, 2, 5, 20):
                for after in (0.5, 2, 10):
                    players, (hand, on_d2, on_g5) = self._bishop(settings)
                    players.wait(players.clock.side(Side.WHITE).main_ns / SECOND - before)
                    players.show(hand)
                    players.show(on_d2)
                    players.wait(0.05)
                    players.show(hand)
                    players.wait(before + after)
                    clock, case = players.clock, (freeze, before, after)
                    self.assertTrue(clock.side(Side.WHITE).expired, case)
                    self.assertIs(clock.turn, Side.WHITE, case)
                    self.assertEqual(len(players.moves()), 4, case)
                    players.show(on_g5)
                    players.wait(2)
                    if not freeze:
                        self.assertEqual(players.moves()[-1], "Bg5", case)
                        self.assertGreater(players.clock.side(Side.WHITE).overtime_ns, 0.4 * SECOND, case)

    @in_loop
    def test_a_piece_that_rests_on_its_way_while_the_time_runs_out(self):
        """It looks like a move, but the player takes it up again: the flag falls after all."""
        settings = ClockSettings((Period(Method.TIME, (60, 60)),))
        players, (hand, on_d2, on_g5) = self._bishop(settings)
        players.wait(players.clock.side(Side.WHITE).main_ns / SECOND - 0.1)
        players.show(on_d2)
        players.wait(0.6)
        self.assertEqual(players.moves()[-1], "Bd2")
        players.show(hand)
        players.wait(10)
        players.show(on_g5)
        players.wait(1)
        self.assertEqual(players.moves()[-1], "Bg5")
        white = players.clock.side(Side.WHITE)
        self.assertTrue(white.expired)
        self.assertEqual(white.overtime_ns, round(10.5 * SECOND))

    @in_loop
    def test_a_press_in_time_for_a_move_reported_too_late(self):
        settings = ClockSettings((Period(Method.TIME, (60, 60)),), freeze=True)
        for early, report, noted, expired in (
            (0.1, 0.15, True, False),
            (0.1, 0.6, True, False),  # longer than a flag waits without a press
            (0.1, 0.25, False, False),
            (0.1, 1.2, True, True),  # there was no move for so long
            (-0.1, 0.05, True, True),  # pressed too late
        ):
            players = Players(settings, delay=0.25, noted=noted).begin()
            players.wait(60 - early)
            self.assertTrue(players.table.takes_press(Side.WHITE, players.loop.now))
            players.wait(report)
            players.show("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
            players.wait(3)
            white, case = players.clock.side(Side.WHITE), (early, report, noted)
            self.assertEqual(white.expired, expired, case)
            if not expired:
                self.assertEqual(white.main_ns, round(early * SECOND), case)
                self.assertIs(players.clock.turn, Side.BLACK)

    @in_loop
    def test_stalemate_with_the_last_seconds(self):
        stalemate = "e3 a5 Qh5 Ra6 Qxa5 h5 h4 Rah6 Qxc7 f6 Qxd7+ Kf7 Qxb7 Qd3 Qxb8 Qh7 Qxc8 Kg6 Qe6".split()
        for freeze in (True, False):
            for mode in ("switch", "write"):
                settings = ClockSettings((Period(Method.TIME, (600, 20)),), freeze=freeze)
                players = Players(settings, mode=mode).begin()
                for san in stalemate:
                    side = Side.from_chess(players.board.turn)
                    players.play(san, think=0, hand=0, after=0.5)
                    if mode == "write":
                        players.service.press(side)
                    players.wait(1.6 if side is Side.WHITE and san != stalemate[-1] else 0)
                players.wait(5)
                clock = players.clock
                self.assertEqual((clock.phase, players.table.notice), (Phase.PAUSED, "stalemate"), (freeze, mode))
                self.assertFalse(clock.side(Side.BLACK).expired)
                self.assertLess(clock.side(Side.BLACK).main_ns, 2 * SECOND)
                if mode == "switch":
                    self.assertEqual(clock.side(Side.BLACK).move_used_ns, 0)

    @in_loop
    def test_a_move_right_after_a_period_has_ended(self):
        settings = ClockSettings((Period(Method.TIME, (60, 60)), Period(Method.TIME, (30, 30))))
        players = Players(settings).begin()
        players.wait(60.1)
        players.show("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(2)
        self.assertEqual(players.clock.side(Side.WHITE).main_ns, round(29.9 * SECOND))

    @in_loop
    def test_the_piece_that_is_taken_is_lifted_first(self):
        """The opponent takes it at once and holds it for long: the move before was complete."""
        players = Players(delay=0, direct=True).begin()
        players.play("e4", "d5", think=0, hand=0)
        players.show("rnbqkbnr/ppp1pppp/8/3p4/4P3/2N5/PPPP1PPP/R1BQKBNR")
        players.wait(0.05)
        players.show("rnbqkbnr/ppp1pppp/8/3p4/8/2N5/PPPP1PPP/R1BQKBNR")
        self.assertEqual(players.moves(), ["e4", "d5", "Nc3"])
        self.assertIs(players.clock.turn, Side.BLACK)

    @in_loop
    def test_a_press_out_of_turn_costs_nobody_time(self):
        players = Players().begin()
        players.play("e4", hand=0, after=2)
        players.show("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(0.2)
        self.assertTrue(players.table.takes_press(Side.WHITE, players.loop.now))
        players.wait(2)
        self.assertEqual(players.moves(), ["e4", "e5"])
        self.assertEqual(players.clock.side(Side.BLACK).used_ns, 2 * SECOND)

    @in_loop
    def test_the_bonus_of_a_move_taken_back(self):
        before_e4, after_e4 = START, "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
        for wait, back_at in ((2.5, 6), (4, 6)):
            players = Players().begin()
            players.show(after_e4)
            players.wait(wait)
            players.show(before_e4)
            players.wait(back_at - wait)
            self.assertEqual(players.moves(), [])
            players.show(after_e4)
            players.wait(3)
            # As if White had not let go of it, or, later, without the time that was Black's.
            used = back_at if wait < 3 else back_at - wait - 1
            self.assertAlmostEqual(
                players.clock.side(Side.WHITE).main_ns, (306 - used) * SECOND, delta=SECOND // 100, msg=str(wait)
            )
            self.assertEqual(players.clock.side(Side.WHITE).moves, 1)

    @in_loop
    def test_a_bonus_is_not_taken_from_somebody_who_has_nothing(self):
        settings = ClockSettings((Period(Method.FISCHER, (0, 0), (10, 10)),))
        players = Players(settings).begin()
        players.play("e4", "e5", "Nf3", think=0, hand=0, after=5)
        players.play("Nc6", think=0, hand=0, after=5)
        players.wait(15.5)
        self.assertEqual(players.clock.side(Side.WHITE).main_ns, (10 + 10 - 5 + 10 - 5) * SECOND - round(15.5 * SECOND))
        for _ in range(2):
            players.board.pop()
        players.show(players.board.board_fen())
        players.wait(1.5)
        self.assertEqual(len(players.moves()), 2)
        self.assertFalse(players.clock.side(Side.WHITE).expired)
        self.assertGreater(players.clock.side(Side.WHITE).main_ns, 0)

    @in_loop
    def test_a_board_that_cannot_be_followed_costs_no_time(self):
        """Every change is read once, however long the board shows something else."""
        for mode in ("switch", "write"):
            players = Players(mode=mode, delay=0).begin()
            players.play("e4")
            pieces = chess.BaseBoard(players.board.board_fen())
            pieces.remove_piece_at(chess.E7)
            players.show(pieces.board_fen())
            players.wait(7)
            self.assertEqual(players.table.squares, ["e7"])
            with unittest.mock.patch("twoplayers.table.read", side_effect=follow.read) as reading:
                for number in range(1000):
                    source, target = (chess.G1, chess.F3) if number % 2 == 0 else (chess.F3, chess.G1)
                    pieces.set_piece_at(target, pieces.remove_piece_at(source))
                    players.show(pieces.board_fen())
                    players.wait(0.2)
                    if number % 100 == 0:
                        self.assertEqual(players.table.notice, "unknown")  # it does not go away meanwhile
                self.assertLessEqual(reading.call_count, 2100, mode)
            self.assertLess(len(players.table._readings), 1000)
            players.wait(2)
            self.assertEqual(players.table.squares, ["e7"])
            pieces.set_piece_at(chess.E7, chess.Piece.from_symbol("p"))
            players.show(pieces.board_fen())
            players.wait(2)
            self.assertEqual(players.table.notice, "")

    @in_loop
    def test_the_clock_was_started_before_picochess_was_ready(self):
        for shown_late in (False, True):
            for turned in (False, True):
                players = Players(turned=turned)
                ready, players.table.host = players.table.host, Host()
                if not shown_late:
                    players.show(START)
                    players.wait(1)
                players.service.start()
                self.assertIs(players.table.stage, Stage.OFF)
                players.table.host = ready
                players.table.arrive()
                if shown_late:
                    players.show(START)
                    players.wait(1)
                self.assertIs(players.table.stage, Stage.PLAYING, (shown_late, turned))
                players.play("e4")
                self.assertEqual(players.moves(), ["e4"])
                self.assertIs(players.clock.turn, Side.BLACK)

    @in_loop
    def test_picochess_is_ready_too_late_or_with_a_clock_that_stands(self):
        players = Players()
        players.table.arrive()
        self.assertEqual((players.table.stage, players.table.notice), (Stage.OFF, ""))
        ready, players.table.host = players.table.host, Host()
        players.service.start()
        players.service.press(Side.WHITE)
        players.show("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        players.table.host = ready
        players.table.arrive()
        self.assertEqual((players.table.stage, players.table.notice), (Stage.OFF, "not_set_up"))
        players.service.press(Side.BLACK)
        players.show(START)
        players.wait(2)
        self.assertIs(players.table.stage, Stage.OFF)  # not a new game in the middle of one

    @in_loop
    def test_the_board_stops_working_the_clock(self):
        players = Players().begin()
        self.assertGreater(players.service.grace_ns, 0)
        players.table.set_mode("write")
        self.assertEqual(players.service.grace_ns, 0)
        players.play("e4")
        self.assertIs(players.clock.turn, Side.WHITE)
        self.assertEqual(players.moves(), ["e4"])
        players.table.set_mode("off")
        self.assertEqual(players.host.calls, ["hold", "release"])
        with self.assertRaises(ValueError):
            players.table.set_mode("on")

    @in_loop
    def test_something_unforeseen_leaves_the_clock_alone(self):
        players = Players().begin()
        players.table._look = lambda: 1 / 0
        with self.assertLogs("twoplayers.table", "ERROR"):
            players.play("e4")
        self.assertTrue(players.table.by_hand)
        self.assertIs(players.clock.phase, Phase.RUNNING)
        players.service.press(Side.WHITE)
        self.assertIs(players.clock.turn, Side.BLACK)


class WriteTest(unittest.TestCase):
    """The players press the clock themselves, the board writes."""

    @in_loop
    def test_pressed_before_and_after_the_board_has_reported(self):
        for delay in (0.1, 1.5):
            players = Players(mode="write", delay=delay).begin()
            for san, side in (("e4", Side.WHITE), ("e5", Side.BLACK), ("Nf3", Side.WHITE)):
                players.play(san, think=2, hand=0, after=0.5)
                self.assertFalse(players.table.takes_press(side, players.loop.now))
                players.service.press(side)
                players.wait(2)
            self.assertEqual(players.moves(), ["e4", "e5", "Nf3"])
            times = players.table.game.times
            self.assertTrue(all(times), times)
            self.assertEqual(times[0], (round((303 - 2.5 + 3) * SECOND), round(2.5 * SECOND)))
            self.assertEqual(times[1][1], round(4.5 * SECOND))

    @in_loop
    def test_a_press_that_was_forgotten(self):
        """As with any chess clock: the time of the one who forgot it runs on, until it is pressed."""
        players = Players(mode="write").begin()
        players.play("e4", think=2, hand=0, after=60)
        self.assertEqual((players.clock.turn, players.moves()), (Side.WHITE, ["e4"]))
        self.assertEqual(players.table.notice, "")
        players.play("e5", think=0, hand=0, after=1)  # Black replies all the same
        self.assertEqual((players.clock.turn, players.moves()), (Side.WHITE, ["e4", "e5"]))
        players.service.press(Side.WHITE)
        players.wait(2)
        players.service.press(Side.BLACK)
        clock = players.clock
        self.assertEqual([clock.side(side).used_ns for side in Side], [63 * SECOND, 2 * SECOND])
        self.assertIs(clock.turn, Side.WHITE)
        self.assertEqual([times[1] for times in players.table.game.times], [63 * SECOND, 2 * SECOND])
        players.play("Nf3", think=5, hand=0, after=1)
        players.service.press(Side.WHITE)
        self.assertEqual(players.table.game.times[-1][1], 6 * SECOND)
        # The other way round: pressed before the board has shown the move.
        players.service.press(Side.BLACK)
        players.play("Nc6", think=0, hand=0)
        self.assertEqual(players.table.game.times[-1][1], 0)

    def _noticed(self, players, seconds):
        """In how many seconds the reminder comes, or None."""
        for tenth in range(seconds * 10):
            if players.table.notice == "not_pressed":
                return tenth / 10
            players.wait(0.1)
        return None

    @in_loop
    def test_the_reminder(self):
        players = Players(mode="write").begin()
        players.table.set_remind(True)
        self.assertIsNone(self._noticed(players, 30))  # White thinks
        players.play("e4", think=0, hand=0, after=0)
        self.assertAlmostEqual(self._noticed(players, 30), 10, delta=0.2)
        players.service.press(Side.WHITE)
        self.assertEqual(players.table.notice, "")
        self.assertIsNone(self._noticed(players, 30))  # Black thinks
        # Pressed at once, before the board is sure of the move.
        players.play("e5", think=0, hand=0, after=0)
        players.service.press(Side.BLACK)
        self.assertIsNone(self._noticed(players, 30))
        # Forgotten, and the opponent has replied all the same.
        players.play("Nf3", think=0, hand=0, after=3)
        players.play("Nc6", think=0, hand=0, after=0)
        self.assertAlmostEqual(self._noticed(players, 30), 7, delta=0.2)
        players.service.press(Side.WHITE)
        self.assertAlmostEqual(self._noticed(players, 30), 10, delta=0.2)
        players.service.press(Side.BLACK)
        self.assertIsNone(self._noticed(players, 30))
        # Not in a pause; after it from its end on.
        players.play("Bb5", think=0, hand=0, after=11)
        self.assertEqual(players.table.notice, "not_pressed")
        players.service.pause()
        self.assertEqual(players.table.notice, "")
        self.assertIsNone(self._noticed(players, 30))
        players.service.resume()
        self.assertAlmostEqual(self._noticed(players, 30), 10, delta=0.2)
        # Put right by hand: nothing to remind of, and later presses are not mixed up.
        players.service.pause()
        players.service.set_turn(Side.BLACK)
        players.service.resume()
        players.play("a6", think=2, hand=0, after=0)
        players.service.press(Side.BLACK)
        self.assertIsNone(self._noticed(players, 30))
        players.play("Ba4", think=0, hand=0, after=0)
        players.service.press(Side.WHITE)
        players.wait(1)
        times = players.table.game.times
        self.assertIsNone(times[-3])
        self.assertEqual([entry[1] for entry in times[-2:]], [2 * SECOND, 30 * SECOND])
        players.play("Nf6", think=0, hand=0, after=11)
        self.assertEqual(players.table.notice, "not_pressed")
        players.table.set_remind(False)
        self.assertIsNone(self._noticed(players, 30))

    @in_loop
    def test_a_press_that_was_forgotten_and_played_over(self):
        """The players go on without the press: clock and board agree again with the next one."""
        for quick in (True, False):  # pressed before or after the board is sure of the move
            for delay in (0.05, 0.35):
                players = Players(mode="write", delay=delay).begin()
                players.table.set_remind(True)
                players.play("e4", think=2, hand=0, after=1)  # forgotten
                players.play("e5", think=2, hand=0, after=1)
                rest = 0.2 if quick else 1
                for number, (san, side) in enumerate(
                    (("Nf3", Side.WHITE), ("Nc6", Side.BLACK), ("Bb5", Side.WHITE), ("a6", Side.BLACK))
                ):
                    with self.subTest(quick=quick, delay=delay, san=san):
                        players.play(san, think=0 if number == 0 else 4, hand=0, after=rest)
                        players.service.press(side)
                        self.assertIsNone(self._noticed(players, 15))  # the opponent thinks
                        times = players.table.game.times
                        self.assertEqual(len(times), 3 + number)
                        used = 6 + rest if number == 0 else 19 + rest
                        self.assertEqual(times[-1][1], round(used * SECOND))
                        if quick:
                            self.assertEqual(times[:2], [None, None])

    @in_loop
    def test_a_pressed_move_that_was_taken_back(self):
        players = Players(mode="write").begin()
        players.table.set_remind(True)
        players.play("e4", think=1, hand=0, after=1)
        players.service.press(Side.WHITE)
        players.board.pop()
        players.show(START)
        players.wait(2)
        players.play("d4", think=0, hand=0, after=2)  # the clock of Black runs already
        players.play("d5", think=0, hand=0, after=0.2)
        players.service.press(Side.BLACK)
        self.assertIsNone(self._noticed(players, 30))
        players.play("c4", think=0, hand=0, after=0.2)
        players.service.press(Side.WHITE)
        self.assertIsNone(self._noticed(players, 30))
        self.assertEqual(players.moves(), ["d4", "d5", "c4"])
        used = [entry and entry[1] for entry in players.table.game.times]
        self.assertEqual(used, [None, round(4.2 * SECOND), round(30.2 * SECOND)])

    @in_loop
    def test_pressed_without_a_move_and_back(self):
        """Such a pair of presses belongs to no move."""
        players = Players(mode="write").begin()
        players.wait(5)
        players.service.press(Side.WHITE)
        players.wait(2)
        players.service.press(Side.BLACK)
        players.play("e4", think=3, hand=0, after=1)
        players.service.press(Side.WHITE)
        players.play("e5", think=3, hand=0, after=1)
        players.service.press(Side.BLACK)
        self.assertEqual([entry[1] for entry in players.table.game.times], [4 * SECOND, 4 * SECOND])

    @in_loop
    def test_two_quick_moves_after_a_press_that_was_forgotten(self):
        """The board waits longer for a rook that may belong to a castling move."""
        players = Players(mode="write", delay=0.05).begin()
        for san, side in zip("Nf3 Nf6 g3 g6 Bg2 Bg7".split(), 3 * tuple(Side)):
            players.play(san, think=1, hand=0, after=1)
            players.service.press(side)
        players.play("a3", think=1, hand=0, after=1)  # forgotten
        players.play("a6", think=1, hand=0, after=1)
        players.play("Rf1", think=1, hand=0, after=0.1)
        players.service.press(Side.WHITE)
        players.play("d6", think=0.6, hand=0, after=0.1)
        players.service.press(Side.BLACK)
        players.wait(3)
        self.assertEqual(players.moves()[-4:], ["a3", "a6", "Rf1", "d6"])
        used = [entry and entry[1] for entry in players.table.game.times[-4:]]
        self.assertEqual(used, [None, None, round(5.1 * SECOND), round(0.7 * SECOND)])

    @in_loop
    def test_both_have_pressed_before_the_board_has_reported(self):
        players = Players(mode="write", delay=0.35).begin()
        players.play("e4", think=1, hand=0, after=0.1)
        players.service.press(Side.WHITE)
        players.play("e5", think=0.05, hand=0, after=0.05)
        players.service.press(Side.BLACK)
        players.wait(2)
        self.assertEqual(players.moves(), ["e4", "e5"])
        self.assertEqual([entry[1] for entry in players.table.game.times], [round(1.1 * SECOND), round(0.1 * SECOND)])

    @in_loop
    def test_no_reminder_unless_wanted_and_needed(self):
        for mode, remind in (("write", False), ("switch", True)):
            players = Players(mode=mode).begin()
            players.table.set_remind(remind)
            for san in ("e4", "e5"):
                players.play(san, think=0, hand=0, after=0)
                self.assertIsNone(self._noticed(players, 30))
        # A wrong position is more important, and neither hides the other for ever.
        players = Players(mode="write").begin()
        players.table.set_remind(True)
        players.play("e4", think=0, hand=0, after=1)
        players.show("rnbqkbnr/pppp1ppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR")
        players.wait(20)
        self.assertEqual(players.table.notice, "unknown")
        players.show(players.board.board_fen())
        players.wait(1)
        self.assertEqual(players.table.notice, "not_pressed")

    @in_loop
    def test_the_board_never_touches_the_clock(self):
        players = Players(mode="write").begin()
        players.play("e4", "e5", after=5)
        players.board.pop()
        players.show(players.board.board_fen())
        players.wait(2)
        self.assertEqual(players.moves(), ["e4"])
        clock = players.clock
        self.assertEqual((clock.turn, clock.side(Side.WHITE).moves), (Side.WHITE, 0))


class GameTest(unittest.TestCase):
    """What is kept of a game."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.games = os.path.join(self.folder, "games")
        self.store = GameStore(self.folder, self.games)

    def _pgn(self, name):
        with open(os.path.join(self.games, name), encoding="utf-8") as handle:
            games = []
            while True:
                game = chess.pgn.read_game(handle)
                if game is None:
                    return games
                games.append(game)

    def test_result_names_and_the_collection(self):
        async def body():
            for number in (1, 2):
                players = Players(store=self.store).begin()
                players.play("e4", "e5", "Nf3")
                players.table.set_names('  Anna "A" \n Muster ', "Bert")
                players.table.set_result("1-0")
                self.assertIs(players.clock.phase, Phase.PAUSED)
                self.assertIs(players.table.stage, Stage.OVER)
                self.assertEqual(players.host.calls, ["hold", "release"])
                await players.table.close()
                (last,) = self._pgn(GameStore.LAST)
                self.assertEqual([node.san() for node in last.mainline()], ["e4", "e5", "Nf3"])
                self.assertEqual((last.headers["Result"], last.headers["Black"]), ("1-0", "Bert"))
                self.assertIn("Anna", last.headers["White"])
                self.assertEqual(last.headers["TimeControl"], "300+3")
                self.assertAlmostEqual(last.next().clock(), 304, delta=1)
                self.assertEqual(os.path.exists(self.store.all), number > 1)
                players.table.set_result("1/2-1/2")  # a mistake is put right
                players.service.reset()
                await players.table.close()
                self.assertIsNone(self.store.load())
                self.assertEqual(len(self._pgn(GameStore.ALL)), number)
            self.assertEqual({game.headers["Result"] for game in self._pgn(GameStore.ALL)}, {"1/2-1/2"})

        asyncio.run(body())

    def test_nothing_is_kept_of_a_game_without_moves(self):
        async def body():
            players = Players(store=self.store).begin()
            players.service.reset()
            await players.table.close()
            self.assertFalse(os.path.exists(self.games))

        asyncio.run(body())

    def test_after_a_power_cut(self):
        async def body():
            for turned in (False, True):
                players = Players(store=self.store, turned=turned).begin()
                players.play("e4", "e5", "Nf3")
                await players.table.close()
                again = Players(turned=turned, store=self.store)
                again.service.clock.start(again.loop.now)
                again.service.clock.press(again.loop.now, Side.WHITE)
                again.service.clock.pause(again.loop.now)
                again.table.load()
                self.assertIs(again.table.stage, Stage.OVER)
                again.board = players.board
                again.show(players.board.board_fen())
                again.wait(1)
                again.service.resume()
                again.wait(1)
                self.assertEqual((again.table.stage, again.table.notice), (Stage.PLAYING, ""))
                again.play("Nc6")
                self.assertEqual(again.moves(), ["e4", "e5", "Nf3", "Nc6"])
                again.table.set_result("*")
                await again.table.close()

        asyncio.run(body())

    def test_continued_before_picochess_was_ready(self):
        async def body():
            for turned in (False, True):
                for shown_late in (False, True):
                    players = Players(store=self.store).begin()
                    players.play("e4", "e5", "Nf3")
                    await players.table.close()
                    again = Players(turned=turned, store=self.store)
                    again.service.clock.start(again.loop.now)
                    again.service.clock.press(again.loop.now, Side.WHITE)
                    again.service.clock.pause(again.loop.now)
                    again.table.load()
                    ready, again.table.host = again.table.host, Host()
                    again.board = players.board
                    if not shown_late:
                        again.show(players.board.board_fen())
                    again.service.resume()
                    again.wait(2)
                    self.assertIs(again.table.stage, Stage.OVER)
                    again.table.host = ready
                    again.table.arrive()
                    self.assertIs(again.table.stage, Stage.PLAYING)
                    self.assertEqual(again.host.calls, ["hold"])
                    if shown_late:
                        again.show(players.board.board_fen())
                    again.wait(1)
                    self.assertEqual(again.table.notice, "")
                    again.play("Nc6")
                    self.assertEqual(again.moves(), ["e4", "e5", "Nf3", "Nc6"], (turned, shown_late))
                    self.assertIs(again.clock.turn, Side.WHITE)
                    await again.table.close()

        asyncio.run(body())

    def test_continue_does_not_take_the_board_from_another_game(self):
        async def body():
            players = Players(store=self.store).begin()
            players.play("e4", "e5")
            players.table.set_result("1-0")
            players.show(START)
            players.wait(1)
            self.assertIs(players.table.stage, Stage.OFF)
            players.show("rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR")  # against the engine
            players.wait(1)
            players.service.resume()
            self.assertEqual((players.table.stage, players.table.notice), (Stage.OFF, "other_position"))
            self.assertEqual(players.host.calls, ["hold", "release"])
            players.service.pause()
            players.show(players.board.board_fen())
            players.wait(1)
            players.service.resume()
            self.assertEqual((players.table.stage, players.table.notice), (Stage.PLAYING, ""))
            # What was entered stays until they really play on.
            self.assertEqual(players.table.game.result, "1-0")
            players.play("Nf3")
            self.assertEqual((players.moves()[-1], players.table.game.result), ("Nf3", "*"))
            await players.table.close()

        asyncio.run(body())

    def test_an_unusable_file(self):
        good = ClockGame(FISCHER)
        good.push(chess.Move.from_uci("e2e4"), 0)
        good.pressed(Side.WHITE, (3, 2), 1)
        self.assertEqual(good.to_dict()["settled"], 1)
        self.assertEqual(ClockGame.from_dict(good.to_dict()).to_dict(), good.to_dict())
        older = good.to_dict()
        del older["settled"]  # saved by an earlier version
        self.assertEqual(ClockGame.from_dict(older).to_dict(), {**good.to_dict(), "settled": 0})
        for change in (
            {"version": 0},
            {"result": "2-0"},
            {"moves": ["e2e5"]},
            {"moves": [3]},
            {"moves": []},
            {"moves": None},
            {"times": [[1]]},
            {"date": "yesterday"},
            {"date": None},
            {"times": [[float("inf"), 1]]},
            {"settled": "x"},
            {"settled": None},
        ):
            with self.assertRaises(ValueError, msg=str(change)):
                ClockGame.from_dict({**good.to_dict(), **change})
        for text in ("", "[]", "{", "[" * 100000, "3"):
            with open(self.store.state, "w", encoding="utf-8") as handle:
                handle.write(text)
            with self.assertLogs("twoplayers.record", "WARNING"):
                self.assertIsNone(self.store.load())

    def test_a_disk_that_cannot_be_written(self):
        async def body():
            with open(self.games, "w", encoding="utf-8"):
                pass  # a file where the folder should be
            players = Players(store=self.store).begin()
            players.play("e4")
            with self.assertLogs("twoplayers.table", "WARNING"):
                players.table.set_result("1-0")
                await players.table.close()

        asyncio.run(body())

    def test_a_look_at_the_game_in_picochess(self):
        async def body():
            players = Players(store=self.store).begin()
            players.play("e4")
            players.table.show()  # not while the clock runs
            self.assertEqual(players.host.calls, ["hold"])
            players.service.pause()
            players.table.show()  # nor in a pause: it may go on
            self.assertEqual((players.host.calls, players.table.stage), (["hold"], Stage.PLAYING))
            self.assertFalse(hasattr(players.table._writer, "_after"))
            players.table.set_result("1-0")
            players.table.show()
            await players.table._writer._after
            self.assertEqual(players.host.calls, ["hold", "release", GameStore.LAST])
            self.assertIs(players.table.stage, Stage.OFF)
            self.assertEqual(len(self._pgn(GameStore.LAST)), 1)
            # They go on after all: no longer as a game without help, also after a restart.
            await players.table.close()
            self.assertTrue(self.store.load().looked_at)
            players.service.resume()
            self.assertIs(players.table.stage, Stage.PLAYING)
            self.assertEqual(players.table.notice, "by_hand")
            players.play("e5")
            self.assertEqual((players.moves(), players.table.game.result), (["e4"], "1-0"))
            await players.table.close()

        asyncio.run(body())

    def test_names_and_time_controls(self):
        with self.assertRaises(ValueError):
            clean_name(None)
        self.assertNotIn("\n", clean_name("a\nb"))
        self.assertLess(len(clean_name("x" * 1000)), 100)
        self.assertEqual(time_control(FISCHER), "300+3")
        for periods, text in (
            ((Period(Method.TIME, (5400, 5400), moves=40), Period(Method.TIME, (1800, 1800))), "40/5400:1800"),
            ((Period(Method.TIME, (300, 600)),), "?"),
            ((Period(Method.DELAY, (300, 300), (5, 5)),), "?"),
        ):
            self.assertEqual(time_control(ClockSettings(periods)), text)


class MovesTest(unittest.TestCase):
    """A board that reports moves (Citrine), and one that cannot tell pieces."""

    @in_loop
    def test_moves_reported(self):
        players = Players(noted=False).begin()
        for uci in ("e2e4", "e7e5", "g1f3"):
            players.wait(3)
            self.assertTrue(players.table.takes_move(chess.Move.from_uci(uci)))
        players.wait(3)
        self.assertEqual(players.moves(), ["e4", "e5", "Nf3"])
        self.assertIs(players.clock.turn, Side.BLACK)
        self.assertTrue(players.table.takes_back())
        players.wait(3)
        self.assertEqual(players.moves(), ["e4", "e5"])
        self.assertIs(players.clock.turn, Side.WHITE)
        players.table.takes_move(chess.Move.from_uci("e1e8"))
        self.assertEqual((players.table.notice, players.table.squares), ("unknown", ["e1", "e8"]))

    @in_loop
    def test_moves_reported_faster_than_they_count(self):
        players = Players(noted=False).begin()
        for uci in ("e2e4", "e7e5", "g1f3"):
            players.table.takes_move(chess.Move.from_uci(uci))
            players.wait(0.1)
        players.wait(3)
        self.assertEqual(players.moves(), ["e4", "e5", "Nf3"])

    @in_loop
    def test_the_players_name_the_piece(self):
        players = Players().begin()
        players.table.promotion_asked(chess.Move.from_uci("b7b8q"))
        self.assertTrue(players.table.view()["promotion"])
        with self.assertRaises(ValueError):
            players.table.promote("k")
        players.table.promote("n")
        self.assertEqual(players.host.calls, ["hold", "b7b8n"])
        self.assertFalse(players.table.view()["promotion"])


def sans(board):
    """The moves in the short form."""
    again = chess.Board()
    return [again.san_and_push(move) for move in board.move_stack]


class HostTest(unittest.IsolatedAsyncioTestCase):
    """PicoChess steps aside while two players have the board."""

    def setUp(self):
        self.shown, self.fired = [], []

        async def show(message):
            self.shown.append(message)

        async def fire(event):
            self.fired.append(event)

        for target, new in (
            ("twoplayers.host.DisplayMsg.show", show),
            ("twoplayers.host.DispatchDgt.fire", fire),
            ("twoplayers.host.Observable.fire", fire),
        ):
            patcher = unittest.mock.patch(target, new)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(FairPlayLock.set_active, False)

    def _install(self, board_type=EBoard.DGT, mode="switch"):
        self.called = []

        def note(name):
            async def call(*args, **kwargs):
                self.called.append(name)

            return call

        tutor = types.SimpleNamespace(set_analysis_enabled=note("tutor"))
        state = types.SimpleNamespace(
            interaction_mode=Mode.NORMAL,
            game=chess.Board(),
            stop_fen_timer=lambda: self.called.append("fen timer"),
            clock_paused_by_board_loss=True,
            picotutor=tutor,
            best_sent_depth=types.SimpleNamespace(reset=lambda: None),
            dgttranslate=types.SimpleNamespace(language="de"),
        )
        main = types.SimpleNamespace(
            board_type=board_type,
            shared={},
            state=state,
            _invalidate_engine_search_results=lambda: self.called.append("invalidate"),
            stop_search_and_clock=note("stop"),
            cancel_brain_hint_timer=lambda **kwargs: None,
            _start_or_stop_analysis_as_needed=note("analysis"),
            tutor_analysis_enabled_for_current_mode=lambda: True,
            _lichess_forget_choice=note("forget"),
        )
        self.players = Players(mode=mode)
        host = TwoPlayersHost(main, self.players.feed)
        host.table, self.players.table.host = self.players.table, host
        self.host, self.main = host, main
        patcher = unittest.mock.patch("twoplayers.host._host", host)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.display = types.SimpleNamespace(
            have_seen_a_fen=False,
            dgtmenu=types.SimpleNamespace(
                inside_updt_menu=lambda: False, set_dgt_fen=lambda fen: self.called.append(fen)
            ),
        )
        return host

    async def _settle(self):
        while self.host._tasks:
            await asyncio.sleep(0)

    async def test_the_engines_rest_from_the_first_moment(self):
        host = self._install()
        self.assertFalse(two_players_hold(self.main))
        self.players.begin()
        self.assertTrue(two_players_hold(self.main))
        self.assertTrue(FairPlayLock.active())
        self.assertFalse(two_players_hold(object()))  # another main loop
        await self._settle()
        self.assertEqual(self.called, ["invalidate", "stop", "fen timer", "tutor", "analysis"])
        self.players.table.set_result("1-0")
        self.assertFalse(two_players_hold(self.main))
        self.assertFalse(FairPlayLock.active())
        await self._settle()
        self.assertEqual(self.called[5:], ["tutor", "analysis"])
        self.assertEqual(host.why_not(), "")

    async def test_a_retro_computer_that_waits_for_its_starting_position_waits_no_longer(self):
        self._install()
        self.main.state.set_position_ack_mame_start = True
        self.main._clear_set_position_ack = lambda: self.called.append("start board")
        self.players.begin()
        await self._settle()
        self.assertEqual(self.called.count("start board"), 1)

    async def test_a_quick_end_stops_and_goes_on_in_order(self):
        self._install()
        self.players.begin()
        self.players.table.set_result("1-0")
        await self._settle()
        self.assertNotIn("stop", self.called)

    async def test_a_board_that_knows_only_occupied_squares_is_told_the_pieces(self):
        self._install()
        self.assertIsNone(two_players_position())
        self.players.begin()
        self.players.table.game.board.push_uci("e2e4")
        position = two_players_position()
        self.assertEqual(position.move_stack, [chess.Move.from_uci("e2e4")])
        position.pop()  # the board goes on with a copy of its own
        self.assertEqual(len(self.players.table.game.board.move_stack), 1)
        told = self.main.dgtboard = unittest.mock.Mock()
        install(self.main, types.SimpleNamespace(table=self.players.table))  # as after a restart
        self.addCleanup(setattr, feed, "heard", feed.heard)
        self.assertEqual(told.expect_position.call_args.args[0], self.players.table.game.board)
        self.players.table.game.by_hand = True  # moved on the page: nobody knows where the pieces are
        self.assertIsNone(two_players_position())
        self.players.table.game.by_hand = False
        self.players.table.set_result("1-0")
        self.players.table.taken_over()
        self.assertIsNone(two_players_position())

    async def test_something_that_fails_leaves_the_lock(self):
        self._install()
        self.main.stop_search_and_clock = lambda: 1 / 0
        self.players.begin()
        with self.assertLogs("twoplayers.host", "ERROR"):
            await self._settle()
        self.assertTrue(FairPlayLock.active())

    async def test_when_the_board_cannot_be_had(self):
        host = self._install()
        FairPlayLock.set_active(True)
        self.assertEqual(host.why_not(), "online")
        FairPlayLock.set_active(False)
        for mode in (Mode.REMOTE, Mode.ENGINE_MATCH):
            self.main.state.interaction_mode = mode
            self.assertEqual(host.why_not(), "online")
        self.assertEqual(self._install(EBoard.NOEBOARD).why_not(), "no_board")

    async def test_the_board_stays_with_who_plays_against_the_engine(self):
        host = self._install()
        control = types.SimpleNamespace(runs=lambda: True)
        self.main.shared["control"] = control
        self.assertEqual(host.why_not(), "taken")
        control.runs = lambda: False
        self.assertEqual(host.why_not(), "")

    async def test_positions(self):
        self._install()
        after = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
        message = Message.DGT_FEN(fen=after, raw=True)
        self.assertFalse(two_players_take_message(message, self.display))
        self.players.begin()
        self.called.clear()
        self.assertTrue(two_players_take_message(message, self.display))
        self.assertEqual(self.called, [after])  # the clock menu knows it
        self.assertTrue(self.display.have_seen_a_fen)
        self.assertTrue(two_players_take_message(Message.DGT_FEN(fen=after, raw=False), self.display))
        self.assertFalse(two_players_take_message(Message.EXIT_MENU(), self.display))
        self.display.dgtmenu.inside_updt_menu = lambda: True
        self.assertFalse(two_players_take_message(message, self.display))

    async def test_events(self):
        self._install()
        new_game, save = Event.NEW_GAME(pos960=518), Event.SAVE_GAME(pgn_filename="x")
        app_board = Event.APPBOARD(action="on", value="chessnut")
        self.assertFalse(await two_players_take_event(self.main, new_game))
        self.players.begin()
        await self._settle()
        self.called.clear()
        self.shown.clear()
        self.assertTrue(await two_players_take_event(self.main, new_game))
        self.assertEqual(self.called, ["forget"])
        self.assertEqual(self.shown[0].text_string, "zu zweit")
        self.shown.clear()
        self.assertTrue(await two_players_take_event(self.main, Event.FEN(fen=START)))
        self.assertTrue(await two_players_take_event(self.main, Event.KEYBOARD_MOVE(move=chess.Move.null())))
        self.assertFalse(await two_players_take_event(self.main, save))
        self.assertFalse(await two_players_take_event(self.main, Event.LICHESS(action="on")))
        self.assertFalse(await two_players_take_event(self.main, app_board))
        self.assertIs(self.players.table.stage, Stage.PLAYING)
        # The game is over: whatever the player asks PicoChess for works again.
        self.players.play("e4")
        self.players.table.set_result("1-0")
        self.assertIs(self.players.table.stage, Stage.OVER)
        self.assertFalse(await two_players_take_event(self.main, Event.FEN(fen=START)))
        self.assertIs(self.players.table.stage, Stage.OVER)
        for wants_the_board in (Event.LICHESS(action="on"), app_board):
            self.players.table.stage = Stage.OVER
            self.assertFalse(await two_players_take_event(self.main, wants_the_board))
            self.assertIs(self.players.table.stage, Stage.OFF)

    async def test_somebody_else_takes_the_pieces_of_a_game_that_is_over(self):
        """The chess trainer does: it starts with no event that would tell the table."""
        self._install()
        self.assertIsNone(two_players_let_go(self.main))  # nobody has played
        self.players.begin()
        self.players.play("e4", "e5")
        after = self.players.board.board_fen()
        self.assertIsNone(two_players_let_go(self.main))  # they play: nobody takes anything
        self.assertIs(self.players.table.stage, Stage.PLAYING)
        self.players.table.set_result("1/2-1/2")
        self.assertIs(self.players.table.stage, Stage.OVER)
        elsewhere = Message.DGT_FEN(fen="8/8/8/8/8/8/8/R7", raw=True)
        self.assertTrue(two_players_take_message(elsewhere, self.display))  # kept from everybody else
        self.assertIsNone(two_players_let_go(object()))  # another main loop
        self.assertIs(self.players.table.stage, Stage.OVER)
        self.assertEqual(two_players_let_go(self.main), "8/8/8/8/8/8/8/R7")  # what the board reported last
        self.assertIs(self.players.table.stage, Stage.OFF)
        self.assertFalse(two_players_take_message(elsewhere, self.display))
        self.assertIsNone(two_players_let_go(self.main))
        self.assertEqual(self.players.board.board_fen(), after)
        self.assertEqual(self.players.moves(), ["e4", "e5"])  # their game is still there

    async def test_every_event_that_is_named_exists_once(self):
        self.assertFalse(set(PASSED_ON) & set(DROPPED))

    async def test_a_board_that_reports_moves(self):
        host = self._install(EBoard.CITRINE)
        self.assertEqual(host.placement(), START)
        self.players.table.game = None
        self.players.service.start()
        self.assertIs(self.players.table.stage, Stage.PLAYING)
        for uci in ("e2e4", "e7e5", "g1f3", "b8c6"):
            self.players.wait(2)
            self.assertTrue(await two_players_take_event(self.main, Event.KEYBOARD_MOVE(move=chess.Move.from_uci(uci))))
        self.players.wait(2)
        self.assertEqual(self.players.moves(), ["e4", "e5", "Nf3", "Nc6"])
        self.assertTrue(await two_players_take_event(self.main, Event.TAKE_BACK(take_back="PGN_TAKEBACK")))
        self.players.wait(2)
        self.assertEqual(self.players.moves(), ["e4", "e5", "Nf3"])
        self.players.wait(130)
        self.assertTrue(await two_players_take_event(self.main, Event.NEW_GAME(pos960=518)))
        self.players.wait(2)
        self.assertIs(self.players.clock.phase, Phase.PAUSED)
        # It was the web page, not the board: they go on.
        self.players.service.resume()
        self.players.wait(2)
        self.assertTrue(await two_players_take_event(self.main, Event.KEYBOARD_MOVE(move=chess.Move.from_uci("g8f6"))))
        self.players.wait(2)
        self.assertEqual(self.players.moves(), ["e4", "e5", "Nf3", "Nf6"])
        # Such a board does not always say that the pieces were set up. The next move is for PicoChess.
        self.players.table.set_result("1-0")
        self.assertIs(self.players.table.stage, Stage.OVER)
        self.assertFalse(await two_players_take_event(self.main, Event.KEYBOARD_MOVE(move=chess.Move.from_uci("e2e4"))))
        self.assertIs(self.players.table.stage, Stage.OFF)

    async def test_promotion_and_a_look_at_the_game(self):
        host = self._install()
        self.players.begin()
        message = Message.PROMOTION_DIALOG(move="b7b8q")
        self.assertFalse(two_players_take_message(message, self.display))
        self.players.table.promote("r")
        host.show("last_clock_game.pgn")
        await self._settle()
        promotion, look = self.fired[-2:]
        self.assertIsInstance(promotion, Event.PROMOTION)
        self.assertIn("b7b8r", str(vars(promotion)))
        self.assertIsInstance(look, Event.READ_GAME)
        self.assertEqual(look.pgn_filename, "last_clock_game.pgn")

    async def test_the_boards_wake_the_table(self):
        self._install()
        clock = types.SimpleNamespace(table=self.players.table)
        with unittest.mock.patch("twoplayers.host._host", None):
            install(self.main, None)
            self.assertFalse(two_players_hold(self.main))
            self.assertFalse(await two_players_take_event(self.main, Event.NEW_GAME(pos960=518)))
            self.assertFalse(two_players_take_message(Message.DGT_FEN(fen=START, raw=True), self.display))
            heard = feed.heard
            self.addCleanup(setattr, feed, "heard", heard)
            install(self.main, clock)
            with unittest.mock.patch.object(self.players.table, "glimpse") as glimpse:
                threading.Thread(target=feed.note, args=("8/8/8/8/8/8/8/8",)).start()
                for _ in range(100):
                    await asyncio.sleep(0.01)
                    if glimpse.called:
                        break
                glimpse.assert_called()

    async def test_lichess_waits(self):
        self._install()
        self.players.begin()
        self.main.lichess_online = lambda: False
        self.main.state.variant = "chess"
        reason = await LichessHostMixin.lichess_enable(self.main)
        self.assertIn("two players", reason)
        self.assertIn(reason, LICHESS_REASONS)


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge
    from upstream, put it back; do not change this test."""

    def _has(self, name, *texts):
        with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
            source = handle.read()
        for text in texts:
            self.assertIn(text, source, name)
        return source

    def test_no_engine_works(self):
        source = self._has("mainloop.py", "if await two_players_take_event(self, event):\n            return")
        for function in (
            "def need_engine_analyser",
            "def tutor_analysis_enabled_for_current_mode",
            "async def _pv_score_depth_analyser",
        ):
            body = source.split(function, 1)[1].split("\n    def ", 1)[0].split("\n    async def ", 1)[0]
            self.assertIn("if two_players_hold(self):", body, function)
        gate = source.index("await two_players_take_event(self, event)")
        self.assertLess(gate, source.index("isinstance(event, Event.FEN)", source.index("async def process_main_events")))

    def test_every_board_says_when_a_position_stood_there(self):
        self._has("dgt/board.py", "board_feed.dgt_dump(fen)", "board_feed.dgt_square(message[0], message[1])")
        self._has("eboard/move_debouncer.py", "board_feed.note(short_fen)")  # Chessnut, Certabo, iChessOne
        self._has("eboard/chesslink/chess_link.py", "board_feed.note(fen)")

    def test_the_rest(self):
        self._has("dgt/display.py", "if two_players_take_message(message, self):\n            return")
        self._has("picochess.py", "install_two_players(my_main, chess_clock)")
        self._has("lichess/host.py", "if two_players_hold(self):")
        self._has(".gitignore", "chessclock-game.json")


if __name__ == "__main__":
    unittest.main()
