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

"""Who may do what from another device: passwords, setup code, users, and the hooks (docs/accounts.md)."""

import asyncio
import base64
import contextlib
import io
import json
import logging
import os
import re
import stat
import subprocess
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path
from urllib.parse import quote

import tornado.testing
import tornado.web

import server
from accounts import __main__ as command
from accounts import service, store, texts, web
from accounts.service import Accounts, Brake, Visitor, source
from accounts.store import AccountError, Store
from trainer.spieler import SpielerFehler, Spielerverzeichnis

ROOT = Path(__file__).resolve().parent.parent
PHONE = "192.168.1.20"
ADA, BEN = "0000000a", "0000000b"


def setUpModule():
    # the real cost makes a password slow to guess, and the tests slow as well
    patcher = unittest.mock.patch.object(store, "_COST", 16)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)
    logging.disable(logging.ERROR)
    unittest.addModuleCleanup(logging.disable, logging.NOTSET)


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class FolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "deep" / "trainer"
        self.clock = Clock()
        self.store = self.again()

    def again(self):
        """Return what a new start of PicoChess reads."""
        one = Store(self.folder, self.clock)
        one.load()
        return one

    def refused(self, reason, action, *args):
        with self.assertRaises(AccountError) as caught:
            action(*args)
        self.assertEqual(caught.exception.reason, reason)


class PasswordTest(FolderTest):
    def test_the_real_cost(self):
        source_text = (ROOT / "accounts" / "store.py").read_text(encoding="utf-8")
        self.assertIn("_COST, _BLOCK, _PARALLEL = 2**15, 8, 3", source_text)

    def test_a_password_is_kept_as_a_salted_hash_only(self):
        one, two = store.hash_password("geheim-ä"), store.hash_password("geheim-ä")
        self.assertNotEqual(one, two)
        self.assertTrue(store.matches("geheim-ä", one))
        for wrong in ("geheim", "", "GEHEIM-ä"):
            self.assertFalse(store.matches(wrong, one))
        for stored in (None, "", "geheim-ä", "scrypt$00$00", one + "0", one + "\n"):
            self.assertFalse(store.matches("geheim-ä", stored), stored)
        self.store.set_password(ADA, "geheim-ä", False)
        for path in self.folder.iterdir():
            self.assertNotIn("geheim", path.read_text(encoding="utf-8"))

    def test_what_is_good_enough(self):
        for reason, password, admin in (
            ("password_short", "abc", False), ("password_short", "", False), ("password_short_admin", "1234567", True),
            ("password_long", "x" * 201, False), ("password", None, False), ("password", ["abcd"], False),
            ("password", "ab\ud800cd", False),
        ):
            self.refused(reason, store.check_password, password, admin)
        self.assertEqual(store.check_password("abcd", False), "abcd")
        self.assertEqual(store.check_password("  12345 ", True), "  12345 ")


class StoreTest(FolderTest):
    def test_nobody_at_first(self):
        self.assertEqual((self.store.admins(), self.store.account(ADA), self.store.who("x"), self.store.who("")), (set(), None, None, None))
        self.assertFalse(self.folder.exists())

    def test_it_stays_after_a_restart(self):
        self.store.set_password(ADA, "passwort1", True)
        self.store.set_password(BEN, "abcd", False)
        token = self.store.sign_in(BEN)
        again = self.again()
        self.assertEqual(again.admins(), {ADA})
        self.assertTrue(store.matches("abcd", again.account(BEN).password))
        self.assertEqual((again.account(ADA).strong, again.account(BEN).strong), (True, False))
        self.assertEqual(again.who(token), (BEN, False, False))
        self.assertNotIn(token, (self.folder / store.FILE).read_text())

    @unittest.skipUnless(os.name == "posix", "rights of files")
    def test_only_the_owner_may_read_it(self):
        old = os.umask(0)
        try:
            self.store.set_password(ADA, "passwort1", True)
            self.store.set_admin(ADA, True)
            self.store.code()
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
        names = sorted(path.name for path in self.folder.iterdir())
        self.assertEqual(names, [store.CODE_FILE, store.FILE, store.FILE + ".bak"])
        for path in self.folder.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path)

    def test_a_new_password_signs_every_device_out(self):
        self.store.set_password(ADA, "passwort1", True)
        self.store.set_password(BEN, "abcd", False)
        ada, ben = self.store.sign_in(ADA), self.store.sign_in(BEN)
        self.store.set_password(ADA, "passwort2", True)
        self.assertIsNone(self.store.who(ada))
        self.assertEqual(self.store.who(ben)[0], BEN)
        self.store.sign_out_all(BEN)
        self.assertIsNone(self.store.who(ben))

    def test_an_old_device_has_to_sign_in_again(self):
        self.store.set_password(ADA, "passwort1", True)
        token = self.store.sign_in(ADA)
        self.clock.now += 60 * 86400
        self.assertEqual(self.store.who(token), (ADA, True, True))
        self.store.touch(token)
        self.assertEqual(self.store.who(token), (ADA, True, False))
        self.clock.now += 90 * 86400
        self.assertIsNotNone(self.again().who(token))
        self.clock.now += 86400
        self.assertIsNone(self.store.who(token))

    def test_a_clock_that_was_wrong_signs_nobody_out(self):
        self.store.set_password(ADA, "passwort1", True)
        token = self.store.sign_in(ADA)
        self.clock.now -= 5 * 365 * 86400  # a Raspberry Pi without a network
        self.assertEqual(self.store.who(token)[0], ADA)

    def test_the_oldest_of_too_many_devices_goes(self):
        self.store.set_password(ADA, "passwort1", True)
        self.store.set_password(BEN, "abcd", False)
        ben = self.store.sign_in(BEN)
        tokens = []
        for _ in range(store.MAX_LOGINS + 2):
            self.clock.now += 86400
            tokens.append(self.store.sign_in(ADA))
        self.assertEqual([self.store.who(token) is None for token in tokens], [True] * 2 + [False] * store.MAX_LOGINS)
        self.assertIsNotNone(self.store.who(ben))
        self.assertEqual(self.store.logins_of(ADA), store.MAX_LOGINS)

    def test_who_is_removed_leaves_nothing(self):
        self.store.set_password(ADA, "passwort1", True)
        self.store.set_password(BEN, "abcd", False)
        token = self.store.sign_in(BEN)
        self.store.forget(BEN, "0000000c")
        self.assertIsNone(self.store.who(token))
        for path in self.folder.iterdir():
            self.assertNotIn(BEN, path.read_text())
        self.refused("no_password", self.store.sign_in, BEN)
        self.assertEqual(self.again().admins(), {ADA})

    def test_who_may_be_an_administrator(self):
        self.refused("no_password", self.store.set_admin, ADA, True)
        self.store.set_password(ADA, "abcd", False)
        self.refused("password_short_admin", self.store.set_admin, ADA, True)
        self.store.set_password(ADA, "passwort1", False)
        self.store.set_admin(ADA, True)
        self.assertEqual(self.again().admins(), {ADA})
        self.store.set_admin(ADA, False)
        self.assertEqual(self.again().admins(), set())
        for kennung in ("", "../x", "0000000A", "0000000a\n"):
            self.refused("unknown", self.store.set_password, kennung, "passwort1", True)

    def test_a_damaged_file_gives_way_to_the_one_before(self):
        self.store.set_password(ADA, "passwort1", True)
        self.store.set_password(BEN, "abcd", False)
        path = self.folder / store.FILE
        good = path.read_bytes()
        for broken in (
            b"", b"{", b"[]", b"null", good[:-5], b"[" * 100000, b'{"format": "x", "version": 1}', b"\xff\xfe",
            good.replace(b"scrypt$", b"plain$"), good.replace(ADA.encode(), b"../etc"), good.replace(b'"version": 1', b'"version": "1"'),
        ):
            path.write_bytes(broken)
            again = self.again()
            self.assertEqual(again.admins(), {ADA}, broken[:20])
            self.assertFalse(again.newer)
        again.set_password(BEN, "abcd", False)  # and the damaged one does not take the place of the good one
        self.assertEqual(store._parse((self.folder / (store.FILE + ".bak")).read_bytes())[0].keys(), {ADA})

    def test_both_files_damaged_leave_nobody(self):
        self.store.set_password(ADA, "passwort1", True)
        for name in (store.FILE, store.FILE + ".bak"):
            (self.folder / name).write_bytes(b"{")
        self.assertEqual(self.again().admins(), set())

    def test_a_file_of_a_later_version_stays_as_it_is(self):
        self.store.set_password(ADA, "passwort1", True)
        path = self.folder / store.FILE
        path.write_bytes(path.read_bytes().replace(b'"version": 1', b'"version": 2'))
        before = path.read_bytes()
        again = self.again()
        self.assertTrue(again.newer)
        self.refused("newer", again.set_password, ADA, "passwort2", True)
        self.assertEqual(path.read_bytes(), before)

    def test_a_full_disk_changes_nothing(self):
        self.store.set_password(ADA, "passwort1", True)
        token = self.store.sign_in(ADA)
        with unittest.mock.patch.object(store.os, "fsync", side_effect=OSError(28, "full")):
            self.refused("disk", self.store.set_password, ADA, "passwort2", True)
            self.refused("disk", self.store.sign_out, token)
        self.assertIsNotNone(self.store.who(token))
        self.assertTrue(store.matches("passwort1", self.again().account(ADA).password))


class CodeTest(FolderTest):
    def test_a_code(self):
        code = self.store.code()
        self.assertRegex(code, r"\A[A-HJKMNP-Z2-9]{4}-[A-HJKMNP-Z2-9]{4}\Z")
        self.assertEqual(self.again().code(), code)  # stays until it is used
        for typed in (code, code.lower(), code.replace("-", ""), f" {code[:4]} {code[5:]} "):
            self.assertTrue(self.store.code_is(typed, True), typed)
        for typed in ("", "-", None, 7, [code], code[:-1], code + "A", "AAAA-AAAA"):
            self.assertFalse(self.store.code_is(typed, True), typed)
        self.store.use_up_code()
        self.store.use_up_code()
        self.assertFalse(self.store.code_is(code, True))
        self.assertFalse(self.store.code_is("", True))
        self.assertNotEqual(self.store.code(), code)

    def test_it_gets_old_once_there_is_an_administrator(self):
        code = self.store.code()
        self.clock.now += store.CODE_SECONDS - 1
        self.assertTrue(self.store.code_is(code, False))
        self.clock.now += 2
        self.assertFalse(self.store.code_is(code, False))
        self.assertTrue(self.store.code_is(code, True))

    def test_a_damaged_code_is_replaced(self):
        code = self.store.code()
        for broken in ("", "{", "[]", '{"code": "", "made": 1}', '{"code": "ABCD-EFGH"}', '{"code": 12345678, "made": 1}'):
            (self.folder / store.CODE_FILE).write_text(broken)
            self.assertFalse(self.store.code_is(code, True))
            self.assertFalse(self.store.code_is("", True))
            self.assertRegex(self.store.code(), r"\A.{4}-.{4}\Z")


class CommandTest(FolderTest):
    def setUp(self):
        super().setUp()
        for patcher in (
            unittest.mock.patch.object(command, "standard_ordner", lambda: self.folder),
            unittest.mock.patch.object(command.os, "geteuid", lambda: 1000, create=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_it(self, *arguments):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = command.main(list(arguments))
        found = re.search(r"[A-Z2-9]{4}-[A-Z2-9]{4}", out.getvalue())
        return code, found.group() if found else None

    def test_the_first_code_is_the_one_on_the_display(self):
        done, code = self.run_it("code", "--first")
        self.assertEqual((done, code), (0, self.store.code()))
        self.assertEqual(self.run_it("code"), (0, code))

    def test_with_an_administrator(self):
        self.store.set_password(ADA, "passwort1", True)
        self.assertEqual(self.run_it("code", "--first"), (0, None))
        _, code = self.run_it("code")
        self.assertIsNotNone(code)
        _, other = self.run_it("code")
        self.assertNotEqual(code, other)  # a new one each time, for an hour
        self.assertEqual((self.store.code_is(code, False), abs(store.read_code(self.folder)[1] - command.time.time()) < 60), (False, True))

    def test_wrong_words_and_root(self):
        for arguments in ((), ("help",), ("code", "--all")):
            self.assertEqual(self.run_it(*arguments), (2, None))
        with unittest.mock.patch.object(command.os, "geteuid", lambda: 0, create=True):
            self.assertEqual(self.run_it("code"), (2, None))
        self.assertFalse(self.folder.exists())

    def test_a_folder_that_cannot_be_written(self):
        with unittest.mock.patch.object(command, "write_code", side_effect=OSError(28, "full")):
            self.assertEqual(self.run_it("code"), (1, None))


class BrakeTest(unittest.TestCase):
    def test_it_waits_longer_and_longer(self):
        clock = Clock(0.0)
        brake = Brake(3, 60, 300, clock)
        waits = []
        for _ in range(7):
            brake.wrong("a")
            waits.append(brake.seconds("a"))
        self.assertEqual(waits, [0, 0, 60, 120, 240, 300, 300])
        self.assertEqual(brake.seconds("b"), 0)
        clock.now += 299.5
        self.assertEqual(brake.seconds("a"), 1)
        clock.now += 0.5
        self.assertEqual(brake.seconds("a"), 0)
        brake.wrong("a")  # still remembered
        self.assertEqual(brake.seconds("a"), 300)
        clock.now += service.FORGET_AFTER + 1
        brake.wrong("a")
        self.assertEqual(brake.seconds("a"), 0)

    def test_it_does_not_grow_without_end(self):
        brake = Brake(1, 60, 60, Clock(0.0))
        for number in range(service.MAX_REMEMBERED + 50):
            brake.wrong(str(number))
        self.assertEqual(len(brake._attempts), service.MAX_REMEMBERED)
        self.assertEqual(brake.seconds(str(service.MAX_REMEMBERED + 49)), 60)

    def test_what_is_one_device(self):
        self.assertEqual(source("192.168.1.5"), "192.168.1.5")
        self.assertEqual(source("::ffff:192.168.1.5"), "192.168.1.5")
        self.assertEqual(source("fe80::1%eth0"), source("fe80::2%wlan0"))
        self.assertNotEqual(source("2001:db8:0:1::1"), source("2001:db8:0:2::1"))
        self.assertEqual(source("what"), "what")


class Trainer:
    """What the accounts need of the trainer: the real players, in a folder of the test."""

    def __init__(self, folder):
        self.players = Spielerverzeichnis(folder)
        self.players.oeffne()

    async def verzeichnis(self):
        return self.players


class ServiceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.trainer = Trainer(self.folder)
        self.clock = Clock(0.0)
        self.accounts = Accounts(self.trainer, now=self.clock)
        self.here = Visitor("", True)

    async def refused(self, reason, job):
        with self.assertRaises((AccountError, SpielerFehler)) as caught:
            await job
        exc = caught.exception
        self.assertEqual(exc.reason if isinstance(exc, AccountError) else exc.art, reason)
        return exc

    async def first(self, name="Ada", password="passwort1"):
        token = await self.accounts.set_up(await self.accounts.code(), name, password, PHONE)
        return token, self.accounts.who(token)

    async def add(self, name="Ben", password="abcd"):
        await self.accounts.change(self.here, {"action": "add", "name": name, "password": password}, "")
        return next(user for user in (await self.accounts.overview(self.here))["users"] if user["name"] == name)["kennung"]

    async def test_the_first_administrator(self):
        await self.accounts.prepare()
        self.assertTrue((self.folder / store.CODE_FILE).exists())
        _, ada = await self.first()
        self.assertTrue(ada.admin)
        self.assertFalse((self.folder / store.CODE_FILE).exists())
        self.assertEqual(await self.accounts.code(), "")
        self.assertFalse((self.folder / store.CODE_FILE).exists())
        self.assertTrue((await self.accounts.overview(self.here))["has_admin"])

    async def test_a_player_who_is_there_becomes_the_administrator(self):
        kennung = self.trainer.players.anlegen("Ada", None, "kinder").kennung
        _, ada = await self.first(" ada ")
        self.assertEqual(ada, Visitor(kennung, True))
        self.assertEqual(len(self.trainer.players.liste()), 1)

    async def test_nothing_is_used_up_by_a_mistake(self):
        code = await self.accounts.code()
        await self.refused("code", self.accounts.set_up("AAAA-AAAA", "Ada", "passwort1", PHONE))
        await self.refused("password_short_admin", self.accounts.set_up(code, "Ada", "1234567", PHONE))
        await self.refused("name", self.accounts.set_up(code, "  ", "passwort1", PHONE))
        await self.refused("name", self.accounts.set_up(code, None, "passwort1", PHONE))
        self.assertEqual(self.trainer.players.liste(), [])
        self.assertIsNotNone(self.accounts.who(await self.accounts.set_up(code, "Ada", "passwort1", PHONE)))

    async def test_a_code_works_once(self):
        code = await self.accounts.code()
        results = await asyncio.gather(
            *(self.accounts.set_up(code, name, "passwort1", PHONE) for name in ("Ada", "Eva")), return_exceptions=True
        )
        self.assertEqual(sorted(type(one).__name__ for one in results), ["AccountError", "str"])
        self.assertEqual(len(self.trainer.players.liste()), 1)

    async def test_a_forgotten_password(self):
        old, ada = await self.first()
        await self.refused("code", self.accounts.set_up("", "Ada", "passwort2", PHONE))
        code = store.write_code(self.folder, store.time.time())
        new = await self.accounts.set_up(code, "Ada", "passwort2", PHONE)
        self.assertEqual((self.accounts.who(old), self.accounts.who(new)), (None, ada))
        code = store.write_code(self.folder, store.time.time() - store.CODE_SECONDS - 5)
        await self.refused("code", self.accounts.set_up(code, "Ada", "passwort3", PHONE))

    async def test_signing_in(self):
        await self.first()
        ben = await self.add()
        token = await self.accounts.sign_in(" BEN ", "abcd", PHONE)
        self.assertEqual(self.accounts.who(token), Visitor(ben, False))
        for name, password in (("Ben", "abce"), ("Nobody", "abcd"), (None, "abcd"), ("Ben", None), ("Ben", "x" * 5000), ("Ben", "\ud800")):
            await self.refused("wrong", self.accounts.sign_in(name, password, "192.168.1.99" + str(name)))
        await self.accounts.sign_out(token)
        self.assertIsNone(self.accounts.who(token))

    async def test_a_name_that_two_have(self):
        self.trainer.players.anlegen("Ada")
        self.trainer.players.anlegen("Ada")
        code = await self.accounts.code()
        await self.refused("name_twice", self.accounts.set_up(code, "Ada", "passwort1", PHONE))
        one, two = (entry.kennung for entry in self.trainer.players.liste())
        for kennung, password in ((one, "erste"), (two, "zweite")):
            await self.accounts.change(self.here, {"action": "password", "kennung": kennung, "password": password}, "")
        self.assertEqual(self.accounts.who(await self.accounts.sign_in("Ada", "zweite", PHONE)).kennung, two)

    async def test_guessing_is_held_up(self):
        await self.first()
        for _ in range(service.WRONG_BEFORE_WAIT):
            await self.refused("wrong", self.accounts.sign_in("Ada", "falsch", PHONE))
        exc = await self.refused("too_often", self.accounts.sign_in("Ada", "passwort1", PHONE))
        self.assertEqual(exc.seconds, 60)
        await self.accounts.sign_in("Ada", "passwort1", "192.168.1.21")  # somebody else is not held up
        self.clock.now += 61
        await self.accounts.sign_in("Ada", "passwort1", PHONE)
        await self.refused("wrong", self.accounts.sign_in("Ada", "falsch", PHONE))
        exc = await self.refused("too_often", self.accounts.sign_in("Ada", "passwort1", PHONE))  # the right one forgave nothing
        self.assertEqual(exc.seconds, 120)

    async def test_many_devices_that_guess_one_name(self):
        await self.first()
        for number in range(service.WRONG_FOR_NAME):
            await self.refused("wrong", self.accounts.sign_in("Ada", "falsch", f"10.0.0.{number}"))
        await self.refused("too_often", self.accounts.sign_in("ada ", "passwort1", "10.0.1.1"))
        self.clock.now += 61
        await self.accounts.sign_in("Ada", "passwort1", "10.0.1.1")

    async def test_many_attempts_at_once_do_not_slip_through(self):
        await self.first()
        results = await asyncio.gather(
            *(self.accounts.sign_in("Ada", "falsch", PHONE) for _ in range(40)), return_exceptions=True
        )
        self.assertEqual(sum(one.reason == "wrong" for one in results), service.WRONG_BEFORE_WAIT)
        self.assertEqual({one.reason for one in results}, {"wrong", "too_often"})
        self.assertEqual(self.accounts._waiting, 0)

    async def test_the_code_cannot_be_guessed_for_long(self):
        code = await self.accounts.code()
        for _ in range(service.WRONG_BEFORE_WAIT):
            await self.refused("code", self.accounts.set_up("AAAA-AAAA", "Ada", "passwort1", PHONE))
        await self.refused("too_often", self.accounts.set_up(code, "Ada", "passwort1", PHONE))

    async def test_what_a_player_may_do(self):
        _, ada = await self.first()
        ben = Visitor(await self.add(), False)
        for wish in (
            {"action": "add", "name": "Eva"}, {"action": "admin", "kennung": ben.kennung, "on": True},
            {"action": "password", "kennung": ada.kennung, "password": "passwort9"}, {"action": "remove", "kennung": ben.kennung},
            {"action": "sign_out_all", "kennung": ada.kennung}, {"action": "password", "password": "abcd"}, {},
        ):
            await self.refused("admin_only", self.accounts.change(ben, wish, PHONE))
        overview = await self.accounts.overview(ben)
        self.assertEqual([user["name"] for user in overview["users"]], ["Ben"])
        self.assertEqual((await self.accounts.overview(Visitor("-", False)))["users"], [])
        own = {"action": "password", "kennung": ben.kennung, "password": "neues"}
        await self.refused("password_old", self.accounts.change(ben, own, PHONE))
        await self.refused("password_old", self.accounts.change(ben, {**own, "old": "falsch"}, PHONE))
        await self.accounts.change(ben, {**own, "old": "abcd"}, PHONE)
        self.assertEqual(self.accounts.who(await self.accounts.sign_in("Ben", "neues", PHONE)), ben)

    async def test_what_an_administrator_may_do(self):
        _, ada = await self.first()
        ben = await self.add()
        token = await self.accounts.sign_in("Ben", "abcd", PHONE)
        await self.refused("password_short_admin", self.accounts.change(ada, {"action": "admin", "kennung": ben, "on": True}, ""))
        await self.accounts.change(ada, {"action": "password", "kennung": ben, "password": "abcdefgh"}, "")
        self.assertIsNone(self.accounts.who(token))
        await self.accounts.change(ada, {"action": "admin", "kennung": ben, "on": True}, "")
        await self.refused("password_short_admin", self.accounts.change(ada, {"action": "password", "kennung": ben, "password": "kurz"}, ""))
        await self.accounts.change(ada, {"action": "admin", "kennung": ada.kennung, "on": False}, "")
        for wish in ({"action": "admin", "kennung": ben}, {"action": "remove", "kennung": ben}):
            await self.refused("last_admin", self.accounts.change(self.here, wish, ""))
        await self.refused("unknown", self.accounts.change(self.here, {"action": "password", "kennung": "0000000f", "password": "abcd"}, ""))
        await self.refused("unknown", self.accounts.change(self.here, {"action": "remove", "kennung": ["x"]}, ""))
        await self.refused("request", self.accounts.change(self.here, {"action": "what", "kennung": ben}, ""))
        await self.accounts.change(self.here, {"action": "remove", "kennung": ada.kennung}, "")
        await self.refused("wrong", self.accounts.sign_in("Ada", "passwort1", PHONE))
        self.assertEqual(len(self.trainer.players.liste()), 2)  # the player stays

    async def test_an_administrator_in_the_bin_is_none(self):
        token, ada = await self.first()
        self.assertFalse(await self.accounts.may_go(ada.kennung))
        ben = await self.add(password="abcdefgh")
        self.assertTrue(await self.accounts.may_go(ben))
        await self.accounts.change(self.here, {"action": "admin", "kennung": ben, "on": True}, "")
        self.assertTrue(await self.accounts.may_go(ada.kennung))
        self.trainer.players.loeschen(ada.kennung)
        self.assertIsNone(self.accounts.who(token))
        await self.accounts.went(ada.kennung, False)
        self.assertFalse(await self.accounts.may_go(ben))
        self.trainer.players.wiederherstellen(ada.kennung)
        self.assertIsNone(self.accounts.who(token))
        self.assertTrue(self.accounts.who(await self.accounts.sign_in("Ada", "passwort1", PHONE)).admin)
        await self.accounts.went(ada.kennung, True)
        await self.refused("wrong", self.accounts.sign_in("Ada", "passwort1", PHONE))

    async def test_a_later_version_opens_no_way_in(self):
        (self.folder / store.FILE).write_text(json.dumps({"format": store.FORMAT, "version": 2}))
        await self.accounts.prepare()
        self.assertEqual(await self.accounts.code(), "")
        code = store.write_code(self.folder, store.time.time())
        await self.refused("newer", self.accounts.set_up(code, "Ada", "passwort1", PHONE))
        await self.refused("newer", self.accounts.sign_in("Ada", "passwort1", PHONE))

    async def test_the_start_never_fails(self):
        for error in (AccountError("disk"), RuntimeError("what")):
            with unittest.mock.patch.object(self.accounts, "open", side_effect=error):
                await self.accounts.prepare()

    async def test_nobody_is_known_before_the_players_are_read(self):
        token, _ = await self.first()
        fresh = Accounts(self.trainer)
        self.assertEqual((fresh.who(token), fresh.ready), (None, False))
        await fresh.prepare()
        self.assertEqual((fresh.who(token).admin, fresh.ready), (True, True))
        self.assertFalse((self.folder / store.CODE_FILE).exists())


class AfterLoginTest(unittest.TestCase):
    def test_only_pages_of_picochess(self):
        for wanted in ("/", "/trainer", "/settings?x=1&y=%2Fz", "/update"):
            self.assertEqual(web.after_login(wanted), wanted)
        for wanted in (
            "", "http://evil", "//evil", "/%2Fevil", "/\\evil", "/%5Cevil", "\\\\evil", "/a\r\nb", "/%0d%0aX: y", "javascript:alert(1)",
            "/\t/evil", "/login", "/login?next=/login", "trainer",
        ):
            self.assertEqual(web.after_login(wanted), "/users", wanted)


class WebTest(tornado.testing.AsyncHTTPTestCase):
    """The real pages of PicoChess, asked from the display and from a phone."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.trainer = Trainer(self.folder)
        self.system = []
        patcher = unittest.mock.patch.object(server, "_system_login", lambda header: self.system.append(header) or header == self.basic())
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        self.accounts = Accounts(self.trainer)
        self.shared["accounts"] = self.accounts
        self.io_loop.run_sync(self.accounts.prepare)

    def get_app(self):
        self.shared = {"trainer": self.host()}
        return server.WebServer().make_app("dark", "merida", "dgt", self.shared)

    def host(self):
        host = unittest.mock.MagicMock()
        host.status.side_effect = lambda nur: {"nr": 1, "nur": nur}

        async def spielerliste():
            return {"bereit": True, "spieler": [{"kennung": one.kennung, "name": one.name} for one in self.trainer.players.liste()]}

        host.spielerliste = spielerliste
        return host

    def get_httpserver_options(self):
        return {"xheaders": True}

    @staticmethod
    def basic():
        return "Basic " + base64.b64encode(b"pi:raspberry").decode()

    def ask(self, path, body=None, cookie="", address=PHONE, **headers):
        headers = {"X-Real-Ip": address, **{name.replace("_", "-"): value for name, value in headers.items()}}
        if cookie:
            headers["Cookie"] = f"picochess_login={cookie}"
        if body is not None:
            return self.fetch(path, method="POST", body=json.dumps(body) if not isinstance(body, str) else body, headers=headers, follow_redirects=False)
        return self.fetch(path, headers=headers, follow_redirects=False)

    def here(self, path, body=None, **headers):
        return self.ask(path, body, address="127.0.0.1", **headers)

    @staticmethod
    def cookie_of(answer):
        return re.search(r"picochess_login=\"?([^;\"]*)", answer.headers["Set-Cookie"]).group(1)

    def set_up(self):
        code = json.loads(self.here("/users/status").body)["code"]
        answer = self.ask("/login/action", {"action": "setup", "code": code, "name": "Ada", "password": "passwort1"})
        self.assertEqual(answer.code, 200, answer.body)
        return self.cookie_of(answer)

    def add_ben(self):
        self.assertEqual(self.here("/users/action", {"action": "add", "name": "Ben", "password": "abcd"}).code, 200)
        return self.cookie_of(self.ask("/login/action", {"action": "in", "name": "Ben", "password": "abcd"}))

    def test_the_way_from_nothing_to_the_settings(self):
        page = self.ask("/trainer", Accept="text/html,*/*")
        self.assertEqual((page.code, page.headers["Location"]), (302, "/login?next=%2Ftrainer"))
        page = self.ask(page.headers["Location"], Accept="text/html")
        self.assertIn(b'data-wanted="/trainer" data-admin="0"', page.body)
        self.assertEqual(page.headers["X-Frame-Options"], "DENY")
        status = json.loads(self.ask("/login/status").body)
        self.assertEqual(status, {"has_admin": False, "signed_in": False, "admin": False, "name": "", "here": False})
        ada = self.set_up()
        status = json.loads(self.ask("/login/status", cookie=ada).body)
        self.assertEqual(status, {"has_admin": True, "signed_in": True, "admin": True, "name": "Ada", "here": False})
        self.assertEqual(self.ask("/trainer", cookie=ada, Accept="text/html").code, 200)
        self.assertEqual(self.ask("/settings", cookie=ada, Accept="text/html").code, 200)
        self.assertEqual(self.ask("/login?next=/settings", cookie=ada).headers["Location"], "/settings")
        self.assertEqual(self.ask("/login/action", {"action": "out"}, cookie=ada).code, 200)
        self.assertEqual(self.ask("/settings", cookie=ada, Accept="text/html").code, 302)

    def test_the_cookie(self):
        code = json.loads(self.here("/users/status").body)["code"]
        answer = self.ask("/login/action", {"action": "setup", "code": code, "name": "Ada", "password": "passwort1"})
        cookie = answer.headers["Set-Cookie"].lower()
        for word in ("httponly", "samesite=lax", "path=/", "max-age=34560000"):
            self.assertIn(word, cookie)
        self.assertNotIn("secure", cookie)  # over http the browser would throw it away
        self.assertNotIn(self.cookie_of(answer).encode(), answer.body)
        answer = self.ask("/login/action", {"action": "in", "name": "Ada", "password": "passwort1"}, X_Scheme="https")
        self.assertIn("secure", answer.headers["Set-Cookie"].lower())

    def test_what_a_player_may_not(self):
        self.set_up()
        ben = self.add_ben()
        self.assertEqual(self.ask("/settings", cookie=ben, Accept="text/html").headers["Location"], "/login?next=%2Fsettings&admin=1")
        self.assertIn(b'data-admin="1"', self.ask("/login?next=%2Fsettings&admin=1", cookie=ben).body)
        answer = self.ask("/settings", cookie=ben)
        self.assertEqual((answer.code, answer.headers["X-PicoChess-Login"], json.loads(answer.body)["grund"]), (403, "admin", "admin_only"))
        answer = self.ask("/channel", "action=sys_shutdown", cookie=ben, Content_Type="application/x-www-form-urlencoded")
        self.assertEqual((answer.code, answer.headers["X-PicoChess-Login"]), (403, "admin"))
        answer = self.ask("/upload-pgn", "", cookie=ben)
        self.assertEqual(answer.code, 403)
        self.assertEqual(self.ask("/upload", cookie=ben).code, 403)
        self.assertEqual(self.ask("/users/action", {"action": "add", "name": "Eva"}, cookie=ben).code, 403)

    def test_a_player_and_the_trainer(self):
        ada = self.set_up()
        ben = self.add_ben()
        kennung = json.loads(self.ask("/users/status", cookie=ben).body)["me"]
        self.assertEqual(json.loads(self.ask("/trainer/status", cookie=ben).body)["nur"], kennung)
        self.assertIsNone(json.loads(self.ask("/trainer/status", cookie=ada).body)["nur"])
        self.assertIsNone(json.loads(self.here("/trainer/status").body)["nur"])
        self.assertEqual([one["name"] for one in json.loads(self.ask("/trainer/spieler", cookie=ben).body)["spieler"]], ["Ben"])
        there, here = json.loads(self.ask("/trainer/spieler", cookie=ada).body), json.loads(self.here("/trainer/spieler").body)
        self.assertEqual([one["name"] for one in there["spieler"]], ["Ada", "Ben"])
        self.assertEqual(there["ich"], there["spieler"][0]["kennung"])
        self.assertNotIn("ich", here)

    def test_nobody_gets_nothing(self):
        for path in ("/settings", "/upload", "/trainer/status", "/trainer/spieler", "/users/status", "/users"):
            answer = self.ask(path)
            self.assertEqual((answer.code, answer.headers["X-PicoChess-Login"]), (401, "user"), path)
            self.assertNotIn("WWW-Authenticate", answer.headers)  # no window of the browser that asks for the Raspberry Pi
        for path in ("/users/action", "/trainer/action", "/upload-pgn"):
            self.assertEqual(self.ask(path, {}).code, 401, path)
        self.assertEqual(self.ask("/settings", cookie="falsch").code, 401)
        self.assertEqual(self.system, [])

    def test_the_display_needs_nothing(self):
        for path in ("/settings", "/trainer", "/users", "/upload"):
            self.assertEqual(self.here(path, Accept="text/html").code, 200, path)
        self.assertEqual(self.here("/login", Accept="text/html").headers["Location"], "/users")

    def test_the_code_shows_on_the_display_only(self):
        here = json.loads(self.here("/users/status").body)
        self.assertRegex(here["code"], r"\A.{4}-.{4}\Z")
        self.assertRegex(here["address"], r":\d+\Z")
        ben = self.add_ben()  # a player with a password, while there is no administrator yet
        for answer in (self.ask("/users/status", cookie=ben), self.ask("/users/status", Authorization=self.basic())):
            self.assertEqual((answer.code, json.loads(answer.body)["code"], json.loads(answer.body)["address"]), (200, "", ""))
        ada = self.set_up()
        there = self.ask("/users/status", cookie=ada)
        self.assertEqual((json.loads(there.body)["code"], json.loads(self.here("/users/status").body)["code"]), ("", ""))
        self.assertNotIn(b"scrypt", there.body)

    def test_another_web_site_gets_nothing(self):
        ada = self.set_up()
        foreign = {"Origin": "http://evil.example"}
        for path, body in (
            ("/users/action", {"action": "add", "name": "Eva"}), ("/login/action", {"action": "out"}), ("/trainer/action", {"aktion": "start"}),
            ("/upload-pgn", {}),
        ):
            self.assertEqual(self.ask(path, body, cookie=ada, **foreign).code, 403, path)
        answer = self.ask("/channel", "action=sys_shutdown", cookie=ada, Content_Type="application/x-www-form-urlencoded", **foreign)
        self.assertEqual(answer.code, 403)
        self.assertEqual(len(self.trainer.players.liste()), 1)

    def test_a_user_of_the_operating_system(self):
        for _ in range(3):  # programs may go on with it, but nothing asks for it
            self.assertEqual(self.ask("/settings", Authorization=self.basic()).code, 200)
        self.assertEqual(len(self.system), 1)
        self.assertEqual(self.ask("/settings", Authorization=self.basic(), address="192.168.1.77").code, 200)
        self.assertEqual(len(self.system), 2)
        for number in range(10):
            self.assertEqual(self.ask("/settings", Authorization=f"Basic {number}").code, 401)
        self.assertEqual(len(self.system), 2 + service.WRONG_BEFORE_WAIT)  # then nobody is asked any more
        self.assertEqual(self.ask("/settings", Authorization=self.basic()).code, 200)  # known for a while

    def test_the_own_password(self):
        self.set_up()
        ben = self.add_ben()
        kennung = json.loads(self.ask("/users/status", cookie=ben).body)["me"]
        wish = {"action": "password", "kennung": kennung, "password": "neues", "old": "falsch"}
        answer = self.ask("/users/action", wish, cookie=ben)
        self.assertEqual((answer.code, json.loads(answer.body)["error"]), (409, "password_old"))
        answer = self.ask("/users/action", {**wish, "old": "abcd"}, cookie=ben)
        self.assertEqual((answer.code, json.loads(answer.body)["again"]), (200, True))
        self.assertEqual(self.ask("/users/status", cookie=ben).code, 401)
        self.assertEqual(self.ask("/users/status", cookie=self.cookie_of(answer)).code, 200)

    def test_mistakes_get_an_answer(self):
        for body in ("", "{", "[]", "7", "[" * 3000, json.dumps({"action": "in", "name": "x" * 5000}), json.dumps({"action": "what"}), "{}"):
            self.assertEqual(self.ask("/login/action", body).code, 400, body[:20])
        answer = self.ask("/login/action", {"action": "in", "name": "Ada", "password": "falsch"})
        self.assertEqual((answer.code, json.loads(answer.body)["error"]), (401, "wrong"))
        self.assertNotIn("Set-Cookie", answer.headers)
        self.assertNotIn("X-PicoChess-Login", answer.headers)
        for _ in range(4):
            self.ask("/login/action", {"action": "in", "name": "Ada", "password": "falsch"})
        self.assertEqual(self.ask("/login/action", {"action": "in", "name": "Ada", "password": "falsch"}).code, 429)
        code = json.loads(self.here("/users/status").body)["code"]
        answer = self.ask("/login/action", {"action": "setup", "code": code, "name": "", "password": "passwort1"}, address="192.168.1.88")
        self.assertEqual((answer.code, json.loads(answer.body)["error"]), (409, "name"))

    def test_while_picochess_starts(self):
        ada = self.set_up()
        self.shared["accounts"] = Accounts(self.trainer)
        self.assertEqual(self.ask("/trainer/status", cookie=ada).code, 503)  # an open page asks again
        self.assertEqual(self.ask("/trainer/status").code, 401)
        self.assertEqual(self.here("/trainer/status").code, 200)
        del self.shared["accounts"]
        self.assertEqual(self.ask("/trainer/status", cookie=ada).code, 503)
        self.assertEqual(self.ask("/login/status").code, 503)

    def test_a_name_is_no_html(self):
        self.here("/users/action", {"action": "add", "name": "<b>x</b>"})
        answer = self.here("/users/status")
        self.assertNotIn(b"<", answer.body)
        self.assertEqual(json.loads(answer.body)["users"][0]["name"], "<b>x</b>")
        page = self.ask("/login?next=" + quote('/x"><script>alert(1)</script>'))
        self.assertNotIn(b"<script>alert", page.body)

    def test_the_script_is_in_the_pages_of_other_devices(self):
        ada = self.set_up()
        tag = b'<script src="/login/login.js"'
        for path in ("/trainer", "/settings", "/users", "/lichess"):
            self.assertEqual(self.ask(path, cookie=ada, Accept="text/html").body.count(tag), 1, path)
            self.assertNotIn(tag, self.here(path, Accept="text/html").body)
        self.assertNotIn(tag, self.ask("/login").body)
        self.assertNotIn(tag, self.ask("/trainer/status", cookie=ada).body)
        script = self.ask("/login/login.js")
        self.assertEqual((script.code, script.headers["Content-Type"]), (200, "text/javascript; charset=utf-8"))


class SystemLoginTest(unittest.TestCase):
    def test_what_is_asked(self):
        asked = []
        pam = types.SimpleNamespace(pam=lambda: types.SimpleNamespace(authenticate=lambda *who: asked.append(who) or who == ("pi", "a:b")))
        with unittest.mock.patch.object(server, "pam", pam):
            self.assertTrue(server._system_login("Basic " + base64.b64encode(b"pi:a:b").decode()))
            self.assertFalse(server._system_login("Basic " + base64.b64encode(b"pi:x").decode()))
            for header in ("Basic", "Basic ", "Basic !!!", "Basic " + base64.b64encode(b"\xff\xfe").decode(), "Basic " + base64.b64encode(b"pi").decode()):
                self.assertFalse(server._system_login(header), header)
        self.assertEqual(asked, [("pi", "a:b"), ("pi", "x")])
        with unittest.mock.patch.object(server, "pam", None):  # Windows
            self.assertFalse(server._system_login("Basic " + base64.b64encode(b"pi:a:b").decode()))


class TextsTest(unittest.TestCase):
    def test_every_reason_has_words_and_every_word_a_reason(self):
        code = "".join((ROOT / "accounts" / name).read_text(encoding="utf-8") for name in ("store.py", "service.py", "web.py"))
        used = set(re.findall(r'(?:AccountError|refuse|texts\.say)\(\s*"(\w+)"', code))
        used |= {"password_short", "password_short_admin", "admin_only", "sign_in"}  # chosen between two
        self.assertEqual(used, set(texts.REASONS))
        for key, words in texts.REASONS.items():
            self.assertEqual(len(words), 2)
            self.assertTrue(all(words), key)
        self.assertEqual(texts.say("too_often", "de", 7), "Zu viele falsche Versuche. Bitte 7 Sekunden warten.")
        self.assertEqual(texts.say("wrong", "fr"), "Name or password is not right.")

    def test_the_page_has_both_languages(self):
        script = (ROOT / "web/picoweb/static/js/accounts.js").read_text(encoding="utf-8")
        german, english = re.search(r"\n        de: \{(.*?)\n        \},\n        en: \{(.*?)\n        \}", script, re.S).groups()
        keys = [set(re.findall(r"(\w+): '", part)) for part in (german, english)]
        self.assertEqual(keys[0], keys[1])
        rest = script.split("var COMMAND", 1)[1]
        used = set(re.findall(r"\bt\(\s*'(\w+)'", rest))
        for choice in re.findall(r"\bt\([\w.]+ \? ([^()]*)\)", rest):
            used |= set(re.findall(r"'(\w+)'", choice))
        self.assertEqual(used - keys[0], set())
        for key in keys[0]:
            self.assertIn(f"'{key}'", rest)
        self.assertNotIn("innerHTML", script)


class HooksTest(unittest.TestCase):
    """When one of these fails after a merge from upstream, put the hook back; do not adapt the test."""

    def has(self, name, *words):
        content = (ROOT / name).read_text(encoding="utf-8")
        for word in words:
            self.assertIn(word, content, name)
        return content

    def test_the_server(self):
        content = self.has(
            "server.py",
            'return handler.application.settings["guard"].admin(handler, realm)',
            "guard = Guard(shared, _request_from_another_site, _system_login)",
            "account_handlers(ServerRequestHandler, shared, guard, _request_from_another_site)",
            "LoginTransform], guard=guard)",
            'if not _require_auth_if_remote(self, "Upload Area"):',
        )
        self.assertNotIn("WWW-Authenticate", content)

    def test_the_upload(self):
        content = self.has("upload_pgn.py", 'self.settings["guard"].admin(self)')
        self.assertNotIn("WWW-Authenticate", content)

    def test_the_start(self):
        content = self.has("picochess.py", "accounts = install_accounts(my_main)", "create_task(accounts.prepare())")
        self.assertLess(content.index("install_trainer(my_main)"), content.index("install_accounts(my_main)"))

    def test_the_menu(self):
        self.has("web/picoweb/templates/clock.html", "value:'users' }", "item.value === 'users'")

    def test_the_installers(self):
        self.has("install-picochess.sh", "-m accounts code --first", "[ -t 1 ]")
        self.has("install-appliance.sh", "-m accounts code --first > /dev/tty")
        for name in ("install-picochess.sh", "install-appliance.sh"):
            self.assertEqual(subprocess.run(["bash", "-n", str(ROOT / name)], check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
