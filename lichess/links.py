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

"""The Lichess accounts of the users of PicoChess, one for each of them.

A user connects an account in one of two ways:

- They sign in at lichess.org and allow PicoChess to play there (OAuth with PKCE).
  Lichess sends the browser back with a code that is worth nothing without the
  secret PicoChess has kept, and PicoChess fetches the token itself over TLS. So the
  token never travels through the home network.
- They type in a personal token.

A token is checked with Lichess before it is kept. Each one lies in a file of its own,
outside the folder of the players, so that no copy of the players holds a token::

    ~/.local/share/picochess-lichess/
        1a2b3c4d.json    the account of this player
        zuletzt          who played last

Tokens are never logged, shown or part of an exception text.
"""

from __future__ import annotations

import asyncio
import base64
import functools
import hashlib
import json
import logging
import os
import re
import secrets
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Optional, Set, Tuple
from urllib.parse import urlencode

from accounts.store import make_folder, write_file
from lichess.http import LichessHttp, LichessHttpError
from lichess.session import TOKEN_RE, read_token_file

logger = logging.getLogger(__name__)

FORMAT = "picochess-lichess"
VERSION = 1
LAST = "zuletzt"
MAX_BYTES = 4000
SCOPE = "board:play"
CLIENT_ID = "picochess-board"
#: how a token came here: through the page of Lichess, or typed in
OAUTH, TYPED = "oauth", "token"
#: ``Links.playing`` when the user of a running game has lost the account: nobody has this id
GONE = "-"
#: seconds in which somebody has to come back from Lichess, and how many may be on their way
WAY_SECONDS, MAX_ON_THE_WAY = 900.0, 50
_KENNUNG = re.compile(r"[0-9a-f]{8}\Z")


class LinkError(Exception):
    """Something cannot be done. The text is a reason of ``page_texts``."""


@dataclass(frozen=True)
class Link:
    """The Lichess account of one user."""

    token: str = field(repr=False)
    account: str
    how: str = TYPED
    #: at the chess computer itself it may be used without the password of the user
    here: bool = False


@dataclass(frozen=True)
class _OnTheWay:
    """Somebody who has gone to Lichess to allow PicoChess to play."""

    asker: str
    kennung: str
    verifier: str = field(repr=False)
    redirect: str
    until: float


def standard_folder() -> Path:
    from trainer.spieler import standard_ordner

    return standard_ordner().with_name("picochess-lichess")


def _parse(content: bytes) -> Link:
    data = json.loads(content)
    if data["format"] != FORMAT or data["version"] != VERSION or not TOKEN_RE.match(data["token"]):
        raise ValueError("not as it has to be")
    return Link(data["token"], str(data["account"])[:100], OAUTH if data["how"] == OAUTH else TYPED, data["here"] is True)


class Links:
    """The accounts. Only ``load`` and the methods that wait touch the disk; one object for a folder."""

    def __init__(
        self,
        folder: Optional[Path] = None,
        base_url: str = "https://lichess.org",
        device_file: str = "",
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.folder = Path(folder) if folder is not None else standard_folder()
        self.base_url = base_url.rstrip("/")
        self._device_file = device_file
        self._now = now
        self._links: Dict[str, Link] = {}
        self._last = ""
        self._device_read: Tuple[Any, bytes] = (None, b"")  # what the file of the device was like, and its token as a digest
        self._way: Dict[str, _OnTheWay] = {}
        self._dropped: Dict[str, int] = {}  # how often the account of a user was dropped
        self._turn = asyncio.Lock()
        self._tasks: "Set[asyncio.Task[Any]]" = set()
        #: the player whose account Lichess is switched on with, "" for nobody; set by the main loop
        self.playing = ""
        self._left: Optional[Link] = None  # an account that went while Lichess was on with it

    def load(self) -> None:
        """Read the files. One that cannot be used counts as no account; nothing is raised."""
        try:
            names = sorted(os.listdir(self.folder))
        except OSError:
            return
        for name in names:
            kennung, dot, end = name.partition(".")
            if not _KENNUNG.match(kennung) or dot + end != ".json":
                continue
            try:
                with open(self.folder / name, "rb") as handle:
                    self._links[kennung] = _parse(handle.read(MAX_BYTES))
            except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
                logger.warning("lichess: the account in %s cannot be used (%s)", name, type(exc).__name__)
        try:
            last = (self.folder / LAST).read_text(encoding="ascii", errors="replace")[:8]
        except OSError:
            last = ""
        self._last = last if last in self._links else ""

    # --- who has an account

    def get(self, kennung: str) -> Optional[Link]:
        return self._links.get(kennung)

    def everybody(self) -> Dict[str, Link]:
        return dict(self._links)

    def clock_player(self) -> str:
        """Return who plays when Lichess is switched on without saying who: on the clock, or when PicoChess starts.

        Only somebody who allows that without a password: who played last, or the only one. "" for nobody.
        """
        free = [kennung for kennung, link in self._links.items() if link.here]
        if self._last in free:
            return self._last
        return free[0] if len(free) == 1 else ""

    # --- changing them

    def _write(self, kennung: str, link: Link) -> None:
        content = {"format": FORMAT, "version": VERSION, **{name: getattr(link, name) for name in ("token", "account", "how", "here")}}
        make_folder(self.folder)
        write_file(self.folder / f"{kennung}.json", json.dumps(content).encode())

    def _erase(self, kennung: str) -> None:
        for name in (f"{kennung}.json", f"{kennung}.json.neu"):  # the second one is left by a power cut
            try:
                os.unlink(self.folder / name)
            except FileNotFoundError:
                pass

    async def _keep(self, kennung: str, link: Link) -> None:
        if not _KENNUNG.match(kennung):
            raise LinkError("choose who plays")
        try:
            await asyncio.to_thread(self._write, kennung, link)
        except OSError as exc:
            logger.error("lichess: an account cannot be saved: %s", exc.strerror)
            raise LinkError("this could not be saved") from None
        self._links[kennung] = link

    def _not_while_playing(self, kennung: str) -> None:
        if self.playing == kennung:
            raise LinkError("switch Lichess off first")

    async def set_here(self, kennung: str, here: bool) -> None:
        async with self._turn:
            link = self._links.get(kennung)
            if link is None:
                raise LinkError("no Lichess account is connected")
            await self._keep(kennung, replace(link, here=here))

    async def connect(
        self, kennung: str, token: Any, how: str = TYPED, here: bool = False, dropped: Optional[int] = None
    ) -> None:
        """Check a token with Lichess and keep it for this user. Raises LinkError.

        ``dropped`` is what ``_dropped`` said when this began, if that was earlier.
        """
        self._not_while_playing(kennung)
        token = token.strip() if isinstance(token, str) else ""
        if not TOKEN_RE.match(token):
            raise LinkError("this is no Lichess token")
        if dropped is None:
            dropped = self._dropped.get(kennung, 0)
        account = await self._check(token)
        async with self._turn:
            self._not_while_playing(kennung)
            if self._dropped.get(kennung, 0) != dropped:  # the user was deleted or got another password meanwhile
                raise LinkError("choose who plays")
            before = self._links.get(kennung)
            await self._keep(kennung, Link(token, account, how, here or (before is not None and before.here)))
        logger.info("lichess: an account was connected (%s)", how)
        if before is not None and before.token != token:
            self._let_go(kennung, before)

    async def remove(self, kennung: str) -> None:
        """Forget the account of this user, at their wish. Raises LinkError."""
        self._not_while_playing(kennung)
        try:
            await self.drop(kennung)
        except OSError as exc:
            logger.error("lichess: an account cannot be removed: %s", exc.strerror)
            raise LinkError("this could not be saved") from None

    async def drop(self, kennung: str) -> None:
        """Forget the account of this user: they are gone, or somebody else has set their password. Raises OSError.

        A game that is running goes on at the board; the token counts for it until Lichess is
        switched off. But it belongs to nobody any more: whoever has set the password could
        sign in as this user and play it.
        """
        self._way = {state: way for state, way in self._way.items() if way.kennung != kennung}
        if not _KENNUNG.match(kennung):
            return
        async with self._turn:
            self._dropped[kennung] = self._dropped.get(kennung, 0) + 1
            link = self._links.get(kennung)
            await asyncio.to_thread(self._erase, kennung)
            self._links.pop(kennung, None)
            if link is not None:
                logger.info("lichess: an account was removed")
                self._let_go(kennung, link)
            if self.playing == kennung:
                self.playing = GONE

    def stopped(self) -> None:
        """Lichess was switched off."""
        self.playing = ""
        left, self._left = self._left, None
        if left is not None:
            self._revoke(left)

    async def note_playing(self, kennung: str) -> None:
        """Remember who played last."""
        if kennung == self._last:
            return
        self._last = kennung
        try:
            await asyncio.to_thread(write_file, self.folder / LAST, kennung.encode("ascii"))
        except OSError as exc:
            logger.warning("lichess: who played last cannot be saved: %s", exc.strerror)

    # --- the token of the device, from the time when there was one for all

    def device_token_waits(self) -> bool:
        """Return whether ``lichess.token`` holds a token that belongs to nobody yet."""
        try:
            found = os.stat(self._device_file) if self._device_file else None
        except OSError:
            return False
        if found is None:
            return False
        if self._device_read[0] != (found.st_mtime_ns, found.st_size):  # a page asks for this every two seconds
            token, problem = read_token_file(self._device_file)
            digest = hashlib.sha256(token.encode()).digest()  # enough to know it again
            self._device_read = ((found.st_mtime_ns, found.st_size), b"" if problem else digest)
        # a file that cannot be used is shown as well: taking it over says what is wrong with it
        digest = self._device_read[1]
        return all(hashlib.sha256(link.token.encode()).digest() != digest for link in self._links.values())

    async def take_device_token(self, kennung: str) -> None:
        """Give the token of the device to this user. The file goes only when the token is safe with them."""
        token, problem = await asyncio.to_thread(read_token_file, self._device_file)
        if not token:
            raise LinkError(problem)
        await self.connect(kennung, token, here=True)  # so far everybody could play with it at the device
        try:
            await asyncio.to_thread(os.unlink, self._device_file)
        except OSError as exc:
            logger.warning("lichess: %s belongs to a user now but cannot be removed: %s", self._device_file, exc.strerror)

    # --- talking to Lichess

    async def _check(self, token: str) -> str:
        """Return the name of the account of a token that may play on boards. Raises LinkError."""
        try:
            known = await self._http("").request("POST", "/api/token/test", text=token)
            found = known.get(token) if isinstance(known, dict) else None
            if not isinstance(found, dict):
                raise LinkError("Lichess does not know this token")
            if SCOPE not in str(found.get("scopes") or "").split(","):
                raise LinkError("this token may not play on boards")
            account = await self._http(token).request("GET", "/api/account")
        except LichessHttpError as exc:
            raise LinkError("Lichess does not answer" if not exc.status else exc.message) from None
        name = str(account.get("username") or "") if isinstance(account, dict) else ""
        if not name:
            raise LinkError("Lichess does not answer")
        if str(account.get("title") or "").upper() == "BOT":
            raise LinkError("bot account")
        return name

    def _http(self, token: str) -> LichessHttp:
        """Return a connection. Raises LinkError where ``lichess-url`` is an address that may get no token."""
        try:
            return LichessHttp(token, self.base_url)
        except ValueError as exc:
            raise LinkError(str(exc)) from None

    def _let_go(self, kennung: str, link: Link) -> None:
        """An account is not kept any more. A game that is played with it still needs the token."""
        if self.playing == kennung:
            self._left = link
        else:
            self._revoke(link)

    def _revoke(self, link: Link) -> None:
        """Tell Lichess that a token counts no more. One that was typed in may be in use elsewhere and stays."""
        if link.how == OAUTH:
            self._do(self._revoke_token(link.token))

    async def _revoke_token(self, token: str) -> None:
        try:
            await self._http(token).request("DELETE", "/api/token")
        except (LichessHttpError, LinkError) as exc:
            logger.warning("lichess: a token could not be revoked: %s", getattr(exc, "reason", exc))

    def _do(self, job: Coroutine[Any, Any, Any]) -> None:
        task: "asyncio.Task[Any]" = asyncio.get_running_loop().create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # --- signing in at Lichess

    def begin(self, asker: str, kennung: str, redirect: str) -> str:
        """Return the address at Lichess where ``asker`` allows PicoChess to play with their account.

        ``asker`` is who has signed in, "" for the display; nobody else can finish it.
        Raises LinkError.
        """
        self._not_while_playing(kennung)
        self._http("")  # nobody is sent to such an address either
        now = self._now()
        self._way = {
            state: way
            for state, way in self._way.items()
            if way.until > now and (way.asker, way.kennung) != (asker, kennung)
        }
        while len(self._way) >= MAX_ON_THE_WAY:
            del self._way[next(iter(self._way))]
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        self._way[state] = _OnTheWay(asker, kennung, verifier, redirect, now + WAY_SECONDS)
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        return f"{self.base_url}/oauth?" + urlencode(
            {
                "response_type": "code",
                "client_id": CLIENT_ID,
                "redirect_uri": redirect,
                "scope": SCOPE,
                "state": state,
                "code_challenge_method": "S256",
                "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"),
            }
        )

    def on_the_way(self, asker: str, state: str) -> Optional[str]:
        """Return the player for whom ``asker`` has gone to Lichess, None if this is not known."""
        way = self._way.get(state)
        return way.kennung if way is not None and way.asker == asker and way.until > self._now() else None

    async def finish(self, asker: str, state: str, code: str, refused: bool = False) -> None:
        """Somebody comes back from Lichess: fetch the token and keep it. Raises LinkError."""
        if self.on_the_way(asker, state) is None:
            raise LinkError("this took too long, please try again")
        way = self._way.pop(state)
        if refused or not code or len(code) > 500:
            raise LinkError("Lichess was not allowed")
        dropped = self._dropped.get(way.kennung, 0)  # Lichess may take seconds to answer
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": way.verifier,
            "redirect_uri": way.redirect,
            "client_id": CLIENT_ID,
        }
        try:
            answer = await self._http("").request("POST", "/api/token", form)
        except LichessHttpError as exc:
            logger.warning("lichess: no token for the code: %s", exc.message)
            raise LinkError("Lichess was not allowed" if exc.status else "Lichess does not answer") from None
        token = answer.get("access_token") if isinstance(answer, dict) else None
        if not isinstance(token, str) or not TOKEN_RE.match(token):
            raise LinkError("Lichess does not answer")
        try:
            await self.connect(way.kennung, token, OAUTH, dropped=dropped)
        except LinkError:
            self._do(self._revoke_token(token))  # nobody knows it here any more
            raise


def install(main: Any) -> Links:
    """Make the accounts of this main loop, after ``accounts.service.install``."""
    from lichess.host import lichess_board_problem, lichess_token_path

    base_url = str(getattr(main.args, "lichess_url", "") or "https://lichess.org")
    links = Links(base_url=base_url, device_file=lichess_token_path(main.args))
    links.load()
    main.shared["lichess_links"] = links
    main.shared["accounts"].links = links
    main.shared["lichess_board"] = functools.partial(lichess_board_problem, main)  # asked anew each time
    return links
