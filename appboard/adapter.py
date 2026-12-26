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

"""Take a Bluetooth adapter of a Linux computer and give it back.

Android and iOS see the emulated boards only if every detail of the Bluetooth
services is under control, and the version of BlueZ that comes with Raspberry Pi OS
"Trixie" cannot advertise on kernels from 6.18 on. The helper therefore speaks to
the adapter itself, through the "user channel" of the kernel. As long as the
channel is open the adapter belongs to the helper alone. When it is closed the
kernel resets the adapter and hands it back to BlueZ; nothing stays behind.

This needs the right CAP_NET_ADMIN and nothing else.
"""

import asyncio
import collections
import contextlib
import ctypes
import errno
import fcntl
import os
import socket
import struct
from collections.abc import Iterator
from pathlib import Path

from bumble.transport.common import ParserSource, Transport

# From the header files of Linux. A Python that was built without those of BlueZ
# does not have these names in its socket module, but can use the numbers.
AF_BLUETOOTH = 31
BTPROTO_HCI = 1
HCI_CHANNEL_USER = 1
HCI_DEVICE_DOWN = 0x400448CA  # _IOW('H', 202, int)
ADAPTERS = Path("/sys/class/bluetooth")

# Something else may switch the adapter on again just when it was switched off.
TAKE_TIMEOUT = 6.0
TAKE_PAUSE = 0.3


class AdapterError(Exception):
    """The adapter cannot be used. ``reason`` is one word that the texts are chosen by."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


REASONS = {
    errno.ENODEV: "missing",
    errno.EPERM: "permission",
    errno.EACCES: "permission",
    errno.EBUSY: "busy",
    errno.EUSERS: "taken",
    errno.ERFKILL: "blocked",
}


def _error(problem: OSError) -> AdapterError:
    return AdapterError(REASONS.get(problem.errno or 0, "failed"), str(problem))


def _open_socket() -> socket.socket:
    try:
        return socket.socket(AF_BLUETOOTH, socket.SOCK_RAW | socket.SOCK_NONBLOCK | socket.SOCK_CLOEXEC, BTPROTO_HCI)
    except OSError as problem:
        raise AdapterError("unsupported", str(problem)) from problem


def _switch_off(hci: socket.socket, index: int) -> None:
    """Switch the adapter off. The kernel only hands over an adapter that is off."""
    fcntl.ioctl(hci.fileno(), HCI_DEVICE_DOWN, index)


def _bind(hci: socket.socket, index: int) -> None:
    """Bind to the user channel. Python itself cannot name a channel."""
    libc = ctypes.CDLL(None, use_errno=True)
    address = struct.pack("=HHH", AF_BLUETOOTH, index, HCI_CHANNEL_USER)
    if libc.bind(hci.fileno(), address, len(address)) != 0:
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number))


def _take(hci: socket.socket, index: int) -> None:
    _switch_off(hci, index)
    _bind(hci, index)


async def open_adapter(index: int = 0) -> Transport:
    """Take the adapter ``hci<index>`` away from the system. Raises AdapterError."""
    hci = _open_socket()
    loop = asyncio.get_running_loop()
    give_up = loop.time() + TAKE_TIMEOUT
    try:
        while True:
            try:
                await asyncio.to_thread(_take, hci, index)
                break
            except OSError as problem:
                if problem.errno != errno.EBUSY or loop.time() > give_up:
                    raise _error(problem) from problem
            await asyncio.sleep(TAKE_PAUSE)
        return AdapterTransport(hci)
    except BaseException:
        hci.close()
        raise


@contextlib.contextmanager
def unblocked(adapter: str) -> Iterator[bool]:
    """Lift the software lock (rfkill) of an adapter for a while. Yields whether there was one.

    Raspberry Pi OS comes with Bluetooth locked. Only root may lift the lock, so this
    is for the test program; for the service, systemd does it.
    """
    lifted = []
    for lock in ADAPTERS.glob(f"hci{adapter}/rfkill*/soft"):
        with contextlib.suppress(OSError):
            if lock.read_text().strip() == "1":
                lock.write_text("0")
                lifted.append(lock)
    try:
        yield bool(lifted)
    finally:
        for lock in lifted:
            with contextlib.suppress(OSError):
                lock.write_text("1")


class _Source(ParserSource):
    """Reads what the adapter says."""

    def __init__(self, hci: socket.socket):
        super().__init__()
        self._hci = hci
        self._loop = asyncio.get_running_loop()
        self._loop.add_reader(hci.fileno(), self._read)

    def _read(self) -> None:
        while True:
            try:
                packet = self._hci.recv(4096)
            except BlockingIOError:
                return
            except OSError:
                packet = b""
            if not packet:
                # the adapter was unplugged or the kernel took it back
                self.close()
                self.on_transport_lost()
                return
            self.parser.feed_data(packet)

    def close(self) -> None:
        if self._hci.fileno() >= 0:
            self._loop.remove_reader(self._hci.fileno())


class _Sink:
    """Tells the adapter what to do. A packet that has to wait keeps its place."""

    def __init__(self, hci: socket.socket):
        self._hci = hci
        self._loop = asyncio.get_running_loop()
        self._packets: collections.deque[bytes] = collections.deque()
        self._waiting = False

    def on_packet(self, packet: bytes) -> None:
        self._packets.append(packet)
        if not self._waiting:
            self._write()

    def _write(self) -> None:
        while self._packets:
            try:
                self._hci.send(self._packets[0])
            except BlockingIOError:
                if not self._waiting:
                    self._waiting = True
                    self._loop.add_writer(self._hci.fileno(), self._write)
                return
            except OSError:
                self._packets.clear()  # the reader notices that the adapter is gone
                break
            self._packets.popleft()
        if self._waiting:
            self._waiting = False
            self._loop.remove_writer(self._hci.fileno())

    def close(self) -> None:
        self._packets.clear()
        if self._waiting:
            self._waiting = False
            self._loop.remove_writer(self._hci.fileno())


class AdapterTransport(Transport):
    """The adapter as Bumble wants to have it."""

    def __init__(self, hci: socket.socket):
        super().__init__(_Source(hci), _Sink(hci))
        self._hci = hci

    async def close(self) -> None:
        await super().close()
        self._hci.close()
