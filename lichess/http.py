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

"""Minimal asyncio HTTP/1.1 client for the Lichess API.

PicoChess runs on one asyncio loop and must not block it, and the Board API
needs long-lived ndjson streams that can be closed at any time (closing the
seek stream is how a seek is cancelled). The standard asyncio streams do both
without a new dependency.

The access token is only ever written to the socket. It is never logged and
never part of an exception text.
"""

import asyncio
import json
import logging
import socket
import ssl
from typing import Any, AsyncIterator, Callable
from urllib.parse import urlencode, urlsplit

from appliance import proxy

logger = logging.getLogger(__name__)

# The system repeats a request for a connection after 1, 3 and 7 seconds and then not before
# 15. A new attempt after 8 seconds reaches a network that has just come back sooner.
CONNECT_TIMEOUT = 8.0
NEXT_ADDRESS_AFTER = 0.3
REQUEST_TIMEOUT = 20.0
MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_LINE_BYTES = 1024 * 1024
USER_AGENT = "picochess-board-client"


class LichessHttpError(Exception):
    """A request failed. ``status`` is 0 when no HTTP answer was received."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message

    @property
    def reason(self) -> str:
        """The reason as the player gets it; how a connection broke belongs in the log."""
        return self.message if self.status else "not connected"


class _Response:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, status: int, headers: dict):
        self.reader = reader
        self.writer = writer
        self.status = status
        self.headers = headers
        self.chunked = "chunked" in headers.get("transfer-encoding", "").lower()
        self._remaining: int | None = None
        if not self.chunked and "content-length" in headers:
            try:
                self._remaining = int(headers["content-length"])
            except ValueError:
                self._remaining = None
        self._chunk_left = 0
        self._eof = False

    async def read_some(self) -> bytes:
        """Return the next piece of the body, or b"" at its end."""
        if self._eof:
            return b""
        if self.chunked:
            if self._chunk_left == 0:
                size_line = await self.reader.readline()
                if not size_line:
                    self._eof = True
                    return b""
                if size_line in (b"\r\n", b"\n"):
                    size_line = await self.reader.readline()
                try:
                    self._chunk_left = int(size_line.split(b";", 1)[0].strip() or b"0", 16)
                except ValueError as exc:
                    raise LichessHttpError(0, "malformed chunked answer") from exc
                if self._chunk_left == 0:
                    self._eof = True
                    return b""
            data = await self.reader.read(min(self._chunk_left, 65536))
            if not data:
                self._eof = True
                return b""
            self._chunk_left -= len(data)
            return data
        if self._remaining is not None:
            if self._remaining <= 0:
                self._eof = True
                return b""
            data = await self.reader.read(min(self._remaining, 65536))
            if not data:
                self._eof = True
                return b""
            self._remaining -= len(data)
            return data
        data = await self.reader.read(65536)
        if not data:
            self._eof = True
        return data

    async def read_all(self) -> bytes:
        parts = []
        total = 0
        while True:
            data = await self.read_some()
            if not data:
                break
            total += len(data)
            if total > MAX_BODY_BYTES:
                raise LichessHttpError(self.status, "answer too large")
            parts.append(data)
        return b"".join(parts)

    def close(self) -> None:
        try:
            self.writer.close()
        except Exception:  # pragma: no cover - closing must never raise
            pass


class LichessHttp:
    """Requests and ndjson streams against one Lichess server, with a token unless that is empty."""

    def __init__(self, token: str, base_url: str = "https://lichess.org"):
        self._token = token
        parts = urlsplit(base_url)
        if parts.scheme not in ("https", "http") or not parts.hostname:
            raise ValueError("invalid Lichess base url")
        self._secure = parts.scheme == "https"
        if not self._secure and parts.hostname not in ("127.0.0.1", "localhost", "::1"):
            # the token must never travel unencrypted over a network
            raise ValueError("plain http is only allowed for a local test server")
        self._host = parts.hostname
        self._port = parts.port or (443 if self._secure else 80)
        self._ssl = ssl.create_default_context() if self._secure else None
        self._address = ""  # the address that answered last
        self._proxy = ""  # whose address that is, when a proxy leads out of this network
        self._lookup: asyncio.Future | None = None

    def __repr__(self) -> str:  # keep the token out of any debug output
        return f"LichessHttp(host={self._host!r})"

    async def _connect(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Connect to the address that answered last, or else find the server by its name.

        Without a network a lookup can hang for half a minute. It occupies one of the few
        worker threads which the board, its clock and the voice need as well, so all
        attempts wait for the same lookup. An address that has just worked needs none.
        """
        by = proxy.proxy_for(self._host) if self._secure else ""
        if by != self._proxy:  # another way out than last time
            self._proxy, self._address, self._lookup = by, "", None
        way = urlsplit(by)
        host, port = (way.hostname or "", way.port or 80) if by else (self._host, self._port)
        address, self._address = self._address, ""  # given up as soon as it does not answer
        if not address:
            if self._lookup is None or self._lookup.done():
                lookup = asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
                self._lookup = asyncio.ensure_future(lookup)
            await asyncio.shield(self._lookup)
        # Try the next address soon when one does not answer: a home network with a
        # dead IPv6 route must not keep the board from reaching Lichess over IPv4.
        if by and self._ssl is not None:
            tunnel = await proxy.open_tunnel(by, self._host, self._port, at=address)
            reader, writer = await proxy.encrypt(tunnel, self._ssl, self._host, MAX_LINE_BYTES)
        else:
            reader, writer = await asyncio.open_connection(
                address or host,
                port,
                ssl=self._ssl,
                server_hostname=self._host if self._secure else None,
                limit=MAX_LINE_BYTES,
                happy_eyeballs_delay=NEXT_ADDRESS_AFTER,
            )
        peer = writer.get_extra_info("peername")
        self._address = str(peer[0]) if peer else ""
        return reader, writer

    async def _open(
        self,
        method: str,
        path: str,
        form: dict | None,
        accept: str = "application/json",
        answer_within: float = REQUEST_TIMEOUT,
        text: str = "",
    ) -> _Response:
        """Send one request and read the head of the answer.

        ``accept`` names exactly one format. Lichess compares the whole header: with a
        list of formats it answers HTTP 406 where it would have given the reason for a
        refusal, and HTTP 406 instead of HTTP 429 when it wants fewer requests.
        """
        body = urlencode(form).encode("ascii") if form else text.encode("ascii")
        try:
            reader, writer = await asyncio.wait_for(self._connect(), timeout=CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError, ssl.SSLError) as exc:
            raise LichessHttpError(0, f"no connection to {self._host}: {type(exc).__name__}") from None
        try:
            host_header = self._host if self._port in (80, 443) else f"{self._host}:{self._port}"
            lines = [
                f"{method} {path} HTTP/1.1",
                f"Host: {host_header}",
                *([f"Authorization: Bearer {self._token}"] if self._token else []),
                f"User-Agent: {USER_AGENT}",
                f"Accept: {accept}",
                "Connection: close",
            ]
            if method != "GET":
                lines.append("Content-Type: " + ("text/plain" if text else "application/x-www-form-urlencoded"))
                lines.append(f"Content-Length: {len(body)}")
            writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("ascii") + body)
            await asyncio.wait_for(writer.drain(), timeout=REQUEST_TIMEOUT)
            status_line = await asyncio.wait_for(reader.readline(), timeout=answer_within)
            fields = status_line.decode("latin-1").split(" ", 2)
            if len(fields) < 2 or not fields[1].isdigit():
                raise LichessHttpError(0, "malformed answer")
            headers: dict[str, str] = {}
            while True:
                line = await asyncio.wait_for(reader.readline(), timeout=REQUEST_TIMEOUT)
                if line in (b"\r\n", b"\n", b""):
                    break
                name, _, value = line.decode("latin-1").partition(":")
                headers[name.strip().lower()] = value.strip()
            return _Response(reader, writer, int(fields[1]), headers)
        except LichessHttpError:
            writer.close()
            raise
        except (OSError, asyncio.TimeoutError, ssl.SSLError, asyncio.IncompleteReadError, ValueError) as exc:
            writer.close()
            raise LichessHttpError(0, f"connection to {self._host} failed: {type(exc).__name__}") from None
        except BaseException:
            writer.close()
            raise

    @staticmethod
    def _error_text(status: int, raw: bytes) -> str:
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
            if isinstance(data, dict) and data.get("error"):
                return str(data["error"])[:200]
        except ValueError:
            pass
        return f"HTTP {status}"

    async def request(
        self,
        method: str,
        path: str,
        form: dict | None = None,
        answer_within: float = REQUEST_TIMEOUT,
        text: str = "",
    ) -> Any:
        """Run one request and return its decoded JSON answer. ``text`` is a body that is no form."""
        response = await self._open(method, path, form, answer_within=answer_within, text=text)
        try:
            raw = await asyncio.wait_for(response.read_all(), timeout=REQUEST_TIMEOUT)
        except (OSError, asyncio.TimeoutError, ssl.SSLError, ValueError) as exc:
            raise LichessHttpError(0, f"connection to {self._host} failed: {type(exc).__name__}") from None
        finally:
            response.close()
        if not 200 <= response.status < 300:
            # a redirect is no success either: it would hide the page of a guest network
            raise LichessHttpError(response.status, self._error_text(response.status, raw))
        try:
            return json.loads(raw.decode("utf-8", "replace")) if raw.strip() else {}
        except ValueError:
            return {}

    async def stream(
        self,
        method: str,
        path: str,
        form: dict | None = None,
        idle_timeout: float = 45.0,
        on_open: Callable[[], None] | None = None,
    ) -> AsyncIterator[dict | None]:
        """Yield the JSON objects of an ndjson stream; ``None`` is a keep-alive line.

        ``on_open`` is called when the server has accepted the request, which can be
        seconds before the first line. The stream ends when the server closes it. If
        nothing at all arrives for ``idle_timeout`` seconds the connection is treated
        as dead. Closing the generator closes the connection.
        """
        response = await self._open(method, path, form, accept="application/x-ndjson")
        try:
            if not 200 <= response.status < 300:
                try:
                    raw = await asyncio.wait_for(response.read_all(), timeout=REQUEST_TIMEOUT)
                except (OSError, asyncio.TimeoutError, ssl.SSLError, ValueError):
                    raw = b""  # the status alone says enough
                raise LichessHttpError(response.status, self._error_text(response.status, raw))
            if on_open is not None:
                on_open()
            buffer = b""
            while True:
                try:
                    data = await asyncio.wait_for(response.read_some(), timeout=idle_timeout)
                except asyncio.TimeoutError:
                    raise LichessHttpError(0, "stream went silent") from None
                except (OSError, ssl.SSLError, asyncio.IncompleteReadError, ValueError) as exc:
                    raise LichessHttpError(0, f"stream broke: {type(exc).__name__}") from None
                if not data:
                    return
                buffer += data
                if len(buffer) > MAX_LINE_BYTES:
                    raise LichessHttpError(0, "stream line too long")
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line = line.strip()
                    if not line:
                        yield None
                        continue
                    try:
                        item = json.loads(line.decode("utf-8", "replace"))
                    except ValueError:
                        logger.warning("ignoring unreadable stream line")
                        continue
                    if isinstance(item, dict):
                        yield item
        finally:
            response.close()
