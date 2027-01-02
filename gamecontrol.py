# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""Who may control the game against the engine, see docs/accounts.md, "Wer die Partie steuert".

The pages of PicoChess can be open on many devices. A game on the screen is controlled by the one device
it is played on; on an electronic board the board itself, its clock and the display always count, and beside them
the device the game was begun on and every device of the same user. All others watch. They can ask: the game of a
guest is handed over to them, that of a user only ever to the same user. For anybody else the game of a user is
saved and ended, and they begin one of their own. Who plays is asked before that, and when nobody answers in time
it happens all the same, so that PicoChess is never blocked.

``Control.allows()`` decides at the one place where the server takes commands about the game (``/channel``,
server.py); ``may_start()`` is for what would take the board away (Lichess, a chess app, the trainer, two players).
Both change the owner only when nobody plays. ``Control.look()`` runs four times a second: it lets a request run
out and tells every page what it may do (``status()``, drawn by ``static/js/control.js``).

A device is a browser, known by a random cookie, not by its address. Only a digest of it is kept. The
display is a device of its own. A program without a cookie is a guest, known by its address.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import secrets
import time
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any, Callable, Collection, Optional

from accounts.service import Visitor
from accounts.store import AccountError, make_folder, write_file
from accounts.web import COOKIE as LOGIN_COOKIE, COOKIE_SECONDS, is_page
from appliance.common import is_here
from dgt.api import Event, Message
from dgt.util import EBoard, Mode, PlayMode
from pgn import ModeInfo
from trainer.gate import trainer_on
from trainer.spieler import standard_ordner
from utilities import DisplayMsg, Observable

logger = logging.getLogger(__name__)

AGAINST_ENGINE = (Mode.NORMAL, Mode.BRAIN, Mode.TRAINING)

COOKIE = "picochess_device"
_COOKIE_VALUE = re.compile(r"[A-Za-z0-9_-]{22,64}\Z")
_KENNUNG = re.compile(r"[0-9a-f]{8}\Z")
#: Tells a page that its command was refused because somebody else plays.
HEADER = "X-PicoChess-Control"
DISPLAY = "display"

LOOK_EVERY = 0.25
#: So long who plays has time to answer: on the screen, and at a board, where a notice is easier to miss.
ANSWER_ON_SCREEN = 60.0
ANSWER_AT_BOARD = 300.0
#: The clock and the voice say it again when so much is left.
REMIND_AT = 60.0
#: After a refusal the same device has to wait so long before it asks again.
ASK_AGAIN = 120.0
#: "Do not ask again" ends when nothing was done in the game for so long.
QUIET_FOR = 600.0
#: The page of who asks may be away so long, for a reload or a weak network.
AWAY_FOR = 10.0
#: A game that was just begun belongs to who began it, before the main loop has begun it.
CLAIM_FOR = 3.0
#: So long nobody else may begin a game when one was ended for somebody.
RESERVED_FOR = 60.0
#: So long a game may take to be loaded.
READ_WITHIN = 30.0
#: So long a game may take to be saved, or to end.
SAVED_WITHIN = 5.0
NAMES_AGAIN = 20.0

#: Actions of /channel that begin a game or go on with one that is over. Who sends them plays.
BEGINS = frozenset(
    {"new_game", "move", "promotion", "command", "load_game", "set_position", "scan_board", "set_position_side",
     "take_back", "pause_resume"}
)  # fmt: skip
#: These make a new game of a running one. It belongs to who sends them.
ANEW = frozenset({"new_game", "load_game"})
#: These go on with a game that is over, and begin none of their own. Only who played it may do that.
GOES_ON = frozenset({"take_back", "pause_resume", "move", "promotion", "command"})

VERSION = 1


def standard_folder() -> Path:
    """Beside the folders of the players and their accounts, so that no update touches it."""
    return standard_ordner().with_name("picochess-game")


@dataclass(frozen=True)
class Who:
    """A device, and the user who has signed in there."""

    device: str
    kennung: str = ""
    #: A program without the cookie. It may sign in for some of its commands only, as the MCP server does.
    program: bool = field(default=False, compare=False)


def _begun_on_a_device(owner: Optional[Who]) -> bool:
    """Return whether a game is that of one certain device, and not of whoever sits at the board or display."""
    return owner is not None and owner.device not in ("", DISPLAY)


@dataclass
class Request:
    """Somebody wants to play. ``kind``: "take" the game of a guest, or begin their "own" instead of that of a user."""

    who: Who
    kind: str
    until: float
    seen: float  # when the page of who asks was open the last time
    reminded: bool = False


def who_asks(request: Any, accounts: Any) -> Who:
    """Return who sends this request or has opened this websocket."""
    if is_here(request):
        return Who(DISPLAY)
    cookie = request.cookies.get(COOKIE)
    known = cookie is not None and _COOKIE_VALUE.match(cookie.value)
    name = f"browser {cookie.value}" if known else f"address {request.remote_ip}"
    login = request.cookies.get(LOGIN_COOKIE)
    visitor = accounts.who(login.value) if login is not None and accounts is not None else None
    device = hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:32]
    return Who(device, visitor.kennung if visitor is not None else "", program=not known)


def remember_device(handler: Any) -> None:
    """Give a browser its cookie with the first page it opens. Called for every request of a page."""
    request = handler.request
    if not is_page(request) or is_here(request):
        return
    cookie = request.cookies.get(COOKIE)
    value = cookie.value if cookie is not None and _COOKIE_VALUE.match(cookie.value) else secrets.token_urlsafe(24)
    handler.set_cookie(
        COOKIE, value, max_age=COOKIE_SECONDS, path="/", httponly=True, samesite="Lax", secure=request.protocol == "https"
    )


class Control:
    """Knows whose game is running, and who has asked for it."""

    def __init__(self, main: Any, folder: Optional[Path] = None, now: Callable[[], float] = time.monotonic) -> None:
        self.main = main
        self._folder = folder or standard_folder()
        self._now = now
        #: whose game it is; None: nobody has begun it on a page, so it belongs to whoever sits at the board
        self.owner: Optional[Who] = None
        self.request: Optional[Request] = None
        self._before: Optional[Who] = None  # the owner before PicoChess was started, for the game that goes on
        self._fresh = True  # no game has run since PicoChess was started
        self._keys: set[str] = set()  # devices that may use the keys of the page beside the board
        self._claimed = float("-inf")
        self._reserved: tuple[str, float] = ("", 0.0)
        self._ending = False  # the game is being saved for its user
        self._quiet = False
        self._alive = float("-inf")  # when something was done in the game
        self._refused: dict[str, float] = {}  # devices that were told no, and until when they have to wait
        self._mover: Optional[Who] = None  # who wanted to go from the board to the screen
        self._ran = False  # a game ran when somebody looked last
        #: whose the game was that is over, while somebody begins another one
        self._played: Optional[tuple[Optional[Who], frozenset[str]]] = None
        #: who begins another game while this one rests, what the state was before, and until when it may come
        self._anew: Optional[tuple[Who, tuple[Any, Any], float]] = None
        self._nameless: Optional[Who] = None  # has begun a game without "new game", which would bring the name
        self._logins: dict[str, str] = {}  # the cookie with which each browser has signed in last
        self._was_on_board = self.on_board()
        self._pieces = ""
        self._parked: dict[str, dict[str, str]] = {}  # interrupted games by user
        self._names: dict[str, str] = {}
        self._names_read = float("-inf")
        self._told: dict[Any, dict[str, Any]] = {}  # what each page knows
        self._turn = asyncio.Lock()
        self._file = asyncio.Lock()
        self._tasks: set[asyncio.Task[Any]] = set()
        self._failed = False

    # ------------------------------------------------------------------- how things stand

    def on_board(self) -> bool:
        """Return whether the moves come from an electronic board, and not from a page."""
        return self.main.board_type != EBoard.NOEBOARD

    def _others_play(self) -> bool:
        """Return whether the board belongs to something else, which has rules of its own."""
        from twoplayers.host import two_players_have_pieces  # local import: it imports the server, as we are

        main = self.main
        return bool(
            main.online_mode()
            or main.pgn_mode()
            or getattr(main, "appboard", None) is not None
            or trainer_on(main)
            or two_players_have_pieces(main)
        )

    def _rests(self) -> bool:
        """Return whether nobody plays against the engine now: analysis, a lesson, Lichess and so on."""
        return self.main.state.interaction_mode not in AGAINST_ENGINE or self._others_play()

    def _is_over(self) -> bool:
        """Return whether the game on the board has ended. It could go on after a takeback."""
        return bool(self.main.state.game.move_stack) and not self._rests() and not self.runs()

    def runs(self) -> bool:
        """Return whether somebody has a game against the engine."""
        state = self.main.state
        if self._rests():
            return False
        if state.game_declared or ModeInfo.get_game_ending() != "*" or state.game.is_game_over():
            return False
        if state.game.move_stack or state.game_started:
            return True
        # a position that was set up is a game as well, the start of another way to play is not
        return state.game.chess960_pos() is None and getattr(state, "variant", "chess") != "racingkings"

    def _lent(self) -> str:
        """Return the user whose name the game on the board carries because their page is open (presence.py)."""
        presence = self.main.shared.get("presence")
        return presence.lent_by() if presence is not None else ""

    def begun_elsewhere(self) -> bool:
        """Return whether the game is that of one certain device, so that nobody else lends it a name (presence.py)."""
        return _begun_on_a_device(self.owner)

    def may(self, who: Who) -> bool:
        """Return whether this device controls the running game."""
        return self._controls(who, self.owner, self._keys)

    def _controls(self, who: Who, owner: Optional[Who], keys: Collection[str]) -> bool:
        theirs = (
            owner is not None
            and owner.device == who.device
            and (who.device == DISPLAY or owner.kennung in ("", who.kennung))  # not when its user has signed out
        )
        if not self.on_board():
            return theirs or owner is None
        if theirs or who.device == DISPLAY or who.device in keys:
            return True
        lent = "" if _begun_on_a_device(owner) else self._lent()
        return bool(who.kennung) and who.kennung in (owner.kennung if owner is not None else "", lent)

    def plays(self, who: Who) -> bool:
        """Return whether a game is running that this device plays, which lets it set the voice without an administrator.

        Stricter than ``may()``: where nobody knows whose game it is, nobody is meant. On Lichess it is the user whose
        account plays. Two players at the clock, a lesson and a chess app name no device that plays."""
        session = getattr(self.main, "lichess", None)
        if session is not None and session.enabled:
            links = self.main.shared.get("lichess_links")
            return bool(session.game_in_progress and links is not None and who.kennung and links.playing == who.kennung)
        if self._ending or not self.runs() or (self.owner is None and not self.on_board()):
            return False
        return self.may(who)

    def speaks(self, who: Who) -> bool:
        """Return whether the page of this device speaks unless somebody has chosen otherwise (page-sound.js).

        That is the device on whose screen a game against the engine is played, also when the game is over, because its
        result is said then. At an electronic board, and for who only watches, the chess computer speaks."""
        if self.on_board() or self._others_play() or self._ending or self.owner is None or who.device == DISPLAY:
            return False
        return self.may(who)

    def page_speaks(self, client: Any) -> bool:
        """What the server asks before the chess computer is silent for a page that says it speaks by itself."""
        return self.speaks(self._who(client))

    def sets_voice(self, request: Any) -> bool:
        """What the server asks when somebody who is no administrator wants another voice, its speed or volume."""
        self._see_where()
        return self.plays(self.who(request))

    def _held_from(self, who: Who, now: float) -> bool:
        """Nothing runs yet, but somebody else has just begun a game, or may begin one now."""
        device, until = self._reserved
        if now < until and device != who.device:
            return True
        return now < self._claimed and self.owner is not None and self.owner.device != who.device

    def watches(self, who: Who) -> bool:
        """Return whether somebody else plays."""
        if self._ending:
            return True
        if self._rests():
            return False
        return not self.may(who) if self.runs() else self._held_from(who, self._now())

    # ------------------------------------------------------------------------- the gates

    def allows(self, who: Who, action: str) -> bool:
        """Decide about a command that concerns the game. Who begins one is its owner from now on."""
        self._see_where()
        now = self._now()
        if self.watches(who):
            return False
        if self._rests():  # the game that rests stays that of its owner, unless another one takes its place
            if action in ANEW and not self._others_play():
                self._anew = (who, self._which_game(), now + READ_WITHIN)
            return True
        if self._is_over():
            if action in GOES_ON:
                return self._go_on(who, now)
            if action in BEGINS and self._played is None:
                self._played = (self.owner, frozenset(self._keys))
        if self.runs() and action not in ANEW:
            if self.owner is None and not self.on_board():
                self._set_owner(Who(who.device) if who.program else who)
            self._adopt(who)
            if action == "screen_play":
                self._mover = who
        elif action in BEGINS:
            self._nameless = None if action in ANEW or not self._is_somebody_else(who) else who
            self._set_owner(who)
            self._claimed = now + CLAIM_FOR
            self._reserved = ("", 0.0)
            self._fresh = False
        self._still_there(now)
        return True

    def _go_on(self, who: Who, now: float) -> bool:
        """Somebody wants to go on with the game that is over, for example take back the last move."""
        owner, keys = self._played or (self.owner, frozenset(self._keys))
        if not self._controls(who, owner, keys):
            return False
        if self._played is not None:  # the other game has not come
            self._set_owner(owner)
            self._keys.update(keys)
            self._played = None
        self._nameless = None
        self._still_there(now)
        return True

    def _is_somebody_else(self, who: Who) -> bool:
        """Return whether the name that is there is that of another player."""
        if who.device == DISPLAY and not who.kennung:
            return self.owner is not None and (self.begun_elsewhere() or bool(self.owner.kennung))
        return who != self.owner

    def _which_game(self) -> tuple[Any, Any]:
        """Return what is different after a new game, and after one was loaded."""
        state = self.main.state
        return getattr(state, "game_generation", 0), getattr(state, "loaded_pgn_game", None)

    def _still_there(self, now: float) -> None:
        """Who plays has done something, which answers a request as well."""
        self._alive = now
        if self.request is not None:
            self._refuse("still_there", now)

    def _set_owner(self, who: Optional[Who]) -> None:
        if who != self.owner:
            self.owner = who
            self._save()
        self._keys.clear()
        self._quiet = False
        self._mover = None

    def _adopt(self, who: Who) -> None:
        """A guest has signed in on the device they play on: from now on it is the game of that user.

        Not that of a program: its next move may come without the name, and would be refused."""
        owner = self.owner
        if not who.program and owner is not None and not owner.kennung and who.kennung and owner.device == who.device:
            self.owner = who
            self._save()
            if self._rests() or self._is_over():  # what is on the board now keeps its names
                self._nameless = who
            else:
                self._do(self._name_game(who))

    def _see_where(self) -> None:
        """Notice what has changed without a command.

        When the game has gone from the board to the screen, who wanted that plays alone there."""
        self._see_rest()
        if self._played is not None and not self._is_over():
            self._played = None
        on_board = self.on_board()
        if self._was_on_board and not on_board and self._mover is not None:
            who, owner = self._mover, self.owner
            if who.device == DISPLAY and owner is not None and owner.kennung:
                who = Who(DISPLAY, owner.kennung)  # it stays the game of its user
            self._set_owner(who)
        self._was_on_board = on_board

    def _see_rest(self) -> None:
        """A game that rests keeps its owner. What was none, or is another one afterwards, does not."""
        runs = self.runs()
        if not self._rests():
            self._ran = runs
        elif not self._ran and not self._others_play() and self._anew is None and self.owner is not None:
            self._set_owner(None)  # no game of anybody was there when the analysis began
        if self._anew is not None:
            who, (generation, loaded), until = self._anew
            now_generation, now_loaded = self._which_game()
            if now_generation != generation or (now_loaded is not None and now_loaded is not loaded):
                self._anew, self._ran = None, True
                self._set_owner(who)
            elif self._now() >= until:
                self._anew = None

    def new_game(self, from_page: bool, was_over: bool) -> None:
        """A game begins. One that was not begun on a page belongs to whoever sits at the board, see gamekeys.py."""
        if not from_page and was_over and self.on_board():
            self._set_owner(None)

    def let_go(self, kennung: str) -> None:
        """A user is gone, or somebody else has set their password: the game goes on as that of a guest."""
        if self.owner is not None and self.owner.kennung == kennung:
            self.owner = Who(self.owner.device)
            self._save()

    async def went(self, kennung: str, for_good: bool) -> None:
        """A user was deleted."""
        self.let_go(kennung)
        self._names.pop(kennung, None)
        if for_good and kennung in self._parked:
            await self._drop(kennung)

    # ------------------------------------------------------------------------- requests

    def offer(self, who: Who) -> str:
        """Return what this device can do about the game of somebody else: "here", "take", "own", or ""."""
        if self._ending or not self.runs() or self.may(who):
            return ""
        owner = self.owner.kennung if self.owner is not None else ""
        if not owner:
            return "take"
        return "here" if owner == who.kennung else "own"

    def _why_not_ask(self, who: Who, now: float) -> str:
        if self.request is not None:
            return "busy" if self.request.who.device != who.device else ""
        if self._quiet:
            return "quiet"
        return "wait" if now < self._refused.get(who.device, now) else ""

    async def ask(self, who: Who) -> str:
        """Ask who plays. The same user goes on here at once. Returns "" or why not."""
        kind, now = self.offer(who), self._now()
        if kind == "here":
            await self._hand_over(who)
            return ""
        if not kind:
            return "not_now"
        reason = self._why_not_ask(who, now)
        if reason or self.request is not None:
            return reason
        on_board = self.on_board()
        self.request = Request(who, kind, now + (ANSWER_AT_BOARD if on_board else ANSWER_ON_SCREEN), now)
        logger.info("another device asks for the game (%s)", kind)
        if on_board:
            await self._say_at_board()
        return ""

    async def _say_at_board(self) -> None:
        """Let the clock and the voice tell who sits at the board.

        An open menu of the clock stays open below the text. Its entry has to come back, or the next button would act on
        something that nobody sees."""
        state = self.main.state
        await DisplayMsg.show(Message.SHOW_TEXT(text_string="K20_control_ask"))
        if state.dgtmenu.inside_main_menu() and not state.done_computer_fen:
            await DisplayMsg.show(Message.EXIT_MENU())

    def cancel(self, who: Who) -> str:
        if self.request is not None and self.request.who.device == who.device:
            self.request = None
        return ""

    async def answer(self, who: Who, how: str) -> str:
        """Who plays says "yes", "no", "never", or "here" for a tap beside the question."""
        if self.request is None:
            return ""
        if not self.runs() or self.watches(who) or self.request.who.device == who.device:
            return "not_now"
        now = self._now()
        if how == "yes":
            await self._grant()
            return ""
        self._alive = now
        self._quiet = how == "never"
        self._refuse({"here": "still_there", "never": "quiet"}.get(how, "refused"), now)
        return ""

    def _refuse(self, news: str, now: float) -> None:
        asked, self.request = self.request, None
        if asked is not None:
            self._refused[asked.who.device] = now + ASK_AGAIN
            self._news(asked.who.device, news)

    async def _grant(self) -> None:
        asked, self.request = self.request, None
        if asked is None:
            return
        logger.info("the game is handed over (%s)", asked.kind)
        if asked.kind == "take":
            await self._hand_over(asked.who)
            self._news(asked.who.device, "granted")
        else:
            await self._end_for(asked.who)

    async def _hand_over(self, who: Who) -> None:
        if self.request is not None:
            self._refuse("still_there", self._now())  # the same user goes on elsewhere
        self._alive = self._now()
        if self.on_board():
            self._keys.add(who.device)
            return
        self._set_owner(who)
        await self._name_game(who)

    async def _name_game(self, who: Who) -> None:
        """Put the name of who plays now into the game, or take that of somebody else out of it."""
        state, presence = self.main.state, self.main.shared.get("presence")
        if presence is not None:
            presence.forget()
            presence.guest = not who.kennung and who.device != DISPLAY
        name = await self._name(who.kennung)
        if name != state.player and (name or not who.kennung):
            state.player = name
            await DisplayMsg.show(Message.PLAYER_NAME(player=name))

    async def _end_for(self, who: Who) -> None:
        """Save the game for its user and end it, so that ``who`` can begin another one."""
        owner, state = self.owner, self.main.state
        self._ending = True
        self.tell()  # saving and ending take a moment
        try:
            if owner is not None and owner.kennung and state.game.move_stack:
                await self._park(owner.kennung)
            name = await self._name(who.kennung)
            guest = not name and who.device != DISPLAY
            self._reserved = (who.device, self._now() + RESERVED_FOR)
            await Observable.fire(Event.NEW_GAME(pos960=518, player=name, guest=guest))
            waited = 0.0
            while self.runs() and waited < SAVED_WITHIN:
                await asyncio.sleep(0.1)
                waited += 0.1
            self._set_owner(None)
        finally:
            self._ending = False
        self._reserved = (who.device, self._now() + RESERVED_FOR)
        self._news(who.device, "begin")

    # ---------------------------------------------------------------- interrupted games

    @staticmethod
    def _file_name(kennung: str) -> str:
        return f"interrupted_{kennung}.pgn"

    def _path(self, kennung: str) -> Path:
        return Path("games") / self._file_name(kennung)  # where pgn.py keeps all games

    async def _park(self, kennung: str) -> None:
        """Save the running game with the times that are left. Only the last one of each user is kept."""
        state = self.main.state
        path = self._path(kennung)
        before = await asyncio.to_thread(_stamp, path)
        await state.stop_clock()
        await DisplayMsg.show(
            Message.SAVE_GAME(
                tc_init=state.time_control.get_parameters(),
                play_mode=state.play_mode,
                game=state.game.copy(),
                pgn_filename=self._file_name(kennung),
                mode=state.interaction_mode,
            )
        )
        waited = 0.0
        while await asyncio.to_thread(_stamp, path) == before:
            if waited >= SAVED_WITHIN:
                logger.error("the interrupted game could not be saved; it is in games.pgn as every ended game")
                return
            await asyncio.sleep(0.1)
            waited += 0.1
        side = "black" if state.play_mode == PlayMode.USER_BLACK else "white"
        self._parked[kennung] = {"side": side}
        self._save()

    async def resume(self, who: Who, kennung: str) -> str:
        """Go on with the interrupted game of a user. Returns "" or why not."""
        parked, state = self._parked.get(kennung), self.main.state
        if parked is None:
            return "not_read"
        if state.interaction_mode not in AGAINST_ENGINE or self._others_play() or self.runs() or self.watches(who):
            return "not_now"
        self._set_owner(Who(who.device, kennung))
        self._claimed = self._now() + READ_WITHIN  # loading takes a moment
        done: asyncio.Future[Any] = asyncio.get_running_loop().create_future()

        def loaded(game_id: Any) -> None:
            if not done.done():
                done.set_result(game_id)

        try:
            await Observable.fire(
                Event.READ_GAME(pgn_filename=self._file_name(kennung), show_headers=False, on_complete=loaded)
            )
            read = await asyncio.wait_for(done, timeout=READ_WITHIN)
        except asyncio.TimeoutError:
            read = None
        self._claimed = float("-inf")
        if not read:
            self._set_owner(None)
            return "not_read"
        side = PlayMode.USER_BLACK if parked.get("side") == "black" else PlayMode.USER_WHITE
        if state.play_mode != side:
            await Observable.fire(Event.SWITCH_SIDES())  # it was the turn of the engine
        name = await self._name(kennung)
        if name:
            state.player = name
            await DisplayMsg.show(Message.PLAYER_NAME(player=name))
        await self._drop(kennung)
        return ""

    async def _drop(self, kennung: str) -> None:
        if self._parked.pop(kennung, None) is not None:
            self._save()
            await asyncio.to_thread(self._path(kennung).unlink, missing_ok=True)

    # ------------------------------------------------------------------- what the pages say

    async def command(self, who: Who, wish: dict[str, str], address: str) -> str:
        """Do what a page has asked for. Returns "" or why not. Raises AccountError for a wrong password."""
        self._see_where()
        what, accounts = wish.get("do", ""), self.main.shared.get("accounts")
        if what == "ask":
            return await self.ask(who)
        if what == "cancel":
            return self.cancel(who)
        if what in ("yes", "no", "never", "here"):
            return await self.answer(who, what)
        if what == "mine" and who.device == DISPLAY and self.offer(who) == "own" and self.owner is not None:
            kennung = self.owner.kennung
            await accounts.check(kennung, wish.get("password", ""), address)
            if self.owner is None or self.owner.kennung != kennung or self.offer(who) != "own":
                return "not_now"  # something has happened while the password was compared
            await self._hand_over(Who(DISPLAY, kennung))
            return ""
        if what in ("resume", "drop"):
            kennung = who.kennung
            if who.device == DISPLAY:
                kennung = wish.get("kennung", "")
                if kennung not in self._parked:
                    return "not_read"
                await accounts.check(kennung, wish.get("password", ""), address)
            if what == "resume":
                return await self.resume(who, kennung)
            await self._drop(kennung)
            return ""
        return "not_now"

    def status(self, who: Who) -> dict[str, Any]:
        """Return what the pages of this device show."""
        now, watches, asked = self._now(), self.watches(who), self.request
        runs = self.runs() and not self._ending  # then somebody is about to begin another one
        owner = self.owner
        status: dict[str, Any] = {"runs": runs, "watches": watches, "offer": self.offer(who), "board": self.on_board()}
        status["voice"] = self.plays(who)
        status["speaks"] = self.speaks(who)
        if watches:
            status["player"] = self._names.get(owner.kennung, "") if owner is not None and runs else ""
            if runs:
                status["why_not"] = self._why_not_ask(who, now)
                at_board = owner is None or (owner.device == DISPLAY and self.on_board())
                status["where"] = "board" if at_board else "display" if owner and owner.device == DISPLAY else "device"
        if asked is not None and runs:
            left = max(0, math.ceil(asked.until - now))
            if asked.who.device == who.device:
                status["asking"] = {"left": left}
            elif not watches:
                status["asked"] = {"left": left, "kind": asked.kind, "name": self._names.get(asked.who.kennung, "")}
        if not runs and not watches and not self._rests():
            mine = self._parked if who.device == DISPLAY else {who.kennung: {}} if who.kennung in self._parked else {}
            status["parked"] = [{"kennung": kennung, "name": self._names.get(kennung, "")} for kennung in mine]
        return status

    def _news(self, device: str, key: str) -> None:
        """Tell the pages of one device something once, after how things stand now."""
        self.tell()
        for client in self._pages():
            if self._who(client).device == device:
                _write(client, {"event": "ControlNews", "msg": key})

    @staticmethod
    def _pages() -> list[Any]:
        from server import EventHandler  # local import: server imports this module

        return list(EventHandler.clients)

    def _who(self, client: Any) -> Who:
        """Return who has a page open. What the page brought along when it was opened can be old by now: somebody has
        signed in with the same browser in another window."""
        if client not in self._told:
            return self.who(client.request)
        who = who_asks(client.request, self.main.shared.get("accounts"))
        token = self._logins.get(who.device)
        visitor = self.main.shared["accounts"].who(token) if token else None
        return Who(who.device, visitor.kennung, who.program) if visitor is not None else who

    def who(self, request: Any) -> Who:
        """Return who sends a request, and remember with what this browser has signed in."""
        who = who_asks(request, self.main.shared.get("accounts"))
        if who.kennung and not who.program:
            self._logins[who.device] = request.cookies.get(LOGIN_COOKIE).value
        return who

    def tell(self) -> None:
        """Send every page how things stand for it, if that has changed."""
        told = {}
        for client in self._pages():
            status = self.status(self._who(client))
            lasting = {
                key: {name: value for name, value in part.items() if name != "left"} if isinstance(part, dict) else part
                for key, part in status.items()
            }
            if self._told.get(client) != lasting:
                _write(client, {"event": "Control", "msg": status})
            told[client] = lasting
        self._told = told  # pages that are gone are forgotten

    # -------------------------------------------------------------------------- watching

    async def run(self) -> None:
        """Look until PicoChess ends. An error that got out of here would end PicoChess."""
        await self._load()
        while True:
            try:
                async with self._turn:
                    await self.look()
            except Exception:  # the game matters more
                if not self._failed:
                    logger.exception("looking after who controls the game failed")
                self._failed = True
            await asyncio.sleep(LOOK_EVERY)

    async def look(self) -> None:
        """One round."""
        now = self._now()
        self._see_where()
        accounts = self.main.shared.get("accounts")
        self._logins = {device: token for device, token in self._logins.items() if accounts.who(token) is not None}
        here = {self._who(client) for client in self._pages()}
        for who in here:
            self._adopt(who)
        self._look_at_pieces(now)
        await self._continued()
        if self._nameless is not None and self.runs():
            who, self._nameless = self._nameless, None
            if who == self.owner and getattr(self.main.state, "loaded_pgn_game", None) is None:
                await self._name_game(who)
        await self._learn_names(now, here)
        if not self.runs():
            self._quiet = False
            self._refused.clear()
            if self.request is not None and not self._ending:
                asked, self.request = self.request, None
                self._news(asked.who.device, "over")
        elif self._quiet and now - self._alive >= QUIET_FOR:
            self._quiet = False
        if self.request is not None:
            await self._look_at_request(self.request, now, {who.device for who in here})
        self.tell()

    async def _look_at_request(self, asked: Request, now: float, here: set[str]) -> None:
        if asked.who.device in here:
            asked.seen = now
        if now - asked.seen >= AWAY_FOR:
            self.request = None  # nobody would play
        elif now >= asked.until:
            await self._grant()
        elif self.on_board() and not asked.reminded and now >= asked.until - REMIND_AT:
            asked.reminded = True
            await self._say_at_board()

    def _look_at_pieces(self, now: float) -> None:
        """Every piece that is moved on the board says that somebody plays there."""
        pieces = self.main.state.dgtmenu.get_dgt_fen() if self.on_board() else ""
        if pieces != self._pieces:
            self._pieces = pieces
            if pieces and self.runs():
                self._still_there(now)

    async def _continued(self) -> None:
        """The last game goes on after a restart, and with it whose it is.

        After a power cut the last game that was saved can be an earlier one, so the name in it counts.
        """
        if not self._fresh or not self.runs():
            return
        self._fresh = False
        before, state = self._before or Who(""), self.main.state
        if self.owner is not None or getattr(state, "loaded_pgn_filename", None) != "last_game.pgn":
            return
        headers = getattr(getattr(state, "loaded_pgn_game", None), "headers", {})
        names = {headers.get("White", ""), headers.get("Black", "")}
        users = {user["kennung"]: user["name"] for user in await self._users(Visitor("", True))}
        own_name = (self.main.shared.get("system_info") or {}).get("own_name")
        whose = next((kennung for kennung, name in users.items() if name in names), "")
        if users.get(before.kennung) in names:
            self._set_owner(before)
        elif whose and users[whose] != own_name:  # the name of picochess.ini stands in the games of guests as well
            self._set_owner(Who("", whose))
        elif before.device and not before.kennung:
            self._set_owner(before)

    async def _learn_names(self, now: float, here: set[Who]) -> None:
        """Know the names of the users that the pages are told of."""
        wanted = {who.kennung for who in here} | set(self._parked)
        if self.owner is not None:
            wanted.add(self.owner.kennung)
        wanted.discard("")
        if wanted <= self._names.keys() and now - self._names_read < NAMES_AGAIN:
            return
        accounts = self.main.shared.get("accounts")
        if not wanted or accounts is None or not accounts.ready:
            return
        names = {}
        for kennung in wanted:
            names[kennung] = await self._ask_name(kennung)
        self._names, self._names_read = names, now

    async def _ask_name(self, kennung: str) -> str:
        users = await self._users(Visitor(kennung, False))
        return next((user["name"] for user in users if user["kennung"] == kennung), "")

    async def _users(self, visitor: Visitor) -> list[dict[str, Any]]:
        try:
            return (await self.main.shared["accounts"].overview(visitor))["users"]
        except AccountError:
            return []

    async def _name(self, kennung: str) -> str:
        if not kennung:
            return ""
        return self._names.get(kennung) or await self._ask_name(kennung)

    # ------------------------------------------------------------------------- the file

    def _do(self, job: Any) -> None:
        task = asyncio.get_running_loop().create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _save(self) -> None:
        self._do(self._write())

    async def _write(self) -> None:
        """Keep whose game it is, for a restart. One file after the other, each with what counts then."""
        async with self._file:
            owner = self.owner
            content = {
                "version": VERSION,
                "owner": None if owner is None else {"device": owner.device, "kennung": owner.kennung},
                "interrupted": self._parked,
            }
            try:
                await asyncio.to_thread(_store, self._folder, json.dumps(content))
            except OSError as exc:
                logger.warning("whose game it is could not be saved: %s", exc)

    async def _load(self) -> None:
        try:
            text = await asyncio.to_thread((self._folder / "control.json").read_text, encoding="utf-8")
            content = json.loads(text)
            if content["version"] != VERSION:
                return
            owner = content["owner"]
            if owner is not None:
                self._before = Who(str(owner["device"]), str(owner["kennung"]))
            for kennung, parked in content["interrupted"].items():
                if _KENNUNG.match(kennung) and kennung not in self._parked:
                    if await asyncio.to_thread(_stamp, self._path(kennung)) is not None:
                        self._parked[kennung] = {"side": "black" if parked.get("side") == "black" else "white"}
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.warning("whose game it was cannot be read (%s)", type(exc).__name__)


def _stamp(path: Path) -> Optional[tuple[int, int]]:
    """Return what changes when a file is written, or None without a file."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size) if stat.st_size else None


def _store(folder: Path, text: str) -> None:
    make_folder(folder)
    write_file(folder / "control.json", text.encode("utf-8"))


def _write(client: Any, message: dict[str, Any]) -> None:
    try:
        client.write_message(message)
    except Exception:  # the page has just gone
        logger.debug("a page could not be told who controls the game")


# ------------------------------------------------------------------------------ the server


def may_control(handler: Any, shared: Optional[dict[str, Any]], action: str) -> bool:
    """What the server asks before whatever concerns the game. Returns False after the request was answered."""
    control: Optional[Control] = (shared or {}).get("control")
    if control is None:
        return True
    who = control.who(handler.request)
    if control.allows(who, action):
        return True
    over = not control.watches(who)  # the game has ended, but is not theirs
    from accounts.web import language
    from web.control_texts import say

    text = say("refused_over" if over else "refused_here", language())
    handler.set_status(403)
    handler.set_header(HEADER, "over" if over else "other")
    handler.set_header("Cache-Control", "no-store")
    if "text/html" in handler.request.headers.get("Accept", ""):  # a form without a script, as for a PGN file
        handler.set_header("Content-Type", "text/html; charset=UTF-8")
        handler.finish(f'<p style="font: 1.2em sans-serif; padding: 2em"><a href="/">{escape(text)}</a></p>')
        return False
    handler.finish({"success": False, "error": "somebody else plays", "grund": "gesteuert", "text": text})
    return False


def may_start(handler: Any, shared: Optional[dict[str, Any]]) -> bool:
    """The same for what takes the board away from a running game: Lichess, a chess app, the trainer, two players."""
    return may_control(handler, shared, "other")


def handlers(base: Any, shared: Optional[dict[str, Any]], foreign: Callable[[Any], bool]) -> list:
    """The routes, for ``WebServer.make_app``."""
    from accounts import texts as account_texts
    from accounts.web import language
    from web.control_texts import say

    class Handler(base):
        def control(self) -> Optional[Control]:
            control = (shared or {}).get("control")
            if control is None:
                self.set_status(503)
                self.finish({"success": False, "error": "starting", "text": account_texts.say("starting", language())})
            return control

        def answer(self, data: dict[str, Any], status: int = 200) -> None:
            self.set_status(status)
            self.set_header("Cache-Control", "no-store")
            self.finish(data)

    class StatusHandler(Handler):
        def get(self) -> None:
            control = self.control()
            if control is not None:
                self.answer(control.status(control.who(self.request)))

    class ActionHandler(Handler):
        async def post(self) -> None:
            control = self.control()
            if control is None:
                return
            if foreign(self.request):
                self.answer({"success": False, "error": "request from another web site"}, 403)
                return
            who = control.who(self.request)
            wish = {name: self.get_argument(name, "") for name in ("do", "password", "kennung")}
            status = 200
            try:
                error = await control.command(who, wish, self.request.remote_ip or "")
                text = say(error, language()) if error else ""
            except AccountError as exc:
                error, text = exc.reason, account_texts.say(exc.reason, language(), exc.seconds)
                status = 429 if exc.seconds else 403
            control.tell()
            self.answer({"success": not error, "error": error, "text": text, "status": control.status(who)}, status)

    return [(r"/control/status", StatusHandler), (r"/control/action", ActionHandler)]


def install(main: Any) -> Control:
    """Start to look after who controls the game. Needs the running loop."""
    control = main.shared["control"] = Control(main)
    main.shared["accounts"].control = control
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(control.run()))
    return control
