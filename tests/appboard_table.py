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
from collections.abc import Iterable

import chess

from appboard.emulation import Lights
from appboard.moves import LampReader, Pieces, Reading, changed_squares, lamps_of, placements_during, same_squares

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


class Table:
    """A board on a table: hands move the pieces, an app switches lamps, time goes by.

    The lamps of a Millennium are on the ``corners`` of the squares. A Pegasus ``switches_off`` its lamps by
    itself when a piece leaves or reaches a lit square.
    """

    def __init__(self, fen: str = "", corners: bool = False, switches_off: bool = False):
        self.reader = LampReader()
        self.corners = corners
        self.switches_off = switches_off
        self.asked_for: frozenset[int] = frozenset()  # the squares that the app has lit last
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
        self.asked_for = frozenset(squares(names))
        lit = lamps_of(self.asked_for, self.corners)
        self.reader.set_lights(Lights(tuple(sorted(lit)), self.corners, brief), self.now)
        return self.reader.look(self.now)

    def wait(self, seconds: float) -> list[Reading]:
        """Let time go by and collect what the lamps mean meanwhile."""
        readings = []
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            reading = self.reader.look(self.now)
            if reading is not None:
                readings.append(reading)
        return readings

    def put(self, placement: str) -> Pieces:
        """Show the reader a position."""
        self.now += 0.3
        before, lit = self.reader.pieces, self.reader._lights.lit
        what = self.reader.set_pieces(placement, self.now)
        if self.switches_off and changed_squares(before, self.reader.pieces) & chess.SquareSet(lit).mask:
            self.reader.set_lights(Lights(brief=True), self.now)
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
        self.said: list[str] = []  # what the reader has said, moves as "e2e4", squares as "e2 e4"

    def hear(self, readings: Iterable[Reading | None]) -> None:
        """Remember what the reader has said."""
        for reading in readings:
            if reading is not None:
                self.said.append(reading.move.uci() if reading.move else names_of(reading.squares))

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
        self.hear([self.table.reader.look(self.table.now)])
        self.wait(self.late)
        self.look()
        return what

    def make(self, uci: str) -> list[Pieces]:
        """A hand makes a move on the board. Returns everything that is not nothing."""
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

    def announced(self) -> chess.Move | None:
        """Return the move that was said. What a pawn becomes, the player sees on the phone."""
        said = self.table.reader.announced
        if said is not None and said.promotion:
            return next((move for move in reversed(self.game.move_stack) if same_squares(said, [move])), said)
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


class AheadTestCase(unittest.TestCase):
    """Offers a table with a game on it and an app that lights all differences."""

    def table_and_app(
        self, moves: str = "", fen: str = "", corners: bool = False, board: str = ""
    ) -> tuple[Table, Mirror]:
        """Return a table on which these moves were made, and an app that knows them."""
        table = Table(fen, corners or board == "Millennium", board == "Pegasus")
        for uci in moves.split():
            table.make(uci)
        app = Mirror(table)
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
