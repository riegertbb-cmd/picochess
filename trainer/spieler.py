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

"""The players of the trainer: who there is, and adding, changing and deleting them.

The folder lies outside the program, so that an update takes nothing away::

    ~/.local/share/picochess-trainer/          (or below $XDG_DATA_HOME)
        spieler/<kennung>.json                 one player, see ``lernstand``
        spieler/<kennung>.json.bak             the file of before
        spieler/<kennung>.defekt-<date>        a damaged file that was set aside
        geloescht/<kennung>.<date>/            deleted players, kept for seven days

There is no list beside the files: the overview is made from them by
``oeffne``. So nothing can disagree with them, and damage hits one player.
The name of a file comes from the random ``kennung``, never from what somebody
typed.

Use one ``Spielerverzeichnis`` for a folder. Its methods may be called from
several threads and wait for the disk: never call them in the event loop, use
``asyncio.to_thread``.
"""

from __future__ import annotations

import functools
import logging
import os
import re
import secrets
import shutil
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar, Union, cast

from trainer import lernstand
from trainer.lernstand import Bild, Spielstand, StandFehler

logger = logging.getLogger(__name__)

#: How many players there can be if nothing else is set, and at most.
GRENZE = 256
MAX_GRENZE = 1024
#: Days a deleted player can be brought back.
PAPIERKORB_TAGE = 7
#: The id of the guest: plays like anybody and is never written to a file.
GAST = "gast"

_KENNUNG = re.compile(r"[0-9a-f]{8}\Z")
_DATEI = re.compile(r"([0-9a-f]{8})\.json(\.bak)?\Z")
_GELOESCHT = re.compile(r"([0-9a-f]{8})\.([0-9]{4}-[0-9]{2}-[0-9]{2})\Z")

#: Why a player is not written to: the hint of ``Eintrag``.
HINWEIS_NEUER = "neuer_stand"
HINWEIS_UNLESBAR = "unlesbar"


class SpielerFehler(Exception):
    """Something cannot be done. ``art`` says why, the message says it in German.

    ``voll`` (the limit is reached), ``name``, ``bild`` (taken or none),
    ``wert``, ``unbekannt`` (no such player), ``gesperrt`` (the file of the
    player must not be written) or ``speichern`` (the disk refused).
    """

    def __init__(self, art: str, meldung: str) -> None:
        super().__init__(meldung)
        self.art = art


@dataclass(frozen=True)
class Eintrag:
    """What is shown of a player where one is picked: no progress."""

    kennung: str
    name: str
    bild: Bild
    altersstufe: str
    zuletzt_am: str
    #: None, ``neuer_stand`` or ``unlesbar``: in both cases nothing is saved
    hinweis: Optional[str] = None


F = TypeVar("F", bound=Callable[..., Any])


def _gesperrt_halten(methode: F) -> F:
    """Run a method while no other one of the same folder runs."""

    @functools.wraps(methode)
    def innen(self: "Spielerverzeichnis", *argumente: Any, **namen: Any) -> Any:
        with self._schloss:
            return methode(self, *argumente, **namen)

    return cast(F, innen)


def standard_ordner() -> Path:
    """Return the folder of the players: below ``$XDG_DATA_HOME``, else in the home folder."""
    basis = os.environ.get("XDG_DATA_HOME", "")
    return (Path(basis) if os.path.isabs(basis) else Path.home() / ".local" / "share") / "picochess-trainer"


def _eintrag(stand: Spielstand, hinweis: Optional[str] = None) -> Eintrag:
    return Eintrag(stand.kennung, stand.name, stand.bild, stand.altersstufe, stand.zuletzt_am, hinweis)


class Spielerverzeichnis:
    def __init__(self, ordner: Union[str, Path, None] = None, grenze: int = GRENZE) -> None:
        if not 1 <= grenze <= MAX_GRENZE:
            raise ValueError(f"Die Grenze liegt zwischen 1 und {MAX_GRENZE}.")
        self.ordner = Path(ordner) if ordner is not None else standard_ordner()
        self.grenze = grenze
        self._spieler_ordner = self.ordner / "spieler"
        self._korb = self.ordner / "geloescht"
        self._schloss = threading.RLock()
        self._eintraege: Dict[str, Eintrag] = {}
        #: players with files none of which can be read
        self._defekt: set = set()
        #: the progress of those who are practising
        self._offen: Dict[str, Spielstand] = {}
        self._ungesichert: set = set()

    # --- reading

    @_gesperrt_halten
    def oeffne(self, heute: Optional[date] = None) -> None:
        """Make the folder and read who is there. Raises SpielerFehler(``speichern``) if that is impossible."""
        try:
            for ordner in (self.ordner, self._spieler_ordner, self._korb):
                ordner.mkdir(mode=0o700, parents=True, exist_ok=True)
                os.chmod(ordner, 0o700)  # mkdir takes the umask into account, and the folder may be old
            namen = os.listdir(self._spieler_ordner)
        except OSError as fehler:
            raise SpielerFehler("speichern", f"Der Ordner der Spieler ist nicht zu gebrauchen: {fehler}") from fehler
        self._eintraege.clear()
        self._defekt.clear()
        self._offen.clear()
        self._ungesichert.clear()
        for name in namen:
            if name.endswith(".neu"):  # left over by a power cut while writing
                try:
                    os.unlink(self._spieler_ordner / name)
                except OSError:
                    pass
        # a file that was set aside and left no other keeps its player in the list of the damaged
        kennungen = {name[:8] for name in namen if _DATEI.match(name) or (_KENNUNG.match(name[:8]) and name[8:].startswith(".defekt-"))}
        for kennung in sorted(kennungen):
            self._lade(kennung, heute)
        self.raeume_papierkorb(heute)

    def _lade(self, kennung: str, heute: Optional[date] = None) -> Optional[Spielstand]:
        """Read the file of a player, or its ``.bak``, and note what was found.

        A damaged file is set aside. Returns None if there is nothing to read.
        """
        hinweis: Optional[str] = None
        stand: Optional[Spielstand] = None
        pfad = self._spieler_ordner / f"{kennung}.json"
        for datei in (pfad, pfad.with_name(pfad.name + ".bak")):
            try:
                roh = lernstand.lies_datei(datei)
            except FileNotFoundError:
                continue
            except OSError as fehler:
                # it may be readable later: keep it, and write nothing over it
                logger.warning("Trainer: %s lässt sich nicht lesen: %s", datei.name, fehler)
                hinweis = HINWEIS_UNLESBAR
                continue
            try:
                stand = lernstand.aus_bytes(roh, kennung)
                break
            except lernstand.NeuereVersion:
                hinweis = HINWEIS_NEUER
                try:
                    stand = lernstand.anschein(roh, kennung)
                except StandFehler as fehler:
                    logger.warning("Trainer: %s: %s", datei.name, fehler)
                break  # never fall back to an older file: it would be written over the newer one
            except StandFehler as fehler:
                logger.warning("Trainer: %s ist beschädigt: %s", datei.name, fehler)
                self._beiseite(datei, kennung, heute)
        if stand is None:
            self._eintraege.pop(kennung, None)
            self._defekt.add(kennung)
            return None
        self._defekt.discard(kennung)
        self._eintraege[kennung] = _eintrag(stand, hinweis)
        return stand

    def _beiseite(self, datei: Path, kennung: str, heute: Optional[date]) -> None:
        stamm = f"{kennung}.defekt-{(heute or date.today()).isoformat()}"
        ziel = self._spieler_ordner / stamm
        nummer = 2
        while os.path.lexists(ziel):
            ziel = self._spieler_ordner / f"{stamm}-{nummer}"
            nummer += 1
        try:
            os.replace(datei, ziel)
        except OSError as fehler:
            logger.warning("Trainer: %s lässt sich nicht beiseitelegen: %s", datei.name, fehler)

    @_gesperrt_halten
    def liste(self) -> List[Eintrag]:
        """Return all players, by name."""
        return sorted(self._eintraege.values(), key=lambda eintrag: (eintrag.name.casefold(), eintrag.kennung))

    @_gesperrt_halten
    def defekte(self) -> List[str]:
        """Return the ids of players whose files cannot be read; they can only be deleted."""
        return sorted(self._defekt)

    @_gesperrt_halten
    def lies(self, kennung: str) -> Spielstand:
        """Return a player with their progress, as a copy. The guest is made on the first call."""
        return self._stand(kennung).kopie()

    def _stand(self, kennung: str) -> Spielstand:
        """Return the progress held in memory, reading it if need be."""
        stand = self._offen.get(kennung)
        if stand is not None:
            return stand
        if kennung == GAST:
            stand = Spielstand(GAST, "Gast", Bild(0, 0))
        else:
            self._bekannt(kennung)
            stand = self._lade(kennung)
            if stand is None:
                raise SpielerFehler("unbekannt", "Der Lernstand dieses Spielers lässt sich nicht lesen.")
        self._offen[kennung] = stand
        return stand

    def _bekannt(self, kennung: str) -> Eintrag:
        eintrag = self._eintraege.get(kennung)
        if eintrag is None:
            raise SpielerFehler("unbekannt", "Diesen Spieler gibt es nicht.")
        return eintrag

    # --- adding and changing

    def _belegt(self) -> set:
        return {eintrag.bild for eintrag in self._eintraege.values()}

    @_gesperrt_halten
    def freie_bilder(self) -> List[Bild]:
        """Return the pictures nobody has, the plain frame first. Other frames
        are offered only when no plain one is left."""
        belegt = self._belegt()
        for rahmen in range(lernstand.RAHMEN):
            frei = [
                Bild(symbol, farbe, rahmen)
                for farbe in range(lernstand.FARBEN)
                for symbol in range(lernstand.SYMBOLE)
                if Bild(symbol, farbe, rahmen) not in belegt
            ]
            if frei:
                return frei
        return []

    def _platz(self) -> None:
        if len(self._eintraege) >= self.grenze:
            raise SpielerFehler("voll", f"Es gibt schon {len(self._eintraege)} Spieler, mehr als {self.grenze} sind nicht eingestellt.")

    def _freies_bild(self) -> Bild:
        frei = self.freie_bilder()
        if not frei:
            raise SpielerFehler("bild", "Es ist kein Bild mehr frei.")
        return secrets.choice(frei)

    def _neue_kennung(self) -> str:
        vergeben = set(self._eintraege) | self._defekt | {eintrag[0] for eintrag in self._im_korb()}
        while True:
            kennung = secrets.token_hex(4)
            if kennung not in vergeben:
                return kennung

    @_gesperrt_halten
    def anlegen(self, name: str, bild: Optional[Bild] = None, altersstufe: str = "erwachsene", heute: Optional[date] = None) -> Eintrag:
        """Add a player and write their file. Without ``bild`` a free one is chosen."""
        self._platz()
        try:
            name = lernstand.pruefe_name(name)
            altersstufe = lernstand.pruefe_altersstufe(altersstufe)
            if bild is None:
                bild = self._freies_bild()
            else:
                bild = lernstand.pruefe_bild(bild)
                if bild in self._belegt():
                    raise SpielerFehler("bild", "Dieses Bild hat schon jemand.")
        except StandFehler as fehler:
            raise SpielerFehler("wert", str(fehler)) from fehler
        tag = (heute or date.today()).isoformat()
        stand = Spielstand(self._neue_kennung(), name, bild, altersstufe, angelegt=tag, zuletzt_am=tag)
        if not self._schreibe(stand):
            raise SpielerFehler("speichern", "Der Spieler lässt sich nicht speichern.")
        self._eintraege[stand.kennung] = _eintrag(stand)
        return self._eintraege[stand.kennung]

    @_gesperrt_halten
    def aendern(self, kennung: str, name: Optional[str] = None, bild: Optional[Bild] = None, altersstufe: Optional[str] = None) -> Eintrag:
        """Change name, picture or age group of a player."""
        self._bekannt(kennung)
        stand = self._stand(kennung).kopie()
        if self._eintraege[kennung].hinweis is not None:
            raise SpielerFehler("gesperrt", "Dieser Spieler kann gerade nicht geändert werden.")
        try:
            if name is not None:
                stand.name = lernstand.pruefe_name(name)
            if altersstufe is not None:
                stand.altersstufe = lernstand.pruefe_altersstufe(altersstufe)
            if bild is not None:
                bild = lernstand.pruefe_bild(bild)
                if bild != stand.bild and bild in self._belegt():
                    raise SpielerFehler("bild", "Dieses Bild hat schon jemand.")
                stand.bild = bild
        except StandFehler as fehler:
            raise SpielerFehler("wert", str(fehler)) from fehler
        if not self._schreibe(stand):
            raise SpielerFehler("speichern", "Die Änderung lässt sich nicht speichern.")
        self._offen[kennung] = stand
        self._ungesichert.discard(kennung)
        self._eintraege[kennung] = _eintrag(stand)
        return self._eintraege[kennung]

    # --- progress

    @_gesperrt_halten
    def verbuche(
        self, kennung: str, lektion: str, aufgabe: str, ergebnis: str, tippstufe: int = 0, fehler: int = 0, heute: Optional[date] = None
    ) -> bool:
        """Note an attempt at a task and save it.

        Returns False if it could not be saved; it is kept in memory then, and
        the next save writes it too. The guest is never saved and gets True.
        """
        stand = self._stand(kennung)
        try:
            stand.verbuche(lektion, aufgabe, ergebnis, tippstufe, fehler, heute or date.today())
        except StandFehler as grund:
            raise SpielerFehler("wert", str(grund)) from grund
        if kennung == GAST:
            return True
        hinweis = self._eintraege[kennung].hinweis
        self._eintraege[kennung] = _eintrag(stand, hinweis)
        self._ungesichert.add(kennung)
        return self.sichere(kennung)

    @_gesperrt_halten
    def sichere(self, kennung: str) -> bool:
        """Write what of a player is only in memory. Returns False if something still is."""
        if kennung not in self._ungesichert:
            return True
        if self._eintraege[kennung].hinweis is not None or not self._schreibe(self._offen[kennung]):
            return False
        self._ungesichert.discard(kennung)
        return True

    @_gesperrt_halten
    def schliesse(self, kennung: str) -> bool:
        """The player has stopped practising: forget their progress in memory.

        Returns False if something of it is not saved. It is then kept for
        another try, unless the file must not be written at all.
        """
        gesichert = self.sichere(kennung)
        if gesichert or self._eintraege[kennung].hinweis is not None:
            self._offen.pop(kennung, None)
            self._ungesichert.discard(kennung)
        return gesichert

    def _schreibe(self, stand: Spielstand) -> bool:
        try:
            lernstand.schreibe_datei(self._spieler_ordner / f"{stand.kennung}.json", lernstand.als_bytes(stand))
        except (OSError, StandFehler) as fehler:
            logger.warning("Trainer: Lernstand %s nicht gespeichert: %s", stand.kennung, fehler)
            return False
        return True

    # --- deleting

    def _dateien(self, kennung: str) -> List[str]:
        """Return the names of all files of a player, the file itself last."""
        namen = [name for name in os.listdir(self._spieler_ordner) if name.startswith(kennung + ".")]
        return sorted(namen, key=lambda name: (name == f"{kennung}.json", name))

    @_gesperrt_halten
    def loeschen(self, kennung: str, sofort: bool = False, heute: Optional[date] = None) -> None:
        """Delete a player. For ``PAPIERKORB_TAGE`` days they can be brought
        back, unless ``sofort`` is set. Raises SpielerFehler."""
        if kennung not in self._eintraege and kennung not in self._defekt:
            raise SpielerFehler("unbekannt", "Diesen Spieler gibt es nicht.")
        if kennung in self._eintraege:
            self.sichere(kennung)  # what is brought back later is up to date; a full disk must not stop deleting
        try:
            if sofort:
                for name in self._dateien(kennung):
                    os.unlink(self._spieler_ordner / name)
            else:
                self._in_den_korb(kennung, heute or date.today())
        except OSError as fehler:
            raise SpielerFehler("speichern", f"Der Spieler lässt sich nicht löschen: {fehler}") from fehler
        lernstand.ordner_sichern(self._spieler_ordner)
        self._eintraege.pop(kennung, None)
        self._defekt.discard(kennung)
        self._offen.pop(kennung, None)
        self._ungesichert.discard(kennung)

    def _in_den_korb(self, kennung: str, heute: date) -> None:
        ziel = self._korb / f"{kennung}.{heute.isoformat()}"
        ziel.mkdir(mode=0o700, parents=True, exist_ok=True)
        verschoben: List[str] = []
        try:
            for name in self._dateien(kennung):
                os.replace(self._spieler_ordner / name, ziel / name)
                verschoben.append(name)
        except OSError:
            for name in verschoben:
                os.replace(ziel / name, self._spieler_ordner / name)
            raise
        lernstand.ordner_sichern(ziel)
        lernstand.ordner_sichern(self._korb)

    def _im_korb(self) -> List[Tuple[str, str, Path]]:
        """Return id, date of deletion and folder of everybody in the bin."""
        try:
            namen = sorted(os.listdir(self._korb))
        except OSError:
            return []
        treffer = (_GELOESCHT.match(name) for name in namen)
        return [(fund[1], fund[2], self._korb / fund[0]) for fund in treffer if fund]

    @_gesperrt_halten
    def papierkorb(self) -> List[Tuple[Eintrag, str]]:
        """Return who can be brought back, each with the day they were deleted."""
        gefunden = []
        for kennung, am, ordner in self._im_korb():
            if kennung in self._eintraege:
                continue
            for name in (f"{kennung}.json", f"{kennung}.json.bak"):
                try:
                    roh = lernstand.lies_datei(ordner / name)
                    try:
                        stand = lernstand.aus_bytes(roh, kennung)
                    except lernstand.NeuereVersion:
                        stand = lernstand.anschein(roh, kennung)
                except (OSError, StandFehler):
                    continue
                gefunden.append((_eintrag(stand), am))
                break
        return gefunden

    @_gesperrt_halten
    def wiederherstellen(self, kennung: str) -> Eintrag:
        """Bring a deleted player back. Somebody else may have taken their
        picture in the meantime; they then get a free one."""
        passend = [eintrag for eintrag in self.papierkorb() if eintrag[0].kennung == kennung]
        if not passend:
            raise SpielerFehler("unbekannt", "Diesen Spieler gibt es im Papierkorb nicht.")
        self._platz()
        belegt = self._belegt()
        _, am = max(passend, key=lambda eintrag: eintrag[1])
        ordner = self._korb / f"{kennung}.{am}"
        try:
            for name in sorted(os.listdir(ordner), key=lambda name: name != f"{kennung}.json"):
                os.replace(ordner / name, self._spieler_ordner / name)
        except OSError as fehler:
            raise SpielerFehler("speichern", f"Der Spieler lässt sich nicht zurückholen: {fehler}") from fehler
        try:
            ordner.rmdir()
        except OSError:
            pass  # empty it is not; the bin is cleared after its days
        lernstand.ordner_sichern(self._spieler_ordner)
        if self._lade(kennung) is None:
            raise SpielerFehler("unbekannt", "Der Lernstand dieses Spielers lässt sich nicht lesen.")
        eintrag = self._eintraege[kennung]
        if eintrag.bild in belegt and eintrag.hinweis is None:
            try:
                eintrag = self.aendern(kennung, bild=self._freies_bild())
                self.schliesse(kennung)
            except SpielerFehler as fehler:  # the player is back, two share a picture until one changes it
                logger.warning("Trainer: %s behält das doppelte Bild: %s", kennung, fehler)
        return eintrag

    @_gesperrt_halten
    def raeume_papierkorb(self, heute: Optional[date] = None) -> None:
        """Remove for good who was deleted ``PAPIERKORB_TAGE`` days ago or earlier."""
        heute = heute or date.today()
        for _, am, ordner in self._im_korb():
            try:
                alter = (heute - date.fromisoformat(am)).days
            except ValueError:
                continue
            if alter >= PAPIERKORB_TAGE:
                shutil.rmtree(ordner, ignore_errors=True)
