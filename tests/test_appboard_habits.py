# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""Random games with apps that light their moves in all kinds of ways, and a hand that touches other pieces first."""

import random
import unittest
from collections.abc import Iterable, Iterator
from itertools import cycle
from math import inf

import chess

from appboard.emulation import Lights
from appboard.moves import Pieces, Reading, lamps_of, moves_shown, placements_during
from tests.appboard_table import ALL_BOARDS, Table, names_of

HABITS = (
    "switches them off",
    "leaves them on",
    "lights them again after every report",
    "clears them before that",
    "marks a king in check",
    "blinks",
    "takes turns",
    "begins with one square",
    "a second at a time",
    "repeats the move of the player",
    "lights the last move as well",
)
REFRESHING = HABITS[2:5]


def lamps_for(habit: str, move: chess.Move, last: str) -> Iterator[tuple[str, float]]:
    """Return the squares that the app lights for its move, and how long they stay on each time."""
    start, end = names_of([move.from_square]), names_of([move.to_square])
    both = f"{start} {end}"
    if habit == "blinks":
        yield from cycle(((both, 0.5), ("", 0.5)))
    elif habit == "takes turns":
        yield from cycle(((start, 0.5), (end, 0.5)))
    elif habit == "begins with one square":
        yield start, 0.5
        yield end, inf
    elif habit == "a second at a time":
        yield from cycle(((both, 1.0), ("", 2.0)))
    else:
        yield (f"{both} {last}" if habit == "lights the last move as well" else both), inf


class Game:
    """The app and the player make random moves, and the hand makes them on the board."""

    def __init__(self, habit: str, board: str, seed: int):
        self.chance = random.Random(seed)
        self.habit = habit
        self.table = Table(corners=board == "Millennium", pegasus=board == "Pegasus")
        self.game = chess.Board()
        self.lamps: Iterator[tuple[str, float]] = iter(())  # what the app lights next, and for how long
        self.lit = ""
        self.next_at = inf
        self.said: list[str] = []

    def hear(self, readings: Iterable[Reading | None]) -> None:
        self.said += [reading.move.uci() for reading in readings if reading is not None and reading.move]

    def light(self, names: str) -> None:
        self.lit = names
        self.hear([self.table.light(names, brief=bool(names) and self.habit == "a second at a time")])

    def go_on(self) -> None:
        names, seconds = next(self.lamps, ("", inf))
        self.next_at = self.table.now + seconds
        self.light(names)

    def wait(self, shortest: float, longest: float) -> None:
        end = self.table.now + self.chance.uniform(shortest, longest)
        while self.table.now < end:
            self.hear(self.table.wait(0.1))
            if self.table.now >= self.next_at:
                self.go_on()

    def put(self, placement: str) -> Pieces:
        """The pieces change. Some apps light the same squares again after that."""
        what = self.table.put(placement)
        self.hear([self.table.reader.look(self.table.now)])
        if self.lit and self.habit in REFRESHING:
            lit = self.lit
            if self.habit == "clears them before that":
                self.light("")
            self.light(lit)
        self.wait(0, 0.6)
        return what

    def touch(self) -> None:
        """Another piece is lifted and put back."""
        pieces = chess.BaseBoard(self.game.board_fen())
        pieces.remove_piece_at(self.chance.choice(list(chess.scan_forward(self.game.occupied))))
        self.put(pieces.board_fen())
        self.put(self.game.board_fen())

    def make(self, move: chess.Move) -> None:
        for placement in placements_during(self.game, move):
            self.put(placement)
        self.game.push(move)

    def app_moves(self, last: chess.Move | None) -> str:
        """The app shows its move until it has seen it on the board. Returns it."""
        moves = [move for move in self.game.legal_moves if move.promotion in (None, chess.QUEEN)]
        shown = names_of((last.from_square, last.to_square)) if last else ""
        if self.habit == "lights the last move as well":
            moves = [move for move in moves if self.is_clear(move, last)] or moves[:1]
        move = self.chance.choice(moves)
        self.lamps = lamps_for(self.habit, move, shown)
        self.light("")
        self.go_on()
        self.wait(1.2, 3)
        if self.chance.random() < 0.3:
            self.touch()
        self.make(move)
        self.wait(0, 0.6)
        if self.habit != "leaves them on":
            self.lamps, self.next_at = iter(()), inf
            self.light("")
        self.mark_king()
        return move.uci()

    def is_clear(self, move: chess.Move, last: chess.Move | None) -> bool:
        """The lamps cannot mean another move together with those of the last one."""
        before = [last.from_square, last.to_square] if last else []
        lit = lamps_of([move.from_square, move.to_square, *before], self.table.corners)
        return len(moves_shown(self.game, Lights(tuple(lit), self.table.corners), frozenset(before))) == 1

    def player_moves(self) -> chess.Move:
        """The player makes a move on the board."""
        move = self.chance.choice([move for move in self.game.legal_moves if move.promotion in (None, chess.QUEEN)])
        if self.chance.random() < 0.3:
            self.touch()
        self.make(move)
        if self.habit == "repeats the move of the player":
            self.wait(0.1, 1)
            self.light(names_of((move.from_square, move.to_square)))
        self.mark_king()
        self.wait(0.5, 3)
        return move

    def mark_king(self) -> None:
        if self.habit == "marks a king in check":
            king = self.game.king(self.game.turn)
            self.light(names_of([king]) if self.game.is_check() and king is not None else "")


class TestHabits(unittest.TestCase):
    """Every move of the app is said once, and nothing else."""

    def test_games(self):
        for habit in HABITS:
            for board in ALL_BOARDS:
                for seed in range(2):
                    with self.subTest(habit=habit, board=board, seed=seed):
                        self.play(Game(habit, board, seed))

    def play(self, game: Game) -> None:
        last: chess.Move | None = None
        while len(game.game.move_stack) < 60 and not game.game.is_game_over():
            before = game.game.fen()
            if game.game.turn == chess.BLACK:
                shown = game.app_moves(last)
                self.assertEqual(game.said, [shown], before)
            else:
                last = game.player_moves()
                self.assertEqual(game.said, [], before)
            game.said.clear()
            self.assertEqual(game.table.board.board_fen(), game.game.board_fen())
            self.assertEqual(game.table.board.turn, game.game.turn)
