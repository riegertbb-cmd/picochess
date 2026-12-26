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


"""Whether the pieces on the board are wrong, or just on their way.

A hand needs time. A lifted piece, a castling of which only the king has moved, a
captured piece that still stands there: none of that is a mistake, and a hint
would disturb. ``what_is_wrong`` tells such pieces from those that stand wrong,
and ``Follower`` remembers whether PicoChess or the hand has left the known
position. Nothing here looks for a good move. The legal moves are only used to be
silent while somebody makes one of them.
"""

from collections.abc import Callable
from dataclasses import dataclass

import chess

from boardview.compare import hand_moves, plan

#: Milliseconds before a hint, if a piece may still be in the hand. The clock says "set pieces" after four seconds.
HAND_WAIT = 5000
#: More missing pieces than this are not in a hand.
HAND_SIZE = 2
#: If more pieces than this stand wrong and nobody was asked to move them, somebody clears the board or sets it up anew.
MOST_BY_HAND = 6

_START = chess.BaseBoard()


@dataclass(frozen=True)
class Known:
    """The position that the pieces should have, as far as it is known for certain."""

    #: The pieces before a move that was announced.
    pieces: chess.BaseBoard
    #: The same with the side to move, and with the moves that led there; None if only the pieces are known.
    board: chess.Board | None = None
    #: The announced move of the opponent, which is not on the board yet, and the pieces after it.
    announced: chess.Move | None = None
    after: chess.BaseBoard | None = None
    #: PicoChess has set up a position itself and waits for the pieces.
    asked: bool = False

    @property
    def goal(self) -> chess.BaseBoard:
        return self.pieces if self.after is None else self.after


def differ(first: chess.BaseBoard, second: chess.BaseBoard) -> chess.Bitboard:
    """Return the squares on which two positions are not the same."""
    same = 0
    for colour in chess.COLORS:
        for piece_type in chess.PIECE_TYPES:
            same |= first.pieces_mask(piece_type, colour) & second.pieces_mask(piece_type, colour)
    return (first.occupied | second.occupied) & ~same


def on_the_way(pieces: chess.BaseBoard, before: chess.BaseBoard, after: chess.BaseBoard) -> bool:
    """Return whether a hand that turns one position into the other may leave the pieces like this for a moment."""
    wrong = differ(pieces, before) & differ(pieces, after)
    return not wrong & pieces.occupied and not wrong & ~differ(before, after)


def in_hand(pieces: chess.BaseBoard, position: chess.BaseBoard) -> bool:
    """Return whether nothing is wrong but one or two pieces that were lifted."""
    missing = differ(pieces, position)
    return not missing & pieces.occupied and chess.popcount(missing) <= HAND_SIZE


def _after(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _pawn_waits(pieces: chess.BaseBoard, board: chess.Board) -> bool:
    """Return whether a pawn has reached the last rank and only has to be exchanged."""
    for move in board.legal_moves:
        if move.promotion != chess.QUEEN:
            continue
        after = _after(board, move)
        after.set_piece_at(move.to_square, chess.Piece(chess.PAWN, board.turn))
        if on_the_way(pieces, board, after) and pieces.piece_type_at(move.to_square) == chess.PAWN:
            return True
    return False


def _made_by_half(pieces: chess.BaseBoard, board: chess.Board) -> chess.Board | None:
    """Return the position after castling or en passant, if only the rook or the captured pawn is left to do.

    Only the king, or the pawn that captures, tells that such a move is meant. No other piece can have got there.
    """
    for move in board.legal_moves:
        castling = board.is_castling(move)
        if not castling and not board.is_en_passant(move):
            continue
        after = _after(board, move)
        moved = after.king(board.turn) if castling else move.to_square
        if moved is None or moved == move.from_square:
            continue  # in Chess960 the king may stay where it is
        if pieces.piece_at(moved) == after.piece_at(moved) and on_the_way(pieces, board, after):
            # In Chess960 the king may also have taken one step, and that is a move of its own
            whole = any(not differ(pieces, _after(board, other)) for other in board.legal_moves)
            return None if whole else after
    return None


def _taken_back(pieces: chess.BaseBoard, board: chess.Board, position: chess.BaseBoard) -> bool:
    """Return whether the last move is being taken back, or the last two, in whatever order."""
    earlier = board.copy(stack=2)
    while earlier.move_stack:
        earlier.pop()
        if on_the_way(pieces, position, earlier):
            return True
    return False


def what_is_wrong(pieces: chess.BaseBoard, known: Known) -> tuple[chess.BaseBoard | None, bool]:
    """Return the position to set up, or None if nothing is wrong, and whether the hand may still be busy."""
    goal = known.goal
    if not differ(pieces, known.pieces) or not differ(pieces, goal):
        return None, False
    if in_hand(pieces, known.pieces) or in_hand(pieces, goal):
        return goal, True
    if known.board is None:
        return goal, False
    if known.announced is not None:
        if on_the_way(pieces, known.pieces, goal):
            return goal, True
        changed = differ(known.pieces, goal)
        announced = _after(known.board, known.announced)
        for answer in announced.legal_moves:
            answered = _after(announced, answer)
            if on_the_way(pieces, goal, answered):
                return _made_by_half(pieces, announced) or goal, True
            left = differ(pieces, answered)
            if not left & ~changed and not left & differ(pieces, known.pieces):
                return answered, False  # the player has answered, but the announced move was forgotten
        return goal, _taken_back(pieces, known.board, known.pieces)
    if any(on_the_way(pieces, known.pieces, _after(known.board, move)) for move in known.board.legal_moves):
        return _made_by_half(pieces, known.board) or goal, True
    if _pawn_waits(pieces, known.board):
        return None, False  # the move is right, and only the player knows which piece it will be
    return goal, _taken_back(pieces, known.board, known.pieces)


class Follower:
    """Follows the pieces and the game, and says when the pieces have to be put right."""

    def __init__(self) -> None:
        self._right = False  # the pieces stood right at the last look
        self._asked = False  # they have not followed yet since PicoChess has gone somewhere else
        self._pieces = ""
        self._known: tuple[str, str] = ("", "")

    def look(
        self, pieces: chess.BaseBoard, known: Known, over: Callable[[], bool] = lambda: False
    ) -> tuple[chess.BaseBoard | None, int | None]:
        """Return the position to set up, or None, and how long to wait with a hint (None: as usual).

        ``over`` tells whether the game has ended. Then the pieces may be put away.
        """
        standing, position = pieces.board_fen(), (known.pieces.board_fen(), known.goal.board_fen())
        jumped = self._right and standing == self._pieces and position != self._known
        self._pieces, self._known = standing, position
        self._right = standing in position
        if self._right:
            self._asked = False
            return None, None
        self._asked = self._asked or jumped
        asked = self._asked or known.asked
        if not asked and over():
            return None, None
        target, busy = what_is_wrong(pieces, known)
        if target is None:
            return None, None
        count = hand_moves(plan(pieces, target))
        if count > MOST_BY_HAND and (not asked or target == _START):
            return None, None  # everybody knows where the pieces stand at the start
        if not asked and hand_moves(plan(pieces, _START)) < count:
            return None, None  # somebody sets the pieces up for a new game
        return target, HAND_WAIT if busy and not asked else None


def wrong_for_app(
    pieces: chess.BaseBoard, game: chess.Board, move: chess.Move | None
) -> tuple[chess.BaseBoard | None, int | None]:
    """Return the same as ``Follower.look()`` for the position ``game`` of an app and its next ``move``.

    An app is only known through its lamps, so there is less to go by, and more reason to say nothing.
    """
    known = Known(game, game, move, None if move is None else _after(game, move))
    target, busy = what_is_wrong(pieces, known)
    if target is None or move is None and busy or hand_moves(plan(pieces, target)) > MOST_BY_HAND:
        return None, None
    return target, HAND_WAIT if busy else None
