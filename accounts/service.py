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

"""The accounts inside PicoChess: they belong to the players of the chess trainer.

Two kinds of users: an administrator may do everything that needs a password, any
other user only reaches the trainer, as the player that they are. Administrators
decide whether every user may add users or only those they have chosen.

At the display of the computer nobody signs in, and whoever stands there may do
nearly everything. As soon as there is an administrator, it asks for a password only
where somebody could give rights that they do not have: adding users (unless
everybody may), who may add them, and who is an administrator. A new password is
free there: it is the way out for a forgotten one.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Set, Tuple

from accounts.store import AccountError, Store, check_password, matches
from trainer import texte
from trainer.spieler import Eintrag, SpielerFehler, Spielerverzeichnis, heisst_jemand_so

logger = logging.getLogger(__name__)

#: Wrong passwords or codes after which a device has to wait, for how long, and at most when it goes on.
WRONG_BEFORE_WAIT, FIRST_WAIT, LONGEST_WAIT = 5, 60.0, 900.0
#: The same for one name, whoever asks: it slows down somebody with many devices.
WRONG_FOR_NAME, NAME_WAIT = 20, 60.0
#: Seconds after which wrong attempts are forgotten, and how many devices and names are remembered.
FORGET_AFTER, MAX_REMEMBERED = 3600.0, 2000
#: Passwords that may wait to be compared. Each takes some tenths of a second and 32 MiB.
MAX_WAITING = 6
#: users with the same name whose passwords are tried
MAX_SAME_NAME = 4


@dataclass(frozen=True)
class Visitor:
    """Who sends a request."""

    #: the player, or nothing for the display of the computer and for a user of the operating system
    kennung: str
    admin: bool
    #: it is the display of the computer, where nobody is signed in
    here: bool = False


@dataclass
class _Attempts:
    wrong: int = 0
    last: float = 0.0
    until: float = 0.0


class Brake:
    """Counts wrong attempts and says how long somebody has to wait."""

    def __init__(self, before: int, first: float, longest: float, now: Callable[[], float]) -> None:
        self._before, self._first, self._longest, self._now = before, first, longest, now
        self._attempts: Dict[str, _Attempts] = {}

    def seconds(self, who: str) -> int:
        """Return the seconds that are left to wait, 0 for none."""
        attempts = self._attempts.get(who)
        return max(0, math.ceil(attempts.until - self._now())) if attempts else 0

    def wrong(self, who: str) -> None:
        now = self._now()
        attempts = self._attempts.pop(who, None)
        if attempts is None or now - attempts.last > FORGET_AFTER:
            attempts = _Attempts()
        attempts.wrong += 1
        attempts.last = now
        over = attempts.wrong - self._before
        if over >= 0:
            attempts.until = now + min(self._longest, self._first * 2 ** min(over, 10))
        self._attempts[who] = attempts  # at the end: the oldest are the first to go
        while len(self._attempts) > MAX_REMEMBERED:
            del self._attempts[next(iter(self._attempts))]

    def right(self, who: str) -> None:
        self._attempts.pop(who, None)


def source(address: str) -> str:
    """Return what counts as one device: an address, or the network of an IPv6 one, which has many."""
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


class Accounts:
    """The users: players of the trainer who have a password."""

    def __init__(self, trainer: Any, store: Optional[Store] = None, now: Callable[[], float] = time.monotonic) -> None:
        self.trainer = trainer
        self._store = store
        self._now = now
        #: the Lichess accounts of the users (lichess/links.py), None where there are none
        self.links: Any = None
        #: whose game against the engine it is (gamecontrol.py)
        self.control: Any = None
        self._players: Optional[Spielerverzeichnis] = None
        self._devices = Brake(WRONG_BEFORE_WAIT, FIRST_WAIT, LONGEST_WAIT, now)
        self._names = Brake(WRONG_FOR_NAME, NAME_WAIT, NAME_WAIT, now)
        #: one change after the other, and one password after the other
        self._turn, self._compare = asyncio.Lock(), asyncio.Lock()
        self._waiting = 0
        self._tasks: "Set[asyncio.Task[Any]]" = set()

    async def open(self) -> Tuple[Store, Spielerverzeichnis]:
        """Return the accounts and the players, reading both on the first call. Raises AccountError."""
        try:
            players = await self.trainer.verzeichnis()
        except SpielerFehler as exc:
            raise AccountError("disk") from exc
        if self._players is None:
            async with self._turn:
                if self._players is None:
                    store = self._store or Store(players.ordner)
                    await asyncio.to_thread(store.load)
                    self._store = store
                    self._players = players
        assert self._store is not None
        return self._store, players

    async def prepare(self) -> None:
        """At the start of PicoChess: read the accounts, and make a setup code if there is no administrator."""
        try:
            store, players = await self.open()
            if not self._admins(store, players):
                await asyncio.to_thread(store.code)
        except AccountError as exc:
            logger.warning("accounts: not ready (%s)", exc.reason)
        except Exception:  # nothing may get out of the tasks of PicoChess: that would end it
            logger.exception("accounts: cannot be read")

    @staticmethod
    def _admins(store: Store, players: Spielerverzeichnis) -> Set[str]:
        """Return the administrators who still are players; one in the bin does not count."""
        return {kennung for kennung in store.admins() if players.gibt_es(kennung)}

    # --- who is there

    def who(self, token: str) -> Optional[Visitor]:
        """Return who is signed in with a device. Never waits; before the players are read nobody is."""
        if self._store is None or self._players is None:
            return None
        known = self._store.who(token)
        if known is None or not self._players.gibt_es(known[0]):
            return None
        if known[2]:
            self._do(self._touch(self._store, token))
        return Visitor(known[0], known[1])

    @property
    def nobody_yet(self) -> bool:
        """Whether it is certain that there is no administrator."""
        if self._store is None or self._players is None or self._store.newer:
            return False
        return not self._admins(self._store, self._players)

    @property
    def ready(self) -> bool:
        return self._players is not None

    def _do(self, job: Any) -> None:
        task = asyncio.get_running_loop().create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    async def _touch(store: Store, token: str) -> None:
        try:
            await asyncio.to_thread(store.touch, token)
        except AccountError:
            pass  # noted with the next request

    # --- signing in

    async def _guess(self, address: str, name: str, attempt: Callable[[], bool]) -> bool:
        """Run a comparison in a thread, one at a time, and hold up who guesses. Raises AccountError.

        ``name`` is what is guessed at: attempts from several devices count together for it.
        """
        device, folded = source(address), name.casefold()
        if self._waiting >= MAX_WAITING:
            raise AccountError("too_often", 5)
        self._waiting += 1
        try:
            async with self._compare:
                # only here: of many attempts at once, all but the first ones find that they have to wait
                wait = max(self._devices.seconds(device), self._names.seconds(folded))
                if wait:
                    raise AccountError("too_often", wait)
                right = await asyncio.to_thread(attempt)
                if right:  # the device is not forgiven: whoever has a password could go on guessing another one
                    self._names.right(folded)
                else:
                    self._devices.wrong(device)
                    self._names.wrong(folded)
                return right
        finally:
            self._waiting -= 1

    async def sign_in(self, name: Any, password: Any, address: str) -> str:
        """Return the secret for a device whose user has given the right password. Raises AccountError."""
        store, players = await self.open()
        if store.newer:
            raise AccountError("newer")
        if not isinstance(name, str) or not isinstance(password, str) or len(password) > 1000 or len(name) > 100:
            raise AccountError("wrong")
        same = [entry.kennung for entry in await self._named(players, name) if store.account(entry.kennung)]
        found: List[str] = []

        def attempt() -> bool:
            typed = password.encode("utf-8", "replace").decode("utf-8")
            for kennung in same[:MAX_SAME_NAME] or [""]:  # without a user it takes as long
                account = store.account(kennung)
                if matches(typed, account.password if account else None):
                    found.append(kennung)
                    return True
            return False

        if not await self._guess(address, f"name:{name.strip()}", attempt):
            raise AccountError("wrong")
        return await asyncio.to_thread(store.sign_in, found[0])

    async def sign_out(self, token: str) -> None:
        store, _ = await self.open()
        await asyncio.to_thread(store.sign_out, token)

    async def set_up(self, code: Any, name: Any, password: Any, address: str) -> str:
        """Make an administrator with the setup code: the first one, or one more when a password is forgotten.

        A player who has this name already becomes the administrator. Returns the secret for the device.
        """
        store, players = await self.open()
        if store.newer:
            raise AccountError("newer")
        check_password(password, admin=True)
        async with self._turn:
            first = not self._admins(store, players)
            if not await self._guess(address, "code:", lambda: store.code_is(code, for_good=first)):
                raise AccountError("code")
            kennung = await self._make_admin(store, players, name, password)
            return await asyncio.to_thread(store.sign_in, kennung)

    async def _make_admin(self, store: Store, players: Spielerverzeichnis, name: Any, password: Any) -> str:
        """Make an administrator of the player with this name, or of a new one, and return their id."""
        same = await self._named(players, name)
        if len(same) > 1:
            raise AccountError("name_twice")
        kennung = same[0].kennung if same else (await asyncio.to_thread(players.anlegen, name)).kennung
        if store.account(kennung) is not None:
            await self._drop_link(kennung)
        await asyncio.to_thread(store.set_password, kennung, password, True)
        await asyncio.to_thread(store.use_up_code)
        logger.info("accounts: an administrator was set up")
        return kennung

    @staticmethod
    async def _named(players: Spielerverzeichnis, name: Any) -> List[Eintrag]:
        if not isinstance(name, str):
            return []
        folded = name.strip().casefold()
        return [entry for entry in await asyncio.to_thread(players.liste) if entry.name.casefold() == folded]

    # --- adding users

    async def adding(self, visitor: Visitor) -> Dict[str, Any]:
        """Return whether this visitor may add users, and at the display who has to allow it with a password."""
        store, players = await self.open()
        if visitor.here:
            asks = self._admins(store, players) and not store.everyone_adds
            return {"may_add": True, "confirm": sorted(filter(players.gibt_es, store.adders())) if asks else []}
        account = store.account(visitor.kennung)
        may = visitor.admin or (account is not None and (store.everyone_adds or account.may_add))
        return {"may_add": may, "confirm": []}

    async def add(self, visitor: Optional[Visitor], name: Any, by: Any, old: Any, address: str, job: Callable[[], Any]) -> None:
        """Run ``job``, which adds a player, in a thread if this visitor may. Raises AccountError or SpielerFehler.

        ``by`` is who allows it at the display, and ``old`` their password. Only an administrator may
        give a new user the name of another one: with that name others could be kept from signing in.
        """
        if visitor is None:  # signed out meanwhile
            raise AccountError("sign_in")
        store, players = await self.open()
        if store.newer:  # who may add users is in a file that this program cannot read: then nobody adds one
            raise AccountError("newer")
        async with self._turn:
            rules = await self.adding(visitor)
            if not rules["may_add"]:
                raise AccountError("may_not_add")
            free = visitor.admin
            if rules["confirm"]:
                free = await self._confirm(store, players, by, old, address, admin=False)
            if not free and await asyncio.to_thread(heisst_jemand_so, players, "", name):
                raise SpielerFehler("name_vergeben", texte.ABSAGEN["name_vergeben"])
            await asyncio.to_thread(job)

    async def _confirm(
        self, store: Store, players: Spielerverzeichnis, by: Any, old: Any, address: str, admin: bool
    ) -> bool:
        """At the display: let user ``by`` allow something with their password. Raises AccountError.

        Returns whether that is an administrator; with ``admin`` it has to be one.
        """
        admins = self._admins(store, players)
        allowed = admins if admin else store.adders()
        if not isinstance(by, str) or by not in allowed or not players.gibt_es(by):
            raise AccountError("confirm_admin" if admin else "confirm")
        await self.check(by, old, address)
        return by in admins

    # --- the users

    async def overview(self, visitor: Visitor) -> Dict[str, Any]:
        """Return the users that this visitor may see."""
        store, players = await self.open()
        admins = self._admins(store, players)
        entries = await asyncio.to_thread(players.liste)
        shown = [entry for entry in entries if visitor.admin or entry.kennung == visitor.kennung]
        users = []
        for entry in shown:
            account = store.account(entry.kennung)
            users.append(
                {
                    "kennung": entry.kennung,
                    "name": entry.name,
                    "password": account is not None,
                    "strong": account is not None and account.strong,
                    "admin": entry.kennung in admins,
                    "may_add": account is not None and account.may_add,
                    "devices": store.logins_of(entry.kennung),
                }
            )
        rules = await self.adding(visitor)
        return {"users": users, "has_admin": bool(admins), "everyone_adds": store.everyone_adds, **rules}

    async def code(self) -> str:
        """Return the setup code while there is no administrator, else nothing. For the display only."""
        store, players = await self.open()
        return "" if self._admins(store, players) or store.newer else await asyncio.to_thread(store.code)

    async def change(self, visitor: Visitor, wish: Mapping[str, Any], address: str) -> None:
        """Do what the page of the users asks for. Raises AccountError or SpielerFehler."""
        store, players = await self.open()
        action, kennung = wish.get("action"), wish.get("kennung")
        own = bool(visitor.kennung) and kennung == visitor.kennung
        if action == "add":
            await self._add_user(store, players, visitor, wish, address)
            return
        if not visitor.admin and not (own and action in ("password", "sign_out_all")):
            raise AccountError("admin_only")
        async with self._turn:
            if action == "first":
                await self._first(store, players, visitor, wish)
                return
            if action == "adding":
                await self._ask_for_rights(store, players, visitor, wish, address)
                await asyncio.to_thread(store.set_everyone_adds, wish.get("everyone") is True)
                return
            if not isinstance(kennung, str) or not players.gibt_es(kennung):
                raise AccountError("unknown")
            about_admin = kennung in store.admins()
            if action == "remove" or (action == "admin" and wish.get("on") is not True):
                self._keep_an_admin(store, players, kennung)
            if action in ("admin", "may_add") or (about_admin and action == "remove"):
                await self._ask_for_rights(store, players, visitor, wish, address)
            if (own and action == "password") or action == "admin" or (about_admin and action in ("password", "remove")):
                await self._ask_again(store, visitor, wish.get("old"), address)
            if not own and action in ("password", "remove") and store.account(kennung) is not None:
                if action == "password":
                    check_password(wish.get("password"), about_admin)  # nothing goes for one that is refused
                await self._drop_link(kennung)
            if action == "password":
                await asyncio.to_thread(store.set_password, kennung, wish.get("password"), about_admin)
            elif action == "sign_out_all":
                await asyncio.to_thread(store.sign_out_all, kennung)
            elif action == "admin":
                on = wish.get("on") is True
                await asyncio.to_thread(store.set_admin, kennung, on)
                if on:
                    await asyncio.to_thread(store.use_up_code)  # it was for making the first one
            elif action == "may_add":
                await asyncio.to_thread(store.set_may_add, kennung, wish.get("on") is True)
            elif action == "remove":
                await asyncio.to_thread(store.forget, kennung)
            else:
                raise AccountError("request")

    async def _add_user(
        self, store: Store, players: Spielerverzeichnis, visitor: Visitor, wish: Mapping[str, Any], address: str
    ) -> None:
        name, password, age = wish.get("name"), wish.get("password"), wish.get("age") or "erwachsene"
        if password:
            check_password(password, admin=False)

        def job() -> None:
            entry = players.anlegen(name, None, age)  # type: ignore[arg-type]
            if password:
                store.set_password(entry.kennung, password, False)

        await self.add(visitor, name, wish.get("by"), wish.get("old"), address, job)

    async def _first(self, store: Store, players: Spielerverzeichnis, visitor: Visitor, wish: Mapping[str, Any]) -> None:
        """Make the first administrator at the display itself, where the setup code would be read as well."""
        if store.newer:
            raise AccountError("newer")
        if not visitor.here or self._admins(store, players):
            raise AccountError("request")
        check_password(wish.get("password"), admin=True)
        await self._make_admin(store, players, wish.get("name"), wish.get("password"))

    async def _ask_for_rights(
        self, store: Store, players: Spielerverzeichnis, visitor: Visitor, wish: Mapping[str, Any], address: str
    ) -> None:
        """At the display an administrator has to allow what is about rights, once there is one."""
        if visitor.here and self._admins(store, players):
            await self._confirm(store, players, wish.get("by"), wish.get("old"), address, admin=True)

    async def _drop_link(self, kennung: str) -> None:
        """Somebody else sets the password of this user: that must not open their Lichess account as well."""
        if self.control is not None:
            self.control.let_go(kennung)
        if self.links is not None:
            try:
                await self.links.drop(kennung)
            except OSError as exc:
                raise AccountError("disk") from exc

    async def check(self, kennung: str, password: Any, address: str) -> None:
        """Ask for the password of a user at the display, where nobody signs in. Raises AccountError.

        A user without a password is let through: they have chosen that.
        """
        store, players = await self.open()
        if not players.gibt_es(kennung):
            raise AccountError("unknown")
        if store.newer:
            raise AccountError("newer")
        account = store.account(kennung)
        if account is None:
            return
        if not isinstance(password, str) or not password or len(password) > 1000:
            raise AccountError("password_wrong")
        typed, stored = password.encode("utf-8", "replace").decode("utf-8"), account.password
        if not await self._guess(address, f"own:{kennung}", lambda: matches(typed, stored)):
            raise AccountError("password_wrong")

    async def _ask_again(self, store: Store, visitor: Visitor, old: Any, address: str) -> None:
        """Ask for the password of whoever is signed in. Raises AccountError if it is wrong.

        A phone that somebody left lying about must not be enough to take an account over, to make
        an administrator or to lock one out. For the display see ``_ask_for_rights``.
        """
        account = store.account(visitor.kennung) if visitor.kennung else None
        if account is None:
            return
        if not isinstance(old, str) or not old or len(old) > 1000:
            raise AccountError("password_old")
        typed, stored = old.encode("utf-8", "replace").decode("utf-8"), account.password
        if not await self._guess(address, f"own:{visitor.kennung}", lambda: matches(typed, stored)):
            raise AccountError("password_old")

    def _keep_an_admin(self, store: Store, players: Spielerverzeichnis, kennung: str) -> None:
        if self._admins(store, players) == {kennung}:
            raise AccountError("last_admin")

    async def renew(self, kennung: str) -> str:
        """Return a new secret for the device with which a user has just signed out all others."""
        store, _ = await self.open()
        return await asyncio.to_thread(store.sign_in, kennung)

    # --- when a player is deleted, see TrainerHost.spieler_aktion

    async def delete(self, kennung: str, job: Callable[[], Any]) -> bool:
        """Run ``job``, which deletes a player, in a thread. Returns False for an administrator, who may not go.

        Somebody has to take that right away first, on the page of the users. So the last one cannot
        be deleted, and nobody can be locked out with a phone that an administrator left lying about.
        No account changes meanwhile.
        """
        store, players = await self.open()
        async with self._turn:
            if kennung in self._admins(store, players):
                return False
            await asyncio.to_thread(job)
            return True

    async def went(self, kennung: str, for_good: bool) -> None:
        """A player was deleted: their devices are signed out, and their password goes when they cannot come back."""
        store, _ = await self.open()
        try:
            await asyncio.to_thread(store.forget if for_good else store.sign_out_all, kennung)
        finally:
            await self._drop_link(kennung)
            if self.control is not None:
                await self.control.went(kennung, for_good)


def install(main: Any) -> Accounts:
    """Make the accounts of this main loop, after the trainer. ``prepare`` has to run as a task."""
    accounts = Accounts(main.shared["trainer"])
    main.shared["trainer"].konten = accounts
    main.shared["accounts"] = accounts
    return accounts
