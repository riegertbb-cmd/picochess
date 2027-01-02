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

"""What a page of the trainer talks to: three addresses, all of them JSON.

``GET /trainer/status`` gives the state (``TrainerHost.status``). With ``nr``,
the number of the state the page has, the answer waits until there is another
one, at most ``host.WARTEN`` seconds, so that a page needs no timer of its own.

``GET /trainer/lektionen`` lists the lessons and their tasks.

``GET /trainer`` is the page. ``GET /trainer/spieler`` lists the players (no
progress), ``GET /trainer/lernstand?spieler=...`` says which tasks one of them
has solved, and ``POST /trainer/spieler`` takes ``anlegen``, ``aendern``,
``loeschen``, ``wiederherstellen`` or ``papierkorb_leeren``. ``anlegen`` in the list
says whether this device may add players (``darf``) and, at the display, which
players may allow it (``mit``): then ``von`` and ``passwort`` have to come along.

``POST /trainer/action`` takes one action as a JSON object: ``aktion`` is
``start`` (with ``lektion``, and if wanted ``aufgabe``, ``spieler``,
``altersstufe``), ``beenden`` (with ``ziel``: ``partie``, ``neu`` or
``sofort``) or one of ``sitzung.AKTIONEN``. An action may carry ``schritt``
from the state it was meant for; a tap that was held up is refused then,
instead of counting for the next task. The answer has the new state. What
cannot be done is answered with 409, ``grund`` (a key of ``texte.ABSAGEN``)
and ``text``.

All texts in the answers are plain text, those of a lesson and the name of a
player included: a page has to escape them.

The computer itself is never asked for a password. On another device a user signs
in, see docs/accounts.md; at the computer only adding players may need one. Who is no administrator is limited to the player they are
(``only``): they see and change nobody else, and somebody else's lesson only shows
as a reason why none can begin. A page of another web site is refused.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Optional

from appliance import common as appliance
from accounts import texts as account_texts
from accounts.store import AccountError
from gamecontrol import may_start
from trainer import texte
from trainer.ablauf import Abgelehnt
from trainer.lernstand import ALTERSSTUFEN, StandFehler
from trainer.spieler import SpielerFehler
from web import words

logger = logging.getLogger(__name__)

#: An action is small; anything longer is not read.
MAX_MESSAGE = 4000
FOLDER = Path(__file__).resolve().parent.parent
#: The piece sets the page can draw, like the main page (``server.WEB_PIECE_SETS``).
PIECE_SETS = ("cburnett", "chessnut", "fantasy", "merida")


def holds(shared: Optional[dict]) -> bool:
    """Return whether the trainer has the board, so that the pages of PicoChess must not change the game."""
    trainer = (shared or {}).get("trainer")
    return trainer is not None and trainer.on


def _nobody(_handler: Any) -> Optional[str]:
    return None


def handlers(
    base: Any,
    shared: Optional[dict],
    allowed: Callable,
    foreign: Callable,
    only: Callable[[Any], Optional[str]] = _nobody,
    me: Callable[[Any], Optional[str]] = _nobody,
    guard: Any = None,
) -> list:
    """The routes, for ``WebServer.make_app``. ``base`` is the request handler
    of PicoChess, ``allowed`` lets another device in only when a user has signed
    in, ``foreign`` finds requests of other web sites. ``only`` returns the player
    to whom a device is limited, None for one that may see and do everything, ``me``
    the player who has signed in, None on the computer itself. ``guard``
    (accounts.web.Guard) knows who may add players."""

    def host() -> Any:
        return (shared or {}).get("trainer")

    class Handler(base):
        def antworte(self, daten: dict, status: int = 200) -> None:
            self.set_status(status)
            self.set_header("Cache-Control", "no-store")
            self.set_header("Content-Type", "application/json; charset=UTF-8")
            # fork: the trainer speaks German, the page the language of PicoChess, see web/words
            daten = words.tree(daten, words.language(appliance.ini_setting(FOLDER, "language", "en")))
            self.finish(json.dumps(daten, ensure_ascii=False).replace("<", "\\u003c"))

        def lies_auftrag(self) -> Optional[dict]:
            """Return the JSON object of a POST, or None after the request was answered."""
            try:
                if len(self.request.body) > MAX_MESSAGE:
                    raise ValueError("too long")
                daten = json.loads(self.request.body)
                if not isinstance(daten, dict):
                    raise ValueError("no object")
            except (ValueError, RecursionError):
                self.antworte({"grund": "unbekannt", "text": texte.ABSAGEN["unbekannt"]}, 400)
                return None
            return daten

        def absage(self, fehler: Exception, status: int = 409) -> None:
            grund = fehler.art if isinstance(fehler, SpielerFehler) else "wert"
            self.antworte({"grund": grund, "text": str(fehler)}, status)

        def trainer(self) -> Any:
            """Return the trainer, or None after the request was answered."""
            trainer = host()
            if trainer is None:
                self.antworte({"grund": "fehler", "text": texte.ABSAGEN["fehler"]}, 503)
            elif foreign(self.request):
                self.antworte({"grund": "fehler", "text": ""}, 403)
            elif allowed(self, "Trainer"):
                return trainer
            return None

        async def zeige(self, liste: dict) -> dict:
            """Leave out of the list of the players whom this device may not see."""
            if guard is not None and liste.get("bereit") and not liste.get("fehler"):  # else asking would wait for them
                regeln = await guard.adding(self)
                liste = {**liste, "anlegen": {"darf": regeln["may_add"], "mit": regeln["confirm"]}}
            nur, ich = only(self), me(self)
            if nur is None:
                return {**liste, "ich": ich} if ich else liste
            eigene = [eintrag for eintrag in liste.get("spieler", ()) if eintrag["kennung"] == nur]
            return {**liste, "nur": nur, "spieler": eigene, "defekte": [], "papierkorb": []}

    class StatusHandler(Handler):
        async def get(self):
            trainer = self.trainer()
            if trainer is None:
                return
            nr = self.get_argument("nr", None)
            if nr is not None:
                try:
                    await trainer.warte(int(nr))
                except ValueError:
                    pass
                if not allowed(self, "Trainer"):  # signed out while the answer waited
                    return
            self.antworte(trainer.status(only(self)))

    class LessonsHandler(Handler):
        def get(self):
            trainer = self.trainer()
            if trainer is None:
                return
            stufe = self.get_argument("altersstufe", None)
            self.antworte(
                {
                    "bereit": trainer.lektionen is not None,
                    "ausgelassen": trainer.ausgelassen,
                    "lektionen": trainer.uebersicht(stufe if stufe in ALTERSSTUFEN else None),
                }
            )

    class ActionHandler(Handler):
        async def post(self):
            trainer = self.trainer()
            if trainer is None:
                return
            daten = self.lies_auftrag()
            if daten is None:
                return
            nur = only(self)
            if not trainer.on and not may_start(self, shared):  # the game of somebody else would have to rest
                return
            try:
                await trainer.aktion(daten, nur)
            except Abgelehnt as absage:
                self.antworte({"grund": absage.grund, "text": str(absage), "status": trainer.status(nur)}, 409)
                return
            self.antworte({"grund": "", "text": "", "status": trainer.status(nur)})

    class PageHandler(base):
        """The page itself. Another device is asked for the password here, so that the browser has it for the rest."""

        def get(self):
            if not allowed(self, "Trainer"):
                return
            values = shared or {}
            language = appliance.ini_setting(FOLDER, "language", "en")
            pieces = values.get("pieces")
            self.set_header("Cache-Control", "no-store")
            # The page has one look only, "Ivory and Black", whatever web-look says.
            self.render(
                str(FOLDER / "web/picoweb/templates/trainer.html"),
                language=words.language(language),
                pieces=pieces if pieces in PIECE_SETS else "merida",
            )

    class PlayersHandler(Handler):
        async def get(self):
            trainer = self.trainer()
            if trainer is None:
                return
            try:
                self.antworte(await self.zeige(await trainer.spielerliste()))
            except AccountError as fehler:
                self.verweigert(fehler)
            except SpielerFehler as fehler:
                self.absage(fehler)

        def verweigert(self, fehler: AccountError) -> None:
            """Say what the accounts have against it: in German, as everything here."""
            status = {"may_not_add": 403, "sign_in": 401, "too_often": 429}.get(fehler.reason, 409)
            self.antworte({"grund": fehler.reason, "text": account_texts.say(fehler.reason, "de", fehler.seconds)}, status)

        async def post(self):
            trainer = self.trainer()
            if trainer is None:
                return
            daten = self.lies_auftrag()
            if daten is None:
                return
            nur = only(self)
            eigener = daten.get("aktion") == "aendern" and daten.get("kennung") == nur
            neuer = daten.get("aktion") == "anlegen" and guard is not None  # for the accounts to decide
            if nur is not None and not (eigener or neuer):
                self.antworte({"grund": "nur_eigener", "text": texte.ABSAGEN["nur_eigener"]}, 403)
                return
            try:
                if neuer:
                    await trainer.spieler_aktion(daten, nur, guard.visitor(self), self.request.remote_ip or "")
                else:
                    await trainer.spieler_aktion(daten, nur)
                self.antworte(await self.zeige(await trainer.spielerliste()))
            except AccountError as fehler:
                self.verweigert(fehler)
            except (SpielerFehler, StandFehler) as fehler:
                self.absage(fehler)

    class ProgressHandler(Handler):
        async def get(self):
            trainer = self.trainer()
            if trainer is None:
                return
            wer = self.get_argument("spieler", "")
            if only(self) not in (None, wer):
                self.antworte({"grund": "nur_eigener", "text": texte.ABSAGEN["nur_eigener"]}, 403)
                return
            try:
                self.antworte(await trainer.lernstand(wer))
            except SpielerFehler as fehler:
                self.absage(fehler)

    return [
        (r"/trainer", PageHandler),
        (r"/trainer/status", StatusHandler),
        (r"/trainer/lektionen", LessonsHandler),
        (r"/trainer/spieler", PlayersHandler),
        (r"/trainer/lernstand", ProgressHandler),
        (r"/trainer/action", ActionHandler),
    ]
