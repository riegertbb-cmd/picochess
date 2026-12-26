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

"""Compare the pieces on the board with the position they should have."""

import math
from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class Change:
    """One thing to do by hand.

    ``kind`` is "move" (from ``source`` to ``target``), "remove" (take the piece
    off), "put" (bring a piece that is not on the board) or "aside". When pieces
    stand on each other's squares, one of them has to wait beside the board: it
    is taken up by "aside" and comes back as a "put" with a ``source``. These two
    are one hand move together.
    """

    kind: str
    piece: chess.Piece
    source: chess.Square | None = None
    target: chess.Square | None = None


def hand_moves(changes: tuple[Change, ...]) -> int:
    """Return how many pieces a plan makes the player take into the hand."""
    return sum(1 for change in changes if not (change.kind == "put" and change.source is not None))


def plan(current: chess.BaseBoard, target: chess.BaseBoard) -> tuple[Change, ...]:
    """Return the changes that turn ``current`` into ``target``, in an order that can be followed.

    No plan needs fewer hand moves: a piece that stands wrong and is needed
    elsewhere is moved there, which counts once. Among the plans of that length
    the one with the shortest ways is chosen.
    """
    removes: list[Change] = []
    moves: list[Change] = []
    puts: list[Change] = []
    for colour in chess.COLORS:
        for piece_type in chess.PIECE_TYPES:
            piece = chess.Piece(piece_type, colour)
            here = current.pieces_mask(piece_type, colour)
            there = target.pieces_mask(piece_type, colour)
            wrong = list(chess.scan_forward(here & ~there))
            empty = list(chess.scan_forward(there & ~here))
            pairs = _closest_pairs(wrong, empty)
            moves.extend(Change("move", piece, source, goal) for source, goal in pairs)
            used_sources = {source for source, _ in pairs}
            used_goals = {goal for _, goal in pairs}
            removes.extend(Change("remove", piece, source) for source in wrong if source not in used_sources)
            puts.extend(Change("put", piece, target=goal) for goal in empty if goal not in used_goals)
    return _in_order(current, removes, moves, puts)


def _in_order(
    current: chess.BaseBoard, removes: list[Change], moves: list[Change], puts: list[Change]
) -> tuple[Change, ...]:
    """Put the changes in an order in which no square is taken when a piece is to go there."""
    occupied = set(chess.scan_forward(current.occupied))
    # first what only clears the board, then moves, then pieces from outside
    pending = sorted(removes, key=_where) + sorted(moves, key=_where) + sorted(puts, key=_where)
    done: list[Change] = []
    while pending:
        ready = next((change for change in pending if change.target is None or change.target not in occupied), None)
        if ready is None:
            # Only rings of moves are left: take one piece of a ring off the board and bring it back later.
            blocked = next(change for change in pending if change.kind == "move")
            pending.remove(blocked)
            done.append(Change("aside", blocked.piece, blocked.source))
            occupied.discard(blocked.source)
            pending.append(Change("put", blocked.piece, blocked.source, blocked.target))
            continue
        pending.remove(ready)
        done.append(ready)
        if ready.source is not None and ready.kind != "put":
            occupied.discard(ready.source)
        if ready.target is not None:
            occupied.add(ready.target)
    return tuple(done)


def _where(change: Change) -> tuple[int, int]:
    return (
        -1 if change.source is None else change.source,
        -1 if change.target is None else change.target,
    )


def _distance(first: chess.Square, second: chess.Square) -> int:
    return round(
        1000
        * math.hypot(
            chess.square_file(first) - chess.square_file(second), chess.square_rank(first) - chess.square_rank(second)
        )
    )


def _closest_pairs(sources: list[chess.Square], goals: list[chess.Square]) -> list[tuple[chess.Square, chess.Square]]:
    """Pair as many sources with goals as possible so that the ways are shortest (Hungarian method)."""
    if not sources or not goals:
        return []
    swapped = len(sources) > len(goals)
    rows, columns = (goals, sources) if swapped else (sources, goals)
    cost = [[_distance(row, column) for column in columns] for row in rows]
    row_price = [0] * (len(rows) + 1)
    column_price = [0] * (len(columns) + 1)
    owner = [0] * (len(columns) + 1)  # the row (from 1) that has the column; owner[0] is the row looking for one
    way = [0] * (len(columns) + 1)
    for row in range(1, len(rows) + 1):
        owner[0] = row
        column = 0
        least = [math.inf] * (len(columns) + 1)
        seen = [False] * (len(columns) + 1)
        while owner[column]:
            seen[column] = True
            step: float = math.inf
            following = 0
            for other in range(1, len(columns) + 1):
                if seen[other]:
                    continue
                reduced = cost[owner[column] - 1][other - 1] - row_price[owner[column]] - column_price[other]
                if reduced < least[other]:
                    least[other] = reduced
                    way[other] = column
                if least[other] < step:
                    step = least[other]
                    following = other
            for other in range(len(columns) + 1):
                if seen[other]:
                    row_price[owner[other]] += int(step)
                    column_price[other] -= int(step)
                else:
                    least[other] -= step
            column = following
        while column:
            owner[column] = owner[way[column]]
            column = way[column]
    pairs = [(rows[owner[c] - 1], columns[c - 1]) for c in range(1, len(columns) + 1) if owner[c]]
    if swapped:
        pairs = [(source, goal) for goal, source in pairs]
    return sorted(pairs)
