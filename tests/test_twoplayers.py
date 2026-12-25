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
import json
import os
import random
import tempfile
import unittest

import chess
import chess.pgn

from chessclock.core import ChessClock, Phase
from chessclock.service import ClockService
from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Period, Side
from twoplayers import follow
from twoplayers.feed import Feed
from twoplayers.follow import Kind
from twoplayers.record import ClockGame, GameStore, clean_name, time_control
from twoplayers.table import Host, Stage, Table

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
                self.service.before_due()
                due = self.service.clock.next_event_ns()
                if due is not None and due + self.service.grace_ns <= self.loop.now:
                    self.service._tell(self.service.clock.poll(self.loop.now))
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
