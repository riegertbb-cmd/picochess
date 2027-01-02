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

"""A table with a board and a hand, for the tests of the trainer.

``handgriffe`` gives all the ways a hand can make a move, ``Tisch`` holds the
pieces of an electronic board and tells a listener about every piece that is
lifted or put down, with the time that passes meanwhile.
"""

import chess

from boardview import plan
from trainer import regeln

#: Seconds between two things a hand does, and how long it rests after a move.
GRIFF = 0.2
RAST = 1.0


def handgriffe(board, move):
    """All ways a hand can make a move: lists of (square, piece or None), one entry per piece put down or lifted.

    A piece that is captured may leave before, between or after; king and rook
    of a castling may be lifted together, the king always first; a pawn that
    promotes may stand on the last row for a moment.
    """
    farbe = board.turn
    stein = board.piece_at(move.from_square)
    am_ziel = chess.Piece(move.promotion, farbe) if move.promotion else stein
    hin = [[(move.from_square, None), (move.to_square, am_ziel)]]
    if move.promotion:
        bauer = chess.Piece(chess.PAWN, farbe)
        hin.append([(move.from_square, None), (move.to_square, bauer), (move.to_square, None), (move.to_square, am_ziel)])
    if board.is_castling(move):
        kurz = move.to_square > move.from_square
        ecke = move.from_square + (3 if kurz else -4)
        neben = (move.from_square + move.to_square) // 2
        turm = chess.Piece(chess.ROOK, farbe)
        k1, k2, t1, t2 = (move.from_square, None), (move.to_square, stein), (ecke, None), (neben, turm)
        return [[k1, k2, t1, t2], [k1, t1, k2, t2], [k1, t1, t2, k2]]
    geschlagen = regeln.geschlagenes_feld(board, move)
    if geschlagen is None:
        return hin
    wege = []
    for weg in hin:
        for stelle in range(len(weg) + 1):
            if geschlagen == move.to_square and stelle > 1:
                break  # the piece cannot be put on a square that is still taken
            wege.append(weg[:stelle] + [(geschlagen, None)] + weg[stelle:])
    return wege


def bilder(board, weg):
    """The positions a board reports on such a way."""
    jetzt = chess.BaseBoard(board.board_fen())
    for feld, stein in weg:
        if stein is None:
            jetzt.remove_piece_at(feld)
        else:
            jetzt.set_piece_at(feld, stein)
        yield jetzt.copy()


class Tisch:
    """The pieces of an electronic board. ``melde(steine, jetzt)`` hears of every change, ``tick(jetzt)`` of the time."""

    def __init__(self, melde, tick=None, steine=chess.STARTING_BOARD_FEN):
        self.steine = chess.BaseBoard(steine)
        self.jetzt = 100.0
        self._melde = melde
        self._tick = tick or (lambda jetzt: None)

    def warte(self, sekunden):
        """Let time pass, in small steps as a timer would."""
        ende = self.jetzt + sekunden
        while self.jetzt < ende - 1e-9:
            self.jetzt = min(ende, self.jetzt + 0.05)
            self._tick(self.jetzt)

    def melde(self):
        self._melde(self.steine.copy(), self.jetzt)

    def nimm(self, feld):
        stein = self.steine.remove_piece_at(feld)
        assert stein is not None, chess.square_name(feld)
        self.melde()
        self.warte(GRIFF)
        return stein

    def setze(self, feld, stein):
        assert self.steine.piece_at(feld) is None, chess.square_name(feld)
        self.steine.set_piece_at(feld, stein)
        self.melde()
        self.warte(GRIFF)

    def versetze(self, von, nach):
        """One piece goes to another square, whatever the rules say."""
        self.setze(nach, self.nimm(von))

    def baue(self, ziel):
        """Bring the pieces to a position, piece by piece, as the board view proposes it."""
        ziel = chess.BaseBoard(ziel.board_fen())
        for schritt in plan(self.steine, ziel):
            if schritt.kind in ("remove", "aside"):
                self.nimm(schritt.source)
            elif schritt.kind == "move":
                self.nimm(schritt.source)
                self.setze(schritt.target, schritt.piece)
            else:
                self.setze(schritt.target, schritt.piece)
        assert self.steine.board_fen() == ziel.board_fen()
        self.warte(RAST)

    def ziehe(self, board, move, weg=0, rast=RAST):
        """Make a move of the position ``board`` on one of the ways of ``handgriffe``."""
        assert self.steine.board_fen() == board.board_fen(), "the pieces do not show the position"
        wege = handgriffe(board, move)
        for feld, stein in wege[weg % len(wege)]:
            if stein is None:
                self.steine.remove_piece_at(feld)
            else:
                self.steine.set_piece_at(feld, stein)
            self.melde()
            self.warte(GRIFF)
        self.warte(rast)
