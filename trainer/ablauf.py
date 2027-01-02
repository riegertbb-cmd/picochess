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

"""A player works on one task: what counts, what is said, and how it ends.

``Aufgabenlauf`` knows neither a board nor a page. It is told what the player
has done (a move, squares, an answer, a wish for help) and keeps where the
task stands:

==============  ==========================================================
``AUFSTELLEN``  the pieces of the task are being set up on the board
``ZIEHEN``      a move is awaited (``weg``, ``sammeln``, ``zug``, ``folge``)
``ZURUECK``     the pieces on the board have to go back to ``stand`` first
``ANTWORTEN``   an answer on the display is awaited (``felder``, ``frage``)
``GELOEST``     solved; ``ergebnis`` is ``richtig`` or ``umweg``
``GEZEIGT``     the solution was shown; ``ergebnis`` is ``gezeigt`` or ``falsch``
==============  ==========================================================

A move that no rule allows counts as a mistake and is explained. An allowed
move that was not asked for costs nothing (but a move that does not mate, when
a mate was asked for, does). Help comes in steps: the idea, the piece, the
square, and at last the solution.

All texts are plain text, those of the lesson included: a page has to escape
them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import chess

from trainer import regeln, texte
from trainer.lektion import NUR_DISPLAY, TIPPSTUFEN, Aufgabe

AUFSTELLEN = "aufstellen"
ZIEHEN = "ziehen"
ZURUECK = "zurueck"
ANTWORTEN = "antworten"
GELOEST = "geloest"
GEZEIGT = "gezeigt"
#: The task is over.
ENDE = (GELOEST, GEZEIGT)

BRETT = "brett"
DISPLAY = "display"

#: Kinds of task in which one piece moves again and again.
ALLEIN = ("weg", "sammeln")
#: The steps of help a player can ask for one after the other; the last step, the solution, ends the task.
TIPPS = TIPPSTUFEN[:3]
#: Moves that may be tried to find the next step of a shortest way for a tip.
TIPP_BUDGET = 60000


class Abgelehnt(ValueError):
    """Something that cannot be done now. ``grund`` is a key of ``texte.ABSAGEN``."""

    def __init__(self, grund: str) -> None:
        super().__init__(texte.ABSAGEN[grund])
        self.grund = grund


@dataclass(frozen=True)
class Meldung:
    """What the trainer says to the last thing the player did.

    ``art`` is ``steht``, ``weiter``, ``richtig``, ``geloest``, ``umweg``,
    ``verboten``, ``nicht_gefragt``, ``schon``, ``falsch``, ``fehlen``,
    ``umwandlung`` or ``gezeigt``. ``felder`` are squares to mark, ``ursachen``
    the pieces that are the reason, ``zug`` the move that was judged.
    """

    art: str
    text: str
    felder: Tuple[chess.Square, ...] = ()
    ursachen: Tuple[chess.Square, ...] = ()
    zug: Optional[chess.Move] = None


@dataclass(frozen=True)
class Tipp:
    """One step of help. ``stufe`` is one of ``TIPPS``."""

    stufe: str
    text: str
    felder: Tuple[chess.Square, ...] = ()


class Aufgabenlauf:
    """One attempt at one task."""

    def __init__(self, aufgabe: Aufgabe, am_brett: bool = False, altersstufe: Optional[str] = None) -> None:
        self.aufgabe = aufgabe
        self.altersstufe = altersstufe
        #: where the task is solved; a task that needs the display stays there
        self.ort = BRETT if am_brett and aufgabe.am_brett() else DISPLAY
        self._brett = aufgabe.brett()
        self._lage = regeln.Alleingang(self._brett, aufgabe.figur) if aufgabe.art in ALLEIN and aufgabe.figur is not None else None
        #: moves that counted, in their order (not for a task that asks for all moves of a kind)
        self.gezogen: List[chess.Move] = []
        #: the right moves found so far in a task that asks for all of them
        self.gefunden: List[chess.Move] = []
        #: squares of the last answer to a task of the kind ``felder``
        self.gewaehlt: Tuple[chess.Square, ...] = ()
        #: the answer given to a task of the kind ``frage``
        self.gegeben: Optional[bool] = None
        self.fehler = 0
        #: the highest step of help that was used: 0 none, 4 the solution
        self.tippstufe = 0
        self.ergebnis: Optional[str] = None
        self.meldung: Optional[Meldung] = None
        self.tipp: Optional[Tipp] = None
        #: a pawn move that still needs the piece the pawn becomes
        self.umwandlung: Optional[Tuple[chess.Square, chess.Square]] = None
        #: what a step on the board still lacks, as a sentence
        self.zwischen: Optional[str] = None
        #: what is to be said aloud, keys of ``texte.UHRTEXTE``; whoever says it takes it out
        self.ansagen: List[str] = []
        self._tipp_gegeben = 0
        #: the next step of a shortest way, by the moves made so far; None where none was found
        self._schritte: Dict[Tuple[chess.Move, ...], Optional[chess.Move]] = {}
        if aufgabe.art in NUR_DISPLAY:
            self.zustand = ANTWORTEN
        elif self.ort == BRETT:
            self.zustand = AUFSTELLEN
        else:
            self.zustand = ZIEHEN

    # --- where the task stands

    @property
    def stand(self) -> chess.Board:
        """The position the task has reached. Not to be changed by the caller."""
        return self._lage.board if self._lage is not None else self._brett

    @property
    def zu_ende(self) -> bool:
        return self.zustand in ENDE

    def geschlagen(self) -> int:
        """Return how many pieces of the other side the piece has captured so far (``sammeln``)."""
        if self._lage is None:
            return 0
        return chess.popcount(self.aufgabe.brett().occupied_co[not self._lage.farbe]) - self._lage.gegner()

    # --- the board

    def steht(self) -> None:
        """The pieces on the board show what they had to show."""
        if self.zustand == AUFSTELLEN:
            self.zustand = ZIEHEN
            self._melde("steht", texte.sage("steht"))
            self.ansagen.append("steht")
        elif self.zustand == ZURUECK:
            self.zustand = ZIEHEN

    def am_display(self) -> None:
        """Go on with this task on the display, whatever the pieces on the board show."""
        if self.ort != BRETT or self.zu_ende:
            raise Abgelehnt("jetzt_nicht")
        self.ort = DISPLAY
        self.zwischen = None
        if self.zustand in (AUFSTELLEN, ZURUECK):
            self.zustand = ZIEHEN

    # --- moves

    def _pruefe(self, zug: chess.Move) -> regeln.Urteil:
        return self._lage.pruefe(zug) if self._lage is not None else regeln.pruefe_zug(self._brett, zug)

    def ziehe(self, zug: chess.Move) -> None:
        """Judge a move of the player. Raises Abgelehnt if no move is awaited or it is none."""
        if self.zustand != ZIEHEN:
            raise Abgelehnt("jetzt_nicht")
        if zug.from_square == zug.to_square:
            raise Abgelehnt("kein_zug")  # a square tapped twice is no mistake
        try:
            urteil = self._pruefe(zug)
        except ValueError as grund:
            raise Abgelehnt("kein_zug") from grund
        self.umwandlung = None
        self.zwischen = None
        if urteil.hinweis == "umwandlung_fehlt":
            self.umwandlung = (zug.from_square, zug.to_square)
            self._melde("umwandlung", texte.sage("umwandlung"), felder=(zug.to_square,))
            return
        if urteil.hinweis is not None:  # allowed in chess, but not a move of this task
            self._melde("nicht_gefragt", texte.satz(urteil), felder=() if urteil.feld is None else (urteil.feld,), zug=zug)
            self._zurueck("nicht_gefragt")
            return
        if not urteil.erlaubt:
            self.fehler += 1
            self._melde("verboten", texte.satz(urteil), felder=() if urteil.feld is None else (urteil.feld,), ursachen=urteil.ursachen, zug=zug)
            self._zurueck("verboten")
            return
        if self._lage is not None:
            self._ziehe_allein(zug)
        elif self.aufgabe.art == "folge":
            self._ziehe_folge(zug)
        else:
            self._ziehe_zug(zug)

    def _ziehe_allein(self, zug: chess.Move) -> None:
        assert self._lage is not None
        aufgabe = self.aufgabe
        self._lage.ziehe(zug)
        self._gezogen(zug)
        am_ziel = self._lage.figur == aufgabe.ziel if aufgabe.art == "weg" else self._lage.gegner() == 0
        if not am_ziel:
            self._melde("weiter", texte.sage("weiter"), zug=zug)
            self.ansagen.append("weiter")
            return
        zuege = texte.anzahl(len(self.gezogen), "Zug", "Zügen")
        if aufgabe.zuege_min is None or len(self.gezogen) <= aufgabe.zuege_min:
            self._ende(GELOEST, "richtig", "geloest", texte.sage("geloest_zuege", zuege=zuege), zug)
        else:
            kuerzer = texte.anzahl(aufgabe.zuege_min, "Zug", "Zügen")
            self._ende(GELOEST, "umweg", "umweg", texte.sage("umweg", zuege=zuege, zuege_min=kuerzer), zug)

    def _ziehe_folge(self, zug: chess.Move) -> None:
        aufgabe = self.aufgabe
        erwartet = aufgabe.zuege[len(self.gezogen)]
        if zug != erwartet:
            self._nicht_gefragt(zug, "folge", (erwartet,))
            return
        self._brett.push(zug)
        self._gezogen(zug)
        if len(self.gezogen) == len(aufgabe.zuege):
            self._ende(GELOEST, "richtig", "geloest", texte.sage("geloest"), zug)
        else:
            self._melde("weiter", texte.sage("weiter_folge", farbe=texte.FARBEN[self._brett.turn]), zug=zug)
            self.ansagen.append("richtig")

    def _ziehe_zug(self, zug: chess.Move) -> None:
        aufgabe = self.aufgabe
        if zug not in aufgabe.zuege:
            if aufgabe.bedingung == "matt":
                self.fehler += 1
            self._nicht_gefragt(zug, aufgabe.bedingung or "frei", aufgabe.zuege)
            return
        if not aufgabe.alle:
            self._brett.push(zug)
            self._gezogen(zug)
            self._ende(GELOEST, "richtig", "geloest", texte.sage("geloest"), zug)
            return
        if zug in self.gefunden:
            self._melde("schon", texte.sage("schon"), zug=zug)
            self._zurueck(None)
            return
        self.gefunden.append(zug)
        self._tipp_gegeben = min(self._tipp_gegeben, 1)
        self.tipp = None
        rest = len(aufgabe.zuege) - len(self.gefunden)
        if rest == 0:
            self._brett.push(zug)
            self._ende(GELOEST, "richtig", "geloest", texte.sage("geloest"), zug)
        else:
            self._melde("richtig", texte.sage("noch", zuege=texte.anzahl(rest, "weiteren Zug", "weitere Züge")), zug=zug)
            self._zurueck("richtig")

    def _gezogen(self, zug: chess.Move) -> None:
        self.gezogen.append(zug)
        # the idea of the task stays told; piece and square belong to the move that was just made
        self._tipp_gegeben = min(self._tipp_gegeben, 1)
        self.tipp = None

    def _nicht_gefragt(self, zug: chess.Move, was: str, gesucht: Sequence[chess.Move]) -> None:
        text = texte.sage("turm_zuerst") if self._turm_zuerst(zug, gesucht) else texte.NICHT_GEFRAGT[was]
        self._melde("nicht_gefragt", text, zug=zug)
        self._zurueck("nicht_gefragt")

    def _turm_zuerst(self, zug: chess.Move, gesucht: Sequence[chess.Move]) -> bool:
        """Tell whether the player has begun a castling that was asked for with the rook."""
        brett = self._brett
        if brett.piece_at(zug.from_square) != chess.Piece(chess.ROOK, brett.turn):
            return False
        for rochade in gesucht:
            if not brett.is_castling(rochade):
                continue
            kurz = rochade.to_square > rochade.from_square
            ecke = rochade.from_square + 3 if kurz else rochade.from_square - 4
            if zug.from_square == ecke and zug.to_square == (rochade.from_square + rochade.to_square) // 2:
                return True
        return False

    def _zurueck(self, ansage: Optional[str]) -> None:
        """The move does not stay. On the board the player has to take it back by hand."""
        if ansage is not None:
            self.ansagen.append(ansage)
        if self.ort == BRETT:
            self.zustand = ZURUECK
            self.ansagen.append("zurueck")

    # --- answers on the display

    def waehle(self, felder: Iterable[chess.Square]) -> None:
        """Judge the squares the player names for a task of the kind ``felder``."""
        aufgabe = self.aufgabe
        if self.zustand != ANTWORTEN or aufgabe.art != "felder" or aufgabe.figur is None:
            raise Abgelehnt("jetzt_nicht")
        gewaehlt = sorted(set(felder))
        if any(not 0 <= feld < 64 for feld in gewaehlt):
            raise Abgelehnt("kein_zug")
        richtig = set(aufgabe.felder)
        falsch = tuple(feld for feld in gewaehlt if feld not in richtig)
        self.gewaehlt = tuple(gewaehlt)
        if falsch:
            self.fehler += 1
            text = texte.sage("felder_falsch")
            if len(falsch) == 1:
                urteil = regeln.pruefe_zug(self._brett, chess.Move(aufgabe.figur, falsch[0]))
                if not urteil.erlaubt and urteil.hinweis is None:
                    text = texte.sage("ein_feld_falsch", grund=texte.satz(urteil))
            self._melde("falsch", text, felder=falsch)
            self.ansagen.append("falsch")
        elif len(gewaehlt) < len(richtig):
            fehlen = len(richtig) - len(gewaehlt)
            satz = "Es fehlt noch 1 Feld" if fehlen == 1 else f"Es fehlen noch {fehlen} Felder"
            self._melde("fehlen", texte.sage("fehlen", felder=satz))
        else:
            self._ende(GELOEST, "richtig", "geloest", texte.sage("geloest"))

    def antworte(self, wert: bool) -> None:
        """Judge the answer to a task of the kind ``frage``. A wrong one ends the task: there are only two."""
        if self.zustand != ANTWORTEN or self.aufgabe.art != "frage":
            raise Abgelehnt("jetzt_nicht")
        self.gegeben = bool(wert)
        if self.gegeben == self.aufgabe.antwort:
            self._ende(GELOEST, "richtig", "geloest", texte.sage("antwort_richtig"))
        else:
            self.fehler += 1
            self._ende(GEZEIGT, "falsch", "falsch", texte.sage("antwort_falsch"))

    # --- help

    def zeige_loesung(self) -> None:
        """The player gives up and is shown the solution."""
        if self.zu_ende:
            raise Abgelehnt("jetzt_nicht")
        self.tippstufe = len(TIPPSTUFEN)
        self._ende(GEZEIGT, "gezeigt", "gezeigt", texte.sage("gezeigt"))

    def hat_tipp(self) -> bool:
        """Tell whether another step of help is left before the solution.

        This never calculates, so that it can be asked for every picture of a
        page: where only a search can tell, the answer is yes.
        """
        if self.zu_ende:
            return False
        for nummer, stufe in enumerate(TIPPS, start=1):
            if nummer <= self._tipp_gegeben:
                continue
            if stufe == "feld" and self._lage is not None and self._schritt_bekannt() is None:
                return True
            if self._tipp(stufe) is not None:
                return True
        return False

    def rechne_vor(self) -> Optional[Callable[[], None]]:
        """Return what has to be calculated before the next help can be given, or None if nothing has to.

        The search for the next step of a shortest way can take a moment. The
        job works on a copy and may run in another thread; ``gib_tipp`` finds
        its result. Without it ``gib_tipp`` calculates itself.
        """
        if self.zu_ende or self._lage is None or self._schritt_bekannt() is not None:
            return None
        schluessel, lage, aufgabe, schritte = tuple(self.gezogen), self._lage.kopie(), self.aufgabe, self._schritte

        def suche() -> None:
            schritte[schluessel] = _suche_schritt(lage, aufgabe)

        return suche

    def gib_tipp(self) -> None:
        """Give the next step of help. Raises Abgelehnt if none is left."""
        if self.zu_ende:
            raise Abgelehnt("jetzt_nicht")
        tipp = self._naechster_tipp()
        if tipp is None:
            raise Abgelehnt("jetzt_nicht")
        self.tipp = tipp
        self._tipp_gegeben = TIPPSTUFEN.index(tipp.stufe) + 1
        self.tippstufe = max(self.tippstufe, self._tipp_gegeben)

    def _naechster_tipp(self) -> Optional[Tipp]:
        if self.zu_ende:
            return None
        for nummer, stufe in enumerate(TIPPS, start=1):
            if nummer <= self._tipp_gegeben:
                continue
            tipp = self._tipp(stufe)
            if tipp is not None:
                return tipp
        return None

    def _tipp(self, stufe: str) -> Optional[Tipp]:
        """Return the help of one step: what the author wrote, or what can be said from the solution."""
        aufgabe = self.aufgabe
        eigen = next((hinweis.text.fuer(self.altersstufe) for hinweis in aufgabe.hinweise if hinweis.stufe == stufe), None)
        if stufe == "idee":
            return None if eigen is None else Tipp(stufe, eigen)
        if aufgabe.art in NUR_DISPLAY:
            return None  # piece and square would be the answer itself
        if self._lage is not None:
            if stufe == "figur":
                return None  # the task has named the piece
            schritt = self._naechster_schritt()
            if schritt is None:
                return None
            feld = schritt.to_square
            return Tipp(stufe, eigen or texte.sage("tipp_naechster", feld=chess.square_name(feld)), (feld,))
        gesucht = self._gesuchter_zug()
        if gesucht is None:
            return None
        if stufe == "figur":
            art = self._brett.piece_type_at(gesucht.from_square)
            if art is None:
                return None
            return Tipp(stufe, eigen or texte.sage("tipp_figur", figur=texte.MIT_FIGUR[art]))
        feld = gesucht.from_square
        return Tipp(stufe, eigen or texte.sage("tipp_feld", feld=chess.square_name(feld)), (feld,))

    def _gesuchter_zug(self) -> Optional[chess.Move]:
        """Return a move that is asked for now and not found yet."""
        aufgabe = self.aufgabe
        if aufgabe.art == "folge":
            return aufgabe.zuege[len(self.gezogen)] if len(self.gezogen) < len(aufgabe.zuege) else None
        return next((zug for zug in aufgabe.zuege if zug not in self.gefunden), None)

    def _schritt_bekannt(self) -> Optional[Tuple[Optional[chess.Move]]]:
        """Return the next step of a shortest way in a tuple if it is known without a search, else None."""
        aufgabe = self.aufgabe
        bisher = len(self.gezogen)
        if tuple(self.gezogen) == aufgabe.zuege[:bisher] and bisher < len(aufgabe.zuege):
            return (aufgabe.zuege[bisher],)  # still on the way the lesson itself shows
        schluessel = tuple(self.gezogen)
        return (self._schritte[schluessel],) if schluessel in self._schritte else None

    def _naechster_schritt(self) -> Optional[chess.Move]:
        """Return the first move of a shortest way from here to the goal of the task, if one is found."""
        assert self._lage is not None
        bekannt = self._schritt_bekannt()
        if bekannt is None:
            self._schritte[tuple(self.gezogen)] = _suche_schritt(self._lage, self.aufgabe)
            bekannt = self._schritt_bekannt()
            assert bekannt is not None
        return bekannt[0]

    # --- inside

    def _melde(
        self,
        art: str,
        text: str,
        felder: Tuple[chess.Square, ...] = (),
        ursachen: Tuple[chess.Square, ...] = (),
        zug: Optional[chess.Move] = None,
    ) -> None:
        self.meldung = Meldung(art, text, felder, ursachen, zug)

    def _ende(self, zustand: str, ergebnis: str, art: str, text: str, zug: Optional[chess.Move] = None) -> None:
        """The task is over. ``art`` is the kind of the last message; all but ``gezeigt`` are said aloud too."""
        self.zustand = zustand
        self.ergebnis = ergebnis
        self.tipp = None
        self.umwandlung = None
        self.zwischen = None
        self._melde(art, text, zug=zug)
        if art != "gezeigt":
            self.ansagen.append(art)


def _suche_schritt(lage: regeln.Alleingang, aufgabe: Aufgabe) -> Optional[chess.Move]:
    """Find the first move of a shortest way from ``lage`` to the goal of the task. ``lage`` is not changed."""
    am_ziel: Callable[[regeln.Alleingang], bool]
    if aufgabe.art == "weg" and aufgabe.ziel is not None:
        am_ziel = regeln.am_feld(aufgabe.ziel)
    else:
        am_ziel = regeln.alles_geschlagen
    budget = regeln.Rechenbudget(TIPP_BUDGET)
    bester: Optional[Tuple[int, chess.Move]] = None
    try:
        for zug in lage.zuege():
            weiter = lage.kopie()
            weiter.ziehe(zug)
            rest = regeln.kuerzeste_zugzahl(weiter, am_ziel, budget=budget)
            if rest is not None and (bester is None or rest < bester[0]):
                bester = (rest, zug)
    except regeln.SucheZuGross:
        return None  # no tip is better than one that leads astray
    return None if bester is None else bester[1]
