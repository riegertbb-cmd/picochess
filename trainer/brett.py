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

"""Find out what a hand has done on the board, from the pieces as they stand.

An electronic board tells where pieces stand, not how they got there. A move
is made in steps: a piece is lifted, a captured one taken off, the king put
down before the rook. ``erkenne`` compares the pieces with the position before
the move and says which of five things it sees:

- ``GLEICH``: the pieces stand as before, also when a piece was put back.
- ``ZUG``: the position after a move that the rules allow.
- ``UNTERWEGS``: a step on the way to an allowed move, or a piece or two in
  the hand. Nothing is judged yet. ``hinweis`` says what is still missing
  where a player may not know it.
- ``VERBOTEN``: one piece stands on another square, and no rule allows that.
  ``zug`` is the move as the player meant it; ``regeln.pruefe_zug`` knows why
  it does not count.
- ``UNKLAR``: anything else. The pieces have to go back.

It knows nothing of the task: whether an allowed move is the one that was
asked for is decided by the caller. A position counts only when it has rested
for a moment; that is the caller's business as well.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import chess

from trainer import regeln

GLEICH = "gleich"
ZUG = "zug"
UNTERWEGS = "unterwegs"
VERBOTEN = "verboten"
UNKLAR = "unklar"

#: What a step on the way still lacks, where a player may not know it: the rook
#: of a castling, the pawn that was captured en passant, the piece a pawn becomes.
HINWEISE: Tuple[str, ...] = ("turm_fehlt", "bauer_wegnehmen", "umwandeln")

#: So many pieces may be in the hand at once: the one that moves and the one it
#: captures, or king and rook.
IN_DER_HAND = 2


@dataclass(frozen=True)
class Befund:
    """What the pieces show. ``zug`` belongs to ``ZUG`` and ``VERBOTEN``, ``hinweis`` to ``UNTERWEGS``."""

    art: str
    zug: Optional[chess.Move] = None
    hinweis: Optional[str] = None


def gedreht(steine: chess.BaseBoard) -> chess.BaseBoard:
    """Return the pieces as somebody on the other side of the board sees them."""
    anders = chess.BaseBoard.empty()
    for feld, stein in steine.piece_map().items():
        anders.set_piece_at(63 - feld, stein)
    return anders


def gleich(eins: chess.BaseBoard, zwei: chess.BaseBoard) -> bool:
    """Tell whether the same pieces stand on the same squares."""
    return eins.piece_map() == zwei.piece_map()


def _nach(ausgang: chess.Board, zug: chess.Move) -> Dict[chess.Square, chess.Piece]:
    danach = ausgang.copy(stack=False)
    danach.push(zug)
    return danach.piece_map()


def _mit_bauer(ausgang: chess.Board, zug: chess.Move) -> Dict[chess.Square, chess.Piece]:
    """The pieces after a promotion whose pawn was not exchanged yet."""
    steine = _nach(ausgang, zug)
    steine[zug.to_square] = chess.Piece(chess.PAWN, ausgang.turn)
    return steine


def _ist_unterwegs(vorher: Dict[chess.Square, chess.Piece], nachher: Dict[chess.Square, chess.Piece], jetzt: Dict[chess.Square, chess.Piece]) -> bool:
    """Tell whether every square that has changed is empty or already as after the move."""
    for feld in chess.SQUARES:
        stein = jetzt.get(feld)
        if stein != vorher.get(feld) and stein is not None and stein != nachher.get(feld):
            return False
    return True


def _was_fehlt(ausgang: chess.Board, zug: chess.Move, jetzt: Dict[chess.Square, chess.Piece]) -> Optional[str]:
    """Say what a player may not know is missing on the way to ``zug``."""
    farbe = ausgang.turn
    if jetzt.get(zug.to_square) != ausgang.piece_at(zug.from_square) or zug.from_square in jetzt:
        return None  # the piece itself has not arrived
    if ausgang.is_castling(zug):
        kurz = zug.to_square > zug.from_square
        ecke = zug.from_square + 3 if kurz else zug.from_square - 4
        return "turm_fehlt" if jetzt.get(ecke) == chess.Piece(chess.ROOK, farbe) else None
    if ausgang.is_en_passant(zug):
        geschlagen = regeln.geschlagenes_feld(ausgang, zug)
        return "bauer_wegnehmen" if geschlagen in jetzt else None
    return None


def _ein_stein_versetzt(ausgang: chess.Board, jetzt: Dict[chess.Square, chess.Piece]) -> Optional[chess.Move]:
    """Return the move of the one piece that stands elsewhere, if that is all that has changed.

    Whatever stood on the square it went to is gone. A pawn of the side to
    move that reached the last row may have become another piece.
    """
    vorher = ausgang.piece_map()
    anders = [feld for feld in chess.SQUARES if vorher.get(feld) != jetzt.get(feld)]
    if len(anders) != 2:
        return None
    leer = [feld for feld in anders if feld not in jetzt]
    if len(leer) != 1:
        return None
    von = leer[0]
    nach = anders[0] if anders[1] == von else anders[1]
    gezogen, steht = vorher[von], jetzt[nach]
    if steht == gezogen:
        return chess.Move(von, nach)
    letzte = 7 if gezogen.color == chess.WHITE else 0
    if (
        gezogen.piece_type == chess.PAWN
        and gezogen.color == ausgang.turn
        and steht.color == gezogen.color
        and steht.piece_type in regeln.UMWANDLUNGEN
        and chess.square_rank(nach) == letzte
    ):
        return chess.Move(von, nach, steht.piece_type)
    return None


def erkenne(ausgang: chess.Board, steine: chess.BaseBoard) -> Befund:
    """Say what the pieces ``steine`` show of a move in the position ``ausgang``."""
    vorher = ausgang.piece_map()
    jetzt = steine.piece_map()
    if jetzt == vorher:
        return Befund(GLEICH)
    zuege: List[chess.Move] = regeln.erlaubte_zuege(ausgang)
    danach = [(zug, _nach(ausgang, zug)) for zug in zuege]
    for zug, nachher in danach:
        if nachher == jetzt:
            return Befund(ZUG, zug)
    for zug in zuege:
        if zug.promotion == chess.QUEEN and _mit_bauer(ausgang, zug) == jetzt:
            return Befund(UNTERWEGS, hinweis="umwandeln")
    in_der_hand = len(vorher) - len(jetzt)
    if 0 <= in_der_hand <= IN_DER_HAND:
        if jetzt.items() <= vorher.items():
            return Befund(UNTERWEGS)  # only lifted: also a piece that cannot move, or one of the other side
        hinweise = set()
        unterwegs = False
        for zug, nachher in danach:
            if _ist_unterwegs(vorher, nachher, jetzt):
                unterwegs = True
                hinweise.add(_was_fehlt(ausgang, zug, jetzt))
        if unterwegs:
            hinweise.discard(None)
            # Two ways on which different things are missing: say nothing rather than something wrong.
            return Befund(UNTERWEGS, hinweis=hinweise.pop() if len(hinweise) == 1 else None)
    versetzt = _ein_stein_versetzt(ausgang, jetzt)
    if versetzt is not None:
        return Befund(VERBOTEN, versetzt)
    return Befund(UNKLAR)
