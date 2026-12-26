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

"""Read the lesson files and check them before anybody is taught from them.

A lesson is one JSON file of the folder ``lektionen/``. Its form is described
by ``lektion-v1.schema.json``. Beyond the form, every task is calculated when
it is read: the squares, the moves, the smallest number of moves and the
reason of a forbidden move in the file have to be what ``regeln`` finds. A
file with a mistake is left out as a whole, the others are read all the same.

    python -m trainer.lektion [folder]    read the folder and say what is wrong
"""

from __future__ import annotations

import codecs
import dataclasses
import json
import logging
import math
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import chess

from trainer import regeln, schema

logger = logging.getLogger(__name__)

FORMAT = "picochess-lektion"
VERSION = 1
#: The lessons that come with the program.
ORDNER = Path(__file__).resolve().parent.parent / "lektionen"
SCHEMADATEI = Path(__file__).resolve().with_name("lektion-v1.schema.json")
#: A position with more pieces than this is solved on the display, never on the board.
BRETT_GRENZE = 8
#: A lesson file is small; anything larger is not read at all.
MAX_BYTES = 1024 * 1024
#: Objects and lists inside one another in a file; a lesson needs five.
MAX_TIEFE = 16
#: What is said about one file; a broken file must not fill the log.
MAX_MELDUNGEN = 20
#: Moves that may be tried to check one file (see ``regeln.Rechenbudget``).
#: The lessons of the program need less than two thousand each; a queen that
#: collects six pawns needs some tens of thousands.
RECHENBUDGET = 250000
#: What all files of a folder together may cost. A file is begun as long as
#: something is left, so the most is this and one file more.
ORDNERBUDGET = 10 * RECHENBUDGET
#: What else bounds the reading of a folder, however it was made. Entries of
#: the folder that are looked at, lesson files that are read (the first ones in
#: the order of their names), bytes of all of them together, and seconds, for
#: all files and for each one. Time is looked at while a file is checked, not
#: while it is read and its form is looked at: that takes up to a few seconds
#: for the largest file on a slow computer and can come on top.
MAX_EINTRAEGE = 5000
MAX_DATEIEN = 200
ORDNER_BYTES = 8 * MAX_BYTES
ORDNER_SEKUNDEN = 30.0
DATEI_SEKUNDEN = 3.0
#: The lessons that come with the program. They are read first and do not count
#: towards what a folder may cost, so that no other file can push them out.
#: Each has the limits of a file all the same. A test holds this list equal to
#: the folder ``lektionen/``.
MITGELIEFERT = ("p1-turm.json", "p2-springer.json", "p3-schach-abwehren.json", "p4-rochade.json", "p5-en-passant.json")
#: The longest message about a file; what a message quotes from the file can be long.
MAX_ZEICHEN = 300
#: Characters no text of a lesson has: control characters other than the line
#: break, and halves of a character that cannot be written to a file or a page.
_KEIN_TEXT = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]")
DATEINAME = re.compile(r"[a-z0-9-]+\.json\Z")

ARTEN = ("felder", "weg", "sammeln", "zug", "frage", "folge")
#: Kinds of task that are answered on the display, whatever the position.
NUR_DISPLAY = ("felder", "frage")
TIPPSTUFEN = ("idee", "figur", "feld", "loesung")
ALTERSSTUFEN = ("kinder", "jugendliche", "erwachsene")

#: What the page tells the player; the details go to the log.
SATZ_VERSION = "Diese Lektion braucht eine neuere Programmversion."


class _ZeitAbgelaufen(regeln.BudgetAufgebraucht):
    """The time for reading a folder is over."""


class _BudgetMitFrist(regeln.Rechenbudget):
    """A budget of moves that also ends at a moment of ``time.monotonic()``."""

    def __init__(self, zuege: int, ende: float) -> None:
        super().__init__(zuege)
        self.ende = ende

    def nimm(self, zuege: int = 1) -> None:
        if time.monotonic() >= self.ende:
            raise _ZeitAbgelaufen("Die Zeit zum Prüfen ist abgelaufen.")
        super().nimm(zuege)


def _zeigbar(text: str) -> str:
    """Return a text as one line that can be written anywhere: the name of a file need not be text."""
    return _KEIN_TEXT.sub("?", text).replace("\n", " ")


class LektionsFehler(Exception):
    """A lesson cannot be used.

    ``art`` says what kind of trouble it is: ``datei`` (cannot be read),
    ``version`` (made for a later program), ``form`` (does not fit the
    schema), ``inhalt`` (a task is wrong), ``doppelt`` (an id is taken),
    ``aufwand`` (the files before it used up what a folder may cost) or
    ``programm`` (the program's own schema is missing or broken).

    The messages go into the log and on a page, and they quote the file. So
    there are at most ``MAX_MELDUNGEN`` of them, each one line of at most
    ``MAX_ZEICHEN`` characters.
    """

    def __init__(self, art: str, meldungen: Sequence[str]) -> None:
        if len(meldungen) > MAX_MELDUNGEN:
            meldungen = list(meldungen[:MAX_MELDUNGEN]) + ["Weitere Meldungen zu dieser Datei sind weggelassen."]
        meldungen = [_zeigbar(meldung if len(meldung) <= MAX_ZEICHEN else meldung[: MAX_ZEICHEN - 2] + " …") for meldung in meldungen]
        super().__init__("; ".join(meldungen))
        self.art = art
        self.meldungen = tuple(meldungen)


@dataclass(frozen=True)
class Ladefehler:
    """A file that was left out, and why."""

    datei: str
    art: str
    meldungen: Tuple[str, ...]


@dataclass(frozen=True)
class Text:
    """A text of a lesson, with wordings for an age group where the author wrote them."""

    standard: str
    kinder: Optional[str] = None
    jugendliche: Optional[str] = None
    erwachsene: Optional[str] = None

    def fuer(self, stufe: Optional[str] = None) -> str:
        """Return the wording for an age group, or the standard one."""
        if stufe in ALTERSSTUFEN:
            return getattr(self, stufe) or self.standard
        return self.standard

    @staticmethod
    def aus(wert: Union[str, Dict[str, str]]) -> "Text":
        return Text(wert) if isinstance(wert, str) else Text(**wert)


@dataclass(frozen=True)
class Werk:
    """A book or collection that tasks of a lesson come from."""

    schluessel: str
    werk: str
    auflage: Optional[str] = None
    jahr: Optional[int] = None
    lizenz: Optional[str] = None
    adresse: Optional[str] = None


@dataclass(frozen=True)
class Quelle:
    """Where a task comes from."""

    herkunft: str
    werk: Optional[str] = None
    seite: Optional[int] = None
    lichess_id: Optional[str] = None
    wertung: Optional[int] = None


@dataclass(frozen=True)
class Hinweis:
    """A tip the author wrote for one step of help."""

    stufe: str
    text: Text


@dataclass(frozen=True)
class Aufgabe:
    """One task. The solution is in ``felder``, ``zuege`` or ``antwort``, depending on ``art``."""

    id: str
    art: str
    titel: str
    fen: str
    aufgabe: Text
    erklaerung: Text
    quelle: Quelle
    #: solution of ``felder``
    felder: Tuple[chess.Square, ...] = ()
    #: solution of ``weg``, ``sammeln`` and ``folge`` (moves in their order) and of ``zug`` (all right moves)
    zuege: Tuple[chess.Move, ...] = ()
    #: solution of ``frage``
    antwort: Optional[bool] = None
    figur: Optional[chess.Square] = None
    ziel: Optional[chess.Square] = None
    zuege_min: Optional[int] = None
    bedingung: Optional[str] = None
    alle: bool = False
    zug: Optional[chess.Move] = None
    #: for a ``frage`` with the answer no: why the move is forbidden (calculated if the file does not say)
    grund: Optional[str] = None
    letzter_zug: Optional[chess.Move] = None
    hinweise: Tuple[Hinweis, ...] = ()
    ort: str = "auto"
    themen: Tuple[str, ...] = ()
    schwierigkeit: Optional[int] = None
    notiz: Optional[str] = None
    reserve: bool = False
    _brett: chess.Board = field(init=False, compare=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_brett", chess.Board(self.fen))

    def brett(self) -> chess.Board:
        """Return the start position, as a board of the caller's own.

        Go on from this board and its copies, not from a FEN written by
        python-chess: that leaves out an en passant square which cannot be
        used, and the task may be about just that square.
        """
        return self._brett.copy(stack=False)

    def steine(self) -> int:
        """Return how many pieces the start position has."""
        return chess.popcount(self._brett.occupied)

    def am_brett(self, grenze: int = BRETT_GRENZE) -> bool:
        """Tell whether the task is set up and solved on the board when there is one."""
        return self.ort == "auto" and self.art not in NUR_DISPLAY and self.steine() <= grenze


@dataclass(frozen=True)
class Lektion:
    """A lesson: its head and its tasks in the order they are given."""

    id: str
    titel: str
    reihenfolge: int
    lizenz: str
    urheber: str
    aufgaben: Tuple[Aufgabe, ...]
    quellen: Tuple[Werk, ...] = ()
    einleitung: Optional[Text] = None
    datei: str = ""

    def aufgabe(self, kennung: str) -> Aufgabe:
        """Return the task with this id. Raises KeyError if there is none."""
        for aufgabe in self.aufgaben:
            if aufgabe.id == kennung:
                return aufgabe
        raise KeyError(kennung)

    def ablauf(self) -> Tuple[Aufgabe, ...]:
        """Return the tasks a player is given, without those kept in reserve."""
        return tuple(aufgabe for aufgabe in self.aufgaben if not aufgabe.reserve)


# --- the form


_schema_gelesen: Optional[Dict[str, Any]] = None


def lies_schema() -> Dict[str, Any]:
    """Return the schema of the lesson files. Raises LektionsFehler(``programm``) if it is missing or broken."""
    global _schema_gelesen
    if _schema_gelesen is None:
        try:
            gelesen = json.loads(SCHEMADATEI.read_text(encoding="utf-8"))
            schema.pruefe_schema(gelesen)
        except (OSError, ValueError, schema.SchemaFehler) as fehler:
            raise LektionsFehler("programm", [f"Das Schema der Lektionen ist nicht zu gebrauchen: {fehler}"]) from fehler
        _schema_gelesen = gelesen
    return _schema_gelesen


def _keine_doppelten(paare: List[Tuple[str, Any]]) -> Dict[str, Any]:
    objekt: Dict[str, Any] = {}
    for name, wert in paare:
        if name in objekt:
            raise ValueError(f"Das Feld {name!r} steht doppelt in einem Objekt.")
        objekt[name] = wert
    return objekt


def _keine_konstante(wort: str) -> Any:
    raise ValueError(f"{wort} ist in einer Lektion keine Zahl.")


def _endliche_zahl(wort: str) -> float:
    zahl = float(wort)
    if not math.isfinite(zahl):
        raise ValueError(f"Die Zahl {wort} ist zu groß.")
    return zahl


def _pruefe_baum(daten: Any) -> None:
    """Refuse data that are nested too deep or have a text that is none. Raises LektionsFehler(``datei``)."""
    offen = [(daten, 1)]
    while offen:
        wert, tiefe = offen.pop()
        if isinstance(wert, str):
            if _KEIN_TEXT.search(wert):
                raise LektionsFehler("datei", ["Ein Text der Datei enthält Steuerzeichen oder ein unvollständiges Zeichen."])
        elif isinstance(wert, (dict, list)):
            if tiefe > MAX_TIEFE:
                raise LektionsFehler("datei", ["Die Datei ist zu tief verschachtelt."])
            if isinstance(wert, dict):
                offen += [(name, tiefe) for name in wert]
            offen += [(teil, tiefe + 1) for teil in (wert.values() if isinstance(wert, dict) else wert)]


def lies_json(roh: bytes) -> Any:
    """Turn the bytes of a file into data. Raises LektionsFehler(``datei``)."""
    if len(roh) > MAX_BYTES:
        raise LektionsFehler("datei", [f"Die Datei ist größer als {MAX_BYTES} Bytes."])
    if roh.startswith(codecs.BOM_UTF8):
        raise LektionsFehler("datei", ["Die Datei beginnt mit einer BOM; verlangt ist UTF-8 ohne BOM."])
    try:
        text = roh.decode("utf-8")
    except UnicodeDecodeError as fehler:
        raise LektionsFehler("datei", [f"Die Datei ist kein UTF-8: {fehler}"]) from fehler
    try:
        daten = json.loads(text, object_pairs_hook=_keine_doppelten, parse_constant=_keine_konstante, parse_float=_endliche_zahl)
    except RecursionError as fehler:
        raise LektionsFehler("datei", ["Die Datei ist zu tief verschachtelt."]) from fehler
    except ValueError as fehler:
        raise LektionsFehler("datei", [f"Die Datei ist kein JSON: {fehler}"]) from fehler
    _pruefe_baum(daten)
    return daten


def pruefe_form(daten: Any) -> None:
    """Raise LektionsFehler if the data are not a lesson of a version this program reads."""
    if isinstance(daten, dict) and daten.get("format") == FORMAT:
        version = daten.get("version")
        if isinstance(version, (int, float)) and not isinstance(version, bool) and version > VERSION:
            raise LektionsFehler("version", [SATZ_VERSION])
    _pruefe_baum(daten)
    fehler = schema.pruefe(daten, lies_schema(), genug=MAX_MELDUNGEN + 1)
    if fehler:
        raise LektionsFehler("form", fehler)


# --- from data to lesson


def _zug(wort: str, wo: str, fehler: List[str]) -> Optional[chess.Move]:
    try:
        return chess.Move.from_uci(wort)
    except ValueError:
        fehler.append(f"{wo}: {wort!r} ist kein Zug.")
        return None


def _zahl(wert: Any) -> Optional[int]:
    return None if wert is None else int(wert)


def _baue_aufgabe(daten: Dict[str, Any], fehler: List[str]) -> Optional[Aufgabe]:
    """Make a task from data that fit the schema; None, with the trouble added to ``fehler``, if a word in it means nothing."""
    kennung = daten["id"]
    vorher = len(fehler)
    try:
        chess.Board(daten["fen"])
    except ValueError as grund:
        fehler.append(f"{kennung}: Die Stellung lässt sich nicht lesen: {grund}")
    art = daten["art"]
    loesung = daten["loesung"]
    felder: Tuple[chess.Square, ...] = ()
    zuege: List[Optional[chess.Move]] = []
    if art == "felder":
        felder = tuple(chess.parse_square(feld) for feld in loesung)
    elif art != "frage":
        zuege = [_zug(wort, f"{kennung}: loesung", fehler) for wort in loesung]
    zug = _zug(daten["zug"], f"{kennung}: zug", fehler) if "zug" in daten else None
    letzter = _zug(daten["letzter_zug"], f"{kennung}: letzter_zug", fehler) if "letzter_zug" in daten else None
    if len(fehler) > vorher:
        return None
    quelle = daten["quelle"]
    return Aufgabe(
        id=kennung,
        art=art,
        titel=daten["titel"],
        fen=daten["fen"],
        aufgabe=Text.aus(daten["aufgabe"]),
        erklaerung=Text.aus(daten["erklaerung"]),
        quelle=Quelle(
            herkunft=quelle["herkunft"],
            werk=quelle.get("werk"),
            seite=_zahl(quelle.get("seite")),
            lichess_id=quelle.get("lichess_id"),
            wertung=_zahl(quelle.get("wertung")),
        ),
        felder=felder,
        zuege=tuple(zug_ for zug_ in zuege if zug_ is not None),
        antwort=loesung if art == "frage" else None,
        figur=chess.parse_square(daten["figur"]) if "figur" in daten else None,
        ziel=chess.parse_square(daten["ziel"]) if "ziel" in daten else None,
        zuege_min=_zahl(daten.get("zuege_min")),
        bedingung=daten.get("bedingung"),
        alle=daten.get("alle", False),
        zug=zug,
        grund=daten.get("grund"),
        letzter_zug=letzter,
        hinweise=tuple(Hinweis(hinweis["stufe"], Text.aus(hinweis["text"])) for hinweis in daten.get("hinweise", ())),
        ort=daten.get("ort", "auto"),
        themen=tuple(daten.get("themen", ())),
        schwierigkeit=_zahl(daten.get("schwierigkeit")),
        notiz=daten.get("notiz"),
        reserve=daten.get("reserve", False),
    )


def _namen(felder: Any) -> str:
    return ", ".join(chess.square_name(feld) for feld in sorted(felder)) or "keine"


def _zugnamen(zuege: Any) -> str:
    return ", ".join(sorted(zug.uci() for zug in zuege)) or "keine"


def _zaehlt(pruefe: Callable[[chess.Move], regeln.Urteil], zug: chess.Move, was: str, fehler: List[str]) -> bool:
    """Tell whether a move of a solution counts; if not, add the reason to ``fehler``. ``was`` names the move, with ``{}`` in its place."""
    try:
        urteil = pruefe(zug)
    except ValueError as grund:
        fehler.append(f"{was.format(zug.uci())} ist kein Zug: {grund}")
        return False
    if not urteil.erlaubt:
        fehler.append(f"{was.format(zug.uci())} ist nicht erlaubt ({urteil.grund or urteil.hinweis}).")
    return urteil.erlaubt


def pruefe_aufgabe(aufgabe: Aufgabe, budget: Optional[regeln.Rechenbudget] = None) -> List[str]:
    """Calculate a task and return what in it is not true; nothing if all is.

    Raises regeln.BudgetAufgebraucht when that takes more moves than
    ``budget`` has (``RECHENBUDGET`` if none is given).
    """
    if budget is None:
        budget = regeln.Rechenbudget(RECHENBUDGET)
    fehler: List[str] = []
    brett = aufgabe.brett()
    fehler += regeln.pruefe_stellung(brett)
    if fehler:
        return fehler

    if aufgabe.figur is not None and brett.color_at(aufgabe.figur) != brett.turn:
        return [f"Auf {chess.square_name(aufgabe.figur)} (figur) steht keine Figur der Seite am Zug."]

    if aufgabe.art == "felder":
        assert aufgabe.figur is not None
        berechnet = set(regeln.zielfelder(brett, aufgabe.figur))
        genannt = set(aufgabe.felder)
        if berechnet != genannt:
            fehler.append(f"Die Felder stimmen nicht: es fehlen {_namen(berechnet - genannt)}, zu viel sind {_namen(genannt - berechnet)}.")
    elif aufgabe.art in ("weg", "sammeln"):
        fehler += _pruefe_alleingang(aufgabe, brett, budget)
    elif aufgabe.art == "zug":
        fehler += _pruefe_zug(aufgabe, brett, budget)
    elif aufgabe.art == "frage":
        fehler += _pruefe_frage(aufgabe, brett)
    else:
        for nummer, zug in enumerate(aufgabe.zuege, 1):
            budget.nimm()
            if not _zaehlt(lambda zug: regeln.pruefe_zug(brett, zug), zug, f"Zug {nummer} der Folge, {{}},", fehler):
                break
            brett.push(zug)

    brett = aufgabe.brett()
    letzter = aufgabe.letzter_zug
    if letzter is not None and not regeln.kann_letzter_zug_sein(brett, letzter):
        fehler.append(f"letzter_zug {letzter.uci()} kann nicht zu dieser Stellung geführt haben.")
    stufen = [hinweis.stufe for hinweis in aufgabe.hinweise]
    if len(set(stufen)) != len(stufen):
        fehler.append("Eine Tippstufe steht doppelt in hinweise.")
    if aufgabe.art in NUR_DISPLAY and set(stufen) - {"idee", "loesung"}:
        fehler.append(f"Bei der Art {aufgabe.art} gibt es nur die Tippstufen idee und loesung.")
    return fehler


def _pruefe_alleingang(aufgabe: Aufgabe, brett: chess.Board, budget: regeln.Rechenbudget) -> List[str]:
    """Check a task in which one piece moves alone.

    The solution of the file shows that its number of moves is enough. Only
    then a search looks whether fewer are enough too, and never further than
    that: a wrong or hostile task costs no search.
    """
    assert aufgabe.figur is not None and aufgabe.zuege_min is not None
    start = regeln.Alleingang(brett, aufgabe.figur)
    if aufgabe.art == "weg":
        assert aufgabe.ziel is not None
        am_ziel = regeln.am_feld(aufgabe.ziel)
        ziel = f"das Feld {chess.square_name(aufgabe.ziel)}"
    else:
        am_ziel = regeln.alles_geschlagen
        ziel = "ein leeres Brett der Gegenseite"
        if brett.kings & brett.occupied_co[not brett.turn]:
            return ["Bei sammeln darf die Gegenseite keinen König haben: er wird nie geschlagen."]
    if am_ziel(start):
        return ["Die Aufgabe ist schon am Anfang gelöst."]

    fehler: List[str] = []
    lage = start.kopie()
    for nummer, zug in enumerate(aufgabe.zuege, 1):
        budget.nimm()
        if not _zaehlt(lage.pruefe, zug, f"Zug {nummer} der Lösung, {{}},", fehler):
            break
        lage._ziehe(zug)
        if am_ziel(lage) and nummer < len(aufgabe.zuege):
            fehler.append(f"Die Lösung ist schon nach {nummer} Zügen am Ziel und zieht dann weiter.")
            break
    else:
        if not am_ziel(lage):
            fehler.append(f"Die Lösung erreicht {ziel} nicht.")
    if len(aufgabe.zuege) != aufgabe.zuege_min:
        fehler.append(f"Die Lösung hat {len(aufgabe.zuege)} Züge, zuege_min nennt {aufgabe.zuege_min}.")
    if fehler:
        return fehler
    try:
        kuerzer = regeln.kuerzeste_zugzahl(start, am_ziel, hoechstens=aufgabe.zuege_min - 1, budget=budget)
    except regeln.BudgetAufgebraucht:
        raise
    except regeln.SucheZuGross:
        return ["zuege_min lässt sich nicht nachrechnen: Die Suche wird zu groß."]
    if kuerzer is not None:
        fehler.append(f"zuege_min ist {aufgabe.zuege_min}, es geht aber in {kuerzer} Zügen.")
    return fehler


def _pruefe_zug(aufgabe: Aufgabe, brett: chess.Board, budget: regeln.Rechenbudget) -> List[str]:
    assert aufgabe.bedingung is not None
    fehler: List[str] = []
    for zug in aufgabe.zuege:
        budget.nimm()  # one by one: the time is looked at between them
        _zaehlt(lambda zug: regeln.pruefe_zug(brett, zug), zug, "Der Lösungszug {}", fehler)
    if aufgabe.alle and len(aufgabe.zuege) < 2:
        fehler.append("alle verlangt mindestens zwei Lösungszüge.")
    if fehler or aufgabe.bedingung == "frei":
        return fehler
    try:
        berechnet = set(regeln.zuege_mit_bedingung(brett, aufgabe.bedingung))
    except ValueError as grund:
        return [f"Die Bedingung {aufgabe.bedingung} passt nicht zur Stellung: {grund}"]
    genannt = set(aufgabe.zuege)
    if berechnet != genannt:
        fehler.append(
            f"Die Lösung ist nicht die Menge aller Züge mit der Bedingung {aufgabe.bedingung}: "
            f"es fehlen {_zugnamen(berechnet - genannt)}, zu viel sind {_zugnamen(genannt - berechnet)}."
        )
    return fehler


def _pruefe_frage(aufgabe: Aufgabe, brett: chess.Board) -> List[str]:
    assert aufgabe.zug is not None
    try:
        urteil = regeln.pruefe_zug(brett, aufgabe.zug)
    except ValueError as grund:
        return [f"Der gefragte Zug ist kein Zug: {grund}"]
    if urteil.hinweis is not None:
        return [f"Der gefragte Zug {aufgabe.zug.uci()} muss die Figur nennen, in die sich der Bauer umwandelt."]
    fehler: List[str] = []
    if urteil.erlaubt != aufgabe.antwort:
        antwort = "erlaubt" if urteil.erlaubt else f"nicht erlaubt ({urteil.grund})"
        fehler.append(f"Die Antwort stimmt nicht: {aufgabe.zug.uci()} ist {antwort}.")
    elif aufgabe.grund is not None and aufgabe.grund != urteil.grund:
        fehler.append(f"Der Grund stimmt nicht: genannt ist {aufgabe.grund}, es ist {urteil.grund}.")
    return fehler


def lies_lektion(daten: Any, datei: str = "", budget: Optional[regeln.Rechenbudget] = None) -> Lektion:
    """Make a lesson from the data of a file. Raises LektionsFehler if form or content are wrong.

    Checking the tasks tries at most as many moves as ``budget`` has
    (``RECHENBUDGET`` if none is given); a file that needs more is no lesson.
    """
    pruefe_form(daten)
    if budget is None:
        budget = regeln.Rechenbudget(RECHENBUDGET)
    erlaubt = budget.rest
    fehler: List[str] = []
    quellen = tuple(
        Werk(schluessel, werk["werk"], werk.get("auflage"), _zahl(werk.get("jahr")), werk.get("lizenz"), werk.get("adresse"))
        for schluessel, werk in daten["quellen"].items()
    )
    aufgaben: List[Aufgabe] = []
    kennungen = set()
    for roh in daten["aufgaben"]:
        if len(fehler) > MAX_MELDUNGEN:
            break
        kennung = roh["id"]
        if kennung in kennungen:
            fehler.append(f"{kennung}: Diese Kennung steht doppelt in der Datei.")
            continue
        kennungen.add(kennung)
        aufgabe = _baue_aufgabe(roh, fehler)
        if aufgabe is None:
            continue
        try:
            budget.nimm(0)  # not every kind of task tries a move, but each one takes time
            meldungen = pruefe_aufgabe(aufgabe, budget)
        except _ZeitAbgelaufen as grund:
            raise LektionsFehler("aufwand", [f"{kennung}: {grund}"]) from grund
        except regeln.BudgetAufgebraucht:
            fehler.append(f"{kennung}: Die Lektion ist zu aufwendig zu prüfen: mehr als {erlaubt} Züge wären auszuprobieren.")
            break
        if aufgabe.quelle.werk is not None and aufgabe.quelle.werk not in daten["quellen"]:
            meldungen.append(f"Das Werk {aufgabe.quelle.werk!r} steht nicht in quellen.")
        fehler += [f"{kennung}: {meldung}" for meldung in meldungen]
        if not meldungen and aufgabe.art == "frage" and aufgabe.antwort is False and aufgabe.grund is None:
            assert aufgabe.zug is not None
            aufgabe = dataclasses.replace(aufgabe, grund=regeln.pruefe_zug(aufgabe.brett(), aufgabe.zug).grund)
        aufgaben.append(aufgabe)
    if fehler:
        raise LektionsFehler("inhalt", fehler)
    return Lektion(
        id=daten["id"],
        titel=daten["titel"],
        reihenfolge=int(daten["reihenfolge"]),
        lizenz=daten["lizenz"],
        urheber=daten["urheber"],
        aufgaben=tuple(aufgaben),
        quellen=quellen,
        einleitung=Text.aus(daten["einleitung"]) if "einleitung" in daten else None,
        datei=datei,
    )


def lade_datei(pfad: Union[str, Path], budget: Optional[regeln.Rechenbudget] = None) -> Lektion:
    """Read one lesson file. Raises LektionsFehler."""
    pfad = Path(pfad)
    try:
        with open(pfad, "rb") as datei:
            roh = datei.read(MAX_BYTES + 1)
    except OSError as fehler:
        raise LektionsFehler("datei", [f"Die Datei lässt sich nicht lesen: {fehler}"]) from fehler
    return lies_lektion(lies_json(roh), pfad.name, budget)


def lade_ordner(pfad: Union[str, Path] = ORDNER) -> Tuple[List[Lektion], List[Ladefehler]]:
    """Read all lessons of a folder: ``*.json`` directly in it, in the order of their names.

    Returns the lessons in the order they are offered, and the files that were
    left out. It never raises: a lesson that cannot be read must not stop
    anything else. An id that an earlier file has already used leaves the
    later file out. The files of ``MITGELIEFERT`` are read before all others,
    so their ids are theirs.

    The reading ends in a time that does not depend on what the folder holds.
    A file is checked for at most ``DATEI_SEKUNDEN`` and ``RECHENBUDGET``
    moves. Beside the files of ``MITGELIEFERT``, the first ``MAX_DATEIEN``
    lesson files are read, and they are left out once they together have more
    than ``ORDNER_BYTES``, have cost more than ``ORDNERBUDGET`` moves or
    ``ORDNER_SEKUNDEN`` have passed. A folder with more than ``MAX_EINTRAEGE``
    entries is not looked through: only ``MITGELIEFERT`` is read from it.

    The time is checked between files, tasks and moves, not while one file is
    read and its form is checked (at most 2.5 s on a Raspberry Pi 4). So other
    files take at most about ``ORDNER_SEKUNDEN`` and one such reading. The files
    of ``MITGELIEFERT`` take a fraction of a second; if somebody replaced them,
    at most ``DATEI_SEKUNDEN`` and a reading each.
    """
    pfad = Path(pfad)
    lektionen: List[Lektion] = []
    fehler: List[Ladefehler] = []
    vergeben: Dict[str, str] = {}

    def zum_ordner(art: str, meldung: str) -> None:
        fehler.append(Ladefehler(_zeigbar(str(pfad))[:MAX_ZEICHEN], art, (_zeigbar(meldung[:MAX_ZEICHEN]),)))

    def lies_eine(name: str, budget: regeln.Rechenbudget) -> None:
        zeige = _zeigbar(name)  # the name of a file need not be text
        try:
            lektion = lade_datei(pfad / name, budget)
            kennungen = [lektion.id] + [aufgabe.id for aufgabe in lektion.aufgaben]
            doppelt = [f"Die Kennung {kennung} gibt es schon in {vergeben[kennung]}." for kennung in kennungen if kennung in vergeben]
            if doppelt:
                raise LektionsFehler("doppelt", doppelt)
        except LektionsFehler as grund:
            fehler.append(Ladefehler(zeige, grund.art, grund.meldungen))
            return
        except Exception as grund:  # a defect of the program must not take the other lessons along
            logger.exception("Lektion %s: unerwarteter Fehler", zeige)
            fehler.append(Ladefehler(zeige, "programm", (_zeigbar(f"Unerwarteter Fehler: {grund!r}"[:MAX_ZEICHEN]),)))
            return
        vergeben.update((kennung, name) for kennung in kennungen)
        lektionen.append(lektion)

    def groesse(name: str) -> Optional[int]:
        """Return the size of a file; None for what is no file. Notes what is wrong with it."""
        try:
            if not (pfad / name).is_file():  # a folder, or a link that leads nowhere
                return None
            anzahl = (pfad / name).stat().st_size
        except OSError as grund:
            fehler.append(Ladefehler(_zeigbar(name), "datei", (_zeigbar(f"Die Datei lässt sich nicht lesen: {grund}"[:MAX_ZEICHEN]),)))
            return None
        if anzahl > MAX_BYTES:
            fehler.append(Ladefehler(_zeigbar(name), "datei", (f"Die Datei ist größer als {MAX_BYTES} Bytes.",)))
            return None
        return anzahl

    for name in MITGELIEFERT:
        if os.path.lexists(pfad / name) and groesse(name) is not None:
            lies_eine(name, _BudgetMitFrist(RECHENBUDGET, time.monotonic() + DATEI_SEKUNDEN))

    ende = time.monotonic() + ORDNER_SEKUNDEN
    namen: List[str] = []
    try:
        with os.scandir(pfad) as eintraege:
            for nummer, gefunden in enumerate(eintraege):
                if nummer >= MAX_EINTRAEGE:
                    zum_ordner("aufwand", f"Der Ordner hat mehr als {MAX_EINTRAEGE} Einträge und wird nicht durchsucht.")
                    namen = []
                    break
                # hidden files, such as those a Mac puts beside its own, are no lessons
                if gefunden.name.endswith(".json") and not gefunden.name.startswith(".") and gefunden.name not in MITGELIEFERT:
                    namen.append(gefunden.name)
    except OSError as grund:
        zum_ordner("datei", f"Der Ordner lässt sich nicht lesen: {grund}")
        namen = []
    namen.sort()
    falsch = [name for name in namen if not DATEINAME.match(name)]
    for name in falsch[:MAX_DATEIEN]:  # they are not read and take no place of the others
        fehler.append(Ladefehler(_zeigbar(name), "datei", ("Der Dateiname darf nur a-z, 0-9 und Bindestriche enthalten.",)))
    namen = [name for name in namen if DATEINAME.match(name)]
    if len(namen) > MAX_DATEIEN:
        zum_ordner("aufwand", f"Nur die ersten {MAX_DATEIEN} Lektionsdateien werden gelesen, {len(namen) - MAX_DATEIEN} weitere nicht.")
        del namen[MAX_DATEIEN:]
    rest = ORDNERBUDGET
    rest_bytes = ORDNER_BYTES
    for name in namen:
        anzahl = groesse(name)
        if anzahl is None:
            continue
        if rest <= 0 or time.monotonic() >= ende:
            fehler.append(Ladefehler(name, "aufwand", ("Die Dateien davor waren zu aufwendig zu prüfen, diese wurde nicht mehr gelesen.",)))
            continue
        if anzahl > rest_bytes:
            fehler.append(Ladefehler(name, "aufwand", ("Die Dateien des Ordners sind zusammen zu groß, diese wurde nicht mehr gelesen.",)))
            continue
        rest_bytes -= anzahl
        budget = _BudgetMitFrist(RECHENBUDGET, min(ende, time.monotonic() + DATEI_SEKUNDEN))
        lies_eine(name, budget)
        rest -= RECHENBUDGET - budget.rest
    for eintrag in fehler:
        for meldung in eintrag.meldungen:
            logger.warning("Lektion %s nicht geladen (%s): %s", eintrag.datei, eintrag.art, meldung)
    lektionen.sort(key=lambda lektion: (lektion.reihenfolge, lektion.datei))
    return lektionen, fehler


def main(argumente: Optional[Sequence[str]] = None) -> int:
    """Read a folder and print what was found. Returns 0 if every file is a lesson."""
    argumente = sys.argv[1:] if argumente is None else argumente
    if len(argumente) > 1 or (argumente and argumente[0].startswith("-")):
        print(__doc__)
        return 2
    ordner = Path(argumente[0]) if argumente else ORDNER
    lektionen, fehler = lade_ordner(ordner)
    for lektion in lektionen:
        brett = sum(1 for aufgabe in lektion.aufgaben if aufgabe.am_brett())
        print(f"{lektion.datei}: {lektion.id} {lektion.titel}, {len(lektion.aufgaben)} Aufgaben, davon {brett} am Brett")
    for eintrag in fehler:
        for meldung in eintrag.meldungen:
            print(f"FEHLER {eintrag.datei} ({eintrag.art}): {meldung}")
    print(f"{len(lektionen)} Lektionen gelesen, {len(fehler)} Dateien ausgelassen.")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
