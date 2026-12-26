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

"""Make lesson files from the list of positions of the first five lessons.

    python -m trainer.umwandeln list.json folder

The list is the file ``stellungsliste-7a.json``: one entry for each task, with
the lesson it belongs to. One file is written for each lesson. Every file is
checked like a lesson that is read, and nothing is written if one of them is
wrong. A file that is there already is never overwritten: authors go on
working in the lesson files, not in the list.

For the tasks that are solved on the board, the number of pieces to be moved
by hand from one task to the next is printed. It is an estimate for authors;
the trainer itself will use the comparison of the board view for that.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import chess

from trainer import lektion, regeln

URHEBER = "Andreas Rieger und Claude (KI von Anthropic)"
LIZENZ = "CC-BY-SA-4.0"
#: Lesson of the list: name of its file and its title.
LEKTIONEN = {
    "P.1": ("p1-turm", "Der Turm"),
    "P.2": ("p2-springer", "Der Springer"),
    "P.3": ("p3-schach-abwehren", "Schach abwehren"),
    "P.4": ("p4-rochade", "Rochade"),
    "P.5": ("p5-en-passant", "En passant"),
}
#: The one book the list may name, and its key in the lesson files.
WERK = "Jean Dufresne, Kleines Lehrbuch des Schachspiels"
WERK_SCHLUESSEL = "dufresne-1887"
BEKANNT = frozenset(
    (
        "id", "lektion", "titel", "fen", "aufgabe", "erklaerung", "art", "loesung", "herkunft", "fundstelle",
        "hinweis", "reserve", "bedingung", "figur", "zug", "zuege_min", "ziel",
    )
)
PFLICHT = ("id", "lektion", "titel", "fen", "aufgabe", "erklaerung", "art", "loesung", "herkunft")
#: The order of the fields of a task in a lesson file.
REIHENFOLGE = (
    "id", "art", "titel", "fen", "aufgabe", "erklaerung", "figur", "ziel", "zuege_min", "bedingung", "alle",
    "zug", "loesung", "grund", "quelle", "notiz", "reserve",
)


class UmwandelFehler(Exception):
    """The list cannot be turned into lessons."""


def _aufgabe(eintrag: Dict[str, Any]) -> Dict[str, Any]:
    """Turn one entry of the list into a task of a lesson file."""
    wer = eintrag.get("id", "?")
    unbekannt = set(eintrag) - BEKANNT
    if unbekannt:
        raise UmwandelFehler(f"{wer}: unbekannte Felder {', '.join(sorted(unbekannt))}")
    fehlt = [name for name in PFLICHT if name not in eintrag]
    if fehlt:
        raise UmwandelFehler(f"{wer}: es fehlen {', '.join(fehlt)}")
    aufgabe: Dict[str, Any] = {name: eintrag[name] for name in ("id", "art", "titel", "fen", "aufgabe", "erklaerung", "loesung")}
    for name in ("figur", "ziel", "zuege_min", "bedingung", "zug"):
        if eintrag.get(name) is not None:
            aufgabe[name] = eintrag[name]
    if eintrag["art"] == "zug" and isinstance(eintrag["loesung"], list) and len(eintrag["loesung"]) > 1:
        aufgabe["alle"] = True
    if eintrag["art"] == "frage" and eintrag["loesung"] is False:
        try:
            urteil = regeln.pruefe_zug(chess.Board(eintrag["fen"]), chess.Move.from_uci(eintrag["zug"]))
        except (KeyError, TypeError, ValueError) as grund:
            raise UmwandelFehler(f"{wer}: Stellung oder Zug lassen sich nicht lesen ({grund})") from grund
        if urteil.grund is None:
            raise UmwandelFehler(f"{wer}: Die Antwort ist Nein, aber der Zug {eintrag['zug']} ist nicht verboten.")
        aufgabe["grund"] = urteil.grund
    aufgabe["quelle"] = {"herkunft": eintrag["herkunft"]}
    fundstelle = eintrag.get("fundstelle")
    if fundstelle:
        if not isinstance(fundstelle, dict) or set(fundstelle) != {"werk", "auflage", "jahr", "seite"}:
            raise UmwandelFehler(f"{wer}: fundstelle braucht genau werk, auflage, jahr und seite.")
        if fundstelle["werk"] != WERK:
            raise UmwandelFehler(f"{wer}: unbekanntes Werk {fundstelle['werk']!r}")
        aufgabe["quelle"].update(werk=WERK_SCHLUESSEL, seite=fundstelle["seite"])
    if eintrag.get("hinweis"):
        aufgabe["notiz"] = eintrag["hinweis"]
    if eintrag.get("reserve"):
        aufgabe["reserve"] = True
    return {name: aufgabe[name] for name in REIHENFOLGE if name in aufgabe}


def umwandle(liste: Any) -> Dict[str, Dict[str, Any]]:
    """Turn the list into lessons: file name (without folder) and what belongs into the file.

    Raises UmwandelFehler if the list has something the lesson format has no
    place for, or if a lesson made from it would not be read.
    """
    if not isinstance(liste, dict) or not isinstance(liste.get("stellungen"), list):
        raise UmwandelFehler('Die Liste braucht das Feld "stellungen" mit einer Liste.')
    dateien: Dict[str, Dict[str, Any]] = {}
    kennungen: Set[str] = set()
    for eintrag in liste["stellungen"]:
        if not isinstance(eintrag, dict):
            raise UmwandelFehler("Ein Eintrag der Liste ist kein Objekt.")
        aufgabe = _aufgabe(eintrag)
        # inside one lesson the reader would notice; in two lessons each file is right by itself,
        # and the folder then loses one of them
        if aufgabe["id"] in kennungen:
            raise UmwandelFehler(f"{aufgabe['id']}: Die Kennung steht zweimal in der Liste.")
        kennungen.add(aufgabe["id"])
        kennung = eintrag["lektion"]
        if kennung not in LEKTIONEN:
            raise UmwandelFehler(f"{aufgabe['id']}: unbekannte Lektion {kennung!r}")
        name, titel = LEKTIONEN[kennung]
        kopf = dateien.setdefault(
            name + ".json",
            {
                "format": lektion.FORMAT,
                "version": lektion.VERSION,
                "id": kennung,
                "titel": titel,
                "reihenfolge": int(kennung[2:]),
                "lizenz": LIZENZ,
                "urheber": URHEBER,
                "quellen": {},
                "aufgaben": [],
            },
        )
        fundstelle = eintrag.get("fundstelle")
        if fundstelle:
            werk = {"werk": WERK, "auflage": fundstelle["auflage"], "jahr": fundstelle["jahr"]}
            if kopf["quellen"].setdefault(WERK_SCHLUESSEL, werk) != werk:
                raise UmwandelFehler(f"{aufgabe['id']}: Auflage oder Jahr des Werks weichen von den anderen Aufgaben ab.")
        kopf["aufgaben"].append(aufgabe)
    fehler: List[str] = []
    for name, daten in dateien.items():
        try:
            lektion.lies_lektion(daten, name)
        except lektion.LektionsFehler as grund:
            fehler += [f"{name}: {meldung}" for meldung in grund.meldungen]
    if fehler:
        raise UmwandelFehler("\n".join(fehler))
    return dateien


def als_text(daten: Dict[str, Any]) -> str:
    """Return a lesson the way it is written into its file."""
    return json.dumps(daten, ensure_ascii=False, indent=2) + "\n"


def schreibe(dateien: Dict[str, Dict[str, Any]], ordner: Path) -> Tuple[List[str], List[str]]:
    """Write the lessons that are not there yet. Returns the names written and the names left alone.

    A file that could not be written to its end (the card is full) is taken
    away again: half a lesson would be found there the next time and left alone.
    """
    geschrieben, gelassen = [], []
    for name, daten in dateien.items():
        text = als_text(daten)
        try:
            datei = open(ordner / name, "x", encoding="utf-8", newline="\n")
        except FileExistsError:
            gelassen.append(name)
            continue
        try:
            with datei:
                datei.write(text)
        except BaseException:
            (ordner / name).unlink()
            raise
        geschrieben.append(name)
    return geschrieben, gelassen


def handgriffe(vorher: chess.BaseBoard, nachher: chess.BaseBoard) -> int:
    """Estimate how many pieces have to be taken, moved or put down to get from one position to another.

    A piece that is on the board and needed elsewhere is moved, which counts
    once.
    """
    griffe = 0
    for farbe in chess.COLORS:
        for art in chess.PIECE_TYPES:
            alt = set(vorher.pieces(art, farbe))
            neu = set(nachher.pieces(art, farbe))
            griffe += max(len(alt - neu), len(neu - alt))
    return griffe


def _endstellung(aufgabe: lektion.Aufgabe) -> chess.Board:
    """Return the position on the board when the task was solved as the lesson shows it."""
    brett = aufgabe.brett()
    if aufgabe.art in ("weg", "sammeln"):
        assert aufgabe.figur is not None
        lage = regeln.Alleingang(brett, aufgabe.figur)
        for zug in aufgabe.zuege:
            lage.ziehe(zug)
        return lage.board
    for zug in aufgabe.zuege if aufgabe.art == "folge" else aufgabe.zuege[-1:]:
        brett.push(zug)
    return brett


def umbauten(gelesen: lektion.Lektion) -> List[Tuple[str, int, int]]:
    """Return for each task on the board: its id, its number of pieces and the hand moves to set it up after the one before.

    The first task counts from an empty board.
    """
    zeilen = []
    steht: chess.BaseBoard = chess.BaseBoard.empty()
    for aufgabe in gelesen.ablauf():
        if not aufgabe.am_brett():
            continue
        zeilen.append((aufgabe.id, aufgabe.steine(), handgriffe(steht, aufgabe.brett())))
        steht = _endstellung(aufgabe)
    return zeilen


def main(argumente: Optional[Sequence[str]] = None) -> int:
    """Convert a list and write the lessons. Returns 0 if all went well."""
    argumente = sys.argv[1:] if argumente is None else argumente
    if len(argumente) != 2 or argumente[0].startswith("-"):
        print(__doc__)
        return 2
    ordner = Path(argumente[1])
    try:
        liste = lektion.lies_json(Path(argumente[0]).read_bytes())
        dateien = umwandle(liste)
        geschrieben, gelassen = schreibe(dateien, ordner)
    except (OSError, lektion.LektionsFehler, UmwandelFehler) as grund:
        print(f"FEHLER: {grund}")
        return 1
    for name in geschrieben:
        print(f"geschrieben: {ordner / name} ({len(dateien[name]['aufgaben'])} Aufgaben)")
    for name in gelassen:
        print(f"nicht überschrieben, weil schon da: {ordner / name}")
    for name, daten in dateien.items():
        zeilen = umbauten(lektion.lies_lektion(daten, name))
        print(f"{name}: am Brett {len(zeilen)} von {len(daten['aufgaben'])} Aufgaben; Handgriffe zum Aufstellen (geschätzt):")
        print("  " + ", ".join(f"{kennung} {griffe}" for kennung, _steine, griffe in zeilen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
