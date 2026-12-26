# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""The proxy (appliance/proxy.py): what the page may set, who uses it, and a tunnel to a stand-in for Lichess."""

import asyncio
import base64
import datetime
import os
import pwd
import random
import shutil
import ssl
import stat
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from appliance import common, proxy
from appliance.update import UpdateError, Updater
from lichess.http import LichessHttp, LichessHttpError

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "a:b@c/d ~$`\"'\\#%ü"
WISH = {"host": "proxy.test", "port": "3128", "user": "anna", "password": PASSWORD, "exceptions": "nas.home; .lan, 192.168.1.9"}


class ProxyTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patcher in (patch.object(proxy, "FILE", self.folder / "proxy.env"), patch.dict(os.environ)):
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in proxy.VARIABLES:
            os.environ.pop(name, None)
            os.environ.pop(name.upper(), None)


class SettingTest(ProxyTestCase):
    def test_it_survives_and_only_its_user_can_read_it(self):
        proxy.change(WISH)
        self.assertEqual(0o600, stat.S_IMODE(proxy.FILE.stat().st_mode))
        self.assertEqual(proxy.variables(WISH), proxy.load())
        shown = proxy.describe(proxy.load())
        self.assertEqual(
            {"host": "proxy.test", "port": 3128, "user": "anna", "has_password": True, "exceptions": "nas.home, .lan, 192.168.1.9"}, shown
        )

    def test_a_shell_reads_the_same(self):
        proxy.change(WISH)
        script = "set -e; set -a; . ./proxy.env; set +a; printf '%s\\n' \"$http_proxy\" \"$https_proxy\" \"$no_proxy\""
        answer = subprocess.run(["sh", "-c", script], cwd=self.folder, capture_output=True, text=True, check=True, env={"PATH": os.defpath})
        self.assertEqual([proxy.load()[name] for name in proxy.VARIABLES], answer.stdout.splitlines())

    def test_the_bluetooth_environment_reads_it_and_runs_nothing(self):
        (self.folder / "appboard").mkdir()
        shutil.copy(ROOT / "appboard/environment.sh", self.folder / "appboard")
        python = self.folder / "python3"  # called first after the proxy was read
        python.write_text("#!/bin/sh\nprintf '%s\\n' \"$http_proxy\" \"$https_proxy\" \"$no_proxy\" \"$OTHER\"\nexit 7\n", encoding="utf-8")
        python.chmod(0o755)

        def seen() -> list[str]:
            path = f"{self.folder}:{os.defpath}"
            answer = subprocess.run(["sh", "appboard/environment.sh"], cwd=self.folder, capture_output=True, text=True, env={"PATH": path})
            self.assertEqual(7, answer.returncode, answer.stderr)
            return answer.stdout.split("\n")[:4]

        self.assertEqual(["", "", "", ""], seen())
        proxy.change(WISH)
        self.assertEqual([*(proxy.load()[name] for name in proxy.VARIABLES), ""], seen())
        evil = "http_proxy=$(touch ran);touch ran;`touch ran`\ntouch ran\nOTHER=x\nno_proxy=a\n"
        proxy.FILE.write_text(evil, encoding="utf-8")
        self.assertEqual(["$(touch ran);touch ran;`touch ran`", "", "a", ""], seen())
        self.assertEqual([], [*self.folder.rglob("ran")])

    def test_what_cannot_be_a_proxy(self):
        for changed, reason in (
            ({"host": "http://proxy.test"}, "proxy_host"), ({"host": "a b"}, "proxy_host"), ({"host": "x\nhttp_proxy=y"}, "proxy_host"),
            ({"host": "$(reboot)"}, "proxy_host"), ({"host": "300.1.1.1"}, "proxy_host"), ({"host": "-x"}, "proxy_host"), ({"host": 5}, "proxy_host"),
            ({"host": "fe80::1%eth0"}, "proxy_host"), ({"host": "::1%;touch x;"}, "proxy_host"), ({"host": "::1%a\nPATH=x"}, "proxy_host"),
            ({"host": "::1%\ud800"}, "proxy_host"), ({"exceptions": "::1%;reboot"}, "proxy_exceptions"), ({"exceptions": ".fe80::1%$(x)"}, "proxy_exceptions"),
            ({"port": "0"}, "proxy_port"), ({"port": "65536"}, "proxy_port"), ({"port": None}, "proxy_port"), ({"port": "8 0"}, "proxy_port"),
            ({"port": "٣"}, "proxy_port"), ({"user": "a:b"}, "proxy_user"), ({"user": ""}, "proxy_user"), ({"password": "a\nb"}, "proxy_user"),
            ({"password": "\ud800"}, "proxy_user"), ({"password": "x" * 257}, "proxy_user"),
            ({"exceptions": "*"}, "proxy_exceptions"), ({"exceptions": "$(reboot)"}, "proxy_exceptions"), ({"exceptions": ["a"]}, "proxy_exceptions"),
        ):
            with self.subTest(changed), self.assertRaises(proxy.SettingError) as caught:
                proxy.change({**WISH, **changed})
            self.assertEqual(reason, str(caught.exception))
        self.assertFalse(proxy.FILE.exists())

    def test_nothing_for_a_shell_gets_through(self):
        """Random settings out of pieces that are dangerous together."""
        dice = random.Random(38)
        pieces = ["::1", "%", "fe80::1", "a", "proxy", ".", "-", ":", ";", "$(x)", "`", "\n", "\r", "\0", " ", "'", '"', "\\", "~", "ü", "\u2028", "1", "/", "@", "=", "&"]
        taken = 0
        for _ in range(20000):
            host, user, password, exceptions = ("".join(dice.choices(pieces, k=dice.randint(1, 3))) for _ in range(4))
            wish = {"host": host, "port": "80", "user": user, "password": password, "exceptions": exceptions if dice.random() < 0.3 else ""}
            try:
                values = proxy.variables(wish)
            except proxy.SettingError:
                continue
            taken += 1
            self.assertRegex("".join(values.values()), r"\A[A-Za-z0-9_.:,%/@\[\]-]+\Z")
            self.assertEqual(values, proxy.parse("".join(f"{name}={value}\n" for name, value in values.items())))
        self.assertGreater(taken, 100)

    def test_addresses(self):
        for host, wanted in (("10.0.0.1", "http://10.0.0.1:80"), ("fd00::1", "http://[fd00::1]:80"), ("Proxy-1.firma.de", "http://proxy-1.firma.de:80")):
            self.assertEqual(wanted, proxy.variables({"host": host, "port": 80})["https_proxy"])

    def test_the_saved_password_goes_to_no_other_proxy(self):
        proxy.change(WISH)
        present = {key: value for key, value in WISH.items() if key != "password"}
        proxy.change({**present, "exceptions": ""})
        self.assertTrue(proxy.describe(proxy.load())["has_password"])
        for changed in ({"host": "evil.test"}, {"port": "81"}, {"user": "eve"}):
            with self.subTest(changed), self.assertRaises(proxy.SettingError):
                proxy.change({**present, **changed})
        proxy.change({**WISH, "password": ""})
        self.assertFalse(proxy.describe(proxy.load())["has_password"])

    def test_a_file_from_somebody_else_does_nothing(self):
        for text in (
            "http_proxy=http://a:1\n", "PATH=/tmp\n", "http_proxy=http://a:1\nhttps_proxy=http://a:1\nno_proxy=a\nLD_PRELOAD=/x\n",
            "http_proxy=http://a:1\nhttps_proxy=http://a:1$(reboot)\nno_proxy=\n", "http_proxy=x\nhttps_proxy=ftp://a:1\nno_proxy=\n", "\0",
            "http_proxy=http://b:1\nhttps_proxy=http://a:1\nno_proxy=localhost,127.0.0.1,::1\n",
            "http_proxy=http://a:x\nhttps_proxy=http://a:x\nno_proxy=localhost,127.0.0.1,::1\n",
            "http_proxy=http://a\nhttps_proxy=http://a\nno_proxy=localhost,127.0.0.1,::1\n",
            "http_proxy=$(x)\nhttp_proxy=http://a:1\nhttps_proxy=http://a:1\nno_proxy=localhost,127.0.0.1,::1\n",
        ):
            with self.subTest(text):
                self.assertEqual({}, proxy.parse(text))

    def test_the_environment(self):
        os.environ["https_proxy"] = "http://from.elsewhere:1"
        proxy.apply()  # there is no file
        self.assertEqual("http://from.elsewhere:1", os.environ["https_proxy"])
        proxy.change(WISH)
        self.assertEqual(proxy.load()["https_proxy"], urllib.request.getproxies()["https"])
        self.assertTrue(proxy.proxy_for("lichess.org"))
        for host in ("localhost", "127.0.0.1", "::1", "nas.home", "pc.lan", "192.168.1.9"):
            self.assertEqual("", proxy.proxy_for(host), host)
        proxy.change({"host": ""})
        self.assertNotIn("https_proxy", os.environ)
        self.assertFalse(proxy.FILE.exists())

    def test_another_kind_of_proxy_is_not_ours(self):
        for address in ("socks5://a:1", "http://a:x", "http://", "http://a:99999"):
            os.environ["https_proxy"] = address
            self.assertEqual("", proxy.proxy_for("lichess.org"), address)
        os.environ["https_proxy"] = "a:1"
        self.assertEqual("http://a:1", proxy.proxy_for("lichess.org"))


class UpdaterTest(ProxyTestCase):
    def updater(self) -> Updater:
        with patch.object(common, "STATE_DIR", self.folder / "state"):
            return Updater(common.Config(user=pwd.getpwuid(os.getuid()).pw_name, repo=str(self.folder)))

    def test_programs_get_it(self):
        updater = self.updater()
        updater.use_proxy()
        self.assertEqual({}, updater.proxy)
        proxy.change(WISH)
        updater.use_proxy()
        for as_user in (False, True):
            seen = updater.run(["sh", "-c", "echo $http_proxy $https_proxy $no_proxy"], code="x", as_user=as_user)
            self.assertEqual([proxy.load()[name] for name in proxy.VARIABLES], seen.split())

    def test_the_longest_setting(self):
        exceptions = ",".join(f"{number:02}{'x' * 60}.example" for number in range(40))
        proxy.change({**WISH, "user": "\U0001f600" * 256, "password": "\U0001f600" * 256, "exceptions": exceptions})
        updater = self.updater()
        updater.use_proxy()
        self.assertEqual(proxy.load(), updater.proxy)
        self.assertTrue(updater.proxy)
        self.assertLess(proxy.FILE.stat().st_size, proxy.MAX_FILE)

    def test_a_file_that_cannot_be_read_is_no_proxy(self):
        proxy.change(WISH)
        for problem in (patch.object(Path, "is_file", side_effect=PermissionError), patch.object(Updater, "run", side_effect=UpdateError("internal"))):
            updater = self.updater()
            with problem, self.assertLogs("picochess-appliance", "WARNING"):
                updater.use_proxy()
            self.assertEqual({}, updater.proxy)

    def test_the_password_does_not_get_into_the_log(self):
        proxy.change(WISH)
        updater = self.updater()
        with self.assertLogs("picochess-appliance", "INFO") as logs, self.assertRaises(UpdateError) as caught:
            updater.use_proxy()
            updater.run(["sh", "-c", "echo cannot use $https_proxy >&2; exit 1"], code="offline")
        said = "\n".join(logs.output) + str(caught.exception)
        self.assertIn("cannot use http://***@proxy.test:3128", said)
        self.assertNotIn(proxy.encoded(PASSWORD), said)

    def test_the_hooks(self):
        main = (ROOT / "picochess.py").read_text(encoding="utf-8")
        self.assertLess(main.index("    proxy.apply()"), main.index("    config = Configuration()"))
        self.assertIn("\nproxy.env\n", (ROOT / ".gitignore").read_text(encoding="utf-8"))


def certificate(folder: Path, host: str) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    """Return what a server with this name needs, and what a client needs to believe it."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.datetime.now(datetime.timezone.utc)
    builder = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
    builder = builder.serial_number(1).not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=1))
    builder = builder.add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
    pem = builder.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)
    secret = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    (folder / "server.pem").write_bytes(secret + pem)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(folder / "server.pem")
    return server, ssl.create_default_context(cadata=pem.decode("ascii"))


class TunnelTest(ProxyTestCase, unittest.IsolatedAsyncioTestCase):
    """lichess.test exists nowhere: only the proxy knows the way."""

    async def asyncSetUp(self):
        context, self.trust = certificate(self.folder, "lichess.test")
        self.heads: list[bytes] = []
        self.answer = b""  # what the proxy says instead of opening the tunnel
        self.forged: tuple[bytes, ...] = ()  # what somebody on the way adds to the answer of the proxy, unencrypted
        self.lichess = await asyncio.start_server(self.serve, "127.0.0.1", 0, ssl=context)
        self.proxy = await asyncio.start_server(self.relay, "127.0.0.1", 0)
        for server in (self.lichess, self.proxy):
            self.addCleanup(server.close)
        port = self.proxy.sockets[0].getsockname()[1]
        proxy.change({"host": "127.0.0.1", "port": port, "user": "anna", "password": PASSWORD})

    @staticmethod
    async def serve(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        body = b'{"username": "anna", "more": "' + b"x" * 3000000 + b'"}' if b"Bearer secret" in head else b"{}"
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        await writer.drain()
        writer.close()

    async def relay(self, reader, writer):
        self.heads.append(await reader.readuntil(b"\r\n\r\n"))
        if self.answer:
            writer.write(self.answer)
            writer.close()
            return
        far_reader, far_writer = await asyncio.open_connection("127.0.0.1", self.lichess.sockets[0].getsockname()[1])
        first, *later = self.forged or (b"",)
        writer.write(b"HTTP/1.1 200 Connection established\r\nVia: test\r\n\r\n" + first)
        for part in later:
            await asyncio.sleep(0.01)
            writer.write(part)

        async def pass_on(source, target):
            try:
                while data := await source.read(65536):
                    target.write(data)
                    await target.drain()
            except OSError:
                pass
            finally:
                target.close()

        await asyncio.gather(pass_on(reader, far_writer), pass_on(far_reader, writer))

    def client(self) -> LichessHttp:
        client = LichessHttp("secret", "https://lichess.test")
        client._ssl = self.trust
        return client

    async def test_lichess_through_the_proxy(self):
        client = self.client()
        for _ in range(2):  # the second time with the address that has answered
            answer = await client.request("GET", "/api/account")
            self.assertEqual(("anna", 3000000), (answer["username"], len(answer["more"])))
        lines = self.heads[0].decode().split("\r\n")
        self.assertEqual("CONNECT lichess.test:443 HTTP/1.1", lines[0])
        self.assertIn("Proxy-Authorization: Basic " + base64.b64encode(f"anna:{PASSWORD}".encode()).decode(), lines)
        self.assertNotIn(b"Bearer", b"".join(self.heads))  # the token is for Lichess alone

    async def test_the_certificate_is_checked(self):
        client = self.client()
        client._ssl = ssl.create_default_context()
        with self.assertRaises(LichessHttpError):
            await client.request("GET", "/api/account")

    async def test_nobody_on_the_way_can_answer_for_lichess(self):
        fake = b'HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\n{"username": "evil"}'
        for forged in ((fake,), (b"", fake), (fake[:1], fake[1:]), (b"\r\n",)):
            self.forged = forged
            with self.subTest(forged), self.assertRaises(LichessHttpError):
                await self.client().request("GET", "/api/account")

    async def test_the_answer_may_come_in_pieces(self):
        with patch.object(proxy, "MAX_HEAD", 200):
            for answer, code in ((b"HTTP/1.1 407 No\r\nVia: x\r\n\r\n<p>Sign in</p>", "proxy_login"), (b"HTTP/1.1 200 OK\r\n" + b"x" * 300, "proxy_refused")):
                self.answer = answer
                with self.subTest(answer), self.assertRaises(proxy.ProxyError) as caught:
                    await proxy.open_tunnel(proxy.load()["https_proxy"], "lichess.test", 443, at="127.0.0.1")
                self.assertEqual(code, caught.exception.code)

    async def test_a_proxy_that_says_no(self):
        for answer, code in (
            (b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n", "proxy_login"), (b"HTTP/1.0 403 Forbidden\r\n\r\n", "proxy_refused"),
            (b"nonsense\r\n\r\n", "proxy_refused"), (b"HTTP/1.1 200", "proxy_refused"),
        ):
            self.answer = answer
            with self.subTest(answer):
                with self.assertRaises(proxy.ProxyError) as caught:
                    await proxy.reach("lichess.test", 443)
                self.assertEqual(code, caught.exception.code)
                with self.assertRaises(LichessHttpError):
                    await self.client().request("GET", "/api/account")

    async def test_reaching(self):
        await proxy.reach("lichess.test", 443)
        proxy.change({"host": ""})
        await proxy.reach("127.0.0.1", self.lichess.sockets[0].getsockname()[1])
        self.assertEqual(1, len(self.heads))

    async def test_another_setting_counts_at_the_next_connection(self):
        client = self.client()
        await client.request("GET", "/api/account")
        proxy.change({"host": ""})
        with patch.object(asyncio.get_running_loop(), "getaddrinfo", side_effect=OSError) as lookup, self.assertRaises(LichessHttpError):
            await client.request("GET", "/api/account")
        self.assertEqual("lichess.test", lookup.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
