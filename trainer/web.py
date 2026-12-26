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

``POST /trainer/action`` takes one action as a JSON object: ``aktion`` is
``start`` (with ``lektion``, and if wanted ``aufgabe``, ``spieler``,
``altersstufe``), ``beenden`` (with ``ziel``: ``partie``, ``neu`` or
``sofort``) or one of ``sitzung.AKTIONEN``. An action may carry ``schritt``
from the state it was meant for; a tap that was held up is refused then,
instead of counting for the next task. The answer has the new state. What
cannot be done is answered with 409, ``grund`` (a key of ``texte.ABSAGEN``)
and ``text``.

There is no page here yet. All texts in the answers are plain text, those of a
lesson and the name of a player included: a page has to escape them.

The computer itself is never asked for a password. Another device is, as for
the settings of PicoChess, because the state names a player; a login of its own
for phones comes later. A page of another web site is refused.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Optional

from trainer import texte
from trainer.ablauf import Abgelehnt
from trainer.lernstand import ALTERSSTUFEN

logger = logging.getLogger(__name__)

#: An action is small; anything longer is not read.
MAX_MESSAGE = 4000


def holds(shared: Optional[dict]) -> bool:
    """Return whether the trainer has the board, so that the pages of PicoChess must not change the game."""
    trainer = (shared or {}).get("trainer")
    return trainer is not None and trainer.on


def handlers(base: Any, shared: Optional[dict], allowed: Callable, foreign: Callable) -> list:
    """The routes, for ``WebServer.make_app``. ``base`` is the request handler
    of PicoChess, ``allowed`` asks another device for the password, ``foreign``
    finds requests of other web sites."""

    def host() -> Any:
        return (shared or {}).get("trainer")

    class Handler(base):
        def antworte(self, daten: dict, status: int = 200) -> None:
            self.set_status(status)
            self.set_header("Cache-Control", "no-store")
            self.set_header("Content-Type", "application/json; charset=UTF-8")
            self.finish(json.dumps(daten, ensure_ascii=False).replace("<", "\\u003c"))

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
            self.antworte(trainer.status())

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
            try:
                if len(self.request.body) > MAX_MESSAGE:
                    raise ValueError("too long")
                daten = json.loads(self.request.body)
                if not isinstance(daten, dict):
                    raise ValueError("no object")
            except (ValueError, RecursionError):
                self.antworte({"grund": "unbekannt", "text": texte.ABSAGEN["unbekannt"]}, 400)
                return
            try:
                await trainer.aktion(daten)
            except Abgelehnt as absage:
                self.antworte({"grund": absage.grund, "text": str(absage), "status": trainer.status()}, 409)
                return
            self.antworte({"grund": "", "text": "", "status": trainer.status()})

    return [(r"/trainer/status", StatusHandler), (r"/trainer/lektionen", LessonsHandler), (r"/trainer/action", ActionHandler)]
