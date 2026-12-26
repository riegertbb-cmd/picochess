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

"""What one player has learned, and the file it is kept in.

The file is one JSON object, see ``als_bytes``. It is replaced as a whole: the
new one is written beside it, forced onto the disk and then given the name of
the old one, which is kept as ``.bak``. At any moment one of the two names
stands for a complete file.

The players are often children. Nothing is stored that the trainer does not
need: no birthday, no address, no full name, no times of the day.

Everything here reads and writes files and may wait for the disk. Call it
outside the event loop.
"""

from __future__ import annotations

import copy
import json
import math
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

FORMAT = "picochess-spieler"
#: Raise it with every new field: an older program then leaves the file alone
#: instead of writing it back without the field.
VERSION = 1
ALTERSSTUFEN = ("kinder", "jugendliche", "erwachsene")
#: How a task ended. ``umweg`` is solved with more moves than needed, ``gezeigt``
#: is a solution the trainer showed.
ERGEBNISSE = ("richtig", "umweg", "falsch", "gezeigt")
GELOEST = frozenset(("richtig", "umweg"))
#: Steps of help: 0 is none, 4 is the solution.
MAX_TIPPSTUFE = 4
#: A picture is a symbol in a colour; the frame is for more than 256 players.
SYMBOLE = 32
FARBEN = 8
RAHMEN = 4
MAX_NAME = 20
#: Attempts that are kept for each task; the older ones are forgotten.
MAX_VERLAUF = 10
#: Tasks one player can have. Ten thousand with a full history each stay below ``MAX_BYTES``.
MAX_AUFGABEN = 10000
MAX_BYTES = 8 * 1024 * 1024
MAX_ZAEHLER = 1_000_000
#: The form of the ids of lessons and tasks, wider than what the lesson schema allows.
_KENNZEICHEN = re.compile(r"[A-Za-z0-9.-]{1,32}\Z")
#: Letters and signs that show nothing.
_UNSICHTBAR = frozenset("\u115f\u1160\u2800\u3164\uffa0")
_DATUM = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


class StandFehler(Exception):
    """A file of a player, or what is to go into one, is not as it has to be."""


class NeuereVersion(StandFehler):
    """The file was written by a later program and must not be touched."""


@dataclass(frozen=True)
class Bild:
    """The picture of a player: what they pick themselves by."""

    symbol: int
    farbe: int
    rahmen: int = 0


@dataclass(frozen=True)
class Versuch:
    """One attempt at a task."""

    am: str
    ergebnis: str
    tippstufe: int = 0
    #: wrong moves or answers before the end
    fehler: int = 0


@dataclass(frozen=True)
class Aufgabenstand:
    geloest: bool = False
    versuche: int = 0
    verlauf: Tuple[Versuch, ...] = ()


@dataclass(frozen=True)
class Stelle:
    """Where a player was last."""

    lektion: str
    aufgabe: str


@dataclass
class Spielstand:
    """A player and what they have learned. ``aufgaben`` is kept by the id of the
    task; ids of lessons that are not there any more stay."""

    kennung: str
    name: str
    bild: Bild
    altersstufe: str = "erwachsene"
    angelegt: str = ""
    zuletzt_am: str = ""
    #: for later: a hash of a PIN, never the PIN itself
    pin: Optional[str] = None
    einstellungen: Dict[str, Any] = field(default_factory=dict)
    zuletzt: Optional[Stelle] = None
    aufgaben: Dict[str, Aufgabenstand] = field(default_factory=dict)

    def kopie(self) -> "Spielstand":
        """Return a copy the caller may change; the entries themselves cannot change."""
        kopie = copy.copy(self)
        kopie.einstellungen = dict(self.einstellungen)
        kopie.aufgaben = dict(self.aufgaben)
        return kopie

    def verbuche(self, lektion: str, aufgabe: str, ergebnis: str, tippstufe: int, fehler: int, am: date) -> None:
        """Add an attempt at a task. Raises StandFehler and changes nothing if a value cannot be."""
        _kennzeichen(lektion)
        _kennzeichen(aufgabe)
        versuch = Versuch(tag(am).isoformat(), _aus(ergebnis, ERGEBNISSE), _zahl(tippstufe, 0, MAX_TIPPSTUFE), _zahl(fehler, 0, MAX_ZAEHLER))
        bisher = self.aufgaben.get(aufgabe)
        if bisher is None:
            if len(self.aufgaben) >= MAX_AUFGABEN:
                raise StandFehler("Mehr Aufgaben passen nicht in den Lernstand.")
            bisher = Aufgabenstand()
        self.aufgaben[aufgabe] = Aufgabenstand(
            geloest=bisher.geloest or ergebnis in GELOEST,
            versuche=min(bisher.versuche + 1, MAX_ZAEHLER),
            verlauf=(bisher.verlauf + (versuch,))[-MAX_VERLAUF:],
        )
        self.zuletzt = Stelle(lektion, aufgabe)
        self.zuletzt_am = versuch.am


# --- checks of single values


def tag(am: Optional[date] = None) -> date:
    """Return a day without a time of day; today if none is given."""
    if am is None:
        return date.today()
    return am.date() if isinstance(am, datetime) else am


def _zahl(wert: Any, von: int, bis: int) -> int:
    if not isinstance(wert, int) or isinstance(wert, bool) or not von <= wert <= bis:
        raise StandFehler(f"Keine Zahl von {von} bis {bis}: {str(wert)[:40]!r}")
    return wert


def _aus(wert: Any, erlaubt: Tuple[str, ...]) -> str:
    if not isinstance(wert, str) or wert not in erlaubt:
        raise StandFehler(f"Keines von {', '.join(erlaubt)}: {str(wert)[:40]!r}")
    return wert


def _kennzeichen(wert: Any) -> str:
    if not isinstance(wert, str) or not _KENNZEICHEN.match(wert):
        raise StandFehler(f"Keine Kennung: {str(wert)[:40]!r}")
    return wert


def _datum(wert: Any) -> str:
    if not isinstance(wert, str) or not _DATUM.match(wert):
        raise StandFehler(f"Kein Datum: {str(wert)[:40]!r}")
    try:
        date.fromisoformat(wert)
    except ValueError as fehler:
        raise StandFehler(f"Kein Datum: {wert!r}") from fehler
    return wert


def pruefe_name(name: Any, neu: bool = True) -> str:
    """Return a nickname as it is stored: 1 to ``MAX_NAME`` visible characters. Raises StandFehler.

    A name that is read from a file (``neu`` is False) is only refused for what
    can never be stored: which characters exist differs between versions of
    Python, and a file must not count as damaged after a change of it.
    """
    if not isinstance(name, str):
        raise StandFehler("Ein Name ist ein Text.")
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise StandFehler(f"Ein Name hat 1 bis {MAX_NAME} Zeichen.")
    # control and format characters, halves of characters, line separators
    verboten = ("Cc", "Cs", "Zl", "Zp") + (("Cf", "Cn", "Co") if neu else ())
    if any(unicodedata.category(zeichen) in verboten or (neu and zeichen in _UNSICHTBAR) for zeichen in name):
        raise StandFehler("Ein Name besteht aus einzelnen sichtbaren Zeichen.")
    return name


def pruefe_altersstufe(stufe: Any) -> str:
    return _aus(stufe, ALTERSSTUFEN)


def pruefe_bild(bild: Any) -> Bild:
    if not isinstance(bild, Bild):
        raise StandFehler("Kein Bild.")
    return Bild(_zahl(bild.symbol, 0, SYMBOLE - 1), _zahl(bild.farbe, 0, FARBEN - 1), _zahl(bild.rahmen, 0, RAHMEN - 1))


def _einstellungen(wert: Any) -> Dict[str, Any]:
    if not isinstance(wert, dict) or len(wert) > 100:
        raise StandFehler("Die Einstellungen sind kein kleines Objekt.")
    if not all(isinstance(name, str) and len(name) <= 40 for name in wert):
        raise StandFehler("Der Name einer Einstellung ist zu lang.")
    for eintrag in wert.values():
        if isinstance(eintrag, float) and not math.isfinite(eintrag):
            raise StandFehler("Eine Einstellung ist keine endliche Zahl.")
        if not (eintrag is None or isinstance(eintrag, (bool, int, float))):
            _kurzer_text(eintrag)
    for name in wert:
        _kurzer_text(name)
    return dict(wert)


def _kurzer_text(wert: Any) -> str:
    """Return a text of at most 200 characters that can be written to a file again."""
    if not isinstance(wert, str) or len(wert) > 200 or any("\ud800" <= zeichen <= "\udfff" for zeichen in wert):
        raise StandFehler("Kein kurzer Text.")
    return wert


# --- the form of the file


def als_bytes(stand: Spielstand) -> bytes:
    """Return the content of the file of a player. Raises StandFehler if it would be too large to be read."""
    daten = {
        "format": FORMAT,
        "version": VERSION,
        "kennung": stand.kennung,
        "name": stand.name,
        "bild": {"symbol": stand.bild.symbol, "farbe": stand.bild.farbe, "rahmen": stand.bild.rahmen},
        "altersstufe": stand.altersstufe,
        "angelegt": stand.angelegt,
        "zuletzt_am": stand.zuletzt_am,
        "pin": stand.pin,
        "einstellungen": stand.einstellungen,
        "zuletzt": None if stand.zuletzt is None else {"lektion": stand.zuletzt.lektion, "aufgabe": stand.zuletzt.aufgabe},
        "aufgaben": {
            kennung: {
                "geloest": aufgabe.geloest,
                "versuche": aufgabe.versuche,
                "verlauf": [{"am": v.am, "ergebnis": v.ergebnis, "tippstufe": v.tippstufe, "fehler": v.fehler} for v in aufgabe.verlauf],
            }
            for kennung, aufgabe in stand.aufgaben.items()
        },
    }
    try:
        roh = json.dumps(daten, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as fehler:
        raise StandFehler(f"Der Lernstand lässt sich nicht schreiben: {fehler}") from fehler
    if len(roh) > MAX_BYTES:
        raise StandFehler("Der Lernstand ist zu groß geworden.")
    return roh


def _lies_json(roh: bytes) -> Any:
    if len(roh) > MAX_BYTES:
        # nothing this version writes is that large: leave it alone rather than set it aside
        raise NeuereVersion("Die Datei ist größer, als diese Programmversion schreibt.")
    try:
        daten = json.loads(roh.decode("utf-8"))
    except (ValueError, RecursionError) as fehler:  # a UnicodeDecodeError is a ValueError
        raise StandFehler(f"Die Datei ist kein JSON: {str(fehler)[:100]}") from fehler
    if not isinstance(daten, dict) or daten.get("format") != FORMAT:
        raise StandFehler("Die Datei ist kein Lernstand.")
    version = daten.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise StandFehler("Die Datei nennt keine Version.")
    return daten


def aus_bytes(roh: bytes, kennung: str) -> Spielstand:
    """Read the content of the file of the player ``kennung``.

    Raises NeuereVersion for a file of a later program and StandFehler for any
    other content that is not the file of this player.
    """
    daten = _lies_json(roh)
    if daten["version"] > VERSION:
        raise NeuereVersion("Der Lernstand stammt von einer neueren Programmversion.")
    try:
        if daten["kennung"] != kennung:
            raise StandFehler("Die Datei gehört zu einem anderen Spieler.")
        bild = daten["bild"]
        zuletzt = daten["zuletzt"]
        pin = daten["pin"]
        if pin is not None:
            _kurzer_text(pin)
        aufgaben = daten["aufgaben"]
        if not isinstance(aufgaben, dict) or len(aufgaben) > MAX_AUFGABEN:
            raise StandFehler("Die Aufgaben sind kein Objekt oder zu viele.")
        return Spielstand(
            kennung=kennung,
            name=pruefe_name(daten["name"], neu=False),
            bild=pruefe_bild(Bild(bild["symbol"], bild["farbe"], bild["rahmen"])),
            altersstufe=pruefe_altersstufe(daten["altersstufe"]),
            angelegt=_datum(daten["angelegt"]),
            zuletzt_am=_datum(daten["zuletzt_am"]),
            pin=pin,
            einstellungen=_einstellungen(daten["einstellungen"]),
            zuletzt=None if zuletzt is None else Stelle(_kennzeichen(zuletzt["lektion"]), _kennzeichen(zuletzt["aufgabe"])),
            aufgaben={
                _kennzeichen(name): Aufgabenstand(
                    geloest=_wahr(eintrag["geloest"]),
                    versuche=_zahl(eintrag["versuche"], 0, MAX_ZAEHLER),
                    verlauf=tuple(
                        Versuch(_datum(v["am"]), _aus(v["ergebnis"], ERGEBNISSE), _zahl(v["tippstufe"], 0, MAX_TIPPSTUFE), _zahl(v["fehler"], 0, MAX_ZAEHLER))
                        for v in eintrag["verlauf"][-MAX_VERLAUF:]
                    ),
                )
                for name, eintrag in aufgaben.items()
            },
        )
    except (KeyError, TypeError, RecursionError) as fehler:  # the last: a value too deep to be shown
        raise StandFehler(f"In der Datei fehlt etwas oder hat die falsche Form: {str(fehler)[:100]}") from fehler


def _wahr(wert: Any) -> bool:
    if not isinstance(wert, bool):
        raise StandFehler("Kein Ja oder Nein.")
    return wert


def anschein(roh: bytes, kennung: str) -> Spielstand:
    """Return name, picture and age group of a file of a later version, as far as
    they are still where this version keeps them, without any progress.

    Raises StandFehler if not even the name and picture can be read.
    """
    daten = _lies_json(roh)
    try:
        bild = daten["bild"]
        stand = Spielstand(kennung, pruefe_name(daten["name"], neu=False), pruefe_bild(Bild(bild["symbol"], bild["farbe"], bild["rahmen"])))
    except (KeyError, TypeError, RecursionError) as fehler:
        raise StandFehler("Die neuere Datei lässt sich gar nicht lesen.") from fehler
    for name, pruefe in (("altersstufe", pruefe_altersstufe), ("zuletzt_am", _datum)):
        try:
            setattr(stand, name, pruefe(daten.get(name)))
        except StandFehler:
            pass  # not known: the value of a new player
    return stand


# --- the disk


def lies_datei(pfad: Path) -> bytes:
    """Return the content of a file, at most one byte more than ``MAX_BYTES``.

    Raises OSError; a pipe, a link or anything else that is not an ordinary
    file counts as one that cannot be read, and never makes the caller wait.
    """
    nummer = os.open(pfad, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(nummer, "rb") as datei:
        if not stat.S_ISREG(os.fstat(datei.fileno()).st_mode):
            raise OSError(f"Keine gewöhnliche Datei: {pfad}")
        return datei.read(MAX_BYTES + 1)


def ordner_sichern(ordner: Path) -> None:
    """Make the names in a folder last through a power cut, where the system can."""
    try:
        nummer = os.open(ordner, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(nummer)
    except OSError:
        pass
    finally:
        os.close(nummer)


def schreibe_datei(pfad: Path, roh: bytes) -> None:
    """Replace a file, keeping the one of before as ``<name>.bak``. Raises OSError.

    The file only its owner can read. Whatever goes wrong, ``pfad`` or its
    ``.bak`` still is a complete file.
    """
    neu = pfad.with_name(pfad.name + ".neu")
    nummer = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(nummer, "wb") as datei:
            datei.write(roh)
            datei.flush()
            os.fsync(datei.fileno())
        try:
            os.replace(pfad, pfad.with_name(pfad.name + ".bak"))
        except FileNotFoundError:
            pass  # there is none yet; a .bak that is there stays
        os.replace(neu, pfad)
    except BaseException:
        try:
            os.unlink(neu)
        except OSError:
            pass
        raise
    ordner_sichern(pfad.parent)
