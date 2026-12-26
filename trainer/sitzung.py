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

"""One player goes through one lesson, on the board or on a display.

``Sitzung`` leads from task to task and is what a page and a board talk to. A
page sends actions (``aktion``) and draws the state (``status``); a board
reports the pieces as they stand (``stellung``). The session knows neither
PicoChess nor a clock: every call that depends on time is given the moment, in
seconds of a clock that only goes forward, and ``faellig`` says when the
session wants to be called again (``tick``).

A position of the board counts when it has rested for ``RUHE``: a rook that
stops on a5 on its way to a8 has not moved to a5.

What has to happen outside is collected in ``wirkungen``, in the order it came
up: ``("ansage", id)`` for the clock and the voice (ids of
``texte.UHRTEXTE``), and ``("verbuche", lektion, aufgabe, ergebnis, tippstufe,
fehler)`` for the progress of the player. The caller takes them out.

The state hides the solution until the task is over. All texts in it are plain
text, those of the lesson included: a page has to escape them.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

import chess

from trainer import brett, regeln, texte
from trainer.ablauf import ANTWORTEN, AUFSTELLEN, BRETT, DISPLAY, ZIEHEN, ZURUECK, Abgelehnt, Aufgabenlauf
from trainer.lektion import Aufgabe, Lektion

#: Seconds a position of the board has to rest before a move is read from it.
#: The boards themselves wait a quarter to half a second before they report.
RUHE = 0.7
#: Moments that differ by less are the same: a timer may ring a hair too early.
GENAU = 1e-6
#: The lesson is through; no task is open.
FERTIG = "fertig"
#: What a page can ask for.
AKTIONEN = ("zug", "felder", "antwort", "tipp", "loesung", "weiter", "nochmal", "aufgabe", "am_display", "gedreht")


def _feld(wert: Any) -> chess.Square:
    try:
        return chess.parse_square(wert)
    except (ValueError, TypeError, AttributeError) as grund:
        raise Abgelehnt("kein_zug") from grund


def _namen(felder: Any) -> List[str]:
    return [chess.square_name(feld) for feld in felder]


class Sitzung:
    """A player in a lesson. ``mit_brett`` tells whether an electronic board takes part."""

    def __init__(
        self,
        lektion: Lektion,
        *,
        mit_brett: bool = False,
        spieler: Optional[str] = None,
        altersstufe: Optional[str] = None,
        aufgabe: Optional[str] = None,
        verbunden: bool = True,
        jetzt: float = 0.0,
    ) -> None:
        self.lektion = lektion
        self.aufgaben: Tuple[Aufgabe, ...] = lektion.ablauf()
        if not self.aufgaben:
            raise Abgelehnt("keine_aufgabe")
        self.mit_brett = mit_brett
        self.spieler = spieler
        self.altersstufe = altersstufe
        #: False while the board is not connected; tasks then begin on the display
        self.brett_verbunden = verbunden
        #: the player sits on the other side: the pieces are read turned round
        self.gedreht = False
        #: whether the player is being asked if they sit on the other side
        self.fragt_gedreht = False
        #: the pieces for which the player has said that the side is right as it is
        self._nein_bei: Optional[chess.BaseBoard] = None
        #: the pieces as the board has reported them last
        self.steine: Optional[chess.BaseBoard] = None
        self._seit = jetzt
        self._wartet: Optional[float] = None
        #: what the pieces show of the task (``brett.GLEICH`` ...), None while the board is not looked at
        self.befund: Optional[str] = None
        #: the pieces of the last move that was judged, so that it is not judged twice
        self._beurteilt: Optional[chess.BaseBoard] = None
        #: how each task of this run ended, by its id
        self.ergebnisse: Dict[str, str] = {}
        self.wirkungen: List[Tuple[Any, ...]] = []
        self.fertig = False
        self._gebucht = False
        self.stelle = 0
        #: goes up whenever an action would mean something else than before; a page sends it along
        self.schritt = 0
        self._merkmal: Tuple[Any, ...] = ()
        self.lauf: Aufgabenlauf
        self._beginne(self._index(aufgabe) if aufgabe is not None else 0, jetzt)

    # --- from task to task

    def _index(self, kennung: Any) -> int:
        for index, aufgabe in enumerate(self.aufgaben):
            if aufgabe.id == kennung:
                return index
        raise Abgelehnt("keine_aufgabe")

    def _beginne(self, index: int, jetzt: float) -> None:
        self.stelle = index
        self.fertig = False
        self._gebucht = False
        self.fragt_gedreht = False
        self._beurteilt = None
        self.lauf = Aufgabenlauf(self.aufgaben[index], self.mit_brett and self.brett_verbunden, self.altersstufe)
        self._schau(jetzt)
        if self.lauf.zustand == AUFSTELLEN:
            self.lauf.ansagen.append("aufbauen")
        elif self.mit_brett and self.lauf.ort == DISPLAY:
            self.lauf.ansagen.append("display")
        self._nach()

    # --- the board

    def sicht(self) -> Optional[chess.BaseBoard]:
        """Return the pieces on the board as the player sees them, or None if nothing is known of them."""
        if self.steine is None:
            return None
        return brett.gedreht(self.steine) if self.gedreht else self.steine

    def soll(self) -> Optional[chess.BaseBoard]:
        """Return the position the pieces on the board should show now, or None if the board is not looked at."""
        lauf = self.lauf
        if self.fertig or lauf.ort != BRETT or lauf.zu_ende:
            return None
        if lauf.zustand == AUFSTELLEN:
            return lauf.aufgabe.brett()
        return lauf.stand.copy(stack=False)

    def stellung(self, steine: Optional[chess.BaseBoard], jetzt: float) -> None:
        """The board reports its pieces; None if nothing is known of them any more."""
        if steine is None or self.steine is None or not brett.gleich(steine, self.steine):
            self._seit = jetzt  # the same pieces reported again have rested since the first time
        self.steine = None if steine is None else steine.copy()
        self._schau(jetzt)
        self._nach()

    def verbunden(self, ist: bool, jetzt: float) -> None:
        """The board was lost or is back."""
        self.brett_verbunden = ist
        if not ist:
            self._wartet = None
        self._schau(jetzt)
        self._nach()

    def faellig(self) -> Optional[float]:
        """Return the moment at which ``tick`` has to be called, or None."""
        return self._wartet

    def tick(self, jetzt: float) -> None:
        """Time has passed."""
        if self._wartet is not None and jetzt >= self._wartet - GENAU:
            self._schau(jetzt)
            self._nach()

    def _schau(self, jetzt: float) -> None:
        """Look at the pieces on the board for what the task waits for."""
        lauf = self.lauf
        self._wartet = None
        self.fragt_gedreht = False
        sicht = self.sicht()
        self.befund = None
        if self.fertig or lauf.ort != BRETT or lauf.zu_ende or sicht is None or not self.brett_verbunden:
            lauf.zwischen = None
            return
        if lauf.zustand == AUFSTELLEN:
            ziel = lauf.aufgabe.brett()
            self.befund = brett.GLEICH if brett.gleich(sicht, ziel) else brett.UNKLAR
            if self.befund == brett.GLEICH:
                lauf.steht()
            elif self.steine != self._nein_bei and brett.gleich(brett.gedreht(sicht), ziel):
                # Seen from the other side it is right. Asked again after every change of the
                # pieces, also when the answer was yes: a wrong tap must not last for the lesson.
                self.fragt_gedreht = True
            return
        if lauf.zustand == ZURUECK and self._beurteilt is not None and brett.gleich(sicht, self._beurteilt):
            self.befund = brett.UNKLAR  # the move that did not count still stands
            return
        befund = brett.erkenne(lauf.stand, sicht)
        self.befund = befund.art
        if befund.art == brett.GLEICH:
            lauf.steht()
            return
        lauf.zwischen = texte.BRETT_SAETZE.get(befund.hinweis or "") if befund.art == brett.UNTERWEGS else None
        if befund.zug is None:
            return
        if jetzt < self._seit + RUHE - GENAU:
            self._wartet = self._seit + RUHE
            return
        # A move made straight from one that did not count needs no way back in between.
        lauf.steht()
        self._beurteilt = sicht.copy()
        try:
            lauf.ziehe(befund.zug)
        except Abgelehnt:
            self.befund = brett.UNKLAR  # nothing that can be judged: the pieces have to go back
            return
        self.befund = brett.GLEICH if lauf.zustand == ZIEHEN else brett.UNKLAR

    # --- the page

    def aktion(self, name: str, daten: Mapping[str, Any], jetzt: float) -> None:
        """Do what a page asks for. Raises Abgelehnt, and changes nothing, if that cannot be done now."""
        lauf = self.lauf
        if name == "aufgabe":
            self._beginne(self._index(daten.get("id")), jetzt)
            return
        if name == "nochmal":
            self._beginne(self.stelle, jetzt)
            return
        if self.fertig:
            raise Abgelehnt("jetzt_nicht")
        if name == "weiter":
            if not lauf.zu_ende:
                raise Abgelehnt("jetzt_nicht")
            if self.stelle + 1 < len(self.aufgaben):
                self._beginne(self.stelle + 1, jetzt)
            else:
                self.fertig = True
                lauf.ansagen.append("fertig")
                self._nach()
            return
        if name == "zug":
            if lauf.ort == BRETT and lauf.zustand in (AUFSTELLEN, ZIEHEN, ZURUECK):
                raise Abgelehnt("am_brett")
            try:
                zug = chess.Move.from_uci(daten.get("zug"))  # type: ignore[arg-type]
            except (ValueError, TypeError, AttributeError) as grund:
                raise Abgelehnt("kein_zug") from grund
            lauf.ziehe(zug)
        elif name == "felder":
            felder = daten.get("felder")
            if not isinstance(felder, (list, tuple)) or len(felder) > 64:
                raise Abgelehnt("kein_zug")
            lauf.waehle([_feld(feld) for feld in felder])
        elif name == "antwort":
            wert = daten.get("wert")
            if not isinstance(wert, bool):
                raise Abgelehnt("kein_zug")
            lauf.antworte(wert)
        elif name == "tipp":
            lauf.gib_tipp()
        elif name == "loesung":
            lauf.zeige_loesung()
        elif name == "am_display":
            lauf.am_display()
        elif name == "gedreht":
            wert = daten.get("wert")
            if not self.fragt_gedreht or not isinstance(wert, bool):
                raise Abgelehnt("jetzt_nicht")
            if wert:
                self.gedreht = not self.gedreht
                self._nein_bei = None
            else:
                self._nein_bei = None if self.steine is None else self.steine.copy()
        else:
            raise Abgelehnt("unbekannt")
        self._schau(jetzt)
        self._nach()

    def _nach(self) -> None:
        """Hand on what came up: what is to be said, and the result of a task that has just ended."""
        lauf = self.lauf
        for ansage in lauf.ansagen:
            self.wirkungen.append(("ansage", ansage))
        lauf.ansagen.clear()
        if lauf.zu_ende and not self._gebucht and lauf.ergebnis is not None:
            self._gebucht = True
            self.ergebnisse[lauf.aufgabe.id] = lauf.ergebnis
            self.wirkungen.append(("verbuche", self.lektion.id, lauf.aufgabe.id, lauf.ergebnis, lauf.tippstufe, lauf.fehler))
        merkmal = (
            id(lauf),
            self.fertig,
            lauf.zustand,
            lauf.ort,
            len(lauf.gezogen),
            len(lauf.gefunden),
            lauf.fehler,
            lauf.tipp,
            lauf.tippstufe,
            lauf.gewaehlt,
            lauf.umwandlung,
            self.fragt_gedreht,
            self.gedreht,
        )
        if merkmal != self._merkmal:
            self._merkmal = merkmal
            self.schritt += 1

    def nimm_wirkungen(self) -> List[Tuple[Any, ...]]:
        """Return what has to happen outside since the last call, and forget it."""
        wirkungen, self.wirkungen = self.wirkungen, []
        return wirkungen

    # --- what a page shows

    def kann(self) -> List[str]:
        """Return the actions that make sense now, for the buttons of a page."""
        lauf = self.lauf
        kann = ["aufgabe", "nochmal"]
        if self.fertig:
            return kann
        if lauf.zu_ende:
            return kann + ["weiter"]
        kann.append("loesung")
        if lauf.hat_tipp():
            kann.append("tipp")
        if lauf.zustand == ANTWORTEN:
            kann.append("felder" if lauf.aufgabe.art == "felder" else "antwort")
        elif lauf.ort == DISPLAY:
            kann.append("zug")
        else:
            kann.append("am_display")
        if self.fragt_gedreht:
            kann.append("gedreht")
        return kann

    def _anweisung(self) -> Optional[str]:
        """Return what the player has to do before the task can go on, as a sentence, or None."""
        lauf = self.lauf
        if self.fertig:
            return texte.sage("fertig")
        if lauf.zu_ende:
            return None
        if lauf.ort == BRETT:
            if not self.brett_verbunden:
                return texte.sage("brett_weg")
            if lauf.zustand == AUFSTELLEN:
                return texte.sage("aufstellen")
            if lauf.zustand == ZURUECK:
                return texte.sage("zurueck")
        elif self.mit_brett and not lauf.aufgabe.am_brett():
            return texte.sage("display")
        return None

    def status(self) -> Dict[str, Any]:
        """Return everything a page needs to draw the session, as data for JSON."""
        lauf = self.lauf
        aufgabe = lauf.aufgabe
        stufe = self.altersstufe
        stand = lauf.stand
        sicht, soll = self.sicht(), self.soll()
        frage: Optional[Dict[str, Any]] = None
        if self.fragt_gedreht:
            frage = {"art": "gedreht", "text": texte.sage("gedreht_zurueck" if self.gedreht else "gedreht")}
        elif lauf.umwandlung is not None:
            frage = {"art": "umwandlung", "text": texte.sage("umwandlung"), "von": chess.square_name(lauf.umwandlung[0]), "nach": chess.square_name(lauf.umwandlung[1])}
        status: Dict[str, Any] = {
            "schritt": self.schritt,
            "spieler": self.spieler,
            "lektion": {
                "id": self.lektion.id,
                "titel": self.lektion.titel,
                "einleitung": None if self.lektion.einleitung is None else self.lektion.einleitung.fuer(stufe),
                "anzahl": len(self.aufgaben),
                "stelle": self.stelle + 1,
                "aufgaben": [{"id": eine.id, "titel": eine.titel, "ergebnis": self.ergebnisse.get(eine.id)} for eine in self.aufgaben],
            },
            "aufgabe": {
                "id": aufgabe.id,
                "art": aufgabe.art,
                "titel": aufgabe.titel,
                "text": aufgabe.aufgabe.fuer(stufe),
                "ort": lauf.ort,
                "bedingung": aufgabe.bedingung,
                "alle": aufgabe.alle,
                "figur": None if aufgabe.figur is None else chess.square_name(aufgabe.figur),
                "ziel": None if aufgabe.ziel is None else chess.square_name(aufgabe.ziel),
                "zug": None if aufgabe.zug is None else aufgabe.zug.uci(),
                "letzter_zug": None if aufgabe.letzter_zug is None else aufgabe.letzter_zug.uci(),
            },
            "zustand": FERTIG if self.fertig else lauf.zustand,
            "stellung": stand.fen(en_passant="fen"),
            "am_zug": "w" if stand.turn == chess.WHITE else "b",
            "zaehler": {
                "gezogen": len(lauf.gezogen),
                "zuege": [zug.uci() for zug in lauf.gezogen],
                "gefunden": [zug.uci() for zug in lauf.gefunden],
                "gesucht": len(aufgabe.zuege) if aufgabe.alle else None,
                "geschlagen": lauf.geschlagen() if aufgabe.art == "sammeln" else None,
                "gegner": chess.popcount(aufgabe.brett().occupied_co[not aufgabe.brett().turn]) if aufgabe.art == "sammeln" else None,
                "gewaehlt": _namen(lauf.gewaehlt),
                "fehler": lauf.fehler,
            },
            "anweisung": self._anweisung(),
            "meldung": None,
            "zwischen": lauf.zwischen,
            "tipp": None,
            "tippstufe": lauf.tippstufe,
            "frage": frage,
            "ergebnis": lauf.ergebnis,
            "loesung": None,
            "erklaerung": None,
            "brett": {
                "dabei": self.mit_brett,
                "verbunden": self.brett_verbunden,
                "gedreht": self.gedreht,
                "steine": None if sicht is None else sicht.board_fen(),
                "soll": None if soll is None else soll.board_fen(),
            },
            "kann": self.kann(),
        }
        if lauf.meldung is not None:
            meldung = lauf.meldung
            status["meldung"] = {
                "art": meldung.art,
                "text": meldung.text,
                "felder": _namen(meldung.felder),
                "ursachen": _namen(meldung.ursachen),
                "zug": None if meldung.zug is None else meldung.zug.uci(),
            }
        if lauf.tipp is not None:
            status["tipp"] = {"stufe": lauf.tipp.stufe, "text": lauf.tipp.text, "felder": _namen(lauf.tipp.felder)}
        if lauf.zu_ende:
            status["loesung"] = self._loesung()
            status["erklaerung"] = aufgabe.erklaerung.fuer(stufe)
            status["zaehler"]["zuege_min"] = aufgabe.zuege_min
        return status

    def _loesung(self) -> Dict[str, Any]:
        """The solution of the task, for a page that may show it."""
        aufgabe = self.lauf.aufgabe
        loesung: Dict[str, Any] = {"felder": _namen(aufgabe.felder), "zuege": [zug.uci() for zug in aufgabe.zuege], "antwort": aufgabe.antwort}
        eigen = next((hinweis.text.fuer(self.altersstufe) for hinweis in aufgabe.hinweise if hinweis.stufe == "loesung"), None)
        loesung["text"] = eigen
        loesung["grund"] = None if aufgabe.grund is None else texte.GRUND_SAETZE[aufgabe.grund]
        loesung["markiert"] = []
        if aufgabe.art == "frage" and aufgabe.zug is not None and aufgabe.antwort is False:
            urteil = regeln.pruefe_zug(aufgabe.brett(), aufgabe.zug)
            loesung["markiert"] = _namen(([] if urteil.feld is None else [urteil.feld]) + list(urteil.ursachen))
        return loesung
