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

"""Rules of the trainer: which moves are allowed, and why a move is not.

Lessons use positions that no game can reach: a single rook, a knight between
pawns, no kings at all. The rules here are those of chess as far as they can
apply to such a position:

- Pieces move and capture as always, castling and en passant included.
- A king of the side to move must not be left in check. A side without a king
  cannot be in check, be pinned or be mated.
- A king is never captured, whoever is to move.

The moves come from python-chess, which generates them for positions without
kings as well. Two things python-chess does differently are corrected here: it
takes the capture of a king for a legal move, and it accepts "king takes its
own rook" as a way to write castling.

Nothing in the trainer may ask ``board.legal_moves``, ``board.is_legal()``,
``board.is_valid()`` or ``board.is_game_over()`` directly; ask this module.

Every reason of ``GRUENDE`` comes with the squares that show it, for a page
that marks them:

==========================  ==========================  ======================
reason                      ``feld``                    ``ursachen``
==========================  ==========================  ======================
kein_stein, falsche_farbe   the start square            -
rochade_recht_weg           -                           -  (a rook stands in the corner)
rochade_versperrt           blocker next to the king    all blockers
rochade_im_schach           the king                    pieces giving check
rochade_durch_schach        square the king passes      its attackers
rochade_ins_schach          square the king lands on    its attackers
zielfeld_eigen              the target square           -
enpassant_nicht_sofort      the pawn beside             -
enpassant_deckt_koenig_auf  the king                    its attackers afterwards
bauer_schlaegt_schraeg      the target square           -
bauer_nichts_zu_schlagen    the target square           -
bauer_blockiert             square in front             -
gangart                     -                           -
weg_versperrt               the first piece in the way  -
koenig_schlagen             the target square           -
koenig_ins_schach           the target square           its attackers afterwards
doppelschach                the king                    pieces giving check
koenig_im_schach            the king                    the piece giving check
gefesselt                   the king                    its attackers afterwards
==========================  ==========================  ======================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

import chess

#: Why a move is against the rules. The order is the order they are looked for.
GRUENDE: Tuple[str, ...] = (
    "kein_stein",
    "falsche_farbe",
    "rochade_recht_weg",
    "rochade_versperrt",
    "rochade_im_schach",
    "rochade_durch_schach",
    "rochade_ins_schach",
    "zielfeld_eigen",
    "enpassant_nicht_sofort",
    "enpassant_deckt_koenig_auf",
    "bauer_schlaegt_schraeg",
    "bauer_nichts_zu_schlagen",
    "bauer_blockiert",
    "gangart",
    "weg_versperrt",
    "koenig_schlagen",
    "koenig_ins_schach",
    "doppelschach",
    "koenig_im_schach",
    "gefesselt",
)

#: What keeps a move from counting although no rule of chess forbids it.
HINWEISE: Tuple[str, ...] = ("falsche_figur", "umwandlung_fehlt")

#: What a task of the kind ``zug`` can ask for.
BEDINGUNGEN: Tuple[str, ...] = (
    "frei",
    "schach_wegziehen",
    "schach_schlagen",
    "schach_dazwischen",
    "schach_abwehren",
    "rochade",
    "enpassant",
    "matt",
)

#: The pieces a pawn may become.
UMWANDLUNGEN: Tuple[chess.PieceType, ...] = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)

#: Positions a search may look at before it gives up.
SUCHGRENZE = 20000

_IGNORIERT = chess.STATUS_NO_WHITE_KING | chess.STATUS_NO_BLACK_KING
_STELLUNGSFEHLER = (
    (chess.STATUS_EMPTY, "Das Brett ist leer."),
    (chess.STATUS_TOO_MANY_KINGS, "Es stehen zu viele Könige auf dem Brett."),
    (chess.STATUS_TOO_MANY_WHITE_PIECES, "Weiß hat mehr als 16 Steine."),
    (chess.STATUS_TOO_MANY_BLACK_PIECES, "Schwarz hat mehr als 16 Steine."),
    (chess.STATUS_TOO_MANY_WHITE_PAWNS, "Weiß hat mehr als 8 Bauern."),
    (chess.STATUS_TOO_MANY_BLACK_PAWNS, "Schwarz hat mehr als 8 Bauern."),
    (chess.STATUS_PAWNS_ON_BACKRANK, "Ein Bauer steht auf der ersten oder letzten Reihe."),
    (chess.STATUS_BAD_CASTLING_RIGHTS, "Das Rochaderecht passt nicht zur Stellung von König und Turm."),
    (chess.STATUS_INVALID_EP_SQUARE, "Das En-passant-Feld passt nicht zur Stellung."),
    (chess.STATUS_OPPOSITE_CHECK, "Der König der Seite, die nicht am Zug ist, steht im Schach."),
    (chess.STATUS_TOO_MANY_CHECKERS, "Mehr als zwei Figuren geben Schach."),
    (chess.STATUS_IMPOSSIBLE_CHECK, "Dieses Schach kann in keiner Partie entstehen."),
)


class SucheZuGross(Exception):
    """A search looked at more positions than it may."""


class BudgetAufgebraucht(SucheZuGross):
    """Searches together tried more moves than their budget allows."""


class Rechenbudget:
    """Moves that may still be tried, shared by everything that is calculated for one piece of work.

    The time a search takes goes with the moves it tries, not with the
    positions it finds: a queen tries twenty moves where a pawn tries one.
    """

    def __init__(self, zuege: int) -> None:
        self.rest = zuege

    def nimm(self, zuege: int = 1) -> None:
        """Take moves off the budget. Raises BudgetAufgebraucht when it does not have them."""
        if zuege > self.rest:
            self.rest = 0
            raise BudgetAufgebraucht("Das Rechenbudget ist aufgebraucht.")
        self.rest -= zuege


@dataclass(frozen=True)
class Urteil:
    """Whether a move counts, and if not, why.

    ``erlaubt`` is True for a move that the rules allow. Otherwise exactly one
    of ``grund`` (a rule forbids it, one of ``GRUENDE``) and ``hinweis`` (no
    rule forbids it, but it is not a complete move or not one of this task,
    one of ``HINWEISE``) is set.
    """

    erlaubt: bool
    grund: Optional[str] = None
    hinweis: Optional[str] = None
    feld: Optional[chess.Square] = None
    ursachen: Tuple[chess.Square, ...] = ()


def _nein(grund: str, feld: Optional[chess.Square] = None, ursachen: chess.Bitboard = chess.BB_EMPTY) -> Urteil:
    return Urteil(False, grund=grund, feld=feld, ursachen=tuple(chess.scan_forward(ursachen)))


def pruefe_stellung(board: chess.Board) -> List[str]:
    """Return what is wrong with a position as a start of a task; nothing if it can be used.

    Kings are not needed. Whatever else python-chess asks of a position holds
    here too, and there is at most one king of each colour.
    """
    fehler = []
    for farbe, name in ((chess.WHITE, "Weiß"), (chess.BLACK, "Schwarz")):
        if chess.popcount(board.kings & board.occupied_co[farbe]) > 1:
            fehler.append(f"{name} hat mehr als einen König.")
    status = board.status() & ~_IGNORIERT
    for bit, text in _STELLUNGSFEHLER:
        if status & bit:
            if bit == chess.STATUS_TOO_MANY_KINGS and fehler:
                continue
            fehler.append(text)
            status &= ~bit
    if status:
        fehler.append(f"Die Stellung ist nicht zu gebrauchen (Status {int(status)}).")
    return fehler


def im_schach(board: chess.Board) -> bool:
    """Tell whether the side to move has a king and it is attacked."""
    return bool(board.checkers_mask())


def erlaubte_zuege(board: chess.Board) -> List[chess.Move]:
    """Return every move the side to move may make."""
    koenige = board.kings
    return [zug for zug in board.legal_moves if not koenige & chess.BB_SQUARES[zug.to_square]]


def ist_matt(board: chess.Board) -> bool:
    """Tell whether the side to move is checkmated."""
    return im_schach(board) and not erlaubte_zuege(board)


def braucht_umwandlung(board: chess.Board, von: chess.Square, nach: chess.Square) -> bool:
    """Tell whether a move from ``von`` to ``nach`` has to name the piece a pawn becomes.

    Only the pawn and the row count; the move may be forbidden all the same.
    """
    stein = board.piece_at(von)
    if stein is None or stein.piece_type != chess.PAWN or stein.color != board.turn:
        return False
    return chess.square_rank(nach) == (7 if stein.color == chess.WHITE else 0)


def geschlagenes_feld(board: chess.Board, zug: chess.Move) -> Optional[chess.Square]:
    """Return the square of the piece an allowed move captures, or None."""
    if board.is_en_passant(zug):
        return chess.square(chess.square_file(zug.to_square), chess.square_rank(zug.from_square))
    if board.occupied_co[not board.turn] & chess.BB_SQUARES[zug.to_square]:
        return zug.to_square
    return None


def zielfelder(board: chess.Board, figur: chess.Square) -> List[chess.Square]:
    """Return the squares the piece on ``figur`` may move to, in the order a1, b1 ... h8."""
    return sorted({zug.to_square for zug in erlaubte_zuege(board) if zug.from_square == figur})


def zuege_mit_bedingung(board: chess.Board, bedingung: str) -> List[chess.Move]:
    """Return all allowed moves that do what ``bedingung`` asks for.

    The three ways out of a check share the allowed moves between them: a move
    that captures a piece giving check is ``schach_schlagen`` (also when the
    king captures), any other king move is ``schach_wegziehen``, any other
    move is ``schach_dazwischen``.

    Raises ValueError for ``frei`` (which asks for nothing that can be
    calculated), for an unknown word, and for a way out of check when there is
    no check.
    """
    if bedingung not in BEDINGUNGEN or bedingung == "frei":
        raise ValueError(f"Für die Bedingung {bedingung!r} lassen sich keine Züge berechnen.")
    zuege = erlaubte_zuege(board)
    if bedingung == "rochade":
        return [zug for zug in zuege if board.is_castling(zug)]
    if bedingung == "enpassant":
        return [zug for zug in zuege if board.is_en_passant(zug)]
    if bedingung == "matt":
        treffer = []
        for zug in zuege:
            danach = board.copy(stack=False)
            danach.push(zug)
            if ist_matt(danach):
                treffer.append(zug)
        return treffer
    geber = board.checkers_mask()
    if not geber:
        raise ValueError("Die Seite am Zug steht nicht im Schach.")
    if bedingung == "schach_abwehren":
        return zuege

    def schlaegt(zug: chess.Move) -> bool:
        feld = geschlagenes_feld(board, zug)
        return feld is not None and bool(geber & chess.BB_SQUARES[feld])

    def koenig(zug: chess.Move) -> bool:
        return board.piece_type_at(zug.from_square) == chess.KING

    if bedingung == "schach_schlagen":
        return [zug for zug in zuege if schlaegt(zug)]
    if bedingung == "schach_wegziehen":
        return [zug for zug in zuege if koenig(zug) and not schlaegt(zug)]
    return [zug for zug in zuege if not koenig(zug) and not schlaegt(zug)]


def pruefe_zug(board: chess.Board, zug: chess.Move) -> Urteil:
    """Judge a move of the side to move.

    A pawn move to the last row without the piece it becomes is judged as if
    it named one: it gets its reason if it is forbidden, and the hint
    ``umwandlung_fehlt`` if only the piece is missing.

    A move to the square it starts from is judged like any other (it is not
    how a piece moves): a square tapped twice must not be an error. That holds
    for a1 too, although python-chess writes the null move as a1 to a1.

    Raises ValueError for something that is no move of a piece at all: a drop,
    a promotion of a piece that is not a pawn on its way to the last row, or a
    promotion to a pawn or a king.
    """
    if zug.drop is not None or not 0 <= zug.from_square < 64 or not 0 <= zug.to_square < 64:
        raise ValueError(f"Von Feld {zug.from_square} nach Feld {zug.to_square} ist kein Zug einer Figur.")
    erlaubt = erlaubte_zuege(board)
    if zug in erlaubt:
        return Urteil(True)
    return _grund(board, zug, erlaubt)


def _grund(board: chess.Board, zug: chess.Move, erlaubt: List[chess.Move]) -> Urteil:
    """Find the reason for a move that is not among the allowed ones."""
    farbe = board.turn
    von, nach = zug.from_square, zug.to_square
    stein = board.piece_at(von)
    if stein is None:
        return _nein("kein_stein", von)
    if stein.color != farbe:
        return _nein("falsche_farbe", von)

    wandelt_um = stein.piece_type == chess.PAWN and chess.square_rank(nach) == (7 if farbe == chess.WHITE else 0)
    if zug.promotion is not None and (not wandelt_um or zug.promotion not in UMWANDLUNGEN):
        raise ValueError(f"{zug.uci()} nennt eine Umwandlung, die es nicht gibt.")
    if wandelt_um and zug.promotion is None:
        zug = chess.Move(von, nach, chess.QUEEN)
        if zug in erlaubt:
            return Urteil(False, hinweis="umwandlung_fehlt", feld=nach)

    heimat = chess.E1 if farbe == chess.WHITE else chess.E8
    if stein.piece_type == chess.KING and von == heimat and nach in (heimat + 2, heimat - 2):
        return _rochade_grund(board, farbe, von, nach)

    if von == nach:
        return _nein("gangart")
    ziel = board.piece_at(nach)
    if ziel is not None and ziel.color == farbe:
        return _nein("zielfeld_eigen", nach)

    if stein.piece_type == chess.PAWN:
        urteil = _bauer_grund(board, farbe, von, nach, ziel is not None)
        if urteil is not None:
            return urteil
    else:
        if not _gangart_passt(stein.piece_type, von, nach):
            return _nein("gangart")
        im_weg = chess.between(von, nach) & board.occupied
        if im_weg:  # empty for a knight: its squares are on no common line
            return _nein("weg_versperrt", min(chess.scan_forward(im_weg), key=lambda feld: chess.square_distance(von, feld)))

    # From here on the piece moves as it may; only kings can still be in the way.
    if ziel is not None and ziel.piece_type == chess.KING:
        return _nein("koenig_schlagen", nach)
    return _koenig_grund(board, farbe, stein, zug)


def _rochade_grund(board: chess.Board, farbe: chess.Color, von: chess.Square, nach: chess.Square) -> Urteil:
    """Say why the king may not go two squares to the side.

    Without an own rook in that corner nobody would call it castling: then it
    is simply not how a king moves.
    """
    kurz = nach > von
    turm = von + 3 if kurz else von - 4
    ueber = (von + nach) // 2
    if board.piece_at(turm) != chess.Piece(chess.ROOK, farbe):
        return _nein("gangart")
    if not board.clean_castling_rights() & chess.BB_SQUARES[turm]:
        return _nein("rochade_recht_weg")
    dazwischen = chess.between(von, turm) & board.occupied
    if dazwischen:
        naechster = min(chess.scan_forward(dazwischen), key=lambda feld: chess.square_distance(von, feld))
        return _nein("rochade_versperrt", naechster, dazwischen)
    gegner = not farbe
    geber = board.attackers_mask(gegner, von)
    if geber:
        return _nein("rochade_im_schach", von, geber)
    # The pieces can stay where they are for this: a line that king or rook
    # would open or close by moving runs along the row through the king's
    # square, so whatever attacks along it gives check already.
    angreifer = board.attackers_mask(gegner, ueber)
    if angreifer:
        return _nein("rochade_durch_schach", ueber, angreifer)
    angreifer = board.attackers_mask(gegner, nach)
    if angreifer:
        return _nein("rochade_ins_schach", nach, angreifer)
    raise RuntimeError(f"Kein Grund gegen die Rochade {chess.square_name(von)}{chess.square_name(nach)} in {board.fen()}")


def _bauer_grund(board: chess.Board, farbe: chess.Color, von: chess.Square, nach: chess.Square, besetzt: bool) -> Optional[Urteil]:
    """Say why a pawn does not move like that; None if it does.

    ``besetzt`` tells that a piece of the other side stands on the target
    square (an own one was dealt with before).
    """
    vor = 1 if farbe == chess.WHITE else -1
    reihe = chess.square_rank(von)
    schritte = (chess.square_rank(nach) - reihe) * vor
    seitlich = abs(chess.square_file(nach) - chess.square_file(von))
    if seitlich == 1 and schritte == 1:
        if besetzt:
            return None
        reihe_ep = 4 if farbe == chess.WHITE else 3
        if board.ep_square is not None and board.ep_square == nach and reihe == reihe_ep:
            return None
        nachbar = chess.square(chess.square_file(nach), reihe)
        if reihe == reihe_ep and board.piece_at(nachbar) == chess.Piece(chess.PAWN, not farbe):
            return _nein("enpassant_nicht_sofort", nachbar)
        return _nein("bauer_nichts_zu_schlagen", nach)
    if seitlich == 0 and schritte == 1:
        return _nein("bauer_schlaegt_schraeg", nach) if besetzt else None
    if seitlich == 0 and schritte == 2 and reihe == (1 if farbe == chess.WHITE else 6):
        mitte = von + 8 * vor
        if board.piece_at(mitte) is not None:
            return _nein("bauer_blockiert", mitte)
        return _nein("bauer_schlaegt_schraeg", nach) if besetzt else None
    return _nein("gangart")


def _gangart_passt(art: chess.PieceType, von: chess.Square, nach: chess.Square) -> bool:
    """Tell whether a piece other than a pawn reaches ``nach`` on an empty board."""
    linien = abs(chess.square_file(nach) - chess.square_file(von))
    reihen = abs(chess.square_rank(nach) - chess.square_rank(von))
    if art == chess.KNIGHT:
        return {linien, reihen} == {1, 2}
    if art == chess.KING:
        return max(linien, reihen) == 1
    gerade = linien == 0 or reihen == 0
    schraeg = linien == reihen
    if art == chess.ROOK:
        return gerade
    if art == chess.BISHOP:
        return schraeg
    return gerade or schraeg


def _koenig_grund(board: chess.Board, farbe: chess.Color, stein: chess.Piece, zug: chess.Move) -> Urteil:
    """Say how a move that the piece could make leaves the own king in check."""
    koenig = board.king(farbe)
    if koenig is None:
        raise RuntimeError(f"Kein Grund gegen {zug.uci()} in {board.fen()}")
    gegner = not farbe
    danach = board.copy(stack=False)
    danach.push(zug)
    if stein.piece_type == chess.KING:
        angreifer = danach.attackers_mask(gegner, zug.to_square)
        if not angreifer:
            raise RuntimeError(f"Kein Grund gegen {zug.uci()} in {board.fen()}")
        return _nein("koenig_ins_schach", zug.to_square, angreifer)
    geber = board.attackers_mask(gegner, koenig)
    angreifer = danach.attackers_mask(gegner, koenig)
    if not angreifer:
        raise RuntimeError(f"Kein Grund gegen {zug.uci()} in {board.fen()}")
    if chess.popcount(geber) >= 2:
        return _nein("doppelschach", koenig, geber)
    if geber & angreifer:
        return _nein("koenig_im_schach", koenig, geber)
    # The check that was there, if any, is answered; the move opens another line.
    if board.is_en_passant(zug):
        return _nein("enpassant_deckt_koenig_auf", koenig, angreifer)
    return _nein("gefesselt", koenig, angreifer)


def kann_letzter_zug_sein(board: chess.Board, zug: chess.Move) -> bool:
    """Tell whether ``zug`` of the side that is not to move can have led to this position.

    It looks at what the position shows: the piece stands on the target
    square, the start square is empty, the piece moves like that and nothing
    stands in its way, and a pawn that can be captured en passant has just
    made its double step. What the move may have captured is not known.
    """
    von, nach = zug.from_square, zug.to_square
    farbe = not board.turn
    stein = board.piece_at(nach)
    if zug.drop is not None or stein is None or stein.color != farbe or board.piece_at(von) is not None:
        return False
    vor = 1 if farbe == chess.WHITE else -1
    reihen = (chess.square_rank(nach) - chess.square_rank(von)) * vor
    linien = abs(chess.square_file(nach) - chess.square_file(von))
    start = 1 if farbe == chess.WHITE else 6
    if board.ep_square is not None:
        return stein.piece_type == chess.PAWN and nach == board.ep_square + 8 * vor and von == board.ep_square - 8 * vor
    if zug.promotion is not None:
        return (
            zug.promotion in UMWANDLUNGEN
            and stein.piece_type == zug.promotion
            and chess.square_rank(von) == start + 5 * vor
            and reihen == 1
            and linien <= 1
        )
    if stein.piece_type == chess.PAWN:
        if reihen == 2:
            return linien == 0 and chess.square_rank(von) == start and board.piece_at(von + 8 * vor) is None
        # a pawn has never stood on the row behind its own
        return reihen == 1 and linien <= 1 and (chess.square_rank(von) - start) * vor >= 0
    heimat = chess.E1 if farbe == chess.WHITE else chess.E8
    if stein.piece_type == chess.KING and von == heimat and nach in (heimat + 2, heimat - 2):
        # castling: the rook stands beside the king, and its corner is empty
        ecke = heimat + 3 if nach > von else heimat - 4
        return board.piece_at((von + nach) // 2) == chess.Piece(chess.ROOK, farbe) and board.piece_at(ecke) is None
    return _gangart_passt(stein.piece_type, von, nach) and not chess.between(von, nach) & board.occupied


class Alleingang:
    """One piece moves again and again; the other side never moves.

    After every move it is the same side's turn, and no pawn can be captured
    en passant any more. Only the piece on ``figur`` moves. All rules stay as
    they are: a king of the moving side is never left in check, and no king is
    captured.
    """

    def __init__(self, board: chess.Board, figur: chess.Square) -> None:
        stein = board.piece_at(figur)
        if stein is None or stein.color != board.turn:
            raise ValueError(f"Auf {chess.square_name(figur)} steht keine Figur der Seite am Zug.")
        self.board = board.copy(stack=False)
        self.farbe: chess.Color = board.turn
        self.figur: chess.Square = figur

    def kopie(self) -> "Alleingang":
        """Return a second one that goes its own way from here."""
        return Alleingang(self.board, self.figur)

    def zuege(self) -> List[chess.Move]:
        """Return the moves the piece may make now."""
        return [zug for zug in erlaubte_zuege(self.board) if zug.from_square == self.figur]

    def pruefe(self, zug: chess.Move) -> Urteil:
        """Judge a move. A move of another own piece gets the hint ``falsche_figur``."""
        urteil = pruefe_zug(self.board, zug)
        if urteil.grund in ("kein_stein", "falsche_farbe") or zug.from_square == self.figur:
            return urteil
        return Urteil(False, hinweis="falsche_figur", feld=zug.from_square)

    def ziehe(self, zug: chess.Move) -> None:
        """Make a move of the piece. Raises ValueError if it does not count."""
        if not self.pruefe(zug).erlaubt:
            raise ValueError(f"{zug.uci()} ist hier nicht erlaubt.")
        self._ziehe(zug)

    def _ziehe(self, zug: chess.Move) -> None:
        self.board.push(zug)
        self.board.clear_stack()
        self.board.turn = self.farbe
        self.board.ep_square = None
        self.figur = zug.to_square

    def gegner(self) -> int:
        """Return how many pieces of the other side are left."""
        return chess.popcount(self.board.occupied_co[not self.farbe])

    def schluessel(self) -> Tuple[int, ...]:
        """Return what tells two of these apart: the pieces, the castling rights and the piece."""
        board = self.board
        return (
            board.occupied_co[chess.WHITE],
            board.occupied_co[chess.BLACK],
            board.pawns,
            board.knights,
            board.bishops,
            board.rooks,
            board.queens,
            board.kings,
            board.clean_castling_rights(),
            self.figur,
        )


def kuerzeste_zugzahl(
    start: Alleingang,
    am_ziel: Callable[[Alleingang], bool],
    grenze: Optional[int] = None,
    hoechstens: Optional[int] = None,
    budget: Optional[Rechenbudget] = None,
) -> Optional[int]:
    """Return the smallest number of moves after which ``am_ziel`` holds, or None if it never does.

    With ``hoechstens`` only that many moves are tried in a row: None then
    means that it cannot be done in so few.

    Raises SucheZuGross when more than ``grenze`` positions (``SUCHGRENZE``
    if none is given) would have to be looked at, and BudgetAufgebraucht when
    ``budget`` does not have the moves to be tried.
    """
    if grenze is None:
        grenze = SUCHGRENZE
    if am_ziel(start):
        return 0
    gesehen = {start.schluessel()}
    rand = [start]
    zugzahl = 0
    while rand and (hoechstens is None or zugzahl < hoechstens):
        zugzahl += 1
        weiter = []
        for lage in rand:
            zuege = lage.zuege()
            if budget is not None:
                budget.nimm(len(zuege))
            for zug in zuege:
                neu = lage.kopie()
                neu._ziehe(zug)
                schluessel = neu.schluessel()
                if schluessel in gesehen:
                    continue
                if am_ziel(neu):
                    return zugzahl
                if len(gesehen) >= grenze:
                    raise SucheZuGross(f"Mehr als {grenze} Stellungen zu durchsuchen.")
                gesehen.add(schluessel)
                weiter.append(neu)
        rand = weiter
    return None


def am_feld(ziel: chess.Square) -> Callable[[Alleingang], bool]:
    """Return the goal "the piece stands on ``ziel``"."""
    return lambda lage: lage.figur == ziel


def alles_geschlagen(lage: Alleingang) -> bool:
    """The goal "no piece of the other side is left"."""
    return lage.gegner() == 0
