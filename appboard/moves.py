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

"""Turn the lamps that an app has switched on into a move.

An app never says which move it wants to have made on the board. It lights the
square the piece comes from and the square it goes to, and nothing tells which is
which, whose move it is, or whether the lamps mean a move at all: apps also light
the squares of lifted pieces, repeat the move just made, or point at a piece that
stands wrong. ``LampReader`` therefore follows the pieces, so that it knows the
position and the side to move, and looks for the legal move that the lamps show.

There is no clock and no voice in here, only the question what the lamps mean.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import Enum

import chess

from appboard.emulation import Lights
from appboard.millennium import corner_lamps

# An app may light the two squares of a move one after the other, and lamps may blink.
# Up to this long between two signs of life they belong together.
BLINK_TIME = 1.5
# An app needs a moment to see that its move was made, and some let their lamps blink
# to the end. Until then the same lamps are not taken for the move back.
STALE_TIME = 2.0
# Lamps that are no move are shown as squares once they have stayed this long.
SQUARES_AFTER = 2.0
# More missing pieces than this are not in a hand: somebody sets up a position.
HAND_SIZE = 2
# More different squares than this are another position, not a move in progress.
MOVE_SIZE = 4
REMEMBERED_POSITIONS = 8


class Pieces(Enum):
    """What a change of the pieces was."""

    NOTHING = "nothing"  # as before, or a piece is in the air
    APP_MOVE = "app move"  # the move that the app had shown
    OWN_MOVE = "own move"  # any other legal move
    NEW_GAME = "new game"
    TAKEBACK = "takeback"
    OTHER = "other"  # pieces are being set up


@dataclass(frozen=True)
class Reading:
    """What the lamps mean: a move in a position, or just squares."""

    move: chess.Move | None = None
    board: chess.Board | None = None  # the position before the move
    squares: tuple[int, ...] = ()


def changed_squares(before: chess.BaseBoard, after: chess.BaseBoard) -> int:
    """Return a bitboard of the squares that do not hold the same piece."""
    same_kind = (
        before.pawns & after.pawns
        | before.knights & after.knights
        | before.bishops & after.bishops
        | before.rooks & after.rooks
        | before.queens & after.queens
        | before.kings & after.kings
    )
    same_colour = (
        before.occupied_co[chess.WHITE] & after.occupied_co[chess.WHITE]
        | before.occupied_co[chess.BLACK] & after.occupied_co[chess.BLACK]
    )
    both_empty = ~(before.occupied | after.occupied)
    return chess.BB_ALL & ~(same_kind & same_colour | both_empty)


def move_between(board: chess.Board, after: chess.BaseBoard) -> chess.Move | None:
    """Return the legal move that leads from ``board`` to these pieces."""
    changed = changed_squares(board, after)
    if not 2 <= chess.popcount(changed) <= 4:
        return None
    for move in board.generate_legal_moves(changed, changed):
        board.push(move)
        found = not changed_squares(board, after)
        board.pop()
        if found:
            return move
    return None


def castling_begun(board: chess.Board, after: chess.BaseBoard) -> chess.Move | None:
    """Return the castling of which only the king's part has been made."""
    changed = changed_squares(board, after)
    if chess.popcount(changed) != 2:
        return None
    for move in board.generate_castling_moves():
        if chess.BB_SQUARES[move.from_square] | chess.BB_SQUARES[move.to_square] == changed:
            king = board.piece_at(move.from_square)
            if after.piece_at(move.to_square) == king and board.is_legal(move):
                return move
    return None


def with_turn(pieces: chess.BaseBoard, turn: chess.Color) -> chess.Board:
    """Return a position with these pieces. Castling stays possible where the pieces allow it."""
    board = chess.Board(None)
    board.set_board_fen(pieces.board_fen())
    board.turn = turn
    board.set_castling_fen("KQkq")
    board.castling_rights = board.clean_castling_rights()
    return board


def touched_squares(board: chess.Board, move: chess.Move) -> frozenset[int]:
    """Return all squares that change with a move, those of the castling rook included."""
    after = board.copy(stack=False)
    after.push(move)
    return frozenset(chess.scan_forward(changed_squares(board, after)))


def last_squares(board: chess.Board) -> frozenset[int]:
    """Return the squares that changed with the move that led to this position."""
    if not board.move_stack:
        return frozenset()
    before = board.copy(stack=1)
    return touched_squares(before, before.pop())


def same_squares(move: chess.Move, others: Iterable[chess.Move]) -> bool:
    """Return whether this is one of the others, whatever a pawn becomes."""
    return any((move.from_square, move.to_square) == (other.from_square, other.to_square) for other in others)


def lamps_of(squares: Iterable[int], corners: bool) -> frozenset[int]:
    """Return the lamps an app switches on to show these squares."""
    if corners:
        return frozenset().union(*(corner_lamps(square) for square in squares))
    return frozenset(squares)


def lit_squares(lights: Lights) -> tuple[int, ...]:
    """Return the squares that the lamps point at.

    With lamps on the corners, two squares with one between them also light the
    corners of the one between. It is left out.
    """
    if not lights.corners:
        return lights.lit
    lit = frozenset(lights.lit)
    squares = [square for square in chess.SQUARES if corner_lamps(square) <= lit]
    for square in list(squares):
        others = lamps_of((other for other in squares if other != square), True)
        if corner_lamps(square) <= others:
            squares.remove(square)
    return tuple(squares)


def moves_shown(board: chess.Board, lights: Lights, last_move: frozenset[int] = frozenset()) -> list[chess.Move]:
    """Return the legal moves that the lamps show, one for each pair of squares, a queen for a promotion.

    ``last_move`` are the squares of the move before. Lamps that still show it as
    well do not matter, but an exact match comes first.
    """
    lit = frozenset(lights.lit)
    left_over = lamps_of(last_move, lights.corners)
    exact: list[chess.Move] = []
    with_rest: list[chess.Move] = []
    for move in board.legal_moves:
        if move.promotion not in (None, chess.QUEEN):
            continue
        for squares in _ways_to_show(board, move):
            lamps = lamps_of(squares, lights.corners)
            if lamps == lit:
                exact.append(move)
                break
            if left_over and lamps < lit and lit - lamps <= left_over:
                with_rest.append(move)
                break
    return exact or with_rest


def _ways_to_show(board: chess.Board, move: chess.Move) -> Iterator[frozenset[int]]:
    """Return the sets of squares an app may light for a move."""
    yield frozenset((move.from_square, move.to_square))
    if board.is_castling(move):
        rook = chess.H1 if board.is_kingside_castling(move) else chess.A1
        yield frozenset((move.from_square, rook ^ (0 if board.turn == chess.WHITE else 56)))
        yield touched_squares(board, move)
    elif board.is_en_passant(move):
        yield touched_squares(board, move)


class LampReader:
    """Follows the pieces and says what the lamps mean.

    ``set_pieces()`` and ``set_lights()`` only take what has changed. ``look()``
    says what the lamps mean, once for every move; call it after both of them, and
    now and then, because some lamps only mean something once they have stayed on.
    """

    def __init__(self) -> None:
        self.board = chess.Board()  # the position with the moves that led to it
        self.pieces = chess.BaseBoard()  # what stands on the board right now
        self._pieces_since = 0.0
        self.announced: chess.Move | None = None  # shown by the app, not made yet
        self._passed_over: chess.Move | None = None  # shown by the app, but the last move was another one
        self.app_colour: chess.Color | None = None  # the side the app has shown moves for
        self._last_move: frozenset[int] = frozenset()  # the squares of the last move on the board
        self._moved_at = 0.0  # lamps that are older say nothing about the position after it
        self._seen: deque[chess.BaseBoard] = deque(maxlen=REMEMBERED_POSITIONS)

        self._lights = Lights()  # what is on right now
        self._sign = Lights()  # the last lamps that were on; the same while they blink
        self._sign_since = 0.0
        self._on_since = self._off_since = 0.0
        self._other_square: Lights | None = None  # the one square lit just before this one
        self._to_read = False  # something has changed since the lamps were read
        self._said = False  # these lamps have been announced as a move
        self._done = False  # and that move, or another one they show, was made
        self._used: frozenset[int] = frozenset()  # the lamps that can show the move made then
        self._used_until = 0.0
        self._squares_shown = False

    # --------------------------------------------------------------- pieces

    def set_pieces(self, placement: str, now: float) -> Pieces:
        """Take the pieces on the board and say what has happened."""
        after = chess.BaseBoard(placement.split(" ")[0])
        if not changed_squares(self.pieces, after):
            return Pieces.NOTHING
        self.pieces, self._pieces_since = after, now
        self._to_read = True
        starting_position = after.board_fen() == chess.STARTING_BOARD_FEN
        if not changed_squares(self.board, after) and not (starting_position and self._seen):
            return Pieces.NOTHING  # a piece was put back
        if starting_position:
            self._start(chess.Board())
            self.app_colour = None
            return Pieces.NEW_GAME
        moved = (
            self._announced_move_made(after)
            or self._move_made(after)
            or self._last_move_corrected(after)
            or self._taken_back(after)
            or self._other_side_moved(after)
        )
        if moved is not None:
            return moved
        if self.in_hand():
            return Pieces.NOTHING
        if chess.popcount(changed_squares(self.board, after)) > MOVE_SIZE:  # not only a piece on a wrong square
            moved = self._move_from_set_up_position(after)
            if moved is not None:
                return moved
        self._seen.append(after)
        return Pieces.OTHER

    def in_hand(self) -> frozenset[int]:
        """Return the squares whose pieces have been lifted and are not back on the board."""
        changed = changed_squares(self.board, self.pieces)
        if changed & self.pieces.occupied or chess.popcount(changed) > HAND_SIZE:
            return frozenset()
        return frozenset(chess.scan_forward(changed))

    def _start(self, board: chess.Board) -> None:
        self.board = board
        self.announced = self._passed_over = None
        self._said = False
        self._used = frozenset()
        self._seen.clear()
        self._last_move, self._moved_at = last_squares(board), 0.0

    def _push(self, move: chess.Move) -> None:
        announced = self.announced is not None and same_squares(move, [self.announced])
        shown = same_squares(move, moves_shown(self.board, self._sign, self._last_move))
        self._last_move, self._moved_at = touched_squares(self.board, move), self._pieces_since
        self.board.push(move)
        self._passed_over, self.announced = None if announced else self.announced, None
        self._done = self._done or shown or self._shows_last_move(self._sign)
        if announced or shown:
            self._used = lamps_of(self._last_move, self._sign.corners).union(self._sign.lit)
            self._used_until = self._pieces_since + STALE_TIME
        self._seen.clear()

    def _step(self, after: chess.BaseBoard) -> chess.Move | None:
        """Return the move of the side to move that led to these pieces."""
        return move_between(self.board, after) or castling_begun(self.board, after)

    def _announced_move_made(self, after: chess.BaseBoard) -> Pieces | None:
        """The move of the app, alone or with the player's quick answer."""
        shown = self.announced
        if shown is None:
            return None
        made = self._step(after)
        if made is not None and same_squares(made, [shown]):
            self._push(made)  # the piece on the board counts, not the queen that was assumed
            return Pieces.APP_MOVE
        self.board.push(shown)
        answer = self._step(after)
        self.board.pop()
        if answer is None:
            return None
        self._push(shown)
        self._push(answer)
        return Pieces.OWN_MOVE

    def _move_made(self, after: chess.BaseBoard) -> Pieces | None:
        move = self._step(after)
        if move is None:
            return None
        self._push(move)
        return Pieces.OWN_MOVE

    def _last_move_corrected(self, after: chess.BaseBoard) -> Pieces | None:
        """The last piece was moved on, or the rook of a castling was moved first."""
        if not self.board.move_stack:
            return None
        last = self.board.pop(), self._last_move, self.announced
        self._last_move, self.announced = last_squares(self.board), self._passed_over
        moved = self._announced_move_made(after) or self._move_made(after)
        if moved is None:
            move, self._last_move, self.announced = last
            self.board.push(move)
        return moved

    def _taken_back(self, after: chess.BaseBoard) -> Pieces | None:
        earlier = self.board.copy()
        while earlier.move_stack:
            earlier.pop()
            if not changed_squares(earlier, after):
                asked_for = self._sign_since > self._moved_at and not self._said
                self._start(earlier)
                self._done = False  # if the lamps still show the move, the app wants to have it made again
                if asked_for:  # but lamps that came after a wrong move only wanted to have it taken back
                    self._moved_at = self._pieces_since
                return Pieces.TAKEBACK
        return None

    def _other_side_moved(self, after: chess.BaseBoard) -> Pieces | None:
        """The side to move was a wrong guess, or a move was made out of turn."""
        turned = with_turn(self.board, not self.board.turn)
        move = move_between(turned, after) or castling_begun(turned, after)
        if move is None:
            return None
        if self._passed_over is not None and move.from_square == self.board.peek().to_square:
            # The piece of the app went to a wrong square and now to the next one.
            self.board.pop()
            self._last_move = last_squares(self.board)
            self.announced, self._passed_over = self._passed_over, None
            return Pieces.OTHER
        self._start(turned)
        self._push(move)
        return Pieces.OWN_MOVE

    def _move_from_set_up_position(self, after: chess.BaseBoard) -> Pieces | None:
        """The first move in a position that was set up by hand tells whose turn it was."""
        for pieces in reversed(self._seen):
            for turn in (chess.WHITE, chess.BLACK):
                board = with_turn(pieces, turn)
                move = move_between(board, after)
                if move is not None:
                    self._start(board)
                    self._push(move)
                    return Pieces.OWN_MOVE
        return None

    # ---------------------------------------------------------------- lamps

    def set_lights(self, lights: Lights, now: float) -> None:
        """Take the lamps that the app has switched on."""
        if set(lights.lit) == set(self._lights.lit) and not lights.brief:
            return
        dark_for = 0.0 if self._lights else now - self._off_since
        by_itself = lights.brief or self._lights.brief
        if not lights and not by_itself and now - self._on_since > BLINK_TIME:
            self._used = frozenset()  # they did not blink, so the app has seen its move
        self._lights = lights
        if not lights:
            self._off_since = now
            return
        self._on_since = now
        if set(lights.lit) == set(self._sign.lit) and dark_for < BLINK_TIME:
            if not self._done or self._shows_last_move(lights):
                return  # they blink
            # Their move was made and another one after it, so this one leads back.
        together = dark_for < BLINK_TIME and len(lit_squares(self._sign)) == 1
        self._other_square = self._sign if together and not self._left_over(self._sign, self._sign_since) else None
        if not self._used.issuperset(lights.lit):
            self._used = frozenset()  # the app has seen its move
        self._sign, self._sign_since = lights, now
        self._to_read = True
        self._said = self._done = self._squares_shown = False

    def look(self, now: float) -> Reading | None:
        """Return what the lamps mean, if that has not been said yet.

        Not every app switches its lamps off once their move was made. Until they
        change they have nothing more to say then, whatever happens on the board.
        """
        lights = self._lights
        if not lights:
            return None
        self._done = self._done or self._shows_last_move(lights)
        if self._done or self._left_over(lights, now):
            return None
        if self._to_read and not self._said:
            self._to_read = False
            reading = self._read(lights) or self._read_two(lights)
            if reading is not None:
                self._said = True
                return reading
        if self._squares_shown or now - max(self._sign_since, self._moved_at) < SQUARES_AFTER:
            return None
        if self.in_hand() or self._shows_announced(lights):
            return None
        self._squares_shown = True
        squares = lit_squares(lights)
        if self.board.is_check() and squares == (self.board.king(self.board.turn),):
            return None  # some apps mark a king in check; the move that gives check has said so
        return Reading(squares=squares) if squares else None

    def _left_over(self, lights: Lights, now: float) -> bool:
        """The app may not have seen yet that its move was made."""
        return self._used.issuperset(lights.lit) and now < self._used_until

    def _shows_last_move(self, lights: Lights) -> bool:
        """Lamps on the last move only repeat it."""
        return bool(self._last_move) and lamps_of(self._last_move, lights.corners).issuperset(lights.lit)

    def _follows_hand(self, lights: Lights) -> bool:
        """Lamps on lifted pieces only answer the hand."""
        lifted = self.in_hand()
        return bool(lifted) and lamps_of(lifted, lights.corners).issuperset(lights.lit)

    def _corrects(self, lights: Lights) -> bool:
        """The app points at squares that are wrong, after an illegal move or another one than it has shown."""
        wrong = frozenset(chess.scan_forward(changed_squares(self.board, self.pieces)))
        if len(wrong) > MOVE_SIZE:
            return False  # another position, which it may know
        if self.announced is not None:
            wrong |= touched_squares(self.board, self.announced)
        elif self._passed_over is not None:
            before = self.board.copy(stack=1)
            before.pop()
            wrong |= self._last_move | touched_squares(before, self._passed_over)
        return lamps_of(wrong, lights.corners).issuperset(lights.lit)

    def _shows_announced(self, lights: Lights) -> bool:
        if self.announced is None:
            return False
        lit = frozenset(lights.lit)
        return any(lit <= lamps_of(squares, lights.corners) for squares in _ways_to_show(self.board, self.announced))

    def _read_two(self, lights: Lights) -> Reading | None:
        """Read two squares that the app lights one after the other."""
        other = self._other_square
        if other is None or other.corners != lights.corners or len(lit_squares(lights)) != 1:
            return None
        return self._read(Lights(other.lit + lights.lit, lights.corners))

    def _read(self, lights: Lights) -> Reading | None:
        """Find the move that the lamps show, if it was not announced before."""
        if self._sign_since < self._moved_at:
            return None  # they cannot be an answer to a move that was made after them
        if self._follows_hand(lights) or self._shows_announced(lights) or self._corrects(lights):
            return None
        lifted = self.in_hand()
        since_before = self._sign_since < self._pieces_since
        for board in self._positions(bool(lifted)):
            if since_before and self.app_colour not in (None, board.turn):
                continue  # the pieces have moved since, but the app cannot have a move for the other side
            moves = moves_shown(board, lights, self._last_move if board is self.board else frozenset())
            if len(moves) != 1:
                continue
            if lifted and board.turn != self.app_colour:
                return None  # the app shows where the lifted piece may go
            if board is not self.board:
                self._start(board)
            self.announced = moves[0]
            self.app_colour = board.turn
            return Reading(move=moves[0], board=board.copy(stack=False))
        return None

    def _positions(self, lifted: bool) -> Iterator[chess.Board]:
        """Return the positions in which the lamps may show a move, the likely ones first."""
        difference = chess.popcount(changed_squares(self.board, self.pieces))
        if difference <= MOVE_SIZE:
            yield self.board
        if lifted:
            return
        turn = self.board.turn
        if difference == 0:
            if self.board.board_fen() != chess.STARTING_BOARD_FEN:  # there it is White's move, that is certain
                yield with_turn(self.board, not turn)
            return
        yield with_turn(self.pieces, turn)
        yield with_turn(self.pieces, not turn)


def placements_during(board: chess.Board, move: chess.Move) -> Iterator[str]:
    """Return what a board sees while a hand makes a move, lift by lift."""
    pieces = chess.BaseBoard(board.board_fen())
    after = board.copy(stack=False)
    after.push(move)
    steps: list[tuple[int, int]] = [(move.from_square, move.to_square)]
    if board.is_castling(move):
        rook, target = (7, 5) if board.is_kingside_castling(move) else (0, 3)
        rank = chess.square_rank(move.from_square)
        steps.append((chess.square(rook, rank), chess.square(target, rank)))
    elif board.is_capture(move) and not board.is_en_passant(move):
        pieces.remove_piece_at(move.to_square)
        yield pieces.board_fen()
    for start, end in steps:
        pieces.remove_piece_at(start)
        yield pieces.board_fen()
        pieces.set_piece_at(end, after.piece_at(end))
        yield pieces.board_fen()
    if pieces.board_fen() != after.board_fen():  # the pawn that was taken in passing
        yield after.board_fen()
