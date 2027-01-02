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

"""A chess board on a table, for the tests of ``appboard.moves``: hands, lamps, time, and an app."""

import unittest
from collections.abc import Collection, Iterable

import chess

from appboard.emulation import Lights
from appboard.moves import (
    LampReader,
    Line,
    Pieces,
    Reading,
    changed_squares,
    lamps_of,
    placements_during,
    same_squares,
    touched_squares,
    way_of,
)

ALL_BOARDS = ("Chessnut", "Millennium", "Pegasus")


def squares(text: str) -> tuple[int, ...]:
    """Return the squares with these names."""
    return tuple(chess.parse_square(name) for name in text.split())


def names_of(those: Iterable[int]) -> str:
    """Return the names of these squares."""
    return " ".join(chess.square_name(square) for square in those)


def after(moves: str, fen: str = chess.STARTING_FEN) -> str:
    """Return how the pieces stand after these moves."""
    board = chess.Board(fen)
    for uci in moves.split():
        board.push_uci(uci)
    return board.board_fen()


def line_of(board: chess.Board, *ways: str, whole: bool = False) -> Line:
    """Return a line of moves from this position, in all the ways in which they may be understood."""
    return Line(tuple(way_of(board, map(chess.Move.from_uci, way.split())) for way in ways), whole=whole)


class Table:
    """A board on a table: hands move the pieces, an app switches lamps, time goes by.

    The lamps of a Millennium are on the ``corners`` of the squares. A ``pegasus`` switches its lamps off by
    itself when a piece leaves or reaches a lit square, and only tells which squares are occupied.
    """

    clears_first = False  # the app switches all lamps off just before it lights others

    def __init__(self, fen: str = "", corners: bool = False, pegasus: bool = False):
        self.reader = LampReader()
        self.corners = corners
        self.pegasus = pegasus
        self.asked_for: frozenset[int] = frozenset()  # the squares that the app has lit last
        self.found: list[Pieces] = []  # what the lamps have told about the pieces
        self.now = 100.0
        if fen:
            board = chess.Board(fen)
            self.reader.set_pieces(board.board_fen(), self.now)
            # the first move of the right side tells the reader whose turn it is; tests start with it known
            self.reader.board = board.copy()
            self.reader._seen.clear()

    @property
    def board(self) -> chess.Board:
        """The position the reader has in mind."""
        return self.reader.board

    def light(self, names: str, brief: bool = False) -> Reading | None:
        """Switch these lamps on and all others off."""
        if self.clears_first and names and self.asked_for:
            assert self.light("") is None
        self.asked_for = frozenset(squares(names))
        lit = tuple(sorted(lamps_of(self.asked_for, self.corners)))
        self.reader.set_lights(Lights(lit, self.corners, brief, self.pegasus), self.now)
        return self.look()

    def look(self) -> Reading | None:
        """Ask the reader what the lamps mean."""
        reading = self.reader.look(self.now)
        if self.reader.found is not Pieces.NOTHING:
            self.found.append(self.reader.found)
        return reading

    def wait(self, seconds: float) -> list[Reading]:
        """Let time go by and collect what the lamps mean meanwhile."""
        readings = []
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            reading = self.look()
            if reading is not None:
                readings.append(reading)
        return readings

    def put(self, placement: str, after: float = 0.3) -> Pieces:
        """Show the reader a position, a moment after what was before."""
        self.now += after
        before, lit = self.reader.pieces, self.reader._lights.lit
        what = self.reader.set_pieces(placement, self.now)
        if self.pegasus and changed_squares(before, self.reader.pieces) & chess.SquareSet(lit).mask:
            self.reader.set_lights(Lights(brief=True, occupied_only=True), self.now)
        return what

    def lift(self, names: str) -> Pieces:
        """Take pieces off the board."""
        pieces = self.reader.pieces.copy()
        for square in squares(names):
            pieces.remove_piece_at(square)
        return self.put(pieces.board_fen())

    def make(self, uci: str) -> list[Pieces]:
        """Make a move as a hand does; returns everything that is not nothing."""
        steps = [self.put(placement) for placement in placements_during(self.board, chess.Move.from_uci(uci))]
        return [step for step in steps if step is not Pieces.NOTHING]


class Mirror:
    """An app that lights every square on which its game and the pieces differ, like WhitePawn and the Chessnut app."""

    def __init__(self, table: Table, late: float = 0.2):
        self.table = table
        self.game = table.board.copy()
        self.late = late  # seconds until it has seen a change on the board
        self.quick_hand = False  # the board never sees a piece in the air (not for castling)
        self.said: list[str] = []  # what the reader has said, moves as "e2e4", squares as "e2 e4"
        self.positions: set[str] = set()  # all that the app has ever had

    def hear(self, readings: Iterable[Reading | None]) -> None:
        """Remember what the reader has said."""
        for reading in readings:
            if reading is not None:
                self.said.append(reading.move.uci() if reading.move else names_of(reading.squares))
        self._check_known_game()

    def _check_known_game(self) -> None:
        """What the board view may ask for (``known_game``) has to be a position of the app, in all these stories."""
        game = self.game.copy()
        self.positions.add(game.board_fen())
        while game.move_stack:
            game.pop()
            self.positions.add(game.board_fen())
        known = self.table.reader.known_game
        if known is not None:
            board, move = known
            if move is not None:
                board.push(move)
            if board.board_fen() not in self.positions:
                raise AssertionError(f"the app never had {board.board_fen()}, last said: {self.said[-3:]}")

    def new_words(self) -> list[str]:
        """Return what the reader has said since the last time."""
        said, self.said = self.said, []
        return said

    def look(self) -> None:
        """The app sees the pieces as they are now and sets its lamps, if that would change them."""
        differ = frozenset(chess.scan_forward(changed_squares(self.game, self.table.reader.pieces)))
        if differ != self.table.asked_for:
            self.hear([self.table.light(names_of(differ))])

    def play(self, moves: str, pause: float = 1.0) -> list[str]:
        """Moves are made in the app, all at once. Returns what the reader says to that during the pause after them."""
        for uci in moves.split():
            self.game.push_uci(uci)
        self.look()
        self.wait(pause)
        return self.new_words()

    def play_and_make(self, moves: str) -> None:
        """Moves are made in the app, and the hand makes them on the board as they are said."""
        self.play(moves)
        self.make_all()
        self.new_words()

    def take_back(self, moves: int, then: str = "", pause: float = 1.0) -> list[str]:
        """Moves are taken back in the app, and others made, all at once. Returns what the reader says to that."""
        for _ in range(moves):
            self.game.pop()
        return self.play(then, pause)

    def wait(self, seconds: float) -> None:
        """Nothing happens."""
        self.hear(self.table.wait(seconds))

    def put(self, placement: str) -> Pieces:
        """The pieces change, and the app sees it a moment later."""
        what = self.table.put(placement)
        self.hear([self.table.look()])
        self.wait(self.late)
        self.look()
        return what

    def make(self, uci: str) -> list[Pieces]:
        """A hand makes a move on the board. Returns everything that is not nothing."""
        if self.quick_hand:
            return [self.whisk(f"{uci[:2]} {uci[2:]}")]
        steps = [self.put(placement) for placement in placements_during(self.table.board, chess.Move.from_uci(uci))]
        return [step for step in steps if step is not Pieces.NOTHING]

    def make_own(self, uci: str, pause: float = 2.0) -> None:
        """The player makes a move on the board, and the app takes it over."""
        self.make(uci)
        self.game.push_uci(uci)
        self.look()
        self.wait(pause)

    def lift(self, name: str) -> chess.Piece:
        """A hand takes the piece from this square."""
        pieces = self.table.reader.pieces.copy()
        piece = pieces.remove_piece_at(chess.parse_square(name))
        assert piece is not None, f"no piece on {name}"
        self.put(pieces.board_fen())
        return piece

    def set_down(self, piece: chess.Piece, name: str) -> Pieces:
        """The piece in the hand comes to this square. Returns what that was."""
        pieces = self.table.reader.pieces.copy()
        pieces.set_piece_at(chess.parse_square(name), piece)
        return self.put(pieces.board_fen())

    def carry(self, way: str) -> Pieces:
        """A hand carries a piece from one square to another one. Returns what that was in the end."""
        start, end = way.split()
        return self.set_down(self.lift(start), end)

    def whisk(self, way: str) -> Pieces:
        """The same, but so quickly that the board never sees the piece in the air."""
        start, end = map(chess.parse_square, way.split())
        pieces = self.table.reader.pieces.copy()
        pieces.set_piece_at(end, pieces.remove_piece_at(start))
        return self.put(pieces.board_fen())

    def announced(self) -> chess.Move | None:
        """Return the move that was said. What a pawn becomes, the player sees on the phone."""
        said = self.table.reader.announced
        if said is not None and said.promotion:
            # a later move over the same squares, like that of the new queen back to where it came from, is not meant
            pawns = (move for move in reversed(self.game.move_stack) if move.promotion)
            return next((move for move in pawns if same_squares(said, [move])), said)
        return said

    def make_all(self, most: int = 100) -> list[str]:
        """The hand makes one move after the other, as they are said. Returns them."""
        made: list[str] = []
        while len(made) < most:
            self.wait(1)
            move = self.announced()
            if move is None:
                break
            made.append(move.uci())
            self.make(move.uci())
        return made


class Listener(Mirror):
    """The same app at a Pegasus, if it knows nothing more than which squares are occupied.

    It takes a piece that comes to a square for the right one, and one that has not moved for right or wrong as before.
    """

    def __init__(self, table: Table, late: float = 0.2):
        super().__init__(table, late)
        self.believed = table.reader.pieces.copy()

    def look(self) -> None:
        """The app hears which squares are occupied now, and sets its lamps. The board may have switched them off."""
        occupied = self.table.reader.pieces.occupied
        for square in chess.scan_forward(self.believed.occupied ^ occupied):
            there = bool(occupied & chess.BB_SQUARES[square])
            piece = self.game.piece_at(square) or self.table.reader.pieces.piece_at(square)
            self.believed.set_piece_at(square, piece if there else None)
        differ = frozenset(chess.scan_forward(changed_squares(self.game, self.believed)))
        if differ != self.table.asked_for or differ and not self.table.reader._lights:
            self.hear([self.table.light(names_of(differ))])

    def make_own(self, uci: str, pause: float = 2.0) -> None:
        """The player makes a move on the board, and the app takes it over."""
        self.make(uci)
        self.game.push_uci(uci)
        self.believed = chess.BaseBoard(self.game.board_fen())
        self.look()
        self.wait(pause)


class Guide(Mirror):
    """An app that takes the hand through one move after the other, like MoveAPiece.

    Both squares of its move stay lit until it was made, together with all others on which something is wrong. On a
    Pegasus it only hears which squares are occupied, one after the other, and lights those that should not be, or
    should. When a capture begins it lights the first square there and then both. Pieces that are lifted while no
    move is to be made are not wrong yet. All this was read in the source of that app.
    """

    def __init__(self, table: Table, late: float = 0.2):
        super().__init__(table, late)
        self.move: chess.Move | None = None  # that the hand is to make
        self.own_squares: frozenset[int] = frozenset()  # all that change with it
        self.target: int | None = None  # where it takes a piece, until somebody has seen that this has gone
        self.wrong = False  # the pieces are to be put right
        self.occupied = table.reader.pieces.occupied  # what the app knows of a Pegasus

    def play(self, moves: str, pause: float = 1.0) -> list[str]:
        """The app makes a move and waits until it stands on the board."""
        if not moves:
            return super().play(moves, pause)
        self.move = move = chess.Move.from_uci(moves)
        self.own_squares = touched_squares(self.game, move)
        self.target = move.to_square if self.game.piece_at(move.to_square) else None
        self.game.push(move)
        if self.table.pegasus and self.target is not None:
            self.light([move.from_square])
        self.light([move.from_square, move.to_square])
        self.wait(pause)
        return self.new_words()

    def take_back(self, moves: int, then: str = "", pause: float = 1.0) -> list[str]:
        """Moves are taken back on the phone."""
        self.move, self.target, self.wrong = None, None, True
        return super().take_back(moves, then, pause)

    def play_own(self, uci: str) -> None:
        """The player makes a move on the phone. Until the pieces have followed, they are wrong."""
        self.wrong = True
        self.game.push_uci(uci)
        self.look()
        self.wait(1)

    def light(self, lit: Collection[int]) -> None:
        """Switch these lamps on and all others off. A Pegasus may have switched them off meanwhile."""
        if lit or self.table.asked_for:
            self.hear([self.table.light(names_of(lit))])

    def look(self) -> None:
        """The app sees the pieces as they are now, and sets its lamps."""
        pieces = self.table.reader.pieces
        if not self.table.pegasus:
            self.target = None
            self._compare(changed_squares(self.game, pieces), pieces.occupied)
            return
        changes = self.occupied ^ pieces.occupied
        for change in (changes & self.occupied, changes & pieces.occupied):  # pieces leave before they arrive
            for square in chess.scan_forward(change):
                self.occupied ^= chess.BB_SQUARES[square]
                if square == self.target:
                    self.target = None
                self._compare(self.game.occupied ^ self.occupied, self.occupied)
        if not changes:
            self._compare(self.game.occupied ^ self.occupied, self.occupied)

    def _compare(self, differ: int, occupied: int) -> None:
        """Light the squares that are wrong. Without any the move was made."""
        lit = frozenset(chess.scan_forward(differ))
        if not differ and self.target is not None:
            self.light([self.target])
        elif not differ:
            self.move, self.wrong = None, False
            king = self.game.king(self.game.turn)
            self.light([king] if self.game.is_check() and king is not None else [])
        elif self.move is None:
            self.wrong = self.wrong or bool(differ & occupied)
            if self.wrong:
                self.light(lit)
        elif self.table.pegasus:
            self.light(lit)
        else:
            self.light(lit - self.own_squares | {self.move.from_square, self.move.to_square})

    def give_up_waiting(self) -> None:
        """Nothing has changed for a second. Then a piece passes for taken although nobody has seen that."""
        self.wait(1)
        self.target = None
        self.look()

    def make_own(self, uci: str, pause: float = 2.0) -> None:
        """The player makes a move on the board."""
        self.table.make(uci)
        self.game.push_uci(uci)
        self.occupied = self.game.occupied
        self.wait(self.late)
        self.look()
        self.wait(pause)


class AheadTestCase(unittest.TestCase):
    """Offers a table with a game on it and an app that lights all differences."""

    def table_and_app(
        self, moves: str = "", fen: str = "", corners: bool = False, board: str = "", kind: type[Mirror] = Mirror
    ) -> tuple[Table, Mirror]:
        """Return a table on which these moves were made, and an app that knows them."""
        table = Table(fen, corners or board == "Millennium", board == "Pegasus")
        for uci in moves.split():
            table.make(uci)
        app = kind(table)
        app.look()
        app.wait(2)
        self.assertEqual(app.new_words(), [])
        return table, app

    def assert_caught_up(self, table: Table, app: Mirror) -> None:
        """The board, the reader and the app have the same position."""
        self.assertEqual(table.reader.pieces.board_fen(), app.game.board_fen())
        self.assertEqual(table.board.board_fen(), app.game.board_fen())
        self.assertEqual(table.board.turn, app.game.turn)
        self.assertFalse(table.reader.wanted or table.reader.missed or table.reader.undone)
