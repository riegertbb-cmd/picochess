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

"""Which moves lead from the game to what the board shows. No clock, no state."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

import chess

#: Two moves in one change no more squares than this (castling and castling).
MOST_SQUARES = 8
#: So many moves are found at once when each was seen on the way.
MOST_MOVES = 6
#: So many different ways are followed at the same time.
MOST_WAYS = 32
#: Only so many of the last positions on the way are looked at.
MOST_SEEN = 40
#: So many moves back is a take-back looked for.
MOST_BACK = 40
#: A return to the starting position after more moves than this is no take-back.
SHORT_GAME = 2


class Kind(enum.Enum):
    SAME = "same"
    MOVES = "moves"  # the next moves
    INSTEAD = "instead"  # the last move was another one, perhaps with moves after it
    BACK = "back"  # moves were taken back
    SET_UP = "set up"  # the pieces stand for a new game
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Reading:
    kind: Kind
    moves: List[chess.Move] = field(default_factory=list)
    back: int = 0


def differing(board: chess.BaseBoard, other: chess.BaseBoard) -> chess.SquareSet:
    """The squares on which two positions differ."""
    mask = 0
    for color in chess.COLORS:
        mask |= board.occupied_co[color] ^ other.occupied_co[color]
    for kind in ("pawns", "knights", "bishops", "rooks", "queens", "kings"):
        mask |= getattr(board, kind) ^ getattr(other, kind)
    return chess.SquareSet(mask)


def pieces_of(placement: str) -> Optional[chess.BaseBoard]:
    try:
        return chess.BaseBoard(placement)
    except ValueError:
        return None


def after(board: chess.Board, move: chess.Move) -> chess.Board:
    copy = board.copy()
    copy.push(move)
    return copy


def _one_move(board: chess.Board, placement: str, squares: chess.SquareSet) -> Optional[chess.Move]:
    for move in board.legal_moves:
        if move.from_square in squares and move.to_square in squares:
            if after(board, move).board_fen() == placement:
                return move
    return None


def _seen_moves(board: chess.Board, placement: str, between: Iterable[str]) -> List[chess.Move]:
    """Several moves, each of which stood on the board for a moment."""
    # The same pieces can stand there with either side to move.
    ways: Dict[Tuple[str, bool], chess.Board] = {(board.board_fen(), board.turn): board}
    start = len(board.move_stack)
    for seen in between:
        pieces = pieces_of(seen)
        if pieces is None:
            continue
        for way in list(ways.values()):
            if len(way.move_stack) - start >= MOST_MOVES or len(ways) >= MOST_WAYS or (seen, not way.turn) in ways:
                continue
            squares = differing(way, pieces)
            move = _one_move(way, seen, squares) if len(squares) <= MOST_SQUARES else None
            if move is not None:
                ways[(seen, not way.turn)] = after(way, move)
    found = [ways[key] for key in ((placement, chess.WHITE), (placement, chess.BLACK)) if key in ways]
    if not found:
        return []
    return list(min(found, key=lambda way: len(way.move_stack)).move_stack[start:])


def _two_moves(board: chess.Board, placement: str, squares: chess.SquareSet) -> List[chess.Move]:
    """Two moves of which only the end was seen."""
    if len(squares) > MOST_SQUARES:
        return []
    pieces = pieces_of(placement)
    if pieces is None:
        return []
    for first in board.legal_moves:
        # Where a piece came from is empty afterwards or holds one of the other
        # side; where it went the same kind of piece as before may stand.
        if first.from_square not in squares:
            continue
        middle = after(board, first)
        second = _one_move(middle, placement, differing(middle, pieces))
        if second is not None:
            return [first, second]
    return []


def read(board: chess.Board, placement: str, between: Iterable[str] = (), deep: bool = True) -> Reading:
    """What has happened when the board, last at ``board``, shows ``placement``.
    ``between`` is what was seen on the way, oldest first. ``deep`` also looks
    for two moves of which only the end was seen, which takes a while."""
    if placement == board.board_fen():
        return Reading(Kind.SAME)
    pieces = pieces_of(placement)
    if pieces is None:
        return Reading(Kind.UNKNOWN)
    between = list(between)[-MOST_SEEN:]
    squares = differing(board, pieces)
    near = len(squares) <= MOST_SQUARES
    move = _one_move(board, placement, squares) if near else None
    if move is not None:
        return Reading(Kind.MOVES, [move])
    moves = _seen_moves(board, placement, [*between, placement])
    if moves:
        return Reading(Kind.MOVES, moves)
    if placement == chess.STARTING_BOARD_FEN and len(board.move_stack) > SHORT_GAME:
        return Reading(Kind.SET_UP)
    if board.move_stack:
        before = board.copy()
        last = before.pop()
        if before.board_fen() == placement:
            return Reading(Kind.BACK, back=1)
        # A piece that was only on its way, or the rook that castled first.
        squares_before = differing(before, pieces)
        if len(squares_before) <= MOST_SQUARES:
            move = _one_move(before, placement, squares_before)
            if move is not None:
                return Reading(Kind.INSTEAD, [move])
            moves = _seen_moves(before, placement, [*between, placement])
            if moves and moves[0] != last:
                return Reading(Kind.INSTEAD, moves)
    earlier = board.copy()
    for back in range(1, min(MOST_BACK, len(board.move_stack)) + 1):
        earlier.pop()
        if back > 1 and earlier.board_fen() == placement:
            return Reading(Kind.BACK, back=back)
    if near and deep:
        moves = _two_moves(board, placement, squares)
        if moves:
            return Reading(Kind.MOVES, moves)
    return Reading(Kind.UNKNOWN)


def may_become_castling(board: chess.Board, move: chess.Move) -> bool:
    """Whether a rook has moved to where castling would put it: some players
    move the rook first."""
    if board.piece_type_at(move.from_square) != chess.ROOK:
        return False
    for castling in board.legal_moves:
        if board.is_castling(castling):
            short = board.is_kingside_castling(castling)
            rank = chess.square_rank(castling.from_square)
            corner = chess.square(7 if short else 0, rank)
            if move == chess.Move(corner, chess.square(5 if short else 3, rank)):
                return True
    return False
