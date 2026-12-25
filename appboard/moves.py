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

An app can also be several moves ahead of the board: the player moves on the phone,
and the opponent answers at once. Some apps, WhitePawn for one, light every square
then on which their game and the pieces differ. ``LampReader`` keeps such moves in a
line and says one after the other, each when the one before stands on the board.

There is no clock and no voice in here, only the question what the lamps mean.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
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
# What the app says about the pieces may be about how they stood this long ago.
LATENCY = 0.7
# An app that lights all differences goes dark once it has taken a move over from the board. It does not want the
# move if that takes longer than this. Those that were tried needed up to 1.2 seconds.
TAKEOVER_TIME = 4.0
# More missing pieces than this are not in a hand: somebody sets up a position.
HAND_SIZE = 2
# More different squares than this are another position, not a move in progress.
MOVE_SIZE = 4
REMEMBERED_POSITIONS = 8
# The app does not make or take back more moves than this before it sets its lamps again.
MOST_CHANGES = 4
# More ways than this to understand the lamps are none, unless all begin with the same move.
MOST_WAYS = 12
WAYS_TO_TELL = 3  # so many of them are written into the log
# What a pawn may have become. Lamps do not tell. It is taken for a queen, unless the moves after it are not possible
# then. A rook comes next, because that is what a player takes when a queen would be stalemate.
PROMOTIONS = (chess.QUEEN, chess.ROOK, chess.KNIGHT, chess.BISHOP)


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


Way = tuple[chess.Move, ...]


@dataclass(frozen=True)
class Line:
    """Moves that the app has made and the board has not, the next one first.

    Lamps only say where the pieces differ and not what stands there. So there can
    be several ways to understand them, until a later picture leaves only one.
    """

    ways: tuple[Way, ...] = ()
    told: chess.Move | None = None  # the move that has been said
    whole: bool = False  # the lamps show all of the moves together, not only the latest

    def __bool__(self) -> bool:
        return bool(self.ways)

    def __str__(self) -> str:
        ways = [" ".join(move.uci() for move in way) or "nothing" for way in self.ways[:WAYS_TO_TELL]]
        return " or ".join(ways + ["..."] * (len(self.ways) > WAYS_TO_TELL))

    @property
    def next(self) -> chess.Move | None:
        """The next move, if there is no doubt about it, apart from what a pawn becomes."""
        moves = [way[0] for way in self.ways if way]
        if not moves or len(moves) < len(self.ways) or not all(same_squares(moves[0], [other]) for other in moves):
            return None
        if self.told in moves:
            return self.told
        return min(moves, key=lambda move: PROMOTIONS.index(move.promotion or chess.QUEEN))

    def shortest(self) -> "Line":
        """Return only the ways with the fewest moves."""
        fewest = min(map(len, self.ways), default=0)
        return replace(self, ways=tuple(way for way in self.ways if len(way) == fewest))

    def after(self, move: chess.Move) -> "Line | None":
        """Return what is left once this move was made on the board, or None if the app has made another one."""
        fitting = [way for way in self.ways if same_squares(move, way[:1])]
        if not fitting:
            return None
        expected = [way for way in fitting if way[0] == move]
        ways = tuple(dict.fromkeys(way[1:] for way in expected or fitting))
        if self.whole and not expected and any(ways):
            ways = (*ways, ())  # a pawn became something else, so the lamps have to tell what came after it
        return Line(ways, whole=self.whole) if any(ways) else Line()


NO_MOVES = Line(((),), whole=True)  # an app that shows all differences is not ahead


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


def position_after(board: chess.Board, moves: Iterable[chess.Move]) -> chess.Board:
    """Return the position once these moves have been made."""
    after = board.copy(stack=False)
    for move in moves:
        after.push(move)
    return after


def positions_along(board: chess.Board, moves: Iterable[chess.Move]) -> Iterator[chess.Board]:
    """Return the position before the first of these moves and after each of them. It is one board that goes along."""
    after = board.copy(stack=False)
    yield after
    for move in moves:
        after.push(move)
        yield after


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


def part_of(squares: Iterable[int], lights: Lights) -> frozenset[int]:
    """Return those of the squares that the lamps show, although others may be lit as well."""
    lit = frozenset(lights.lit)
    return frozenset(square for square in squares if lamps_of([square], lights.corners) <= lit)


def shows_only(lights: Lights, squares: Iterable[int]) -> bool:
    """Return whether nothing but these squares is lit, or only some of them.

    Lamps on the corners need a closer look: all those of f6 belong to f5 or f7 too.
    """
    return lamps_of(part_of(squares, lights), lights.corners) == frozenset(lights.lit)


def moves_shown(board: chess.Board, lights: Lights, last_move: frozenset[int] = frozenset()) -> list[chess.Move]:
    """Return the legal moves that the lamps show, one for each pair of squares, a queen for a promotion.

    ``last_move`` are the squares of the move before. Lamps that still show it as
    well do not matter, but an exact match comes first.
    """
    lit = frozenset(lights.lit)
    left_over = lamps_of(part_of(last_move, lights), lights.corners)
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


def shows_difference(lights: Lights, board: chess.BaseBoard, pieces: chess.BaseBoard) -> bool:
    """Return whether the lamps are on where these two positions differ, and nowhere else."""
    return lamps_of(chess.scan_forward(changed_squares(board, pieces)), lights.corners) == frozenset(lights.lit)


def shows_rest(lights: Lights, board: chess.BaseBoard, pieces: chess.BaseBoard) -> bool:
    """Return the same for a position that the app is known to have or may well have.

    If the board only tells which squares are occupied, some apps compare nothing more than that.
    """
    if lights.occupied_only and chess.SquareSet(lights.lit) == board.occupied ^ pieces.occupied:
        return True
    return shows_difference(lights, board, pieces)


def new_moves(
    board: chess.Board,
    pieces: chess.BaseBoard,
    lights: Lights,
    plies: int = 1,
    held: chess.Bitboard = 0,
    promotions: tuple[chess.PieceType, ...] = (chess.QUEEN,),
) -> set[Way]:
    """Return what the app may have played if the lamps are on where its game and the pieces differ.

    ``board`` is its game before that, ``pieces`` is what it has seen last, and
    ``plies`` says how many moves it has made, one or two. None of them was made with
    a piece that is ``held``, and a pawn has become one of the ``promotions``.
    """
    after = board.copy(stack=False)
    lit = frozenset(lights.lit)
    may_differ = chess.SquareSet(s for s in chess.SQUARES if lamps_of([s], lights.corners) <= lit).mask
    found: set[Way] = set()

    def search(way: Way) -> None:
        differ = changed_squares(after, pieces)
        left = plies - len(way)
        if chess.popcount(differ & ~may_differ) > MOVE_SIZE * left:
            return
        area = may_differ | differ  # every square that a move changes differs afterwards, or did before
        for move in list(after.generate_legal_moves(area & ~held, area)):
            if move.promotion not in (None, *promotions):
                continue
            after.push(move)
            if left > 1:
                search((*way, move))
            elif shows_difference(lights, after, pieces):
                found.add((*way, move))
            after.pop()

    search(())
    return found


def changed_ways(
    positions: dict[Way, chess.Board],
    way: Way,
    pieces: chess.BaseBoard,
    lights: Lights,
    changes: int,
    held: chess.Bitboard = 0,
    promotions: tuple[chess.PieceType, ...] = (chess.QUEEN,),
) -> set[Way]:
    """Return what may have become of a way if the lamps are on where the app's game and the pieces differ.

    ``positions`` holds the position after the way, and after it without its last moves.
    ``changes`` counts the moves that the app has taken back or made meanwhile: two new
    ones at most, or one after it has taken some back. A move more is possible if it
    leaves the lamps as they are, like a capture between squares that are lit anyway.
    """
    ways: set[Way] = set()
    for back in range(min(changes, len(way)) + 1):
        start, more = way[: len(way) - back], changes - back
        if more > (1 if back else 2):
            continue
        after = positions[start]
        if more:
            ends = new_moves(after, pieces, lights, more, held, promotions)
        else:
            ends = {()} if shows_rest(lights, after, pieces) else set()
        for end in ends:
            hidden = new_moves(position_after(after, end), pieces, lights, 1, held, promotions)
            ways.update((*start, *end, *last) for last in ((), *hidden))
    return ways


def can_promote(board: chess.Board) -> bool:
    """Return whether a pawn is one step from the end."""
    last_steps = board.occupied_co[chess.WHITE] & chess.BB_RANK_7 | board.occupied_co[chess.BLACK] & chess.BB_RANK_2
    return bool(board.pawns & last_steps)


def legal_beginning(board: chess.Board, way: Way) -> Way:
    """Return the moves up to the first one that is not legal."""
    after = board.copy(stack=False)
    for number, move in enumerate(way):
        if not after.is_legal(move):
            return way[:number]
        after.push(move)
    return way


def other_promotions(board: chess.Board, ways: Iterable[Way]) -> Iterator[Way]:
    """Return the ways with another piece for a pawn, as far as they are legal then."""
    for way in ways:
        for number, move in enumerate(way):
            for piece in PROMOTIONS:
                if move.promotion not in (None, piece):
                    other = chess.Move(move.from_square, move.to_square, piece)
                    rest = way[number + 1 :]  # noqa: E203
                    yield legal_beginning(board, (*way[:number], other, *rest))


def _all_pieces(board: chess.BaseBoard) -> tuple[chess.Bitboard, ...]:
    """Return a key that is the same for the same pieces, quicker than a FEN."""
    kinds = board.pawns, board.knights, board.bishops, board.rooks, board.queens, board.kings
    return *kinds, board.occupied_co[chess.WHITE]


def without_detours(board: chess.Board, ways: Iterable[Way]) -> tuple[Way, ...]:
    """Return the shortest ways to the same pieces. Moves that only lead back are left out."""
    shortest: dict[tuple[chess.Bitboard, ...], Way] = {}
    for way in sorted(ways, key=len):
        after = board.copy(stack=False)
        direct: Way = ()
        reached = {(after.turn, _all_pieces(after)): direct}
        for move in way:
            after.push(move)
            direct = reached.setdefault((after.turn, _all_pieces(after)), (*direct, move))
        shortest.setdefault(_all_pieces(after), direct)
    return tuple(shortest.values())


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
        self._recent = deque([(0.0, self.pieces)], REMEMBERED_POSITIONS)  # what stood there lately, and since when
        # what the app may have seen when it set the lamps, the latest first
        self._placements: tuple[chess.BaseBoard, ...] = (self.pieces,)
        self.wanted = Line()  # shown by the app, not made yet
        self.missed = Line()  # the same, but the last move on the board was another one
        self._before = self.wanted, self.missed  # how that was before the last move
        self.earlier: chess.Board | None = None  # where the app is if it does not have the last moves on the board
        self.later = NO_MOVES  # and what it has played from there
        self._perhaps = Line()  # moves that were taken back on the board; the app may still have them
        self.app_colour: chess.Color | None = None  # the side the app has shown its latest move for
        self._app_colours: set[chess.Color] = set()  # all that it has shown moves for
        self._own_colour: chess.Color | None = None  # the side that the player moves on the board
        self._mirrors = False  # the app has lit all squares on which its game and the pieces differ
        self._goes_dark = False  # and has switched its lamps off once a move was made
        self._agreed = False  # it has the last move
        self._last_move: frozenset[int] = frozenset()  # the squares of the last move on the board
        self._moved_at = 0.0  # lamps that are older say nothing about the position after it
        self.found = Pieces.NOTHING  # what ``look()`` has found out about the pieces
        self._seen: deque[chess.BaseBoard] = deque(maxlen=REMEMBERED_POSITIONS)

        self._lights = Lights()  # what is on right now
        self._sign = Lights()  # the last lamps that were on; the same while they blink
        self._sign_since = 0.0
        self._on_since = self._off_since = 0.0
        self._other_square: Lights | None = None  # the one square lit just before this one
        self._to_check = False  # something has changed since the lamps were compared with what is known
        self._explained = False  # they only show moves that are known
        self._by_hand = False  # they are on because of a piece that was lifted
        self._to_read = False  # something has changed since the lamps were read
        self._settled = True  # nothing has changed for a moment
        self._said = False  # these lamps have been announced as a move
        self._told_by = Lights()  # the lamps that were on when the last move was said
        self._done = False  # and that move, or another one they show, was made
        self._used: frozenset[int] = frozenset()  # the lamps that can show the move made then
        self._used_until = 0.0
        self._squares_shown = False

    @property
    def announced(self) -> chess.Move | None:
        """The move that the app waits for, if it has been said."""
        return self.wanted.next if self.wanted.told == self.wanted.next else None

    @property
    def passed_over(self) -> chess.Move | None:
        """The move that the app waits for while the last move on the board was another one."""
        return self.missed.next

    @property
    def undone(self) -> list[chess.Move]:
        """The last moves on the board that the app does not have, because they were taken back there."""
        return [] if self.earlier is None else self.board.move_stack[len(self.earlier.move_stack) :]  # noqa: E203

    @property
    def your_move(self) -> bool:
        """The player is to move, as far as one can tell: both sides' moves may be made in the app."""
        if self.wanted or self.missed or self.earlier is not None:
            return False
        if self._own_colour is None:
            return self._app_colours == {not self.board.turn}
        return self.board.turn == self._own_colour

    # --------------------------------------------------------------- pieces

    def set_pieces(self, placement: str, now: float) -> Pieces:
        """Take the pieces on the board and say what has happened."""
        after = chess.BaseBoard(placement.split(" ")[0])
        if not changed_squares(self.pieces, after):
            return Pieces.NOTHING
        self.pieces, self._pieces_since = after, now
        self._recent.append((now, after))
        self._to_read, self._settled = True, False
        starting_position = after.board_fen() == chess.STARTING_BOARD_FEN
        shown = self.wanted and (self._lights or self._lights.brief)  # perhaps the first move, which only went wrong
        if not changed_squares(self.board, after) and not (starting_position and self._seen and not shown):
            return Pieces.NOTHING  # a piece was put back
        moved = self._gone_back(after) if self.earlier is not None else None
        new_game = starting_position and not (self.missed and len(self.board.move_stack) == 1)  # a wrong first move
        if new_game and moved in (None, Pieces.TAKEBACK):
            if moved is None:
                self._start(chess.Board())
                self._mirrors = False  # perhaps it is another app
            self.app_colour = self._own_colour = None
            self._app_colours.clear()
            return Pieces.NEW_GAME
        moved = moved or self._recognised(after)
        if moved is not None:
            return moved
        if self.in_hand():
            return Pieces.NOTHING
        # not only a piece on a wrong square, and nothing that leads back to where the app is
        if chess.popcount(changed_squares(self.board, after)) > MOVE_SIZE and self.earlier is None:
            moved = self._move_from_set_up_position(after)
            if moved is not None:
                return moved
        self._seen.append(after)
        return Pieces.OTHER

    def _recognised(self, after: chess.BaseBoard) -> Pieces | None:
        return (
            self._announced_move_made(after)
            or self._move_made(after)
            or self._last_move_corrected(after)
            or self._taken_back(after)
            or (self._other_side_moved(after) if self.earlier is None else None)
        )

    def in_hand(self) -> frozenset[int]:
        """Return the squares whose pieces have been lifted and are not back on the board."""
        changed = changed_squares(self.board, self.pieces)
        if changed & self.pieces.occupied or chess.popcount(changed) > HAND_SIZE:
            return frozenset()
        return frozenset(chess.scan_forward(changed))

    def _start(self, board: chess.Board) -> None:
        self.board, self.earlier, self.later = board, None, NO_MOVES
        self.wanted = self.missed = self._perhaps = Line()
        self._before = self.wanted, self.missed
        self._said = self._agreed = False
        self._used = frozenset()
        self._seen.clear()
        self._last_move, self._moved_at = last_squares(board), 0.0

    def _push(self, move: chess.Move) -> None:
        self._agreed = False
        left = self.wanted.after(move)
        announced = left is not None
        if not self.wanted:
            self._own_colour = self.board.turn
        shown = same_squares(move, moves_shown(self.board, self._sign, self._last_move))
        self._last_move, self._moved_at = touched_squares(self.board, move), self._pieces_since
        self.board.push(move)
        if left and move.promotion:  # perhaps not the queen that was assumed
            ways = tuple(dict.fromkeys(legal_beginning(self.board, way) for way in left.ways))
            left = replace(left, ways=ways) if left.whole or any(ways) else Line()
        self._before = self.wanted, self.missed
        self.wanted, self.missed = (Line(), self.wanted) if left is None else (left, Line())
        if self.earlier is not None:
            self.missed = Line()  # the app has gone back, so it does not wait for that move any more
        self._perhaps = Line()
        self._done = self.earlier is None and (self._done or shown or self._shows_last_move(self._sign))
        if announced or shown:
            others = () if self._mirrors else self._sign.lit  # what differs elsewhere is about another move
            self._used = lamps_of(self._last_move, self._sign.corners).union(others)
            self._used_until = self._pieces_since + STALE_TIME
        self._seen.clear()

    def _step(self, after: chess.BaseBoard) -> chess.Move | None:
        """Return the move of the side to move that led to these pieces."""
        return move_between(self.board, after) or castling_begun(self.board, after)

    def _announced_move_made(self, after: chess.BaseBoard) -> Pieces | None:
        """The move of the app, alone or with the player's quick answer."""
        made = self._step(after)
        if made is not None and self.wanted.after(made) is not None:
            self._push(made)  # the piece on the board counts, not the queen that was assumed
            return Pieces.APP_MOVE
        for shown in dict.fromkeys(way[0] for way in self.wanted.ways if way):
            board = position_after(self.board, [shown])
            answer = move_between(board, after) or castling_begun(board, after)
            if answer is None:
                continue
            self._push(shown)
            expected = self.wanted.after(answer) is not None
            self._push(answer)
            return Pieces.APP_MOVE if expected else Pieces.OWN_MOVE
        return None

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
        last = self.board.peek(), self._last_move, self.wanted, self.missed
        self.wanted, self.missed = self._line_before(), self._before[1]
        self.board.pop()
        self._last_move = last_squares(self.board)
        moved = self._announced_move_made(after) or self._move_made(after)
        if moved is None:
            move, self._last_move, self.wanted, self.missed = last
            self.board.push(move)
        return moved

    def _line_before(self) -> Line:
        """Return what the app waited for before the last move, with all that it has done since."""
        wanted = self._before[0]
        if self.missed or not wanted:
            return self.missed or wanted
        last = self.board.peek()
        return Line(tuple((last, *way) for way in self.wanted.ways or ((),)), wanted.told, self.wanted.whole)

    def _taken_back(self, after: chess.BaseBoard) -> Pieces | None:
        earlier = self.board.copy()
        while earlier.move_stack:
            earlier.pop()
            if not changed_squares(earlier, after):
                asked_for = self._sign_since > self._moved_at and not self._said
                known = self.earlier is not None or self.wanted.whole or bool(self.missed)
                still_there = self._line_from(earlier)
                self._start(earlier)
                self.wanted, self._perhaps = (still_there, Line()) if known else (Line(), still_there)
                self._done = False  # if the lamps still show the move, the app wants to have it made again
                if asked_for:  # but lamps that came after a wrong move only wanted to have it taken back
                    self._moved_at = self._pieces_since
                return Pieces.TAKEBACK
        return None

    def _line_from(self, earlier: chess.Board) -> Line:
        """Return what the app has and the board has not once the pieces are back at this position."""
        board, line = self._line()
        made = tuple(board.move_stack[len(earlier.move_stack) :])  # noqa: E203
        if not made:
            return replace(line, told=None)
        if not self._mirrors:
            return Line()  # nobody knows if the app still has these moves
        return Line(without_detours(earlier, ((*made, *way) for way in line.ways or ((),))), whole=True)

    def _gone_back(self, after: chess.BaseBoard) -> Pieces | None:
        """The app has taken moves back, and the pieces follow. None if they do something else."""
        moved = self._caught_up(after)
        if moved is not None:
            return moved
        board, line = self._line()
        before = board.copy()
        while before.move_stack:
            before.pop()
            if not changed_squares(before, after):  # they went back further than the app
                still_there = self._line_from(before)
                self._start(before)
                self._moved_at = self._pieces_since
                self.wanted = still_there
                return Pieces.TAKEBACK
        elsewhere = after.occupied  # pieces that stand where they have never been since then
        for way in (self.undone, *line.ways):
            for position in positions_along(board, way):
                elsewhere &= changed_squares(position, after)
        return None if elsewhere else Pieces.NOTHING  # some of the pieces are right, and the others will follow

    def _caught_up(self, after: chess.BaseBoard) -> Pieces | None:
        """The pieces stand as the app has them, or had them on the way there, but were not moved one by one."""
        board, line = self._line()
        for way in line.ways:
            for count, position in enumerate(positions_along(board, way)):
                if changed_squares(position, after) or not count and self.earlier is None:
                    continue
                moves = self.board.move_stack.copy()
                if self.earlier is not None:
                    self._start(board)
                    self._moved_at = self._pieces_since  # this is what the lamps wanted
                self.board, self.wanted, self.missed = board, line if any(line.ways) else Line(), Line()
                for made in way[:count]:
                    self._push(made)
                now = self.board.move_stack
                return Pieces.TAKEBACK if now == moves[: len(now)] else Pieces.APP_MOVE
        return None

    def _other_side_moved(self, after: chess.BaseBoard) -> Pieces | None:
        """The side to move was a wrong guess, or a move was made out of turn."""
        turned = with_turn(self.board, not self.board.turn)
        move = move_between(turned, after) or castling_begun(turned, after)
        if move is None:
            return None
        if self.passed_over is not None and move.from_square == self.board.peek().to_square:
            # The piece of the app went to a wrong square and now to the next one.
            self._forget_wrong_move()
            return Pieces.OTHER
        if self.missed.after(move) is not None:
            # The move of the app was made, but the wrong one before it still stands on the board.
            self._forget_wrong_move()
            self._push(move)
            return Pieces.APP_MOVE
        wanted = self.wanted.next
        if wanted is not None and position_after(self.board, [wanted]).is_legal(move):
            self.wanted = replace(self.wanted, told=None)  # the player has answered, but not made the app's move yet
            return Pieces.OTHER
        self._start(turned)
        self._push(move)
        return Pieces.OWN_MOVE

    def _forget_wrong_move(self) -> None:
        """The last move on the board is none. The app still waits for the one that it has shown before."""
        self.board.pop()
        self._last_move = last_squares(self.board)
        self.wanted, self.missed = self.missed, Line()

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
        if set(lights.lit) == set(self._lights.lit) and not lights.brief and (lights or not self._lights.brief):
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
        # Lamps that come back after a piece was moved answer that piece, although they look like the ones before.
        # Taken for blinking, they were compared with the pieces as they stood before.
        # The same goes for lamps that the board has switched off because of a piece.
        answer = dark_for > 0.0 and (self._pieces_since > self._off_since or by_itself)
        if set(lights.lit) == set(self._sign.lit) and dark_for < BLINK_TIME and not answer:
            if not self._done or self._shows_last_move(lights):
                return  # they blink
            # Their move was made and another one after it, so this one leads back.
        self._other_square = self._sign if dark_for < BLINK_TIME and self._may_begin_a_move(self._sign) else None
        if not self._used.issuperset(lights.lit):
            self._used = frozenset()  # the app has seen its move
        self._sign, self._sign_since = lights, now
        while len(self._recent) > 1 and now - self._recent[1][0] > LATENCY:
            self._recent.popleft()
        self._placements = tuple(pieces for _, pieces in reversed(self._recent))
        self._to_check = self._to_read = True
        self._settled = self._explained = self._by_hand = False
        self._said = self._done = self._squares_shown = False

    def look(self, now: float) -> Reading | None:
        """Return what the lamps mean, if that has not been said yet.

        Not every app switches its lamps off once their move was made. Until they
        change they have nothing more to say then, whatever happens on the board.
        """
        lights = self._lights
        if lights.brief and self._shows_all:
            lights = self._sign  # the board has switched them off, but the app has not
        self.found = Pieces.NOTHING
        if not self._settled and now - max(self._sign_since, self._pieces_since) > LATENCY:
            self._settled = self._to_check = self._to_read = True
            self._placements = (self.pieces,)  # now it is certain what the app has seen
            self.found = self._caught_up(self.pieces) or Pieces.NOTHING
        earlier = self.earlier
        if lights or lights.brief:  # what the board has switched off is still on for the app
            if self._to_check:
                self._to_check = self._explained = False
                self._app_went_on(self._sign, now)
                self._by_hand = self._by_hand or self._differ(self._sign, self.board)
        elif now - max(self._off_since, self._pieces_since) > BLINK_TIME:
            self._app_agrees()
        if self.earlier is not earlier and changed_squares(self.board, self.pieces):
            # When the pieces were moved, the app was thought to be somewhere else.
            moved = self._recognised(self.pieces) if self.earlier is None else self._gone_back(self.pieces)
            self.found = moved or Pieces.NOTHING
        reading = self._next_move()
        if reading is not None or not lights:
            return reading
        self._done = self._done or self.earlier is None and self._shows_last_move(self._with_other_square(lights))
        if self._done and self._lacks_last_move(lights, now):
            self._done = False
        if self._done or self._left_over(lights, now) and not self.wanted.whole:
            return None
        if self._to_read and not self._said:
            self._to_read = False
            if not self._explained and not self._read_lamps(lights) and self._settled:
                self._read_two_moves(lights)
        reading = self._next_move()
        if reading is not None:
            self._said = True
            return reading
        if self._squares_shown or now - max(self._sign_since, self._pieces_since) < SQUARES_AFTER:
            return None
        if self.in_hand() or self.announced and (self._said or self._shows_wanted(lights)):
            return None
        if self._explained and self.wanted.next and not changed_squares(self.board, self.pieces):
            return None  # nothing stands wrong, and the player knows what to do
        self._squares_shown = True
        if self._marked_king(lights) is not None:
            return None  # the move that gives check has said so
        squares = self._squares_to_show(lights)
        return Reading(squares=squares) if squares else None

    def _next_move(self) -> Reading | None:
        """Say the move that the app waits for, if that has not been done yet."""
        line, move = self.wanted, self.wanted.next
        lamps_on = self._lights or self._lights.brief
        if move in (None, line.told) or line.whole and not (lamps_on and self._explained):
            return None
        if not self.board.is_legal(move):
            self.wanted = Line()  # a pawn became something else than the queen that was assumed
            return None
        if line.whole and self.pieces.piece_at(move.from_square) not in (None, self.board.piece_at(move.from_square)):
            return None  # another piece stands there and has to go first, the squares say so
        self.wanted, self._told_by = replace(line, told=move), self._sign
        self._agreed = True  # the app has the moves before this one
        self.app_colour = self.board.turn
        self._app_colours.add(self.app_colour)
        return Reading(move=move, board=self.board.copy(stack=False))

    def _squares_to_show(self, lights: Lights) -> tuple[int, ...]:
        """Return what the lamps point at, without the moves that come later."""
        board, line = self._line()
        if not self._explained or not line:
            return lit_squares(lights)
        if self.earlier is not None:
            return self._squares_to_go_back(lights) or lit_squares(lights)
        squares = 0
        for beginning in {way[:1] for way in line.ways}:  # each move that may be the next
            squares |= changed_squares(position_after(board, beginning), self.pieces)
        return tuple(chess.scan_forward(squares))

    def _squares_to_go_back(self, lights: Lights) -> tuple[int, ...]:
        """Return the lit squares of the moves that the app has taken back, in the order in which they were made.

        That is also the best order to take them back. With only the last one gone, the
        pieces would show the first move, and the app would take it as made once more.
        """
        wrong = chess.SquareSet(changed_squares(self._line()[0], self.pieces))
        squares = [square for move in self.undone for square in (move.to_square, move.from_square)] + list(wrong)
        shown = part_of(squares, lights)
        return tuple(square for square in dict.fromkeys(squares) if square in wrong and square in shown)

    def _left_over(self, lights: Lights, now: float) -> bool:
        """The app may not have seen yet that its move was made."""
        return self._used.issuperset(lights.lit) and now < self._used_until

    def _shows_last_move(self, lights: Lights) -> bool:
        """Lamps on the last move only repeat it."""
        return bool(self._last_move) and shows_only(lights, self._last_move)

    @property
    def _shows_all(self) -> bool:
        """The app lights all squares on which its game and the pieces differ, and only them, as far as one can tell."""
        return self._mirrors and self._goes_dark

    @property
    def _outdated(self) -> bool:
        """The lamps are older than the last move, and it is not certain that they are still right after it."""
        return self._sign_since < self._moved_at and not (self._shows_all and self._settled)

    def _marked_king(self, lights: Lights, gone: bool = True) -> chess.Color | None:
        """Return the colour of the king in check if the only lamp marks him, as some apps do.

        The app may not have seen yet that he has ``gone`` with the last move, and mark the square that he has left.
        """
        squares = lit_squares(lights)
        if len(squares) != 1:
            return None
        positions = [self.board]
        if gone and self.board.move_stack:
            positions.append(self.board.copy(stack=1))
            positions[1].pop()
        for board in positions:
            if board.is_check() and squares == (board.king(board.turn),):
                return board.turn
        return None

    def _may_begin_a_move(self, lights: Lights) -> bool:
        """These lamps, the last ones so far, may be on one of the two squares of a move that the app has made."""
        if len(lit_squares(lights)) != 1 or self._explained or self._by_hand:
            return False
        if self._sign_since < self._moved_at or self._left_over(lights, self._sign_since):
            return False
        king = self._marked_king(lights)
        return king is None or king != self._own_colour  # the king of the player does not move in the app

    def _repeated(self) -> frozenset[int]:
        """Return the squares that the app may light although the last move was made.

        An app that lights all differences does so only until it has seen the move.
        """
        seen = self._settled or self._sign_since - self._moved_at > LATENCY
        return frozenset() if self._shows_all and seen else self._last_move

    def _lacks_last_move(self, lights: Lights, now: float) -> bool:
        """An app that lights all differences has taken the last move back, or does not take it over from the board."""
        waited = now - max(self._sign_since, self._pieces_since)
        if not (self._shows_all or self._goes_dark and self.announced):
            return False
        if waited < (LATENCY if self._agreed else TAKEOVER_TIME):
            return False
        return not self._line()[1].whole and self._leads_back(lights)

    def _follows_hand(self, lights: Lights) -> bool:
        """Lamps on lifted pieces only answer the hand."""
        lifted = self.in_hand()
        return bool(lifted) and shows_only(lights, lifted)

    def _corrects(self, lights: Lights) -> bool:
        """The app points at squares that are wrong, after an illegal move or another one than it has shown."""
        wrong = frozenset(chess.scan_forward(changed_squares(self.board, self.pieces)))
        if len(wrong) > MOVE_SIZE:
            return False  # another position, which it may know
        before, line = self._line()
        if line.next:
            wrong |= touched_squares(before, line.next)
            if not self.wanted:
                wrong |= self._last_move
        return shows_only(lights, wrong)

    def _shows_wanted(self, lights: Lights) -> bool:
        """The lamps only repeat a move that the app waits for."""
        for way in self.wanted.ways:
            board = self.board.copy(stack=False)
            for move in way[:1] if self.wanted.whole else way:
                if any(shows_only(lights, squares) for squares in _ways_to_show(board, move)):
                    return True
                board.push(move)
        return False

    # ----------------------------------------------- the line of the app's moves

    def _line(self) -> tuple[chess.Board, Line]:
        """Return the moves that the app has made and the board has not, and the position before them."""
        if self.earlier is not None:
            return self.earlier, self.later
        if self.wanted or not self.missed:
            return self.board, self.wanted
        before = self.board.copy()
        before.pop()
        return before, self.missed

    def _set_line(self, line: Line) -> None:
        if self.earlier is not None:
            self.later = line or NO_MOVES
            self._made_again()
        elif self.wanted or not self.missed:
            self.wanted = line
        else:
            self.missed = line

    def _go_back(self, earlier: chess.Board, ways: Iterable[Way]) -> None:
        """The app is at an earlier position, or has played something else from there."""
        self.earlier, self.later = earlier, Line(tuple(ways), whole=True)
        self.wanted = self.missed = Line()
        self._explained = self._mirrors = True

    def _made_again(self) -> None:
        """Moves that the app has taken back and made again can stay on the board."""
        moves, ways = self.undone, self.later.ways
        same = 0
        while same < len(moves) and all(way[same : same + 1] == (moves[same],) for way in ways):  # noqa: E203
            same += 1
        if not same:
            return
        rest = replace(self.later, ways=tuple(way[same:] for way in ways))
        if same == len(moves):
            self.earlier, self.later = None, NO_MOVES
            self.wanted = rest if any(rest.ways) else Line()
            return
        self.earlier, self.later = self.board.copy(), rest
        for _ in moves[same:]:
            self.earlier.pop()

    def _differ(self, lights: Lights, board: chess.Board) -> bool:
        """The lamps are on where the pieces differ from this position, or did when the app looked at them last."""
        return any(shows_rest(lights, board, pieces) for pieces in self._placements)

    def _app_went_on(self, lights: Lights, now: float) -> bool:
        """The lamps show the moves that are known, or what the app has made of them meanwhile."""
        board, line = self._line()
        known = any(self._differ(lights, position_after(board, way)) for way in line.ways)
        if not known and self._still_shows_move(lights):
            self._explained = True
            return True
        if line.whole:
            # That both sides move back is less likely than that their moves were taken back.
            if not known and self._leads_back(lights) or self._follow(lights, 0, MOST_CHANGES):
                return True
            if not known and self._leads_back(lights, MOST_CHANGES):
                return True
            if self._settled and self._marked_king(lights) == self.board.turn:
                self._app_agrees()  # nothing is wrong if it only marks him
            elif self._settled:
                self._forget_earlier()
            return False
        if not line:
            self.wanted, self._perhaps = self._perhaps, Line()
            if self.wanted and self._follow(lights, 0, MOST_CHANGES):
                return True
            self.wanted, self._perhaps = Line(), self.wanted
            return False
        old = self._said or self._done or self._left_over(lights, now) or self._outdated
        return self._follow(lights, 0, 0 if old or self._nothing_new(lights) else 1)

    def _still_shows_move(self, lights: Lights) -> bool:
        """The lamps are on both squares of the move that the app waits for, and wherever else something is wrong.

        Some apps that light all differences otherwise do that until their move was made.
        """
        board, line = self._line()
        move = line.next
        if move is None or self.earlier is not None or any(len(way) > 1 for way in line.ways):
            return False
        after, own, lit = position_after(board, [move]), touched_squares(board, move), frozenset(lights.lit)
        for pieces in self._placements:
            others = frozenset(chess.scan_forward(changed_squares(after, pieces))) - own
            if any(lamps_of(squares | others, lights.corners) == lit for squares in _ways_to_show(board, move)):
                return True
        return False

    def _follow(self, lights: Lights, fewest: int, most: int, now_only: bool = False) -> bool:
        """Follow the app if the lamps show all that the board has not.

        The ways with the fewest changes are taken. If the lamps would have to be about
        pieces that have changed since, one change more is as likely. With ``now_only`` they
        have to be about the pieces as they stand. A pawn has not become a queen only if
        nothing else explains the lamps.
        """
        board, line = self._line()
        known = line.ways or ((),)
        seen = self._placements[:1] if now_only else self._placements
        ways = self._what_became_of(known, lights, seen, fewest, most, (chess.QUEEN,))
        if not ways:
            others = tuple(other_promotions(board, known))
            if others or any(can_promote(position_after(board, way)) for way in known):
                ways = self._what_became_of((*known, *others), lights, seen, fewest, most, PROMOTIONS)
        whole = line.whole or self._shows_all or all(len(way) > 1 for way in ways) or self._answers_hand(lights)
        new = Line(without_detours(board, ways), line.told, whole)
        going_back = self.earlier is not None  # nothing is said about what comes later, so it may be uncertain
        if self._settled and new.next is None and not going_back:
            new = new.shortest()
        if new.next is not None or going_back:  # the shortest will do, because later pictures tell more about the end
            new = replace(new, ways=tuple(sorted(new.ways, key=len)[:MOST_WAYS]))
        if not new or len(new.ways) > MOST_WAYS or not line and new.next is None:
            return False
        self._mirrors = self._mirrors or new.whole
        self._set_line(new if any(new.ways) else Line())
        self._explained = True
        return True

    def _answers_hand(self, lights: Lights) -> bool:
        """The lamps have changed since the hand has begun to make the move that they had shown."""
        move = self.announced
        if move is None or not changed_squares(self.board, self.pieces):
            return False
        if not self._differ(lights, position_after(self.board, [move])):
            return False
        ways = {lamps_of(squares, lights.corners) for squares in _ways_to_show(self.board, move)}
        if all(way > frozenset(self._told_by.lit) for way in ways):
            return False  # it lights one square after the other, whatever the hand does
        return frozenset(lights.lit) not in ways

    def _what_became_of(
        self,
        known: Iterable[Way],
        lights: Lights,
        seen: tuple[chess.BaseBoard, ...],
        fewest: int,
        most: int,
        promotions: tuple[chess.PieceType, ...],
    ) -> set[Way]:
        """Return the ways that explain the lamps with the fewest changes of those that are known.

        ``seen`` is what the app may have seen of the pieces, the latest first.
        """
        board, line = self._line()
        positions: dict[Way, chess.Board] = {}  # after each way, and after it without its last moves
        for way in known:
            earliest = max(0, len(way) - most)
            after = positions[way[:earliest]] = position_after(board, way[:earliest])
            for count, move in enumerate(way[earliest:], earliest + 1):
                after = positions[way[:count]] = position_after(after, (move,))

        def changed(pieces: chess.BaseBoard, changes: int) -> set[Way]:
            # as long as it is not certain that the lamps show differences, they may be about a piece in the hand
            held = 0 if line.whole else changed_squares(board, pieces)
            found = (changed_ways(positions, way, pieces, lights, changes, held, promotions) for way in known)
            return set().union(*found)

        ways: set[Way] = set()
        for changes in range(fewest, most + 1):
            now, *before = (changed(pieces, changes) for pieces in seen)
            if ways:
                ways |= now
                break
            ways = now.union(*before)
            if now:
                break
        return ways

    def _app_agrees(self) -> None:
        """The lamps have stayed off. An app that shows all the differences has seen none then."""
        self._agreed = True
        self._goes_dark = self._goes_dark or bool(self.board.move_stack)
        if (self.wanted.whole or self.missed.whole) and not self._half_made():
            self.wanted = self.missed = Line()
        self._perhaps = Line()
        self._forget_earlier()

    def _half_made(self) -> bool:
        """The app may take its move for made, although the hand has only begun with it.

        Not all apps light the squares of lifted pieces. And if an app only sees which squares are occupied, nothing
        is missing any more once a pawn stands where it becomes a queen.
        """
        if self.in_hand():
            return True
        board, line = self._line()
        made = any(position_after(board, way).occupied == self.pieces.occupied for way in line.ways)
        return made and bool(changed_squares(self.board, self.pieces))

    def _forget_earlier(self) -> None:
        """The app is no longer where it had gone back to."""
        earlier, self.earlier, self.later = self.earlier, None, NO_MOVES
        if earlier is None or not changed_squares(self.board, self.pieces):
            return
        move = move_between(earlier, self.pieces)
        if move is not None:  # it was made from there, although the pieces have never shown that position
            self._start(earlier)
            self._push(move)
            self.found = Pieces.OWN_MOVE

    def _app_went_on_alone(self, lights: Lights) -> bool:
        """The lamps show the latest move of the app, and nothing of those that it waits for."""
        line = self.wanted
        if len(line.ways) != 1 or self._sign_since < self._pieces_since:
            return False
        way = line.ways[0]
        if not self.in_hand() <= touched_squares(self.board, way[0]):
            return False  # the app shows where the lifted piece may go
        before = position_after(self.board, way[:-1])
        moves = moves_shown(position_after(before, way[-1:]), lights, touched_squares(before, way[-1]))
        if len(moves) != 1:
            return False
        self.wanted = Line(((*way, moves[0]),), line.told)
        return True

    # ------------------------------------------------------------- new moves

    def _read_lamps(self, lights: Lights) -> bool:
        """Find out what the lamps show that was not known before. Returns whether it is a move."""
        if self._outdated or self._nothing_new(lights):
            return False
        if self.wanted and not self.wanted.whole and self._app_went_on_alone(lights):
            return True
        if self.earlier is not None:
            return False  # the app was at an earlier position; the lamps may be about pieces that have changed since
        if self.app_colour != self.board.turn and self._leads_back(lights):
            return True  # and not a piece of the app that goes back to where it was
        return self._read(lights) or self._read_two(lights) or self._read_with_hand(lights)

    def _nothing_new(self, lights: Lights) -> bool:
        """The lamps only answer the hand, repeat a move or point at a wrong square."""
        return self._follows_hand(lights) or self._shows_wanted(lights) or self._corrects(lights)

    def _leads_back(self, lights: Lights, most: int = 2) -> bool:
        """The app has taken moves back, the last one among them, and waits for the pieces to follow.

        More than a move and its answer are only assumed if nothing else explains the lamps.
        What the app has and the board has not must have been taken back before them.
        """
        line = self._line()[1]
        ahead = min(map(len, line.ways), default=0)
        earlier, seen = self.earlier, self._placements
        if earlier is None:
            earlier, seen = self.board, (self.pieces,)
        earlier = earlier.copy()
        ways: list[Way] = []
        fewer = MOST_CHANGES
        for count, move in enumerate(reversed(earlier.move_stack[-MOST_CHANGES:]), 1):
            earlier.pop()
            if any(shows_rest(lights, earlier, pieces) for pieces in seen):
                fewer = min(fewer, ahead + count - 1)
                # perhaps it has gone back even further, and the lamps have not changed
                ways = [(), *((move, *way) for way in ways)]
            elif ways:
                earlier.push(move)
                break
            elif count == most:
                return False
        if not ways:
            return False
        if line and not self.missed and self._follow(lights, 0, fewer, now_only=True):
            return True  # fewer changes explain the lamps as well: the app has only moved on
        self._go_back(earlier, ways)
        return self._follow(lights, 0, 0)  # or it has made a move that leaves them as they are

    def _plays_otherwise(self, lights: Lights) -> bool:
        """The app has taken moves back and made another one, all at once.

        Or it has only taken them back, and the piece that was moved last had been where it is before.
        """
        earlier = self.board.copy()
        for _ in earlier.move_stack[-MOST_CHANGES:]:
            earlier.pop()
            ways = {()} if shows_difference(lights, earlier, self.pieces) else new_moves(earlier, self.pieces, lights)
            if ways:
                self._go_back(earlier, ways)
                return True
        return False

    def _with_other_square(self, lights: Lights) -> Lights:
        """Return the only lamp together with the one before it, if both may show a move, one after the other."""
        other = self._other_square
        if other is None or other.corners != lights.corners or len(lit_squares(lights)) != 1:
            return lights
        return replace(lights, lit=other.lit + lights.lit)

    def _read_two(self, lights: Lights) -> bool:
        """Read two squares that the app lights one after the other."""
        both = self._with_other_square(lights)
        if both is lights or self._by_hand:
            return False
        if self._marked_king(lights, gone=False) is not None:
            return False  # only a mark; if he had gone, the app knew that when it lit the other square
        return not self._nothing_new(both) and self._read(both)

    def _read_with_hand(self, lights: Lights) -> bool:
        """Read a move together with the squares of pieces that are, or just were, in the hand."""
        if self._by_hand or self._line()[1] or self.app_colour not in (None, self.board.turn):
            return False
        return not moves_shown(self.board, lights, self._repeated()) and self._follow(lights, 1, 1)

    def _read_two_moves(self, lights: Lights) -> bool:
        """Read two moves that the app has made at once."""
        if self.earlier is not None or changed_squares(self.board, self.pieces) or self._outdated:
            return False
        if moves_shown(self.board, lights, self._repeated()):
            return False  # it is one move, only not certain which
        if self._leads_back(lights):
            return True
        if self._repeated() or not lamps_of(self._last_move, lights.corners) <= frozenset(lights.lit):
            if self._follow(lights, 2, 2) or self._plays_otherwise(lights):
                return True
            return self._shows_all and not self._nothing_new(lights) and self._read(lights, either_side=True)
        if self._plays_otherwise(lights) or self._follow(lights, 2, 2):  # the last move was taken back
            return True
        self._mirrors = False  # it only lights the last move as well
        return self._read(lights)

    def _read(self, lights: Lights, either_side: bool = False) -> bool:
        """Find a single move that the lamps show, and take it for the one that the app waits for."""
        lifted = self.in_hand()
        since_before = self._sign_since < self._pieces_since
        for board in self._positions(bool(lifted), either_side or not self._shows_all):
            if board.was_into_check():
                continue  # this side cannot be to move, it would take the king
            if since_before and self.app_colour not in (None, board.turn):
                continue  # the pieces have moved since, but the app cannot have a move for the other side
            moves = moves_shown(board, lights, self._repeated() if board is self.board else frozenset())
            if len(moves) != 1:
                continue
            if lifted and board.turn != self.app_colour:
                return False  # the app shows where the lifted piece may go
            whole = self._shows_all and self._differ(lights, position_after(board, moves))
            if self._shows_all and not whole and changed_squares(board, self.pieces):
                continue  # more would have to be lit, so this is not the position of the app
            if board is not self.board:
                self._start(board)
            self.wanted, self.missed = Line((tuple(moves),), whole=whole), Line()
            self._explained = self._explained or whole
            return True
        return False

    def _positions(self, lifted: bool, either_side: bool) -> Iterator[chess.Board]:
        """Return the positions in which the lamps may show a move, the likely ones first.

        Once moves were made it is known whose turn it is. Only what an app tells can still
        prove that wrong (``either_side``).
        """
        difference = chess.popcount(changed_squares(self.board, self.pieces))
        if difference <= MOVE_SIZE:
            yield self.board
        if lifted:
            return
        turn = self.board.turn
        if difference == 0:
            certain = self.board.board_fen() == chess.STARTING_BOARD_FEN or not either_side and self.board.move_stack
            if not certain:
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
