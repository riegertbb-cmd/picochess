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

"""The page ``/lichess`` and who may do what there.

Whoever plays on Lichess plays with their own account. On another device that is the
user who has signed in. At the display nobody signs in, so a user is chosen there, and
their password is asked for unless they have allowed the device to do without.

While Lichess is on, the game belongs to the user it was switched on for: only they and
whoever stands at the display may move, offer a draw, resign or switch it off. An
administrator may also switch it off, which works between two games only. Signing in or
out on any device changes nothing about a running game.

``GET /lichess/status`` gives the state and the accounts this device may see.
``POST /lichess/action`` takes a command (a form with ``action``; for ``on`` at the display
also ``player`` and ``password``). ``POST /lichess/account`` takes a JSON object with
``action``: ``begin`` (answers with ``url``, the page of Lichess), ``token`` (``token``),
``here`` (``on``), ``remove`` or ``device``, at the display with ``player`` and ``password``.
``GET /lichess/back`` is where Lichess sends the browser afterwards.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urlencode

from accounts import texts as account_texts
from accounts.service import Accounts, Visitor
from accounts.store import AccountError
from accounts.web import Guard
from appliance import common as appliance
from appliance.network import own_address
from dgt.api import Event
from gamecontrol import may_start
from lichess import page_texts
from lichess.links import LinkError, Links
from lichess.session import SEEK_PRESETS
from lichess.view_texts import for_lichess_page
from utilities import Observable

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).resolve().parent.parent
MAX_BODY = 4000
ACTIONS = (
    "on",
    "off",
    "seek",
    "cancel_seek",
    "resign",
    "abort",
    "draw",
    "draw_no",
    "takeback_yes",
    "takeback_no",
    "challenge_yes",
    "challenge_no",
    "play_screen",
    "stay_screen",
    "play_board",
    "board_wait",
    "board_ask",
    "board_anew",
)


def language() -> str:
    chosen = appliance.ini_setting(FOLDER, "language", "en")
    return chosen if chosen in page_texts.LANGUAGES else "en"


def state(shared: Optional[dict]) -> Dict[str, Any]:
    """Return what the main loop has published. It never contains a token."""
    status = ((shared or {}).get("system_info") or {}).get("lichess")
    return dict(status) if isinstance(status, dict) else {"enabled": False, "state": "off"}


def engine_game(shared: Optional[dict]) -> bool:
    """Return whether a game against the engine is going on that Lichess would end."""
    info = (shared or {}).get("system_info") or {}
    playing = info.get("interaction_mode") in ("normal", "brain", "training")
    return playing and bool(info.get("game_started")) and not info.get("game_over") and not state(shared).get("enabled")


def board_problem(shared: Optional[dict]) -> str:
    """Return why nobody can play on the electronic board now, or ""."""
    ask: Optional[Callable[[], str]] = (shared or {}).get("lichess_board")
    return ask() if ask is not None else ""


def _links(shared: Optional[dict]) -> Optional[Links]:
    return (shared or {}).get("lichess_links")


def is_theirs(handler: Any, guard: Guard, shared: Optional[dict]) -> bool:
    """Return whether the game on Lichess belongs to who sends this request."""
    if appliance.is_here(handler.request):
        return True
    links, me = _links(shared), guard.me(handler)
    return links is not None and me is not None and links.playing == me


def may_play(handler: Any, shared: Optional[dict]) -> bool:
    """What ``/channel`` asks before whatever concerns a game. Returns False after the request was answered.

    Without Lichess everybody may play. A move that somebody else makes on Lichess would
    count for the account of the player.
    """
    if not state(shared).get("enabled"):
        return True
    guard = handler.application.settings["guard"]
    if is_theirs(handler, guard, shared):
        return guard.user(handler)  # refuses a request of another web site
    if guard.user(handler):
        reason = "somebody else plays on Lichess"
        handler.set_status(403)
        handler.finish({"success": False, "error": reason, "text": page_texts.reason(reason, language())})
    return False


def handlers(base: Any, shared: Optional[dict], guard: Guard, foreign: Callable[[Any], bool], look: Callable, theme: str) -> list:
    """The routes, for ``WebServer.make_app``."""

    class Handler(base):
        def answer(self, data: dict, status: int = 200) -> None:
            self.set_status(status)
            self.set_header("Cache-Control", "no-store")
            self.set_header("Content-Type", "application/json; charset=UTF-8")
            self.finish(json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))

        def refuse(self, reason: str, status: int = 409) -> None:
            self.answer({"success": False, "error": reason, "text": page_texts.reason(reason, language())}, status)

        def failed(self, exc: AccountError) -> None:
            if exc.reason == "password_wrong":
                self.refuse("wrong password", 403)
            elif exc.reason == "unknown":
                self.refuse("choose who plays")
            else:
                text = account_texts.say(exc.reason, language(), exc.seconds)
                self.answer({"success": False, "error": exc.reason, "text": text}, 429 if exc.seconds else 409)

        def parts(self) -> Optional[Tuple[Links, Accounts]]:
            """Return the accounts at Lichess and in PicoChess, or None after the request was answered."""
            links, accounts = _links(shared), guard.accounts
            if foreign(self.request):
                self.refuse("request from another web site", 403)
            elif not guard.user(self):
                pass
            elif links is None or accounts is None:
                self.refuse("PicoChess is still starting", 503)
            else:
                return links, accounts
            return None

        async def player(self, accounts: Accounts, links: Links, wish: Dict[str, Any], free: bool = False) -> str:
            """Return for whom this device asks: who has signed in, or who was chosen at the display.

            ``free`` lets the display do without the password where the user allows that.
            Raises AccountError or LinkError.
            """
            if not appliance.is_here(self.request):
                me = guard.me(self)
                if not me:  # a user of the operating system is no user of PicoChess
                    raise LinkError("choose who plays")
                return me
            chosen = wish.get("player")
            if not chosen and free:
                chosen = links.clock_player()
            if not isinstance(chosen, str) or not chosen:
                raise LinkError("choose who plays")
            link = links.get(chosen)
            if not (free and link is not None and link.here):
                await accounts.check(chosen, wish.get("password"), self.request.remote_ip or "")
            return chosen

    class PageHandler(Handler):
        def get(self):
            if not guard.user(self):
                return
            chosen = language()
            self.set_header("Cache-Control", "no-store")
            self.set_header("X-Frame-Options", "DENY")  # no other site shows it in a frame and has it tapped on
            words = {"page": {**page_texts.page(chosen), **for_lichess_page(chosen)}, "reasons": page_texts.reasons(chosen)}
            self.render(
                str(FOLDER / "web/picoweb/templates/lichess.html"),
                theme=theme,
                look=look(shared),
                language=chosen,
                presets=[{"label": label, "minutes": minutes, "increment": increment} for label, minutes, increment in SEEK_PRESETS],
                # as a script value: nothing in it may end the script element
                words=json.dumps(words, ensure_ascii=False).replace("<", "\\u003c"),
            )

    class StatusHandler(Handler):
        async def get(self):
            parts = self.parts()
            if parts is None:
                return
            links, accounts = parts
            here, me = appliance.is_here(self.request), guard.me(self)
            try:
                users = (await accounts.overview(Visitor(me or "", here)))["users"] if accounts.ready else []
            except AccountError:
                users = []
            visitor = guard.visitor(self)
            if visitor is None:  # signed out meanwhile
                guard.user(self)
                return
            status, theirs = state(shared), is_theirs(self, guard, shared)
            if status.get("enabled") and not theirs:  # whom they play against is nobody else's business
                status = {"enabled": True, "state": "busy"}
            everybody = links.everybody()
            shown = []
            for user in users:
                if not here and user["kennung"] != me:  # an administrator does not play for others either
                    continue
                link = everybody.get(user["kennung"])
                shown.append(
                    {
                        "kennung": user["kennung"],
                        "name": user["name"],
                        "password": user["password"],
                        "account": link.account if link is not None else "",
                        "how": link.how if link is not None else "",
                        "here": link is not None and link.here,
                    }
                )
            port = self.request.host.rpartition(":")[2]
            self.answer(
                {
                    **status,
                    "board": board_problem(shared),
                    "engine_game": engine_game(shared),  # asked about before Lichess is switched on
                    "ready": accounts.ready,
                    "at_device": here,
                    # Chromium on the display of an appliance shows only pages of PicoChess
                    "kiosk": here and appliance.installed(),
                    "address": own_address() + (f":{port}" if port.isdecimal() and port != "80" else "") if here else "",
                    "users": shown,
                    "playing": links.playing if theirs else "",
                    "clock_player": links.clock_player() if here else "",
                    "may_switch_off": theirs or visitor.admin,
                    "device_token": visitor.admin and links.device_token_waits(),
                }
            )

    class ActionHandler(Handler):
        async def post(self):
            action = self.get_argument("action", "")
            parts = self.parts()
            if parts is None:
                return
            links, accounts = parts
            if action not in ACTIONS:
                self.refuse("unknown command", 400)
                return
            try:
                minutes = int(self.get_argument("minutes", "0"))
                increment = int(self.get_argument("increment", "0"))
            except ValueError:
                self.refuse("unknown command", 400)
                return
            player = ""
            if action == "on":
                wish = {name: self.get_argument(name, "") for name in ("player", "password")}
                try:
                    player = await self.player(accounts, links, wish, free=True)
                except AccountError as exc:
                    self.failed(exc)
                    return
                except LinkError as exc:
                    self.refuse(str(exc))
                    return
                if links.get(player) is None:
                    self.refuse("no Lichess account is connected")
                    return
                if links.playing and links.playing != player:
                    self.refuse("somebody else plays on Lichess")
                    return
            elif not is_theirs(self, guard, shared):
                visitor = guard.visitor(self)
                if state(shared).get("enabled") and not (action == "off" and visitor is not None and visitor.admin):
                    self.refuse("somebody else plays on Lichess", 403)
                    return
                if state(shared).get("state") == "playing" or self.get_argument("how", ""):  # resigning is for the player only
                    self.refuse("finish the Lichess game first")
                    return
            screen = self.get_argument("screen", "") == "1" if action == "on" else state(shared).get("screen")
            how = self.get_argument("how", "")
            if how not in ("", "resign", "abort") or how and action != "off":
                self.refuse("unknown command", 400)
                return
            if action in ("on", "seek", "challenge_yes") and not screen and board_problem(shared):
                self.refuse(board_problem(shared))  # the main loop would refuse it too, but later
                return
            if action == "on" and not may_start(self, shared):  # it would end the game of somebody else
                return
            rated = self.get_argument("rated", "false").lower() in ("1", "true", "yes", "on")
            await Observable.fire(
                Event.LICHESS(
                    action=action,
                    minutes=minutes,
                    increment=increment,
                    rated=rated,
                    player=player,
                    screen=bool(screen),
                    how=how,
                )
            )
            self.answer({"success": True})

    class AccountHandler(Handler):
        async def post(self):
            parts = self.parts()
            if parts is None:
                return
            links, accounts = parts
            try:
                wish = json.loads(self.request.body) if len(self.request.body) <= MAX_BODY else None
            except (ValueError, RecursionError):
                wish = None
            if not isinstance(wish, dict):
                self.refuse("unknown command", 400)
                return
            action = wish.get("action")
            asker = guard.me(self) or ""
            try:
                player = await self.player(accounts, links, wish)
                if action == "begin":
                    back = f"{self.request.protocol}://{self.request.host}/lichess/back"
                    self.answer({"success": True, "url": links.begin(asker, player, back)})
                    return
                if action == "token":
                    await links.connect(player, wish.get("token"))
                elif action == "here":
                    await links.set_here(player, wish.get("on") is True)
                elif action == "remove":
                    await links.remove(player)
                elif action == "device":
                    visitor = guard.visitor(self)
                    if visitor is None or not visitor.admin:
                        raise AccountError("admin_only")
                    await links.take_device_token(player)
                else:
                    self.refuse("unknown command", 400)
                    return
            except AccountError as exc:
                self.failed(exc)
                return
            except LinkError as exc:
                self.refuse(str(exc))
                return
            self.answer({"success": True})

    class BackHandler(Handler):
        """Lichess sends the browser here, with a code or because the user has said no."""

        async def get(self):
            self.set_header("Referrer-Policy", "no-referrer")
            self.set_header("Cache-Control", "no-store")
            if not guard.user(self):
                return
            links = _links(shared)
            said = "connected"
            try:
                if links is None:
                    raise LinkError("this took too long, please try again")
                await links.finish(
                    guard.me(self) or "",
                    self.get_argument("state", ""),
                    self.get_argument("code", ""),
                    bool(self.get_argument("error", "")),
                )
            except LinkError as exc:
                said = str(exc)
            self.redirect("/lichess?" + urlencode({"said": said}))

    return [
        (r"/lichess", PageHandler),
        (r"/lichess/status", StatusHandler),
        (r"/lichess/action", ActionHandler),
        (r"/lichess/account", AccountHandler),
        (r"/lichess/back", BackHandler),
    ]
