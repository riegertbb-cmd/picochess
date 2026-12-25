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

"""Find out which pieces an app has, for a virtual board.

With a real board the player sees the position on the phone and sets it up. A
virtual board has no hands for that. But an app that lights every square on which
its game and the pieces differ says of every square whether the piece there is
right. So ``PositionFinder`` tries pieces until nothing is lit any more.

What is tried must never look like a move, because the app would make it in its
game. So there is never more than one king on the board until all pieces are known.
"""

from collections import Counter
from collections.abc import Collection, Iterator

import chess

# No more pieces of a kind than a set has are tried at once, unless nothing else is left: a pawn may have become one.
SET = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1}
MOST_PROMOTED = 3
MOST_TRIES = 60  # then it is given up; about ten are normal
SIGNAL = chess.Piece(chess.KNIGHT, chess.WHITE)


class PositionFinder:
    """Finds the pieces of an app that lights all differences.

    ``next_try()`` returns the pieces to show, and ``answer()`` takes the lamps that the app sets then. A piece that
    appears on an empty square with one try and is gone with the next one tells which lamps belong to which try.
    """

    def __init__(self, pieces: chess.BaseBoard, lit: Collection[int]):
        self.known = pieces.copy()  # what the app has as well
        self.tries = 0
        self._wrong: dict[int, set[chess.Piece | None]] = {}  # the other squares, with what they do not hold
        for square in lit:
            self._is_wrong(square, pieces.piece_at(square))
        self._now: dict[int, chess.Piece | None] = {}  # what is tried now
        self._king: int | None = None  # the king that is missing now
        self._signals = self._empty_squares()
        self._signal = next(self._signals, chess.E4)
        self._signal_on = False
        self._promoted = 0

    @property
    def found(self) -> bool:
        """Nothing is wrong any more."""
        return not self._wrong

    def _is_wrong(self, square: int, piece: chess.Piece | None) -> None:
        self._wrong.setdefault(square, set()).add(piece)
        self.known.remove_piece_at(square)

    def _empty_squares(self) -> Iterator[int]:
        """Return the squares for the piece that comes and goes, those in the middle of the board first."""
        for square in sorted(chess.SQUARES, key=lambda square: abs(chess.square_rank(square) - 3.5)):
            if square not in self._wrong and not self.known.piece_at(square):
                yield square

    def next_try(self) -> chess.BaseBoard | None:
        """Return the next pieces to show, or None if it makes no sense to go on."""
        self.tries += 1
        if self.tries > MOST_TRIES:
            return None
        board = self.known.copy()
        if self.found:
            return board
        self._now = self._choose()
        while not self._now:
            if self._promoted < MOST_PROMOTED:
                self._promoted += 1  # a pawn may have become something
            else:
                self._promoted = 0
                self._wrong = {square: set() for square in self._wrong}  # the app has moved meanwhile
            self._now = self._choose()
        self._king = next(iter(chess.scan_forward(board.kings)), None)
        if self._king is not None:
            board.remove_piece_at(self._king)
        self._signal_on = not self._signal_on
        for square, piece in (self._now | {self._signal: SIGNAL if self._signal_on else None}).items():
            board.set_piece_at(square, piece)
        return board

    def _choose(self) -> dict[int, chess.Piece | None]:
        """Return what to try on the squares that are wrong, as many as possible at once."""
        there = Counter(self.known.piece_map().values())
        left = Counter(
            {chess.Piece(kind, colour): most + self._promoted for kind, most in SET.items() for colour in chess.COLORS}
        )
        for colour in chess.COLORS:  # one king at most, so the second one has to wait until the first one is known
            king = chess.Piece(chess.KING, colour)
            if not there[king] and (colour or self.known.kings):
                left[king] = 1
        left -= there
        choice: dict[int, chess.Piece | None] = {}
        for square, wrong in sorted(self._wrong.items(), key=lambda item: -len(item[1])):
            if None not in wrong:
                choice[square] = None
                continue
            pieces = [piece for piece in left if left[piece] and piece not in wrong and _may_stand(piece, square)]
            if pieces:
                choice[square] = chosen = min(pieces, key=lambda piece: _distance(piece, square))
                left[chosen] -= 1
        return choice

    def answer(self, lit: Collection[int]) -> bool:
        """Take the lamps that are on. Returns False if they do not belong to the last try yet."""
        if self.found:
            return not lit
        if (self._signal in lit) != self._signal_on:
            return False
        for square, piece in self._now.items():
            if square in lit:
                self._wrong[square].add(piece)
            else:
                del self._wrong[square]
                self.known.set_piece_at(square, piece)
        for square in lit:
            if square not in self._wrong and square not in (self._king, self._signal):
                self._has_changed(square)
        if self._king is not None and self._king not in lit:
            self._has_changed(self._king)  # he is missing on the board, so he must be lit where he is
        return True

    def _has_changed(self, square: int) -> None:
        """The app has moved meanwhile, so nothing is known any more about the squares that are left."""
        piece = self.known.piece_at(square)
        self._wrong = {other: set() for other in self._wrong}
        self._is_wrong(square, piece)

    def no_answer(self, lit: Collection[int]) -> bool:
        """The right lamps do not come. Returns whether it makes sense to go on."""
        moved = lit if self.found else {self._signal} & set(lit)
        for square in moved:  # the app has moved since the last try
            self._has_changed(square)
        self._signal = next(self._signals, self._signal)
        return bool(moved)


def _may_stand(piece: chess.Piece, square: int) -> bool:
    return piece.piece_type != chess.PAWN or chess.square_rank(square) not in (0, 7)


def _distance(piece: chess.Piece, square: int) -> int:
    """Pieces are looked for near the place where they start."""
    home = 1 if piece.piece_type == chess.PAWN else 0
    return abs(chess.square_rank(square) - (home if piece.color else 7 - home))
