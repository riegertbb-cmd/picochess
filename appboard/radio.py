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

"""Bluetooth for one emulated board.

``Radio`` shows an ``EmulatedBoard`` to the phones around, carries what an app
writes to the board and what the board answers back to the app. The Bluetooth
stack is Bumble (https://github.com/google/bumble, Apache-2.0).
"""

import asyncio
import contextlib
import hashlib
import logging
from collections.abc import Callable
from typing import cast

from bumble import core, gatt, hci, pairing, rfcomm
from bumble.device import Connection, Device, DeviceConfiguration
from bumble.transport.common import Transport

from appboard.emulation import SERIAL_PORT, Advertising, EmulatedBoard

logger = logging.getLogger(__name__)

# Change this when the services of a board change: phones remember them by address.
SERVICES_VERSION = 1

ADVERTISING_INTERVAL = 100.0  # milliseconds; short, so that an app finds the board at once
ADVERTISING_SIZE = 31
FLAGS = 0x06  # "general discoverable", "no classic Bluetooth at this address"

AD_FLAGS, AD_UUIDS_128, AD_NAME, AD_TX_POWER, AD_MANUFACTURER = 0x01, 0x07, 0x09, 0x0A, 0xFF

SERIAL_CHANNEL = 6
SERIAL_RECORD = 0x00010001
CLASS_UNCATEGORIZED = 0x1F00

PROPERTIES = {
    "read": gatt.Characteristic.Properties.READ,
    "write": gatt.Characteristic.Properties.WRITE,
    "write-without-response": gatt.Characteristic.Properties.WRITE_WITHOUT_RESPONSE,
    "notify": gatt.Characteristic.Properties.NOTIFY,
    "indicate": gatt.Characteristic.Properties.INDICATE,
}

DISCONNECT_REASONS = {
    0x08: "out of range",
    0x13: "ended by the app",
    0x15: "the phone was switched off",
    0x16: "ended by this side",
    0x3D: "interference",
    0x3E: "the connection was never established",
}


def board_address(seed: bytes, key: str) -> str:
    """Return the Bluetooth address of a board: always the same one here, different for every board.

    Phones remember the services of a device by its address, so the three boards
    must not share one.
    """
    digest = bytearray(hashlib.sha256(seed + f"/{key}/{SERVICES_VERSION}".encode()).digest()[:6])
    digest[0] |= 0xC0  # marks a random address that does not change
    return ":".join(f"{byte:02X}" for byte in digest)


def _field(kind: int, content: bytes) -> bytes:
    return bytes((len(content) + 1, kind)) + content


def advertising_data(advertising: Advertising) -> tuple[bytes, bytes]:
    """Return what the board sends out by itself, and what it adds when a phone asks."""
    data = _field(AD_FLAGS, bytes((FLAGS,)))
    if advertising.service_uuids:
        uuids = b"".join(core.UUID(uuid).to_bytes() for uuid in advertising.service_uuids)
        data += _field(AD_UUIDS_128, uuids)
    if advertising.manufacturer_data is not None:
        company, content = advertising.manufacturer_data
        data += _field(AD_MANUFACTURER, company.to_bytes(2, "little") + content)
    if advertising.tx_power is not None:
        data += _field(AD_TX_POWER, advertising.tx_power.to_bytes(1, "little", signed=True))
    name = _field(AD_NAME, advertising.name.encode())
    if len(data) + len(name) <= ADVERTISING_SIZE:
        return data + name, b""
    return data, name


class _Device(Device):
    """A device that can be told to do without the newer advertising commands."""

    plain_advertising = False

    @property
    def supports_le_extended_advertising(self) -> bool:
        return not self.plain_advertising and super().supports_le_extended_advertising


class Radio:
    """Shows one board to the phones around.

    ``on_link`` is told "waiting", "connected" and "lost" with a text for people.
    """

    def __init__(
        self,
        board: EmulatedBoard,
        transport: Transport,
        *,
        address: str,
        key_file: str | None = None,
        classic: bool = True,
        on_link: Callable[[str, str], None] = lambda state, text: None,
    ):
        self.board = board
        self.classic = classic and board.classic
        self._transport = transport
        self._address = address
        self._key_file = key_file
        self._on_link = on_link
        self._device: _Device | None = None
        self._characteristics: dict[str, gatt.Characteristic] = {}
        self._outbox: asyncio.Queue[tuple[str, bytes]] = asyncio.Queue()
        self._links: list[object] = []  # connections and serial ports in use
        self._serial: rfcomm.DLC | None = None
        self._tasks: list[asyncio.Task] = []

    # ------------------------------------------------------------ on and off

    async def start(self) -> None:
        """Switch the adapter on and advertise the board."""
        try:
            await self._start(plain=False)
        except (hci.HCI_Error, core.CommandTimeoutError) as problem:
            # Some adapters offer the newer advertising commands and then refuse them. The two
            # kinds must not be mixed, so this starts again from a reset.
            logger.warning("advertising failed (%s), trying the older commands", problem)
            await self._start(plain=True)
        self.board.send = self._send
        self._tasks = [asyncio.create_task(self._deliver())]
        if self.board.interval:
            self._tasks.append(asyncio.create_task(self._tick()))
        self._transport.source.terminated.add_done_callback(self._adapter_gone)  # type: ignore[attr-defined]
        self._on_link("waiting", f"visible as {self.board.name}")

    async def _start(self, plain: bool) -> None:
        device = self._build()
        device.plain_advertising = plain
        await device.power_on()
        data, response = advertising_data(self.board.advertising())
        await device.start_advertising(
            own_address_type=hci.OwnAddressType.RANDOM,
            auto_restart=True,
            advertising_data=data,
            scan_response_data=response,
            advertising_interval_min=ADVERTISING_INTERVAL,
            advertising_interval_max=ADVERTISING_INTERVAL,
        )
        self._device = device

    async def stop(self) -> None:
        """Disconnect the phone and stop advertising. The transport is closed by its owner."""
        for task in self._tasks:
            task.cancel()
        self._tasks = []
        self.board.send = lambda channel, data: None
        device, self._device = self._device, None
        if device is None:
            return
        with contextlib.suppress(Exception):
            async with asyncio.timeout(3):
                await device.stop_advertising()
                for connection in list(device.connections.values()):
                    await connection.disconnect()
        with contextlib.suppress(Exception):
            async with asyncio.timeout(2):
                await device.host.reset()

    def _build(self) -> _Device:
        config = DeviceConfiguration(
            name=self.board.name,
            address=hci.Address(self._address),
            class_of_device=CLASS_UNCATEGORIZED,
            classic_enabled=self.classic,
            keystore=f"JsonKeyStore:{self._key_file}" if self._key_file else None,
            irk=hashlib.sha256(b"irk" + self._address.encode()).digest()[:16],
        )
        device = cast(_Device, _Device.from_config_with_hci(config, self._transport.source, self._transport.sink))
        # The real boards need no pairing. A phone that asks for it gets it without questions, and
        # finds the board again by the address it advertises, not by the one of the adapter.
        device.pairing_config_factory = lambda connection: pairing.PairingConfig(
            sc=True,
            mitm=False,
            bonding=True,
            delegate=pairing.PairingDelegate(),
            identity_address_type=pairing.PairingConfig.AddressType.RANDOM,
        )
        self._characteristics = {}
        for service in self.board.services():
            characteristics = [self._characteristic(item) for item in service.characteristics]
            device.add_service(gatt.Service(service.uuid, characteristics))
        device.on(device.EVENT_CONNECTION, self._connected)
        if self.classic:
            server = rfcomm.Server(device)
            server.listen(self._serial_opened, channel=SERIAL_CHANNEL)
            device.sdp_service_records = {
                SERIAL_RECORD: rfcomm.make_service_sdp_records(
                    SERIAL_RECORD, SERIAL_CHANNEL, core.BT_SERIAL_PORT_SERVICE
                )
            }
        return device

    def _characteristic(self, item) -> gatt.Characteristic:
        properties = gatt.Characteristic.Properties(0)
        for name in item.properties:
            properties |= PROPERTIES[name]
        uuid, content = item.uuid, [item.value]

        def read(_connection) -> bytes:
            return content[0]

        def write(_connection, value: bytes) -> None:
            if "read" in item.properties:
                content[0] = bytes(value)
            self._received(uuid, bytes(value))

        permissions = gatt.Characteristic.READABLE | gatt.Characteristic.WRITEABLE
        value = gatt.CharacteristicValue(read=read, write=write)
        characteristic: gatt.Characteristic[bytes] = gatt.Characteristic(uuid, properties, permissions, value)
        if "notify" in item.properties:
            characteristic.on(
                characteristic.EVENT_SUBSCRIPTION,
                lambda _bearer, notify, indicate: self._subscribed(uuid, notify or indicate),
            )
        self._characteristics[uuid] = characteristic
        return characteristic

    # ------------------------------------------------------------- the phone

    def _connected(self, connection: Connection) -> None:
        if connection.transport != core.PhysicalTransport.LE:
            return  # the serial port counts once it is open
        connection.on(connection.EVENT_DISCONNECTION, lambda reason: self._disconnected(connection, reason))
        self._link_up(connection, "Bluetooth Low Energy")

    def _disconnected(self, connection: object, reason: int) -> None:
        self._link_down(connection, DISCONNECT_REASONS.get(reason, f"reason 0x{reason:02x}"))

    def _serial_opened(self, port: rfcomm.DLC) -> None:
        self._serial = port
        port.sink = lambda data: self._received(SERIAL_PORT, bytes(data))
        port.on(port.EVENT_CLOSE, lambda: self._serial_closed(port))
        self._link_up(port, "classic Bluetooth")

    def _serial_closed(self, port: rfcomm.DLC) -> None:
        if self._serial is port:
            self._serial = None
        self._link_down(port, "ended by the app")

    def _link_up(self, link: object, text: str) -> None:
        self._links.append(link)
        if len(self._links) == 1:
            self._empty_outbox()
            self.board.connected()
        self._on_link("connected", text)

    def _link_down(self, link: object, text: str) -> None:
        if link not in self._links:
            return
        self._links.remove(link)
        if not self._links:
            self.board.disconnected()
            self._on_link("waiting", text)

    def _adapter_gone(self, _future: object) -> None:
        if self._device is not None:
            self._on_link("lost", "the Bluetooth adapter is gone")

    def _subscribed(self, uuid: str, on: bool) -> None:
        self.board.on_command(f"{'listens to' if on else 'stops listening to'} {uuid[:13]}")

    def _received(self, channel: str, data: bytes) -> None:
        try:
            self.board.receive(channel, data)
        except Exception:
            # whatever an app sends, the board stays there
            logger.exception("%s could not read %s", self.board.label, data.hex(" "))

    # ------------------------------------------------------------ the board

    def _send(self, channel: str, data: bytes) -> None:
        if self._links:
            self._outbox.put_nowait((channel, data))

    def _empty_outbox(self) -> None:
        while not self._outbox.empty():
            self._outbox.get_nowait()

    async def _deliver(self) -> None:
        """Send the messages of the board in their order."""
        while True:
            channel, data = await self._outbox.get()
            try:
                if channel == SERIAL_PORT:
                    if self._serial is not None:
                        self._serial.write(data)
                else:
                    await self._notify(self._characteristics[channel], data)
            except Exception as problem:
                logger.warning("a message to the app was lost: %s", problem)

    async def _notify(self, characteristic: gatt.Characteristic, data: bytes) -> None:
        """Send one message. The phone decides how much fits into a packet."""
        device = self._device
        if device is None:
            return
        for connection in list(device.connections.values()):
            if connection.transport != core.PhysicalTransport.LE:
                continue
            size = connection.att_mtu - 3
            for start in range(0, len(data), size):
                await device.notify_subscriber(connection, characteristic, data[start:start + size])

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(self.board.interval)
            try:
                self.board.tick()
            except Exception:
                logger.exception("%s stumbled", self.board.label)
