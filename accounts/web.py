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

"""Signing in on another device: who may see the protected pages, and the pages ``/login`` and ``/users``.

``Guard`` is what ``server.py`` asks before a protected page. A device is known by a
cookie. A page that needs somebody else to sign in leads to ``/login``; every other
request is answered with 401, or with 403 for a user who is no administrator, and
the header ``X-PicoChess-Login`` says which it is. ``login.js``, which is put into
every page of another device, then offers the way to ``/login``.

``GET /login/status`` says who is signed in. ``POST /login/action`` takes a JSON
object with ``action``: ``in`` (``name``, ``password``), ``setup`` (also ``code``) or
``out``. ``GET /users/status`` lists the users that this device may see and, on the
display only, the setup code. ``POST /users/action`` takes ``add`` (``name``, and if
wanted ``age``, ``password``), ``password`` (``kennung``, ``password``), ``admin`` (``kennung``,
``on``), ``may_add`` (``kennung``, ``on``), ``adding`` (``everyone``), ``remove`` and
``sign_out_all`` (``kennung``), and on the display ``first`` (``name``, ``password``) while there
is no administrator. For the own password and for whatever concerns an administrator, ``old`` is
the present password of whoever asks. On the display, where nobody is signed in, ``by`` names the
user who allows something, and ``old`` is theirs: for ``may_add``, ``adding``, ``admin``, for
``remove`` of an administrator, and for ``add`` when ``confirm`` in the status is not empty.

Names are plain text: a page has to escape them.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import quote, unquote

import tornado.web  # type: ignore

from accounts import texts
from accounts.service import FIRST_WAIT, LONGEST_WAIT, WRONG_BEFORE_WAIT, Accounts, Brake, Visitor, source
from accounts.store import AccountError
from appliance import common as appliance
from appliance.network import own_address
from trainer.spieler import SpielerFehler
from web import words

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).resolve().parent.parent
COOKIE = "picochess_login"
COOKIE_SECONDS = 400 * 86400  # as long as browsers allow; the server decides when a device has to sign in again
HEADER = "X-PicoChess-Login"
MAX_BODY = 4000
#: seconds for which the name and password of a user of the operating system count without asking again
SYSTEM_SECONDS = 60.0


def after_login(wanted: str) -> str:
    """Return the page to go to after signing in: one of PicoChess, never another web site."""
    plain = unquote(wanted)
    if not wanted.startswith("/") or any(letter in plain for letter in "\\\r\n\t\0") or plain.startswith("//"):
        return "/users"
    return "/users" if plain.startswith("/login") else wanted


def is_page(request: Any) -> bool:
    """Return whether a browser asks for a page to show, not a script for data."""
    return (
        request.method == "GET"
        and "text/html" in request.headers.get("Accept", "")
        and request.headers.get("X-Requested-With") != "XMLHttpRequest"
    )


class Guard:
    """Decides who may do what.

    ``system_login`` checks an ``Authorization`` header with the operating system, where the setting
    ``web-system-login`` allows that; else it is None and nobody is asked.
    """

    def __init__(self, shared: Optional[dict], foreign: Callable[[Any], bool], system_login: Optional[Callable[[str], bool]]) -> None:
        self._shared = shared
        self._foreign = foreign
        self._system_login = system_login
        self._system: Dict[bytes, float] = {}
        self._salt = os.urandom(32)
        self._wrong = Brake(WRONG_BEFORE_WAIT, FIRST_WAIT, LONGEST_WAIT, time.monotonic)

    @property
    def accounts(self) -> Optional[Accounts]:
        return (self._shared or {}).get("accounts")

    def visitor(self, handler: Any) -> Optional[Visitor]:
        """Return who sends this request, or None for somebody who is not signed in."""
        request = handler.request
        if appliance.is_here(request):
            return Visitor("", True, here=True)
        accounts = self.accounts
        cookie = request.cookies.get(COOKIE)
        if accounts is not None and cookie is not None:
            known = accounts.who(cookie.value)
            if known is not None:
                return known
        header = request.headers.get("Authorization", "")
        if header.startswith("Basic ") and self._system_knows(request.remote_ip or "", header):
            return Visitor("", True)
        return None

    def _system_knows(self, address: str, header: str) -> bool:
        """Return whether a program names a user of the operating system. Asking holds up PicoChess, so a right answer counts for a while."""
        if self._system_login is None:
            return False
        now = time.monotonic()
        digest = hashlib.blake2b(f"{address} {header}".encode("utf-8", "replace"), key=self._salt).digest()
        self._system = {known: until for known, until in self._system.items() if until > now}
        if digest not in self._system:
            if self._wrong.seconds(source(address)):
                return False
            if not self._system_login(header):
                self._wrong.wrong(source(address))
                return False
            self._system[digest] = now + SYSTEM_SECONDS
        return True

    def admin(self, handler: Any, _realm: str = "") -> bool:
        """Let only administrators in. Returns False after the request was answered."""
        return self._let_in(handler, True)

    def user(self, handler: Any, _realm: str = "") -> bool:
        """Let everybody in who has signed in. Returns False after the request was answered."""
        return self._let_in(handler, False)

    def only(self, handler: Any) -> Optional[str]:
        """Return the player to whom this device is limited, None for one that may see everybody."""
        visitor = self.visitor(handler)
        if visitor is not None and visitor.admin:
            return None
        return visitor.kennung if visitor is not None else "-"  # nobody has this id

    def me(self, handler: Any) -> Optional[str]:
        """Return the player who has signed in, None on the computer itself."""
        visitor = self.visitor(handler)
        return (visitor.kennung or None) if visitor is not None else None

    async def adding(self, handler: Any) -> dict:
        """Return whether this device may add users, and who has to allow it, see ``Accounts.adding``."""
        visitor, accounts = self.visitor(handler), self.accounts
        if visitor is None or accounts is None:
            return {"may_add": False, "confirm": []}
        return await accounts.adding(visitor)

    async def name(self, handler: Any) -> str:
        """Return the name of the user who sends this request, empty for the display and for everybody else."""
        visitor, accounts = self.visitor(handler), self.accounts
        if visitor is None or not visitor.kennung or accounts is None:
            return ""
        try:
            overview = await accounts.overview(visitor)
        except AccountError:
            return ""
        return next((user["name"] for user in overview["users"] if user["kennung"] == visitor.kennung), "")

    @property
    def nobody_yet(self) -> bool:
        """Whether PicoChess has no administrator who could sign in. False while it does not know."""
        accounts = self.accounts
        return accounts is not None and accounts.nobody_yet

    def _let_in(self, handler: Any, admin: bool) -> bool:
        visitor = self.visitor(handler)
        request = handler.request
        if visitor is not None and (visitor.admin or not admin):
            # The browser sends the cookie by itself, so a page of another web site must not use it.
            if not appliance.is_here(request) and request.method not in ("GET", "HEAD") and self._foreign(request):
                handler.set_status(403)
                handler.finish({"error": "request from another web site"})
                return False
            return True
        if is_page(request):
            why = "&admin=1" if visitor is not None else ""
            handler.set_header("Cache-Control", "no-store")
            handler.redirect(f"/login?next={quote(request.uri, safe='')}{why}")
            return False
        if visitor is None and COOKIE in request.cookies and not (self.accounts is not None and self.accounts.ready):
            # PicoChess has just started and does not know its users yet: an open page shall ask again, not sign in
            handler.set_status(503)
            handler.set_header("Cache-Control", "no-store")
            handler.finish({"error": "starting", "grund": "starting", "text": texts.say("starting", language())})
            return False
        handler.set_status(403 if visitor is not None else 401)
        handler.set_header(HEADER, "admin" if visitor is not None else "user")
        handler.set_header("Cache-Control", "no-store")
        reason = "admin_only" if visitor is not None else "sign_in"
        handler.finish({"error": reason, "grund": reason, "text": texts.say(reason, language())})
        return False


def language() -> str:
    return words.language(appliance.ini_setting(FOLDER, "language", "en"))


def handlers(base: Any, shared: Optional[dict], guard: Guard, foreign: Callable[[Any], bool]) -> list:
    """The routes, for ``WebServer.make_app``."""

    class Handler(base):
        def answer(self, data: dict, status: int = 200) -> None:
            self.set_status(status)
            self.set_header("Cache-Control", "no-store")
            self.set_header("Content-Type", "application/json; charset=UTF-8")
            self.finish(json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))

        def refuse(self, reason: str, status: int = 409, seconds: int = 0) -> None:
            self.answer({"error": reason, "text": texts.say(reason, language(), seconds)}, status)

        def failed(self, exc: Exception) -> None:
            if isinstance(exc, SpielerFehler):  # says itself in German what is wrong with a name
                self.answer({"error": exc.art, "text": words.from_german(str(exc), language())}, 409)
            else:
                assert isinstance(exc, AccountError)
                status = {"too_often": 429, "wrong": 401, "code": 401, "admin_only": 403, "may_not_add": 403}.get(exc.reason, 409)
                self.refuse(exc.reason, status, exc.seconds)

        def accounts(self) -> Optional[Accounts]:
            """Return the accounts, or None after the request was answered."""
            accounts = guard.accounts
            if accounts is None:
                self.refuse("starting", 503)
            elif foreign(self.request):
                self.answer({"error": "foreign", "text": ""}, 403)
            else:
                return accounts
            return None

        def wish(self) -> Optional[dict]:
            """Return the JSON object of a POST, or None after the request was answered."""
            try:
                wish = json.loads(self.request.body) if len(self.request.body) <= MAX_BODY else None
            except (ValueError, RecursionError):
                wish = None
            if isinstance(wish, dict):
                return wish
            self.refuse("request", 400)
            return None

        def token(self) -> str:
            cookie = self.request.cookies.get(COOKIE)
            return cookie.value if cookie is not None else ""

        def keep(self, token: str) -> None:
            """Let the browser remember the device. Without a token it forgets it."""
            self.set_cookie(
                COOKIE, token, max_age=COOKIE_SECONDS if token else 0, path="/", httponly=True, samesite="Lax",
                secure=self.request.protocol == "https",
            )

        def show(self, page: str, **values: Any) -> None:
            self.set_header("Cache-Control", "no-store")
            self.set_header("X-Frame-Options", "DENY")  # no other site shows it in a frame and has it tapped on
            self.render(str(FOLDER / "web/picoweb/templates" / page), language=language(), **values)

    class LoginPageHandler(Handler):
        def get(self):
            wanted = after_login(self.get_argument("next", "/users"))
            visitor = guard.visitor(self)
            needs_admin = self.get_argument("admin", "") == "1"
            if visitor is not None and (visitor.admin or not needs_admin):
                self.redirect(wanted)
                return
            self.show("login.html", wanted=wanted, needs_admin=needs_admin)

    class LoginStatusHandler(Handler):
        async def get(self):
            accounts = self.accounts()
            if accounts is None:
                return
            try:
                await accounts.open()
                visitor = guard.visitor(self)
                overview = await accounts.overview(visitor or Visitor("-", False))
            except AccountError as exc:
                self.failed(exc)
                return
            mine = [user["name"] for user in overview["users"] if visitor and user["kennung"] == visitor.kennung]
            self.answer(
                {
                    "has_admin": overview["has_admin"],
                    "signed_in": visitor is not None,
                    "admin": visitor is not None and visitor.admin,
                    "name": mine[0] if mine else "",
                    "here": appliance.is_here(self.request),
                }
            )

    class LoginActionHandler(Handler):
        async def post(self):
            accounts = self.accounts()
            wish = self.wish() if accounts is not None else None
            if accounts is None or wish is None:
                return
            action = wish.get("action")
            address = self.request.remote_ip or ""
            try:
                if action == "in":
                    token = await accounts.sign_in(wish.get("name"), wish.get("password"), address)
                elif action == "setup":
                    token = await accounts.set_up(wish.get("code"), wish.get("name"), wish.get("password"), address)
                elif action == "out":
                    await accounts.sign_out(self.token())
                    token = ""
                else:
                    self.refuse("request", 400)
                    return
            except (AccountError, SpielerFehler) as exc:
                self.failed(exc)
                return
            self.keep(token)
            self.answer({"error": "", "text": ""})

    class UsersPageHandler(Handler):
        def get(self):
            if guard.user(self):
                self.show("users.html")

    class UsersStatusHandler(Handler):
        async def get(self):
            accounts = self.accounts()
            if accounts is not None and guard.user(self):
                await self.tell(accounts)

        async def tell(self, accounts: Accounts) -> None:
            visitor = guard.visitor(self)
            here = appliance.is_here(self.request)
            if visitor is None:  # signed out meanwhile
                guard.user(self)
                return
            try:
                overview = await accounts.overview(visitor)
                code = await accounts.code() if here else ""
            except AccountError as exc:
                self.failed(exc)
                return
            port = self.request.host.rpartition(":")[2]
            self.answer(
                {
                    **overview,
                    "me": visitor.kennung,
                    "admin": visitor.admin,
                    "here": here,
                    "code": code,
                    "address": own_address() + (f":{port}" if port.isdecimal() and port != "80" else "") if code else "",
                }
            )

    class UsersActionHandler(UsersStatusHandler):
        async def post(self):
            accounts = self.accounts()
            if accounts is None or not guard.user(self):
                return
            wish = self.wish()
            visitor = guard.visitor(self)
            if wish is None or visitor is None:
                return
            try:
                await accounts.change(visitor, wish, self.request.remote_ip or "")
                own = bool(visitor.kennung) and wish.get("kennung") == visitor.kennung
                if own and wish.get("action") in ("password", "sign_out_all"):  # all others are out now, this one stays
                    self.keep(await accounts.renew(visitor.kennung))
                    self.answer({"error": "", "text": "", "again": True})
                    return
            except (AccountError, SpielerFehler) as exc:
                self.failed(exc)
                return
            await self.tell(accounts)

    class ScriptHandler(base):
        def get(self):
            self.set_header("Content-Type", "text/javascript; charset=utf-8")
            self.set_header("Cache-Control", "no-cache")
            self.write((FOLDER / "accounts" / "login.js").read_bytes())

    return [
        (r"/login", LoginPageHandler),
        (r"/login/status", LoginStatusHandler),
        (r"/login/action", LoginActionHandler),
        (r"/login/login.js", ScriptHandler),
        (r"/users", UsersPageHandler),
        (r"/users/status", UsersStatusHandler),
        (r"/users/action", UsersActionHandler),
    ]


class LoginTransform(tornado.web.OutputTransform):
    """Put login.js into every page of another device, those of later additions included."""

    def __init__(self, request: Any) -> None:
        self.active = request.method == "GET" and not appliance.is_here(request) and not request.path.startswith("/login")

    def transform_first_chunk(self, status_code, headers, chunk, finishing):
        end = chunk.rfind(b"</body>")  # an answer without it is no page, whatever its type says
        if (
            self.active and finishing and end >= 0 and status_code < 400
            and headers.get("Content-Type", "").startswith("text/html")
        ):
            tag = (
                f'<script src="/words.js?lang={language()}"></script>'
                f'<script src="/login/login.js" data-language="{language()}"></script>'
            )
            chunk = chunk[:end] + tag.encode() + chunk[end:]
            if "Content-Length" in headers:
                headers["Content-Length"] = str(len(chunk))
        return status_code, headers, chunk
