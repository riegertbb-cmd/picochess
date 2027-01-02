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


"""A move as people say it: "Dame schlägt den Turm auf F drei", "Springer von G eins nach F drei".

PicoTalker builds a move from single words, as it is written: "knight", "f", "3". The first of these words can carry
the move itself (``as_move()``). A speaker who has the clips that ``clips()`` names speaks these instead, in one go;
every other speaker says the words. The clips are made by build/make_voice.py, which knows the same names.
"""

import re
from dataclasses import dataclass

import chess

# what a move may need; a speaker who has all of these can say every move in every style
SAMPLES = ("pawn-e-4", "knight-from-g-1", "knight-at-g-1", "to-f-3", "on-f-3", "e-pawn-takes-the-rook", "takes-rook")

# spoken when a choice was changed: position, move
EXAMPLES = {
    "pawn": (chess.STARTING_FEN, "e2e4"),
    "captures": ("4k3/8/8/8/8/5r2/8/3QK3 w - - 0 1", "d1f3"),
    "origin": (chess.STARTING_FEN, "g1f3"),
}


@dataclass(frozen=True)
class Style:
    """The choices of the menu Sound > Announcements that concern the wording of a move."""

    pawn: bool = True  # "Bauer, E vier", not only "E vier"
    brief: bool = False  # "Dame schlägt Turm, F drei"
    origin: bool = False  # say where the piece comes from, even if only one piece can go there


class MoveWord(str):
    """The first word of a move, which knows the move and how many words stand for it."""

    board: chess.Board
    move: chess.Move
    replaces: int


def as_move(words: list[str], board: chess.Board, move: chess.Move) -> list[str]:
    """Return the same words; the first one carries the move. ``board`` is the position before it."""
    if not words or move.drop is not None:
        return words
    first = MoveWord(words[0])
    first.board, first.move, first.replaces = board, move, len(words)
    return [first, *words[1:]]


def _square(square: chess.Square) -> str:
    return "-".join(chess.square_name(square))


def _is_ambiguous(board: chess.Board, move: chess.Move) -> bool:
    """Whether another piece of the kind could go there, too; then the notation names the square or its half."""
    if board.piece_type_at(move.from_square) == chess.PAWN:
        return any(
            other.to_square == move.to_square
            and other.from_square != move.from_square
            and board.piece_type_at(other.from_square) == chess.PAWN
            for other in board.legal_moves
        )
    return re.match(r"[NBRQK][a-h1-8]{1,2}x?[a-h][1-8]", board.san(move)) is not None


def clips(board: chess.Board, move: chess.Move, style: Style) -> list[str]:
    """Return the names of the clips that say this move, without a promotion and without check."""
    kind = board.piece_type_at(move.from_square)
    if kind is None:
        return []
    piece, target = chess.piece_name(kind), _square(move.to_square)
    ambiguous = _is_ambiguous(board, move)
    start = ""  # "Springer von G eins", or only "Springer G eins" when it has to be said
    if style.origin:
        start = f"{piece}-from-{_square(move.from_square)}"
    elif ambiguous and kind != chess.PAWN:
        start = f"{piece}-at-{_square(move.from_square)}"
    if board.is_capture(move):
        taken = chess.piece_name(board.piece_type_at(move.to_square) or chess.PAWN)
        takes = f"takes-{taken}" if style.brief else f"takes-the-{taken}"
        end = target if style.brief else f"on-{target}"
        if start:
            return [start, takes, end]
        file = f"{chess.square_name(move.from_square)[0]}-" if ambiguous else ""
        return [f"{file}{piece}-{takes}", end]
    if start:
        return [start, f"to-{target}"]
    if kind == chess.PAWN and not style.pawn:
        return [target]
    return [f"{piece}-{target}"]
