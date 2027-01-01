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

"""The chess trainer inside PicoChess: it borrows the board, the clock and the voice.

While a lesson runs the game of PicoChess rests, unchanged: no engine works, the
clock stands, and nothing that the pieces show is a move or a command for it.
The positions of the board go to the lesson (``Sitzung``) instead, the pages
send their actions here, and what the trainer has to say goes to the clock on
the table as a short text, to the voice if the speaker has the clip, and to the
board view of the display.

At the end the pieces are brought back to where the game stood (or to the
starting position), with the help of the board view. Only then PicoChess looks
at them again, so that the way back is no move, no takeback and no new game.

This module and ``web.py`` are the only ones of the package that know PicoChess.
Everything runs in the shared event loop; reading the lessons and the files of
the players waits in a worker thread.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import time
from pathlib import Path
from typing import Any, Awaitable, Coroutine, Dict, Iterable, List, Mapping, Optional, Set, Tuple, Union

import chess

import pairing_ipc
from appboard.host import appboard_on
from boardview import hand_moves, picture, plan
from boardview.picture import way_of_hints
from dgt import fork_texts
from dgt.api import Dgt, Event, Message
from dgt.util import BeepLevel, EBoard, Mode, flip_board_fen
from lichess.host import lichess_online
from screenplay import leave_screen
from trainer import brett, gate, lektion as lektionen, texte
from trainer.ablauf import AUFSTELLEN, ZIEHEN, ZURUECK, Abgelehnt
from trainer.lernstand import ALTERSSTUFEN, Bild
from trainer.sitzung import Sitzung
from trainer.spieler import GAST, GRENZE, Eintrag, SpielerFehler, Spielerverzeichnis, heisst_jemand_so
from twoplayers.host import two_players_hold, two_players_let_go
from uci.engine import FairPlayLock
from utilities import DispatchDgt, DisplayMsg, Observable

logger = logging.getLogger(__name__)

# These have nothing to do with a game. Lichess and the app board answer themselves why they do not work now.
PASSED_ON = (
    Event.LICHESS,
    Event.APPBOARD,
    Event.KEYBOARD_BUTTON,
    Event.KEYBOARD_FEN,
    Event.EXIT_MENU,
    Event.SET_VOICE,
    Event.SHOW_ENGINENAME,
    Event.PICOCOMMENT,
    Event.EMAIL_LOG,
    Event.UPDATE_PICO,
    Event.UPDATE_ENGINES,
    Event.BOARD_CONNECTION_LOST,
    Event.BOARD_CONNECTION_RESTORED,
    Event.SHUTDOWN,
    Event.REBOOT,
    Event.RESTART,
    Event.EXIT,
)
# These come by themselves, or only prepare something that is refused right after. Nobody waits for an answer.
DROPPED = (
    Event.FEN,
    Event.LEVEL,
    Event.SET_PGN_REPLAY_TUTOR_REGENERATION,
    Event.BEST_MOVE,
    Event.NEW_PV,
    Event.NEW_SCORE,
    Event.NEW_DEPTH,
    Event.START_SEARCH,
    Event.STOP_SEARCH,
    Event.OUT_OF_TIME,
    Event.CLOCK_TIME,
    Event.PROMOTION,
    Event.DRAWRESIGN,
)
# In these modes somebody else has the board.
OTHER_MODES = (Mode.REMOTE, Mode.ENGINE_MATCH)
# Boards that do not tell which piece stands where: their lessons are solved on the display.
WITHOUT_PIECES = (EBoard.NOEBOARD, EBoard.CITRINE, EBoard.OSA)
NO_PIECES = "8/8/8/8/8/8/8/8"

#: The trainer is off; a lesson runs; the pieces are brought back for the game.
AUS, LEKTION, RUECKBAU = "aus", "lektion", "rueckbau"
#: How the trainer can be left: back to the game as it stood, to a new game, or at once as the pieces stand.
ZIELE = ("partie", "neu", "sofort")
#: Seconds a short text stays on the clock on the table.
TEXT_DAUER = 2.0
#: Milliseconds before the display says that pieces stand wrong in the middle of a task.
#: The way to set up a task and the way back are shown at once.
FALSCH_NACH = 3000
#: Seconds after a change on the board in which PicoChess may still be taking a move and starting its answer.
ZUG_KOMMT = 3.0
#: The buttons of the clock that open and work its menu, and both ends of its lever. They mean nothing in a lesson.
KNOEPFE = (0, 1, 2, 3, 4, 0x40, -0x40)
#: Seconds without anything from the player after which a lesson no longer holds back an update.
VERLASSEN_NACH = 600.0
#: A page waits at most so long for news, in seconds, and so many pages wait at a time.
WARTEN = 25.0
MAX_WARTENDE = 32
#: Seconds after the start of PicoChess before the bin of the players is looked at first, and between two looks.
PFLEGE_NACH, PFLEGE_TAKT = 60.0, 3600.0
#: seconds before the folder of the players is tried again when it could not be used
NEUER_VERSUCH = 60.0
#: Seconds the computer gets to say whether its clock is set.
UHR_FRIST = 10.0
#: How often the driver is asked whether its board is still there, in seconds.
BRETT_TAKT = 1.0


class TrainerHost:
    """PicoChess, as the trainer sees it."""

    def __init__(
        self,
        main: Any,
        ordner: Union[str, Path] = lektionen.ORDNER,
        spieler_ordner: Union[str, Path, None] = None,
        grenze: int = GRENZE,
    ) -> None:
        self.main = main
        self.grenze = grenze
        #: the day on which the bin of the players was last looked at
        self._geraeumt: Optional[datetime.date] = None
        #: what the pages of PicoChess were told last: whether the trainer has the board
        self._gemeldet: Optional[bool] = None
        #: why the players cannot be used and when that was found out, None as long as they can
        self._spieler_fehler: Optional[Tuple[str, float]] = None
        self.ordner = Path(ordner)
        self.spieler_ordner = spieler_ordner
        #: the lessons, None until they are read
        self.lektionen: Optional[Tuple[lektionen.Lektion, ...]] = None
        #: how many lesson files were left out
        self.ausgelassen = 0
        self.stufe = AUS
        self.sitzung: Optional[Sitzung] = None
        #: whether the board tells which piece stands where; without that, everything is solved on the display
        self.mit_brett = False
        self.spieler = GAST
        self.spielername = ""
        #: True while the progress of the player could not be written
        self.nicht_gespeichert = False
        #: the pieces on the board as PicoChess sees them, None while nothing is known
        self.steine: Optional[str] = None
        #: the same as the board itself has reported them last, None if it has said nothing since the trainer began
        self._roh: Optional[str] = None
        self._davor: Optional[str] = None  # the pieces as the display knew them when the lesson began
        self.verbunden = True
        #: how the trainer is being left (one of ``ZIELE``), None while nobody has asked for that
        self._weg: Optional[str] = None
        #: the last position that the board or PicoChess has told the display, and when it changed
        self._gesehen: Optional[str] = None
        self._bewegt = float("-inf")
        self._haelt_uhr = False
        #: goes up with every change of what a page shows
        self.nr = 0
        self._wartende: Set["asyncio.Future[None]"] = set()
        self._ansicht: Optional[Dict[str, Any]] = None
        self._ansicht_aus: Optional[Tuple[Any, ...]] = None
        self._seite: Optional[Tuple[Dict[str, Any], bool, Dict[str, Any]]] = None
        self._wege: Tuple[Any, Dict[str, Optional[int]]] = (None, {})
        self._weg_zurueck: Tuple[Any, ...] = (None, None, None)
        self._zuletzt = 0.0
        self._turn = asyncio.Lock()
        self._verzeichnis: Optional[Spielerverzeichnis] = None
        #: the passwords of the players (accounts/service.py), None where there are none
        self.konten: Any = None
        self._oeffnen = asyncio.Lock()
        self._arbeit: "Optional[asyncio.Queue[Awaitable[None]]]" = None
        self._wecker: Optional[asyncio.TimerHandle] = None
        self._brettwache: Optional[asyncio.TimerHandle] = None
        self._tasks: "Set[asyncio.Task[Any]]" = set()

    # ------------------------------------------------------------ what is there

    @property
    def on(self) -> bool:
        """The trainer has the board: PicoChess rests."""
        return self.stufe != AUS

    def in_use(self) -> bool:
        """Somebody is practising, so that nothing may interrupt. A lesson left behind does not count."""
        return self.on and time.monotonic() - self._zuletzt < VERLASSEN_NACH

    @property
    def _vorher(self) -> str:
        """The game that rests, which is where the pieces go back to.

        Read anew every time: a move that PicoChess was just taking when the lesson
        began still gets into the game a moment later.
        """
        return str(self.main.state.game.board_fen())

    @property
    def ziel(self) -> Optional[str]:
        """Where the pieces go at the end, None while the trainer is not being left."""
        if self._weg is None:
            return None
        return chess.STARTING_BOARD_FEN if self._weg == "neu" else self._vorher

    def _do(self, job: Coroutine[Any, Any, Any]) -> None:
        task: "asyncio.Task[Any]" = asyncio.get_running_loop().create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def lies_lektionen(self) -> None:
        """Read the lessons. This calculates, so it is done in a thread; nothing of it can raise."""
        gelesen, fehler = await asyncio.to_thread(lektionen.lade_ordner, self.ordner)
        self.lektionen = tuple(gelesen)
        self.ausgelassen = len(fehler)
        for einer in fehler:
            logger.warning("trainer: lesson file left out (%s): %s", einer.art, "; ".join(einer.meldungen))
        logger.info("trainer: %d lessons read, %d files left out", len(gelesen), len(fehler))
        self._neu()

    async def verzeichnis(self) -> Spielerverzeichnis:
        """Return the players, read on the first call. Raises SpielerFehler if their folder cannot be used."""
        async with self._oeffnen:
            if self._verzeichnis is None:
                verzeichnis = Spielerverzeichnis(self.spieler_ordner, self.grenze)
                await asyncio.to_thread(verzeichnis.oeffne)
                self._spieler_fehler = None
                self._verzeichnis = verzeichnis
            return self._verzeichnis

    # ------------------------------------------------------------ the players

    async def spielerliste(self) -> Dict[str, Any]:
        """Return who can practise, for the page. No progress is in it.

        Reading the players takes seconds where there are many, so until it is
        done the answer only says so (``bereit``) and the reading goes on. Where
        their folder cannot be used, the answer says why (``fehler``), so that the
        page offers the guest; another try is made only now and then.
        """
        if self._verzeichnis is None:
            fehler = self._spieler_fehler
            if not self._oeffnen.locked() and (fehler is None or time.monotonic() - fehler[1] >= NEUER_VERSUCH):
                self._do(self._oeffne_leise())
            if fehler is None:
                return {"bereit": False}
            return {"bereit": True, "fehler": fehler[0], "spieler": [], "defekte": [], "papierkorb": [], "frei": []}
        verzeichnis = self._verzeichnis

        def lies() -> Dict[str, Any]:
            return {
                "bereit": True,
                "spieler": [self._zeige_eintrag(eintrag) for eintrag in verzeichnis.liste()],
                "defekte": verzeichnis.defekte(),
                "papierkorb": [{**self._zeige_eintrag(eintrag), "am": am} for eintrag, am in verzeichnis.papierkorb()],
                "frei": [{"symbol": b.symbol, "farbe": b.farbe, "rahmen": b.rahmen} for b in verzeichnis.freie_bilder()],
                "grenze": verzeichnis.grenze,
            }

        return await asyncio.to_thread(lies)

    async def _oeffne_leise(self) -> None:
        try:
            await self.verzeichnis()
        except SpielerFehler as fehler:
            logger.warning("trainer: the players cannot be used (%s)", fehler.art)
            self._spieler_fehler = (str(fehler), time.monotonic())
        except Exception:  # nothing may get out of the tasks of PicoChess: that would end it
            logger.exception("trainer: the players could not be read")
            self._spieler_fehler = (texte.ABSAGEN["fehler"], time.monotonic())

    @staticmethod
    def _zeige_eintrag(eintrag: Eintrag) -> Dict[str, Any]:
        return {
            "kennung": eintrag.kennung,
            "name": eintrag.name,
            "bild": {"symbol": eintrag.bild.symbol, "farbe": eintrag.bild.farbe, "rahmen": eintrag.bild.rahmen},
            "altersstufe": eintrag.altersstufe,
            "zuletzt_am": eintrag.zuletzt_am,
            "hinweis": eintrag.hinweis,
        }

    async def lernstand(self, kennung: str) -> Dict[str, Any]:
        """Return which tasks a player has solved, and where they were last. Raises SpielerFehler."""
        verzeichnis = await self.verzeichnis()
        stand = await asyncio.to_thread(verzeichnis.lies, kennung)
        if not (self.stufe == LEKTION and self.spieler == kennung):
            await asyncio.to_thread(self._vergiss, verzeichnis, kennung)  # only looked at: not held in memory
        return {
            "geloest": [name for name, aufgabe in stand.aufgaben.items() if aufgabe.geloest],
            "zuletzt": None if stand.zuletzt is None else {"lektion": stand.zuletzt.lektion, "aufgabe": stand.zuletzt.aufgabe},
        }

    @staticmethod
    def _vergiss(verzeichnis: Spielerverzeichnis, kennung: str) -> None:
        if kennung != GAST:
            try:
                verzeichnis.schliesse(kennung)
            except KeyError:  # deleted meanwhile
                pass

    async def spieler_aktion(
        self, daten: Mapping[str, Any], nur: Optional[str] = None, besucher: Any = None, adresse: str = ""
    ) -> None:
        """Add, change, delete or bring back a player. Raises SpielerFehler, or AccountError where a password is asked.

        A device that is limited to the player ``nur`` cannot take the name of another one. Whether
        ``besucher`` (accounts.service.Visitor) may add a player is for the accounts to say; at the
        display ``von`` names who allows it, with ``passwort``.
        """
        name = daten.get("aktion")
        verzeichnis = await self.verzeichnis()
        kennung = daten.get("kennung")
        if name in ("aendern", "loeschen", "wiederherstellen") and not isinstance(kennung, str):
            raise SpielerFehler("unbekannt", "Diesen Spieler gibt es nicht.")
        wer = str(kennung)  # checked above wherever it is used
        if name == "anlegen":
            bild = self._bild_von(daten)

            def lege_an() -> None:
                verzeichnis.anlegen(daten.get("name"), bild, daten.get("altersstufe") or "erwachsene")  # type: ignore[arg-type]

            if self.konten is None:
                if nur is not None:  # nobody is there to say that a limited device may
                    raise SpielerFehler("nur_eigener", texte.ABSAGEN["nur_eigener"])
                await asyncio.to_thread(lege_an)
            else:  # comparing a password takes a while: not under the lock of the actions, or a lesson would wait
                await self.konten.add(besucher, daten.get("name"), daten.get("von"), daten.get("passwort"), adresse, lege_an)
        elif name == "aendern":
            async with self._turn:  # of two who want the same name, only one gets it
                if nur is not None and await asyncio.to_thread(heisst_jemand_so, verzeichnis, wer, daten.get("name")):
                    raise SpielerFehler("name_vergeben", texte.ABSAGEN["name_vergeben"])
                await asyncio.to_thread(
                    verzeichnis.aendern, wer, daten.get("name"), self._bild_von(daten), daten.get("altersstufe")
                )
        elif name == "loeschen":
            # Under the lock of the actions, so that no lesson for this player begins meanwhile.
            async with self._turn:
                if self.stufe == LEKTION and self.spieler == kennung:
                    raise SpielerFehler("uebt", texte.ABSAGEN["uebt"])
                sofort = daten.get("sofort") is True
                if self.konten is None:
                    await asyncio.to_thread(verzeichnis.loeschen, wer, sofort)
                elif not await self.konten.delete(wer, lambda: verzeichnis.loeschen(wer, sofort)):
                    raise SpielerFehler("verwalter", texte.ABSAGEN["verwalter"])
                await self._zugang_weg([wer], sofort)
        elif name == "wiederherstellen":
            await asyncio.to_thread(verzeichnis.wiederherstellen, wer)
        elif name == "papierkorb_leeren":
            await self._zugang_weg(await asyncio.to_thread(verzeichnis.leere_papierkorb), True)
        else:
            raise SpielerFehler("unbekannt_befehl", texte.ABSAGEN["unbekannt"])

    async def _zugang_weg(self, kennungen: Iterable[str], endgueltig: bool) -> None:
        """Sign the devices of deleted players out. The player is gone already, so a full disk is only noted."""
        if self.konten is None:
            return
        for kennung in kennungen:
            try:
                await self.konten.went(kennung, endgueltig)
            except Exception:
                logger.exception("trainer: the password of a deleted player could not be removed")

    @staticmethod
    def _bild_von(daten: Mapping[str, Any]) -> Optional[Bild]:
        bild = daten.get("bild")
        if bild is None:
            return None
        if not isinstance(bild, dict):
            raise SpielerFehler("wert", "Das ist kein Bild.")
        return Bild(bild.get("symbol"), bild.get("farbe"), bild.get("rahmen", 0))  # type: ignore[arg-type]

    # --- the bin of the players

    async def pflege(self) -> None:
        """Remove about once a day who has been in the bin for long enough; runs as long as PicoChess does."""
        await self._oeffne_leise()
        warten = PFLEGE_NACH
        while True:
            await asyncio.sleep(warten)
            warten = PFLEGE_TAKT
            try:
                await self.raeume()
            except Exception:  # the trainer must never end PicoChess
                logger.exception("trainer: the bin could not be looked at")

    async def raeume(self) -> None:
        """Look at the bin once a day, and only when the clock of the computer is set.

        A Raspberry Pi has no clock of its own: before it has asked the network it
        may be days ahead, and one look then could delete a player too early.
        """
        if self._geraeumt == datetime.date.today() or not await uhr_gestellt():
            return
        heute = datetime.date.today()  # only now: the clock may have been set while we asked
        verzeichnis = await self.verzeichnis()
        weg = await asyncio.to_thread(verzeichnis.raeume_papierkorb, heute)
        self._geraeumt = heute
        await self._zugang_weg(weg, True)
        if weg:
            logger.info("trainer: %d deleted players removed for good", len(weg))

    def _hat_figuren(self) -> bool:
        """Return whether the board tells which piece stands where."""
        art = getattr(self.main, "board_type", EBoard.NOEBOARD)
        if art in WITHOUT_PIECES:
            return False
        if art == EBoard.CERTABO:
            # A Sentio is driven as a Certabo, but has no chips to read: it knows occupied squares only. The driver
            # has found chips (piece_recognition), or it has taken a line without them (initial_position_received).
            protokoll = getattr(getattr(getattr(self.main, "dgtboard", None), "agent", None), "brd", None)
            if protokoll is not None and getattr(protokoll, "initial_position_received", False):
                return bool(getattr(protokoll, "piece_recognition", True))
        return True

    def _treiber_weiss(self) -> Optional[bool]:
        """Return what the driver knows of its board: it is there, it is gone, or None where nothing tells.

        A value is read; the driver is never asked. Its question, ``is_connected()``, is not harmless: the
        driver of the DGT board takes a line that is not open for a board it has lost and begins to look for
        one, in Bluetooth as well, until PicoChess is started again. PicoChess keeps that driver also where no
        board is set and never starts it there. So without a board nothing is read either: a driver that was
        never started knows of none, and that is not a board that has gone.
        """
        if getattr(self.main, "board_type", EBoard.NOEBOARD) == EBoard.NOEBOARD:
            return None
        ist = getattr(getattr(self.main, "dgtboard", None), "connected", None)
        return ist if isinstance(ist, bool) else None

    def _ist_verbunden(self) -> bool:
        try:
            return self._treiber_weiss() is not False
        except Exception:  # a driver in trouble must not keep the trainer from starting
            return True

    def _sprache(self) -> str:
        return str(self.main.state.dgttranslate.language)

    # ---------------------------------------------------------------- the pages

    def _melde_seiten(self) -> None:
        """Tell the pages of PicoChess whether the trainer has the board, so that they offer the way to it."""
        if self._gemeldet == self.on:
            return
        self._gemeldet = self.on
        from server import EventHandler  # local import: server imports the handlers of the trainer

        status = {"enabled": self.on}
        self.main.shared.setdefault("system_info", {})["trainer"] = status
        EventHandler.write_to_clients({"event": "SystemInfo", "msg": {"trainer": status}})

    def _neu(self) -> None:
        """Something that a page shows has changed."""
        self._melde_seiten()
        self.nr += 1
        wartende, self._wartende = self._wartende, set()
        for einer in wartende:
            if not einer.done():
                einer.set_result(None)

    async def warte(self, nr: int, sekunden: float = WARTEN) -> None:
        """Return when the state is another than number ``nr``, or after ``sekunden``."""
        if nr != self.nr:
            return
        if len(self._wartende) >= MAX_WARTENDE:
            await asyncio.sleep(1.0)  # no place to wait: the page shall not ask again at once
            return
        loop = asyncio.get_running_loop()
        zukunft: "asyncio.Future[None]" = loop.create_future()
        self._wartende.add(zukunft)

        def genug() -> None:
            if not zukunft.done():
                zukunft.set_result(None)

        wecker = loop.call_later(max(0.0, min(sekunden, WARTEN)), genug)
        try:
            await zukunft
        finally:
            wecker.cancel()
            self._wartende.discard(zukunft)

    def warum_nicht(self) -> Optional[str]:
        """Return why no lesson can begin now (a key of ``texte.ABSAGEN``), or None."""
        main = self.main
        state = main.state
        if self.lektionen is None:
            return "liest"
        if self.on:
            return None
        if lichess_online(main):
            return "lichess"
        if appboard_on(main):
            return "app"
        if two_players_hold(main):
            return "zu_zweit"
        if FairPlayLock.active():
            return "gesperrt"
        if state.interaction_mode in OTHER_MODES:
            return "spielart"
        if state.set_position_ack_pending or state.position_checkpoint_restore_pending:
            return "stellung_offen"
        if main.engine is not None and main.engine.is_thinking():
            return "engine_rechnet"
        if state.done_computer_fen is not None:
            return "zug_offen"
        if self._zug_kommt():
            return "engine_rechnet"
        return None

    def _zug_kommt(self) -> bool:
        """Return whether PicoChess is still taking a move that was just made, or is about to answer it.

        It needs most of a second to take a move, and its answer from the opening book
        comes half a second later still. A lesson that began in between found a clock
        running and an answer that nobody announced. Only for some seconds after the
        pieces have changed: nothing that stays as it is may keep the trainer out.
        """
        main, state = self.main, self.main.state
        if time.monotonic() - self._bewegt >= ZUG_KOMMT or not main.eng_plays():
            return False
        steine, partie = state.dgtmenu.get_dgt_fen(), state.game.board_fen()
        if steine != partie:
            return steine in state.legal_fens  # a move stands on the board that the game does not have yet
        return not state.is_user_turn()  # the game has it, and the answer is due

    def uebersicht(self, altersstufe: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return the lessons for a page that offers them. All texts are plain text."""
        return [
            {
                "id": eine.id,
                "titel": eine.titel,
                "einleitung": None if eine.einleitung is None else eine.einleitung.fuer(altersstufe),
                "aufgaben": [{"id": aufgabe.id, "titel": aufgabe.titel, "am_brett": aufgabe.am_brett()} for aufgabe in eine.ablauf()],
            }
            for eine in self.lektionen or ()
        ]

    def status(self, nur: Optional[str] = None) -> Dict[str, Any]:
        """Return what a page needs to draw the trainer. It never holds a solution before the task is over.

        For a device that is limited to the player ``nur`` a lesson of somebody
        else is only a reason why none can begin.
        """
        if self.besetzt(nur):
            return {
                "nr": self.nr,
                "an": False,
                "stufe": AUS,
                "bereit": self.lektionen is not None,
                "ausgelassen": self.ausgelassen,
                "sperre": {"grund": "besetzt", "text": texte.ABSAGEN["besetzt"]},
            }
        grund = self.warum_nicht()
        status: Dict[str, Any] = {
            "nr": self.nr,
            "an": self.on,
            "stufe": self.stufe,
            "bereit": self.lektionen is not None,
            "ausgelassen": self.ausgelassen,
            "sperre": None if grund is None else {"grund": grund, "text": texte.ABSAGEN[grund]},
        }
        if not self.on:
            return status
        status["ansicht"] = self.ansicht()
        status["rueckweg"] = self._rueckwege()
        if self.stufe == RUECKBAU:
            ziel = self.ziel or self._vorher
            steine, griffe = self.steine, None
            if steine is not None:
                steine, _, griffe = self._zurueck()
            status["rueckbau"] = {
                "text": texte.sage("partie" if ziel == self._vorher else "neue_partie"),
                "ziel": ziel,
                "steine": steine,
                "handgriffe": griffe,
            }
            status["kann"] = ["start", "beenden"]
            return status
        sitzung = self.sitzung
        assert sitzung is not None
        status.update(sitzung.status())
        status["spieler"] = {"kennung": self.spieler, "name": self.spielername}
        status["nicht_gespeichert"] = texte.sage("nicht_gespeichert") if self.nicht_gespeichert else None
        sicht, soll = sitzung.sicht(), sitzung.soll()
        status["aufbau"] = None
        if sicht is not None and soll is not None and sitzung.lauf.zustand == AUFSTELLEN:
            status["aufbau"] = {"handgriffe": self._handgriffe(sicht, soll)}
        status["kann"] = list(status["kann"]) + ["start", "beenden"]
        return status

    @staticmethod
    def _handgriffe(steine: chess.BaseBoard, ziel: chess.BaseBoard) -> int:
        return hand_moves(plan(steine, ziel))

    def _rueckwege(self) -> Dict[str, Optional[int]]:
        """Return how many pieces have to be taken into the hand for each way to leave, None if nobody knows."""
        vorher = self._vorher
        if self._wege[0] != (self.steine, vorher) or not self._wege[1]:
            wege: Dict[str, Optional[int]] = {"partie": None, "neu": None}
            if self.steine is not None and self.mit_brett and self.verbunden:
                steine = chess.BaseBoard(self.steine)
                wege["partie"] = self._handgriffe(steine, chess.BaseBoard(vorher))
                start = chess.BaseBoard()
                wege["neu"] = min(self._handgriffe(steine, start), self._handgriffe(brett.gedreht(steine), start))
            self._wege = ((self.steine, vorher), wege)
        return dict(self._wege[1])

    # ------------------------------------------------------------ the board view

    def ansicht(self) -> Optional[Dict[str, Any]]:
        """Return the picture for the board view, the same object while nothing has changed.

        The way to set up a task is what the trainer has to say, not a hint that can be
        switched off; the setting only decides whether the marks blink.
        """
        bild = self._bild()
        if bild is None:
            return None
        blinken = way_of_hints(self.main.shared) == "blink"
        if self._seite is None or self._seite[0] is not bild or self._seite[1] != blinken:
            self._seite = (bild, blinken, {**bild, "blink": blinken})
        return self._seite[2]

    def _bild(self) -> Optional[Dict[str, Any]]:
        """What the board view shows: the pieces as they stand, and where they have to go."""
        aus = self._bild_aus()
        if aus != self._ansicht_aus:
            self._ansicht_aus = aus
            self._ansicht = None
            if aus is not None:
                _, _, steine, ziel, warten = aus
                self._ansicht = picture(
                    chess.BaseBoard(steine),
                    None if ziel is None else chess.BaseBoard(ziel),
                    language=self._sprache(),
                    stay=True,
                    wait=warten,
                )
        return self._ansicht

    def _bild_aus(self) -> Optional[Tuple[Any, ...]]:
        """Return what the picture is made from, None if the board is not looked at."""
        if self.steine is None or not self.verbunden:
            return None
        if self.stufe == RUECKBAU:
            steine, ziel, _ = self._zurueck()
            return (self.stufe, self._sprache(), steine, ziel, 0)
        sitzung = self.sitzung
        if sitzung is None or self.stufe != LEKTION:
            return None
        sicht, soll = sitzung.sicht(), sitzung.soll()
        if sicht is None or soll is None:
            return None
        zustand = sitzung.lauf.zustand
        if zustand in (AUFSTELLEN, ZURUECK):
            return (self.stufe, self._sprache(), sicht.board_fen(), soll.board_fen(), 0)
        if zustand == ZIEHEN and sitzung.befund == brett.UNKLAR:
            return (self.stufe, self._sprache(), sicht.board_fen(), soll.board_fen(), FALSCH_NACH)
        return (self.stufe, self._sprache(), sicht.board_fen(), None, None)  # a piece in the hand is no mistake

    def _zurueck(self) -> Tuple[str, str, int]:
        """Return the pieces on the way back as the player sees them, where they go, and the hand moves left.

        A new game may be set up from either side. The side that is nearer counts.
        """
        assert self.steine is not None
        ziel = self.ziel or self._vorher
        if self._weg_zurueck[:2] != (self.steine, ziel):
            jetzt, soll = chess.BaseBoard(self.steine), chess.BaseBoard(ziel)
            steine, griffe = self.steine, self._handgriffe(jetzt, soll)
            if ziel == chess.STARTING_BOARD_FEN:
                anders = self._handgriffe(brett.gedreht(jetzt), soll)
                if anders < griffe:
                    steine, griffe = flip_board_fen(self.steine), anders
            self._weg_zurueck = (self.steine, ziel, (steine, ziel, griffe))
        return self._weg_zurueck[2]

    # ------------------------------------------------------- one after the other

    def _spaeter(self, job: Awaitable[None]) -> None:
        """Do something that waits (clock, voice, disk) after what was asked for before."""
        if self._arbeit is None:
            self._arbeit = asyncio.Queue()
            self._do(self._arbeite(self._arbeit))
        self._arbeit.put_nowait(job)

    @staticmethod
    async def _arbeite(arbeit: "asyncio.Queue[Awaitable[None]]") -> None:
        while True:
            job = await arbeit.get()
            try:
                await job
            except asyncio.CancelledError:
                raise
            except Exception:  # the trainer must never end PicoChess
                logger.exception("trainer: a step failed")

    def _nach(self, zuerst: Optional[str] = None) -> None:
        """After every change: hand on what the lesson wants said and saved, and wake the pages.

        The first text replaces what the clock shows, for it is about what the
        player has just done; the others of the same moment wait for their turn.
        """
        sitzung = self.sitzung
        ansagen = [] if zuerst is None else [zuerst]
        if sitzung is not None:
            for wirkung in sitzung.nimm_wirkungen():
                if wirkung[0] == "ansage":
                    ansagen.append(wirkung[1])
                elif wirkung[0] == "verbuche" and self.spieler != GAST:
                    self._spaeter(self._verbuche(self.spieler, *wirkung[1:]))
            self._stelle_wecker(sitzung.faellig())
        for stelle, ansage in enumerate(ansagen):
            self._spaeter(self._sage(ansage, warten=stelle > 0))
        self._neu()

    def _stelle_wecker(self, wann: Optional[float]) -> None:
        if self._wecker is not None:
            self._wecker.cancel()
            self._wecker = None
        if wann is not None:
            warten = max(0.0, wann - time.monotonic()) + 0.01
            self._wecker = asyncio.get_running_loop().call_later(warten, self._tick)

    def _tick(self) -> None:
        self._wecker = None
        if self.sitzung is not None and self.stufe == LEKTION:
            self.sitzung.tick(time.monotonic())
            self._nach()

    async def _sage(self, ansage: str, warten: bool = False) -> None:
        """Show a short text on the clock on the table and let the voice say it, if the speaker has the clip."""
        await self._zeige(ansage, warten=warten)
        clip = texte.clip(ansage)
        talker = getattr(self.main, "pico_talker", None)
        if clip is not None and talker is not None:
            await talker.talk_if_recorded(clip)

    async def _zeige(self, ansage: str, warten: bool = False, im_menue: bool = False) -> None:
        state = self.main.state
        if state.dgtmenu.inside_main_menu() and not im_menue:
            return  # the next button would act on an entry that nobody sees any more
        sprache = self._sprache()
        formen = fork_texts.forms(f"trainer_{ansage}", sprache) or texte.UHRTEXTE[ansage][1 if sprache == "de" else 0]
        text = Dgt.DISPLAY_TEXT(
            web_text=formen[0],
            large_text=formen[1],
            medium_text=formen[2],
            small_text=formen[3],
            wait=warten,
            beep=state.dgttranslate.bl(BeepLevel.OKAY),
            maxtime=TEXT_DAUER,
            devs={"ser", "i2c", "web"},
        )
        await DispatchDgt.fire(state.dgttranslate.capital_text(text))

    async def _verbuche(self, spieler: str, *werte: Any) -> None:
        """Save the result of a task. Names and results never go into the log."""
        try:
            verzeichnis = await self.verzeichnis()
            gesichert = await asyncio.to_thread(verzeichnis.verbuche, spieler, *werte)
        except SpielerFehler as fehler:
            logger.warning("trainer: a result was not noted (%s)", fehler.art)
            gesichert = False
        if spieler == self.spieler and self.nicht_gespeichert == bool(gesichert):
            self.nicht_gespeichert = not gesichert
            self._neu()

    async def _schliesse(self, spieler: str) -> None:
        """The player has stopped practising."""
        if spieler == GAST or self._verzeichnis is None:
            return
        try:
            await asyncio.to_thread(self._verzeichnis.schliesse, spieler)
        except (SpielerFehler, KeyError):  # deleted meanwhile
            pass

    # ------------------------------------------------------------------ commands

    def besetzt(self, nur: Optional[str]) -> bool:
        """Return whether somebody else practises than the player to whom a device is limited."""
        return nur is not None and self.on and self.spieler != nur

    async def aktion(self, daten: Mapping[str, Any], nur: Optional[str] = None) -> None:
        """Do what a page asks for. Raises Abgelehnt, and changes nothing, if that cannot be done now.

        ``nur`` is the player to whom the device that asks is limited: it starts
        lessons for nobody else and does not touch a lesson of somebody else.
        """
        name = daten.get("aktion")
        async with self._turn:
            if self.besetzt(nur):
                raise Abgelehnt("besetzt")
            if nur is not None and name == "start" and daten.get("spieler") != nur:
                raise Abgelehnt("kein_spieler")
            if name == "start":
                await self._starte(daten)
            elif name == "beenden":
                await self._beende(daten.get("ziel", "partie"))
            else:
                sitzung = self.sitzung
                if self.stufe != LEKTION or sitzung is None:
                    raise Abgelehnt("aus")
                if not isinstance(name, str):
                    raise Abgelehnt("unbekannt")
                schritt = daten.get("schritt")
                if schritt is not None and schritt != sitzung.schritt:
                    raise Abgelehnt("veraltet")  # the tap was meant for what the page showed then
                if name == "tipp":
                    await self._rechne_vor(sitzung)
                sitzung.aktion(name, daten, time.monotonic())
                self._zuletzt = time.monotonic()
                self._nach()

    @staticmethod
    async def _rechne_vor(sitzung: Sitzung) -> None:
        """The help for a way may need a search. It runs in a thread; the board can go on meanwhile."""
        for _ in range(3):  # a move made meanwhile asks for another search
            suche = sitzung.lauf.rechne_vor()
            if suche is None:
                return
            await asyncio.to_thread(suche)

    async def _starte(self, daten: Mapping[str, Any]) -> None:
        if self.lektionen is None:
            raise Abgelehnt("liest")
        lektion = next((eine for eine in self.lektionen if eine.id == daten.get("lektion")), None)
        if lektion is None:
            raise Abgelehnt("keine_lektion")
        altersstufe = daten.get("altersstufe")
        if altersstufe is not None and altersstufe not in ALTERSSTUFEN:
            raise Abgelehnt("altersstufe")
        aufgabe = daten.get("aufgabe")
        if aufgabe is not None and all(eine.id != aufgabe for eine in lektion.ablauf()):
            raise Abgelehnt("keine_aufgabe")
        grund = self.warum_nicht()
        if grund is not None:
            raise Abgelehnt(grund)
        spieler = daten.get("spieler") or GAST
        name = ""
        if spieler != GAST:
            try:
                if not isinstance(spieler, str):
                    raise SpielerFehler("unbekannt", "")
                stand = await asyncio.to_thread((await self.verzeichnis()).lies, spieler)
            except SpielerFehler as fehler:
                raise Abgelehnt("kein_spieler") from fehler
            name, altersstufe = stand.name, altersstufe or stand.altersstufe
        # From here on nothing waits until the trainer has the board.
        grund = self.warum_nicht()
        if grund is not None:
            if spieler != self.spieler:
                self._spaeter(self._schliesse(spieler))
            raise Abgelehnt(grund)
        war_an, bisher = self.on, self.spieler
        jetzt = time.monotonic()
        menue_offen = False
        if not war_an:
            leave_screen(self.main, only_for_board=True)
            menue = self.main.state.dgtmenu
            self.mit_brett = self._hat_figuren()
            self.verbunden = self._ist_verbunden()
            self.steine = self._davor = menue.get_dgt_fen() or None
            self._roh = None
            # The pieces of a game of two players that is over: its table lets them go, or it
            # would keep every position to itself. PicoChess has never seen them.
            roh = two_players_let_go(self.main)
            if roh is not None:
                self._roh = roh
                self.steine = flip_board_fen(roh) if menue.get_flip_board() else roh
                menue.set_dgt_fen(self.steine)
            # The clock menu is closed in a lesson: an entry chosen there would be noted
            # before the main loop refuses it, and take effect all the same.
            menue_offen = bool(menue.inside_main_menu())
            menue.exit_menu()
        sitzung = Sitzung(
            lektion,
            mit_brett=self.mit_brett,
            spieler=name or None,
            altersstufe=altersstufe,
            aufgabe=aufgabe,
            verbunden=self.verbunden,
            jetzt=jetzt,
        )
        self.stufe = LEKTION
        self.sitzung, self.spieler, self.spielername = sitzung, spieler, name
        self._weg = None
        self.nicht_gespeichert = False
        self._zuletzt = jetzt
        if war_an:
            if bisher != spieler:
                self._spaeter(self._schliesse(bisher))
        else:
            logger.info("trainer: a lesson begins, the game rests")
            try:
                await self._lasse_ruhen()
            except Exception:
                logger.exception("trainer: the game could not be put to rest")
                await self._gib_frei()
                raise Abgelehnt("fehler") from None
            if menue_offen:
                await DisplayMsg.show(Message.EXIT_MENU())  # the clock still shows the entry
        if self.mit_brett and self.steine is not None:
            sitzung.stellung(chess.BaseBoard(self.steine), time.monotonic())
        if self._brettwache is None:
            self._brettwache = asyncio.get_running_loop().call_later(BRETT_TAKT, self._beobachte_brett)
        self._nach(None if war_an else "an")

    async def _lasse_ruhen(self) -> None:
        """Let the game of PicoChess rest: no engine, no clock, no timer."""
        main = self.main
        state = main.state
        FairPlayLock.set_active(True)
        main._invalidate_engine_search_results()
        await main.stop_search_and_clock()
        state.stop_fen_timer()
        state.clock_paused_by_board_loss = False  # nobody but the player starts the clock again
        main.cancel_brain_hint_timer(resume_paused_clock=False)
        if state.picotutor is not None:
            await state.picotutor.set_analysis_enabled(False)
        state.best_sent_depth.reset()
        await main._start_or_stop_analysis_as_needed()
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "engine", "clear": True}))
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "tutor", "clear": True}))
        await DispatchDgt.fire(Dgt.LIGHT_CLEAR(devs={"ser", "web"}))

    async def _beende(self, ziel: Any) -> None:
        """Leave the trainer: at once, or when the pieces are back where the game needs them."""
        if not self.on:
            raise Abgelehnt("aus")
        if ziel not in ZIELE:
            raise Abgelehnt("ziel")
        if self.stufe == LEKTION:
            self._spaeter(self._schliesse(self.spieler))
        self.sitzung = None
        self._stelle_wecker(None)
        self._zuletzt = time.monotonic()
        self._weg = ziel
        if ziel == "sofort" or not self.mit_brett or self.steine is None or not self.verbunden or self._steht_am_ziel():
            await self._gib_frei()
            return
        self.stufe = RUECKBAU
        self._spaeter(self._zeige("partie"))
        self._neu()

    def _steht_am_ziel(self) -> bool:
        """Return whether the pieces stand where they have to go at the end."""
        if self.steine is None or self.ziel is None:
            return False
        if self.steine == self.ziel:
            return True
        # A new game may be set up from either side; PicoChess turns the board itself then.
        return self.ziel == chess.STARTING_BOARD_FEN and flip_board_fen(self.steine) == self.ziel

    async def _gib_frei(self) -> None:
        """Give the board back and let PicoChess look at the pieces once."""
        main = self.main
        steine, roh, davor = self.steine, self._roh, self._davor
        self.stufe = AUS
        self.sitzung = None
        self._weg = None
        self._stelle_wecker(None)
        if self._brettwache is not None:
            self._brettwache.cancel()
            self._brettwache = None
        FairPlayLock.set_active(False)
        self._neu()
        logger.info("trainer: over, the game goes on")
        await self._zeige("aus")
        tutor = main.state.picotutor
        if tutor is not None:
            await tutor.set_analysis_enabled(main.tutor_analysis_enabled_for_current_mode())
        await main._start_or_stop_analysis_as_needed()
        if roh is None or steine is None:
            return  # no piece was touched
        start = chess.STARTING_BOARD_FEN
        if steine == main.state.game.board_fen() and (steine != start or steine == davor):
            # The pieces show the game: it goes on where it was. Only of the starting position
            # PicoChess has to hear when it has not seen it there before the lesson: a new game
            # that was asked for on the page waits for the pieces, and so does the wish for Black.
            return
        if self.on or main.state.dgtmenu.get_dgt_fen() != steine:
            return  # the board has told PicoChess something newer meanwhile, or a new lesson has begun
        if steine == start:
            await Observable.fire(Event.NEW_GAME(pos960=518))
        elif flip_board_fen(steine) == start:
            # As if the board reported it now: PicoChess sees who sits where, turns the board and begins a new game.
            await DisplayMsg.show(Message.DGT_FEN(fen=roh, raw=True))
        else:
            await Observable.fire(Event.FEN(fen=steine))

    # ------------------------------------------------ what PicoChess would get

    def takes_message(self, message: Any, display: Any) -> bool:
        """The board shows a position, or a button of the clock was pressed. True: it is not for PicoChess."""
        if isinstance(message, Message.DGT_BUTTON):
            return self.on and self._nimm_knopf(message, display)
        if not isinstance(message, Message.DGT_FEN) or display.dgtmenu.inside_updt_menu():
            return False
        steine = str(message.fen).split(" ")[0]
        if steine != self._gesehen:
            self._gesehen, self._bewegt = steine, time.monotonic()
        if not self.on:
            return False
        if not message.raw:
            return True  # a move on the page of PicoChess; the game rests
        self._roh = steine
        if display.dgtmenu.get_flip_board():
            steine = flip_board_fen(steine)
        display.dgtmenu.set_dgt_fen(steine)
        display.have_seen_a_fen = True
        self._stellung(steine)
        return True

    def _nimm_knopf(self, message: Any, display: Any) -> bool:
        """A button or the lever of the clock in a lesson. True: it does nothing but say so.

        The clock menu notes a choice before it asks the main loop: the tutor's settings
        are written to picochess.ini, "read position" turns the board round. Refusing the
        event afterwards would leave all that behind, so the menu does not open at all.
        """
        try:
            knopf = int(message.button)
        except (TypeError, ValueError):
            return False
        if knopf not in KNOEPFE or pairing_ipc.is_active():
            return False  # switching off and restarting stay what they are, and so does pairing a board
        if display.dgtmenu.inside_updt_menu() or display.dgtmenu.get_engine_restart():
            return False
        self._do(self._zeige("gesperrt"))
        return True

    def _stellung(self, steine: str) -> None:
        """The pieces on the board have changed."""
        try:
            neu = chess.BaseBoard(steine)
        except ValueError:
            logger.warning("trainer: the board reported something that is no position")
            return
        self.steine = steine
        self._zuletzt = time.monotonic()
        if self.stufe == RUECKBAU:
            if self._steht_am_ziel():
                self._do(self._fertig_zurueck())
            self._neu()
            return
        if self.sitzung is not None and self.mit_brett:
            self.sitzung.stellung(neu, time.monotonic())
        self._nach()

    async def _fertig_zurueck(self) -> None:
        async with self._turn:
            if self.stufe == RUECKBAU and self._steht_am_ziel():
                await self._gib_frei()

    def _verbindung(self, ist: bool) -> None:
        self.verbunden = ist
        if self.sitzung is not None:
            self.sitzung.verbunden(ist, time.monotonic())
        self._nach()

    def _beobachte_brett(self) -> None:
        """Ask the driver now and then whether its board is still there, and see that no clock of the game runs.

        Only the driver of the DGT board tells with an event that the board is
        gone. The others just know it, so their value is read: no call, nothing
        that could wait.
        """
        self._brettwache = None
        if not self.on:
            return
        try:
            ist = self._treiber_weiss()
            if ist is not None and ist != self.verbunden:
                self._verbindung(ist)
        except Exception:  # the watch must go on
            logger.exception("trainer: could not look after the board")
        try:
            # A move that PicoChess was still taking when the lesson began starts the clock for the answer.
            uhr = getattr(self.main.state, "time_control", None)
            if uhr is not None and uhr.internal_running() is True and not self._haelt_uhr:
                self._do(self._halte_uhr())
        except Exception:
            logger.exception("trainer: could not look after the clock")
        self._brettwache = asyncio.get_running_loop().call_later(BRETT_TAKT, self._beobachte_brett)

    async def _halte_uhr(self) -> None:
        self._haelt_uhr = True
        try:
            logger.info("trainer: a clock runs in a lesson, stopping it")
            await self.main.stop_search_and_clock()
        finally:
            self._haelt_uhr = False

    async def takes_event(self, event: Any) -> bool:
        """An event for the main loop. True: it must not see it."""
        if not self.on:
            return False
        if isinstance(event, (Event.BOARD_CONNECTION_LOST, Event.BOARD_CONNECTION_RESTORED)):
            self._verbindung(isinstance(event, Event.BOARD_CONNECTION_RESTORED))
            return False
        if isinstance(event, PASSED_ON):
            return False
        if isinstance(event, DROPPED):
            return True
        logger.info("refusing %s while the trainer has the board", type(event).__name__)
        if isinstance(event, (Event.SET_INTERACTION_MODE, Event.NEW_ENGINE)):
            # Only these two: what is put back for the others is what was noted when Lichess was last switched on.
            await self.main._lichess_forget_choice(event)
        await self._zeige("gesperrt", im_menue=True)
        await DisplayMsg.show(Message.EXIT_MENU())
        return True


async def uhr_gestellt() -> bool:
    """Return whether the computer says that its clock has been set from the network."""
    try:
        frage = await asyncio.create_subprocess_exec(
            "timedatectl",
            "show",
            "--property=NTPSynchronized",
            "--value",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:  # no such program: Windows, a Mac
        return False
    try:
        antwort, _ = await asyncio.wait_for(frage.communicate(), UHR_FRIST)
    except asyncio.TimeoutError:
        frage.kill()
        await frage.wait()
        return False
    return antwort.strip() == b"yes"


def install(main: Any) -> TrainerHost:
    """Make the trainer of this main loop and read its lessons in the background. Needs the running loop."""
    host = TrainerHost(main)
    gate.set_host(host)
    main.shared["trainer"] = host
    host._melde_seiten()  # a page that was open before a restart must not stay locked
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(host.lies_lektionen()))
    return host
