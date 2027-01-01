# Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
# This file is part of the PicoChess fork riegertbb-cmd/picochess.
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

"""The name of who has signed in stands in the game at once, see docs/accounts.md, "Dein Name in der Partie".

``Presence`` looks twice a second which users have the main page open. It lends the game a name in two cases:

* A page was opened and nothing has been moved: the name of that user.
* Nobody has a name in the game, and picochess.ini holds none either (``pgn-user = Player``): the
  name of the only user who is there, also in the middle of a game and for a game begun on the board.
  Not for a game that was started on another device without signing in, unless the user opens the page after that.

A name that was given by starting a game on a page (gamekeys.py), or one that is in a game with
moves, is never replaced. A finished or loaded game keeps its names, and nothing happens while
Lichess, a chess app, the trainer or two players have the board.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from accounts.service import Visitor
from accounts.web import COOKIE
from appliance.common import is_here
from dgt.api import Message
from pgn import ModeInfo
from server import EventHandler
from trainer.gate import trainer_on
from twoplayers.host import two_players_have_pieces
from utilities import DisplayMsg

logger = logging.getLogger(__name__)

#: Seconds between two looks.
LOOK_EVERY = 0.5
#: Seconds after which the names are read again: a user may get another one.
READ_AGAIN = 20.0


class Presence:
    """Knows who has the main page open, and lends the game their name."""

    def __init__(self, main: Any) -> None:
        self.main = main
        self._names: dict[str, str] = {}  # of the users who are there, by id
        self._tokens: dict[str, str] = {}  # a device of each
        self._read = float("-inf")
        self._lent = ""  # the device whose user has lent the game their name; empty for a name given otherwise
        #: the game was started on another device where nobody has signed in, so it is not that of a user who is there
        self.guest = False
        self._failed = False

    async def run(self) -> None:
        """Look until PicoChess ends. An error that got out of here would end PicoChess."""
        while True:
            try:
                await self.look(time.monotonic())
            except Exception:
                if not self._failed:
                    logger.exception("presence: who has signed in was not understood")
                self._failed = True
            await asyncio.sleep(LOOK_EVERY)

    async def look(self, now: float) -> None:
        """See who is there, and put their name into the game if it has a place for it."""
        accounts, shared = self.main.shared.get("accounts"), self.main.shared
        if accounts is None or not accounts.ready or "headers" not in shared or "own_name" not in shared["system_info"]:
            return
        opened = await self._see(accounts, now)
        state = self.main.state
        if self._others_play() or self._keeps_its_names():
            return
        if self._begun_elsewhere():
            opened = ""  # gamecontrol.py gives that game its name
        player, moved = state.player, bool(state.game.move_stack)
        if opened and (not moved or opened == self._only_one()):
            self.guest = False  # signed in only now, perhaps on the same device
        if self._lent and not moved and accounts.who(self._lent) is None:
            player = ""  # signed out before the first move
        gone = bool(self._lent) and player not in self._names.values()
        if opened and not moved and (not player or gone):
            player = self._lend(opened)
        elif not player:
            player = self._lend(self._stand_in())
        if player != state.player:
            state.player = player
            await DisplayMsg.show(Message.PLAYER_NAME(player=player))

    def name_for_new_game(self) -> str:
        """Return whose name a game gets that nobody has started on a page. Empty for the one of picochess.ini."""
        return "" if self._others_play() else self._lend(self._stand_in())

    def lent_by(self) -> str:
        """Return the id of the user who has lent the game their name, see gamecontrol.py."""
        accounts = self.main.shared.get("accounts")
        visitor = accounts.who(self._lent) if self._lent and accounts is not None else None
        return visitor.kennung if visitor is not None else ""

    def forget(self) -> None:
        """The game has got its name in another way."""
        self._lent = ""

    async def _see(self, accounts: Any, now: float) -> str:
        """Read who has the page open; returns the id of a user who has just opened it."""
        there: dict[str, str] = {}
        opened = ""
        for client in list(EventHandler.clients):
            cookie = None if is_here(client.request) else client.request.cookies.get(COOKIE)
            token = cookie.value if cookie is not None else ""
            visitor = accounts.who(token) if token else None
            if visitor is not None and visitor.kennung:
                there[visitor.kennung] = token
                if client.just_opened and "again" not in client.request.query_arguments:  # not only connected again
                    opened = visitor.kennung
            client.just_opened = False
        if there.keys() != self._names.keys() or (there and now - self._read >= READ_AGAIN):
            names = {}
            for kennung in there:
                users = (await accounts.overview(Visitor(kennung, False)))["users"]
                names.update({user["kennung"]: user["name"] for user in users if user["kennung"] == kennung})
            self._names, self._read = names, now
        self._tokens = there
        return opened

    def _only_one(self) -> str:
        """Return the id of the user who is there, if there is just one."""
        return next(iter(self._names)) if len(self._names) == 1 else ""

    def _stand_in(self) -> str:
        """Return the id of the user whose name may stand in for the missing one."""
        own = str(self.main.shared.get("system_info", {}).get("own_name") or "").strip().casefold()
        return self._only_one() if own in ("", "player") and not self.guest and not self._begun_elsewhere() else ""

    def _begun_elsewhere(self) -> bool:
        """Return whether the game is played on a certain device: then it is not that of who only opens the page."""
        control = self.main.shared.get("control")
        return control is not None and control.begun_elsewhere()

    def _lend(self, kennung: str) -> str:
        name = self._names.get(kennung, "")
        self._lent = self._tokens.get(kennung, "") if name else ""
        return name

    def _others_play(self) -> bool:
        """Return whether the game on the board is none of PicoChess, or brings its own names."""
        main = self.main
        return bool(
            main.online_mode()
            or main.pgn_mode()
            or main.appboard is not None
            or trainer_on(main)
            or two_players_have_pieces(main)
        )

    def _keeps_its_names(self) -> bool:
        """Return whether the game was loaded, or is over: then it may be saved already."""
        state = self.main.state
        return bool(
            state.loaded_pgn_game is not None
            or state.game_declared
            or ModeInfo.get_game_ending() != "*"
            or state.game.is_game_over()
        )


def install(main: Any) -> Presence:
    """Start to see who is there. Needs the running loop."""
    presence = main.shared["presence"] = Presence(main)
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(presence.run()))
    return presence
