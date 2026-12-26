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

"""An HTTP proxy for a network that lets nobody out without one: for updates, Lichess and the Bluetooth packages.

The setting is the file ``proxy.env`` in the PicoChess folder, which only its user can read. It holds the three
variables that Git, apt, pip and Python know, so that everybody can take it as it is. Nothing gets into it that means
something to a shell: names and passwords are percent-encoded.

PicoChess itself has the variables in its environment (``apply()``). For its own connections it asks the proxy for a
tunnel (``open_tunnel()``); what goes through it is encrypted up to Lichess or GitHub.

The updater runs a copy of this file as root, so it uses the standard library only.
"""

import asyncio
import base64
import ipaddress
import os
import re
import ssl
import urllib.request
from pathlib import Path
from typing import Any, Mapping, Optional, cast
from urllib.parse import quote, unquote, urlsplit

from appliance import common

FILE = Path(__file__).resolve().parent.parent / "proxy.env"
VARIABLES = ("http_proxy", "https_proxy", "no_proxy")
ALWAYS_DIRECT = ("localhost", "127.0.0.1", "::1")
NAME = re.compile(r"(?=.{1,253}$)[A-Za-z0-9_](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?(?:\.[A-Za-z0-9_](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?)*")
MAX_SECRET = 256
MAX_EXCEPTIONS = 40
MAX_HEAD = 65536
MAX_FILE = 65536  # more than the longest names and passwords need
NEXT_ADDRESS_AFTER = 0.25
# What the variables may look like, whatever has gone wrong before. Nothing here means anything to a shell.
ADDRESS = re.compile(r"http://(?:[\w.%-]+:[\w.%-]*@)?(?:\[[0-9a-f:.]+\]|[\w.-]+):[0-9]{1,5}", re.ASCII)
DIRECT = re.compile(r"[\w.:,-]+", re.ASCII)


class ProxyError(OSError):
    """The proxy gives no tunnel. The code is a word that the page knows: ``proxy_login`` or ``proxy_refused``."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class SettingError(ValueError):
    """A setting that cannot be right. The text is a word that the page knows."""


def is_host(text: str) -> bool:
    """Return whether this is a name or an IP address. One with a zone (``fe80::1%eth0``) is not: Python allows any sign in it."""
    try:
        ipaddress.ip_address(text)
        return bool(re.fullmatch(r"[0-9A-Fa-f:.]+", text))
    except ValueError:
        return bool(NAME.fullmatch(text)) and not re.fullmatch(r"[\d.]+", text)


def secret(value: Any) -> str:
    """Return a user name or password that can be sent to a proxy."""
    text = "" if value is None else value
    if not isinstance(text, str) or len(text) > MAX_SECRET or any(ord(sign) < 32 or ord(sign) == 127 for sign in text):
        raise SettingError("proxy_user")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:  # half of a character
        raise SettingError("proxy_user") from None
    return text


def encoded(text: str) -> str:
    return quote(text, safe="").replace("~", "%7E")  # a shell could take ~ for a folder


def variables(request: Mapping[str, Any]) -> dict[str, str]:
    """Check what the page sends, and return the variables for it. Without a host there is no proxy."""
    host, port, exceptions = request.get("host"), request.get("port"), request.get("exceptions") or ""
    if host in ("", None):
        return {}
    if not isinstance(host, str) or not is_host(host):
        raise SettingError("proxy_host")
    if not re.fullmatch(r"[0-9]{1,5}", str(port)) or not 1 <= int(str(port)) <= 65535:
        raise SettingError("proxy_port")
    user, password = secret(request.get("user")), secret(request.get("password"))
    if ":" in user or (password and not user):  # a colon ends the name where it is sent
        raise SettingError("proxy_user")
    if not isinstance(exceptions, str) or len(exceptions) > 4000:
        raise SettingError("proxy_exceptions")
    direct = [part for part in re.split(r"[\s,;]+", exceptions) if part]
    if len(direct) > MAX_EXCEPTIONS or not all(is_host(part.removeprefix(".")) for part in direct):
        raise SettingError("proxy_exceptions")
    login = f"{encoded(user)}:{encoded(password)}@" if user else ""
    address = f"http://{login}{f'[{host.lower()}]' if ':' in host else host.lower()}:{int(str(port))}"
    without = ",".join(dict.fromkeys([*ALWAYS_DIRECT, *direct]))
    if not ADDRESS.fullmatch(address) or not DIRECT.fullmatch(without):
        raise SettingError("proxy_host")
    return {"http_proxy": address, "https_proxy": address, "no_proxy": without}


def parse(text: str) -> dict[str, str]:
    """Return the variables of a file; nothing when anything in it is not as variables() makes it."""
    found = {}
    for line in text.split("\n"):
        name, equals, value = line.partition("=")
        if line.startswith("#") or not line:
            continue
        if not equals or name not in VARIABLES or name in found:
            return {}
        found[name] = value
    try:
        wish = {**describe(found), "password": password_of(found)}
        return found if variables(wish) == found else {}
    except (KeyError, ValueError):
        return {}


def password_of(values: Mapping[str, str]) -> str:
    return unquote(urlsplit(values["https_proxy"]).password or "")


def load() -> dict[str, str]:
    try:
        return parse(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(values: Mapping[str, str]) -> None:
    """Keep the setting, or remove it when there is none."""
    if not values:
        FILE.unlink(missing_ok=True)
        return
    lines = ["# The proxy of PicoChess, written by the page /network. Holds a password: do not pass it on."]
    common.write_file(FILE, "\n".join([*lines, *(f"{name}={values[name]}" for name in VARIABLES)]) + "\n", mode=0o600)


def apply(values: Optional[Mapping[str, str]] = None, clear: bool = False) -> None:
    """Put the setting into the environment of this program. What came from elsewhere stays, unless ``clear`` is set."""
    values = load() if values is None else values
    if values or clear:
        for name in VARIABLES:
            os.environ.pop(name, None)
            os.environ.pop(name.upper(), None)
        os.environ.update(values)


def describe(values: Mapping[str, str]) -> dict[str, Any]:
    """Return the setting for the page, without the password."""
    if not values:
        return {}
    address = urlsplit(values["https_proxy"])
    direct = [part for part in values["no_proxy"].split(",") if part not in ALWAYS_DIRECT]
    return {
        "host": address.hostname, "port": address.port, "user": unquote(address.username or ""),
        "has_password": bool(address.password), "exceptions": ", ".join(direct),
    }


def hide(text: str, values: Mapping[str, str]) -> str:
    """Return a message of another program without the password."""
    login = urlsplit(values.get("https_proxy", "")).netloc.rpartition("@")[0]
    for part in (login, login.partition(":")[2], unquote(login.partition(":")[2])):
        text = text.replace(part, "***") if part else text
    return text


def change(request: Mapping[str, Any]) -> None:
    """Take over what the page sends. A password that is left out stays, but only for the same user at the same proxy."""
    old = load()
    values = variables(request)
    before = describe(old)
    if values and before.get("has_password") and request.get("password") is None:
        now = describe(values)
        if any(now[part] != before[part] for part in ("host", "port", "user")):
            raise SettingError("proxy_password")
        values = variables({**request, "password": password_of(old)})
    save(values)
    apply(values, clear=True)


# -- connections of PicoChess itself ---------------------------------------------------


def proxy_for(host: str) -> str:
    """Return the address of the proxy for an encrypted connection to a host, or nothing."""
    address = urllib.request.getproxies_environment().get("https", "")
    address = address if "://" in address else f"http://{address}"
    try:
        parts = urlsplit(address)
        usable = parts.scheme == "http" and bool(parts.hostname) and parts.port != 0  # another kind was set by somebody else
    except ValueError:  # no number for the port
        return ""
    return address if usable and not urllib.request.proxy_bypass(host) else ""


class Answer(asyncio.Protocol):
    """Takes what the proxy says before the tunnel is open."""

    def __init__(self) -> None:
        self.complete: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._said = b""
        self._transport: Optional[asyncio.Transport] = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self._transport = cast(asyncio.Transport, transport)

    def data_received(self, data: bytes) -> None:
        self._said += data
        if self._transport is not None and (b"\r\n\r\n" in self._said or len(self._said) > MAX_HEAD):
            self._transport.pause_reading()  # whatever comes now is for the encryption
            if not self.complete.done():
                self.complete.set_result(self._said)

    def connection_lost(self, exc: Optional[Exception]) -> None:
        if not self.complete.done():
            self.complete.set_result(self._said)


async def open_tunnel(address: str, host: str, port: int, at: str = "") -> asyncio.Transport:
    """Connect to the proxy and ask it for a tunnel to a host. ``at`` is the IP address of the proxy when it is known.

    Raises ProxyError when the proxy says no, and OSError when it does not answer.
    """
    target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    lines = [f"CONNECT {target} HTTP/1.1", f"Host: {target}"]
    parts = urlsplit(address)
    if parts.username is not None:
        login = f"{unquote(parts.username)}:{unquote(parts.password or '')}".encode("utf-8")
        lines.append(f"Proxy-Authorization: Basic {base64.b64encode(login).decode('ascii')}")
    transport, answer = await asyncio.get_running_loop().create_connection(
        Answer, at or parts.hostname or "", parts.port or 80, happy_eyeballs_delay=NEXT_ADDRESS_AFTER
    )
    try:
        transport.write(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
        head, end, rest = (await answer.complete).partition(b"\r\n\r\n")
        status = re.match(rb"HTTP/1\.[01] (\d{3})\b", head)
        if status is None or not end or not status.group(1).startswith(b"2"):
            raise ProxyError("proxy_login" if status and status.group(1) == b"407" else "proxy_refused")
        if rest:  # the host waits for us to begin, so this comes from somebody on the way
            raise ProxyError("proxy_refused")
    except BaseException:
        transport.close()
        raise
    return transport


async def encrypt(
    tunnel: asyncio.Transport, context: ssl.SSLContext, host: str, limit: int
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Begin with TLS inside of a tunnel. The certificate has to be that of the host, not of the proxy.

    The reader is new: nothing that came unencrypted can ever be in it.
    """
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader(limit=limit, loop=loop)
    protocol = asyncio.StreamReaderProtocol(reader, loop=loop)
    try:
        transport = await loop.start_tls(tunnel, protocol, context, server_hostname=host)
    except BaseException:
        tunnel.close()
        raise
    if transport is None:  # closed meanwhile
        raise ConnectionResetError
    protocol.connection_made(transport)  # start_tls() does not do it
    return reader, asyncio.StreamWriter(transport, protocol, reader, loop)


async def reach(host: str, port: int) -> None:
    """Make sure that a host answers, through the proxy when there is one. Raises OSError when it does not."""
    address = proxy_for(host)
    if address:
        (await open_tunnel(address, host, port)).close()
    else:
        _, writer = await asyncio.open_connection(host, port, happy_eyeballs_delay=NEXT_ADDRESS_AFTER)
        writer.close()
