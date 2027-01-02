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

"""Passwords, signed-in devices and the setup code, kept in a file.

The players of the chess trainer are the users. Their names stay in the files of
the trainer; here they are only known by their id::

    ~/.local/share/picochess-trainer/
        zugang.json          passwords (scrypt) and signed-in devices (SHA-256 of a random value)
        zugang.json.bak      the file of before
        einrichtungscode     the setup code while there is one

Whoever has a setup code may make an administrator, so it is shown only on the
computer itself: on its display and to who may read this file.

Everything here may wait for the disk and calculates for a good part of a second,
except ``who``: call it through ``asyncio.to_thread``. One ``Store`` for a folder.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple, Union

logger = logging.getLogger(__name__)

FORMAT = "picochess-zugang"
VERSION = 2
FILE = "zugang.json"
CODE_FILE = "einrichtungscode"
MAX_BYTES = 4 * 1024 * 1024

#: Characters of a password. An administrator can change everything, so theirs is longer.
MIN_PASSWORD, MIN_ADMIN_PASSWORD, MAX_PASSWORD = 4, 8, 200
#: Days without use after which a device has to sign in again, and devices of one user.
LOGIN_DAYS = 90
MAX_LOGINS = 10
#: Characters of the setup code: none that looks like another one.
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
#: Seconds a setup code counts once there is an administrator: it is for a forgotten password then.
CODE_SECONDS = 3600

#: scrypt: 32 MiB for each calculation, some tenths of a second on a Raspberry Pi 4
_COST, _BLOCK, _PARALLEL = 2**15, 8, 3
_KENNUNG = re.compile(r"[0-9a-f]{8}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_HASH = re.compile(r"scrypt\$([0-9a-f]{32})\$([0-9a-f]{64})\Z")


class AccountError(Exception):
    """Something cannot be done. ``reason`` is a key of ``texts.REASONS``."""

    def __init__(self, reason: str, seconds: int = 0) -> None:
        super().__init__(reason)
        self.reason = reason
        self.seconds = seconds


@dataclass(frozen=True)
class Account:
    """A user who may sign in."""

    password: str
    admin: bool = False
    #: the password is long enough for an administrator
    strong: bool = False
    #: may add users although only administrators and chosen users may
    may_add: bool = False


@dataclass(frozen=True)
class Login:
    """A device that is signed in."""

    kennung: str
    used: str


def _scrypt(password: str, salt: bytes) -> str:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_COST, r=_BLOCK, p=_PARALLEL, maxmem=64 * 1024 * 1024, dklen=32
    ).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt)}"


def matches(password: str, stored: Optional[str]) -> bool:
    """Return whether a password is the one that was stored. Takes as long where nothing is stored."""
    parts = _HASH.match(stored or "")
    right = _scrypt(password, bytes.fromhex(parts[1]) if parts else b"\0" * 16)
    return hmac.compare_digest(right, parts[2]) if parts else False


def check_password(password: Any, admin: bool) -> str:
    """Return a new password if it is good enough. Raises AccountError."""
    if not isinstance(password, str) or any("\ud800" <= letter <= "\udfff" for letter in password):
        raise AccountError("password")
    if len(password) > MAX_PASSWORD:
        raise AccountError("password_long")
    if len(password) < (MIN_ADMIN_PASSWORD if admin else MIN_PASSWORD):
        raise AccountError("password_short_admin" if admin else "password_short")
    return password


def new_code() -> str:
    letters = "".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))
    return f"{letters[:4]}-{letters[4:]}"


def plain_code(code: Any) -> str:
    """Return a code as it is compared: without the dash, blanks and small letters somebody typed."""
    return re.sub(r"[^A-Z0-9]", "", code[:40].upper()) if isinstance(code, str) else ""


def write_file(path: Path, content: bytes) -> None:
    """Write a file that only its owner may read, so that a power cut leaves the old one or the new one."""
    beside = path.with_name(path.name + ".neu")
    try:
        os.unlink(beside)  # left by a power cut
    except FileNotFoundError:
        pass
    handle = os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    os.replace(beside, path)
    if os.name == "posix":
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)


def make_folder(folder: Path) -> None:
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(folder, 0o700)


def write_code(folder: Path, now: float) -> str:
    """Make a new setup code; the one of before is worth nothing any more. Raises OSError."""
    code = new_code()
    make_folder(folder)
    write_file(folder / CODE_FILE, json.dumps({"code": code, "made": int(now)}).encode())
    return code


def read_code(folder: Path) -> Tuple[str, float]:
    """Return the setup code and when it was made, or an empty one."""
    try:
        data = json.loads((folder / CODE_FILE).read_bytes()[:1000])
        code, made = data["code"], data["made"]
        if len(plain_code(code)) == CODE_LENGTH and isinstance(code, str) and isinstance(made, int):
            return code, float(made)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        pass
    return "", 0.0


class Store:
    """The accounts of a folder."""

    def __init__(self, folder: Union[str, Path], now: Callable[[], float] = time.time) -> None:
        self.folder = Path(folder)
        self._now = now
        self._lock = threading.RLock()
        #: replaced as a whole and never changed, so that ``who`` needs no lock
        self._accounts: Dict[str, Account] = {}
        self._logins: Dict[str, Login] = {}
        #: every user may add users, not only administrators and those with ``Account.may_add``
        self.everyone_adds = False
        #: the file was written by a later program: nobody can sign in, and nothing is written over it
        self.newer = False

    # --- the file

    def load(self) -> None:
        """Read the file, or the one of before if it is damaged. Without either nobody has an account."""
        with self._lock:
            path = self.folder / FILE
            for file in (path, path.with_name(FILE + ".bak")):
                try:
                    with open(file, "rb") as handle:
                        accounts, logins, everyone_adds = _parse(handle.read(MAX_BYTES + 1))
                except FileNotFoundError:
                    continue
                except _Newer:
                    logger.warning("accounts: %s is of a later version, nobody can sign in", file.name)
                    self.newer = True
                    return
                except (OSError, ValueError) as exc:
                    logger.warning("accounts: %s cannot be used: %s", file.name, exc)
                    continue
                self._accounts, self._logins, self.everyone_adds = accounts, logins, everyone_adds
                return

    def _save(self, accounts: Dict[str, Account], logins: Dict[str, Login], everyone_adds: Optional[bool] = None) -> None:
        """Write a new state and take it over. Raises AccountError and changes nothing if that fails."""
        if self.newer:
            raise AccountError("newer")
        everyone = self.everyone_adds if everyone_adds is None else everyone_adds
        # As long as nobody has used what came with version 2, an older program can go on with the file:
        # an update that is taken back must not lock everybody out.
        plain = not everyone and not any(one.may_add for one in accounts.values())
        content = json.dumps(
            {
                "format": FORMAT,
                "version": 1 if plain else VERSION,
                **({} if plain else {"jeder_legt_an": everyone}),
                "konten": {
                    kennung: {
                        "passwort": one.password, "verwalter": one.admin, "stark": one.strong,
                        **({"legt_an": True} if one.may_add else {}),
                    }
                    for kennung, one in accounts.items()
                },
                "anmeldungen": {digest: {"kennung": one.kennung, "zuletzt": one.used} for digest, one in logins.items()},
            }
        ).encode()
        path = self.folder / FILE
        try:
            make_folder(self.folder)
            try:
                before = path.read_bytes()
                _parse(before)
            except (OSError, ValueError):  # none, or damaged: it must not take the place of a good one
                pass
            else:
                write_file(path.with_name(FILE + ".bak"), before)
            write_file(path, content)
        except OSError as exc:
            logger.error("accounts: cannot be saved: %s", exc)
            raise AccountError("disk") from exc
        self._accounts, self._logins, self.everyone_adds = accounts, logins, everyone

    # --- accounts

    def account(self, kennung: str) -> Optional[Account]:
        return self._accounts.get(kennung)

    def admins(self) -> set:
        return {kennung for kennung, one in self._accounts.items() if one.admin}

    def adders(self) -> set:
        """Return the users who may add users whatever the setting is."""
        return {kennung for kennung, one in self._accounts.items() if one.admin or one.may_add}

    def logins_of(self, kennung: str) -> int:
        return sum(one.kennung == kennung for one in self._logins.values())

    def set_password(self, kennung: str, password: Any, admin: bool) -> None:
        """Give a user a password, and make them an administrator or not. Every device of theirs has to sign in again."""
        if not _KENNUNG.match(kennung):
            raise AccountError("unknown")
        password = check_password(password, admin)
        account = Account(hash_password(password), admin, len(password) >= MIN_ADMIN_PASSWORD)
        with self._lock:
            before = self._accounts.get(kennung)
            account = replace(account, may_add=before is not None and before.may_add)
            self._save({**self._accounts, kennung: account}, self._without(kennung))

    def set_admin(self, kennung: str, admin: bool) -> None:
        with self._lock:
            account = self._accounts.get(kennung)
            if account is None:
                raise AccountError("no_password")
            if admin and not account.strong:
                raise AccountError("password_short_admin")
            self._save({**self._accounts, kennung: replace(account, admin=admin)}, self._logins)

    def set_may_add(self, kennung: str, may_add: bool) -> None:
        with self._lock:
            account = self._accounts.get(kennung)
            if account is None:
                raise AccountError("no_password")
            self._save({**self._accounts, kennung: replace(account, may_add=may_add)}, self._logins)

    def set_everyone_adds(self, everyone: bool) -> None:
        with self._lock:
            self._save(self._accounts, self._logins, everyone)

    def forget(self, *kennungen: str) -> None:
        """Take the password and every signed-in device of these users away."""
        gone = set(kennungen)
        with self._lock:
            if gone & (set(self._accounts) | {one.kennung for one in self._logins.values()}):
                self._save(
                    {kennung: one for kennung, one in self._accounts.items() if kennung not in gone},
                    {digest: one for digest, one in self._logins.items() if one.kennung not in gone},
                )
                try:
                    os.unlink(self.folder / (FILE + ".bak"))  # nothing of them is left there either
                except OSError:
                    pass

    # --- devices

    def _without(self, kennung: str) -> Dict[str, Login]:
        return {digest: one for digest, one in self._logins.items() if one.kennung != kennung}

    def _today(self) -> date:
        return date.fromtimestamp(self._now())

    def sign_in(self, kennung: str) -> str:
        """Return the secret by which a device is known from now on. Only its hash is kept."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            if kennung not in self._accounts:
                raise AccountError("no_password")
            mine = sorted((one.used, digest) for digest, one in self._logins.items() if one.kennung == kennung)
            gone = {digest for _, digest in mine[: max(0, len(mine) - MAX_LOGINS + 1)]}
            logins = {digest: one for digest, one in self._logins.items() if digest not in gone}
            logins[_digest(token)] = Login(kennung, self._today().isoformat())
            self._save(self._accounts, logins)
        return token

    def who(self, token: str) -> Optional[Tuple[str, bool, bool]]:
        """Return the id of who is signed in with a device, whether that is an administrator, and whether the use
        of today still has to be noted (``touch``). None for a device that is not signed in. Never waits."""
        login = self._logins.get(_digest(token)) if token else None
        account = self._accounts.get(login.kennung) if login else None
        if login is None or account is None:
            return None
        today = self._today()
        if (today - date.fromisoformat(login.used)).days > LOGIN_DAYS:
            return None
        return login.kennung, account.admin, login.used != today.isoformat()

    def touch(self, token: str) -> None:
        """Note that a device was used today."""
        digest = _digest(token)
        with self._lock:
            login, today = self._logins.get(digest), self._today().isoformat()
            if login is not None and login.used != today:  # a page asks for many things at once
                self._save(self._accounts, {**self._logins, digest: replace(login, used=today)})

    def sign_out(self, token: str) -> None:
        digest = _digest(token)
        with self._lock:
            if digest in self._logins:
                self._save(self._accounts, {other: one for other, one in self._logins.items() if other != digest})

    def sign_out_all(self, kennung: str) -> None:
        with self._lock:
            if self.logins_of(kennung):
                self._save(self._accounts, self._without(kennung))

    # --- the setup code

    def code(self) -> str:
        """Return the setup code for the display, making one if there is none. Raises AccountError."""
        with self._lock:
            code, _ = read_code(self.folder)
            try:
                return code or write_code(self.folder, self._now())
            except OSError as exc:
                logger.error("accounts: the setup code cannot be saved: %s", exc)
                raise AccountError("disk") from exc

    def code_is(self, code: Any, for_good: bool) -> bool:
        """Return whether this is the setup code. Without ``for_good`` it counts only for an hour after it was made."""
        right, made = read_code(self.folder)
        fresh = for_good or abs(self._now() - made) < CODE_SECONDS
        return bool(right) and fresh and hmac.compare_digest(plain_code(code), plain_code(right))

    def use_up_code(self) -> None:
        try:
            os.unlink(self.folder / CODE_FILE)
        except FileNotFoundError:
            pass
        except OSError as exc:
            logger.error("accounts: the setup code cannot be removed: %s", exc)
            raise AccountError("disk") from exc


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


class _Newer(Exception):
    pass


def _parse(content: bytes) -> Tuple[Dict[str, Account], Dict[str, Login], bool]:
    """Read the content of the file. Raises ValueError for what is none, _Newer for one of a later program."""
    if len(content) > MAX_BYTES:
        raise ValueError("too large")
    try:
        data = json.loads(content)
        if data["format"] != FORMAT or type(data["version"]) is not int:
            raise ValueError("another file")
        if data["version"] > VERSION:
            raise _Newer()
        accounts = {}
        for kennung, one in data["konten"].items():
            if not _KENNUNG.match(kennung) or not _HASH.match(one["passwort"]):
                raise ValueError("an account")
            accounts[kennung] = Account(one["passwort"], one["verwalter"] is True, one["stark"] is True, one.get("legt_an") is True)
        logins = {}
        for digest, one in data["anmeldungen"].items():
            if not _DIGEST.match(digest) or not _KENNUNG.match(one["kennung"]):
                raise ValueError("a device")
            logins[digest] = Login(one["kennung"], date.fromisoformat(one["zuletzt"]).isoformat())
    except (KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise ValueError(f"not as it has to be ({type(exc).__name__})") from exc
    return accounts, logins, data.get("jeder_legt_an") is True
