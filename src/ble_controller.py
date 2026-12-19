"""Bluetooth Low Energy (BLE) controller for Lotus Lantern / ELK-BLEDOB LED strips."""

import asyncio
import logging
import sys
from typing import Any, Optional, Union

from bleak import BleakClient, BleakError

logger = logging.getLogger(__name__)


async def is_bluetooth_enabled() -> Optional[bool]:
    """Check if the Windows Bluetooth radio is turned ON.

    Returns:
        True if a Bluetooth radio is ON, False if Bluetooth radios exist and all are OFF,
        or None if status cannot be determined (e.g., non-Windows or missing WinRT).
    """
    if sys.platform != "win32":
        return None
    try:
        from winrt.windows.devices.radios import Radio, RadioKind, RadioState

        radios = await Radio.get_radios_async()
        bt_radios = [r for r in radios if r.kind == RadioKind.BLUETOOTH]
        if not bt_radios:
            return None
        return any(r.state == RadioState.ON for r in bt_radios)
    except Exception:
        return None


async def enable_bluetooth() -> bool:
    """Attempt to turn ON the Windows Bluetooth radio via WinRT."""
    if sys.platform != "win32":
        return False
    try:
        from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

        radios = await Radio.get_radios_async()
        for r in radios:
            if r.kind == RadioKind.BLUETOOTH and r.state != RadioState.ON:
                status = await r.set_state_async(RadioState.ON)
                if status == RadioAccessStatus.ALLOWED:
                    return True
        return False
    except Exception:
        return False

DEFAULT_BLE_ADDRESS = "BE:37:0C:00:3F:54"
DEFAULT_CHAR_UUID = "0000fff3-0000-1000-8000-00805f9b34fb"


def make_color_packet(
    r: Union[int, float],
    g: Union[int, float],
    b: Union[int, float],
    order: str = "RGB",
) -> bytearray:
    """Generate 9-byte packet to set static RGB color on ELK-BLEDOB / Lotus Lantern."""
    r_int = max(0, min(255, int(round(r))))
    g_int = max(0, min(255, int(round(g))))
    b_int = max(0, min(255, int(round(b))))
    
    # Map channels according to physical strip pin order (e.g. RGB, BGR, GRB, RBG)
    order_clean = str(order).upper().strip()
    mapping = {"R": r_int, "G": g_int, "B": b_int}
    c1 = mapping.get(order_clean[0], r_int) if len(order_clean) >= 1 else r_int
    c2 = mapping.get(order_clean[1], g_int) if len(order_clean) >= 2 else g_int
    c3 = mapping.get(order_clean[2], b_int) if len(order_clean) >= 3 else b_int

    return bytearray([0x7E, 0x00, 0x05, 0x03, c1, c2, c3, 0x00, 0xEF])


def make_turn_on_packet() -> bytearray:
    """Generate 9-byte packet to turn power ON."""
    return bytearray([0x7E, 0x04, 0x04, 0xF0, 0x00, 0x01, 0xFF, 0x00, 0xEF])


class BLEController:
    """Manages BLE connection lifecycle and color packet transmissions."""

    def __init__(
        self,
        address: str = DEFAULT_BLE_ADDRESS,
        char_uuid: str = DEFAULT_CHAR_UUID,
        connect_timeout: float = 5.0,
    ) -> None:
        self.address = address
        self.char_uuid = char_uuid
        self.connect_timeout = connect_timeout
        self.client: Optional[BleakClient] = None
        self._target_char: Any = None
        self._lock: asyncio.Lock = asyncio.Lock()
        self.bluetooth_off: bool = False

    @property
    def is_connected(self) -> bool:
        """Return True if BLE client is active and connected."""
        return bool(self.client is not None and getattr(self.client, "is_connected", False))

    def _on_disconnected(self, client: Any) -> None:
        """Handle unexpected BLE disconnection."""
        logger.warning("BLE device %s disconnected.", self.address)
        self.client = None
        self._target_char = None

    async def connect(self) -> bool:
        """Connect to the BLE device, discover characteristic, and send power-on packet."""
        async with self._lock:
            if self.is_connected:
                self.bluetooth_off = False
                return True

            await self._cleanup_client()

            bt_enabled = await is_bluetooth_enabled()
            if bt_enabled is False:
                self.bluetooth_off = True
                logger.warning("Bluetooth adapter is turned off.")
                return False
            self.bluetooth_off = False

            logger.info("Connecting to BLE device at %s...", self.address)
            client = BleakClient(self.address, disconnected_callback=self._on_disconnected)

            try:
                await asyncio.wait_for(client.connect(), timeout=self.connect_timeout)
                if not client.is_connected:
                    logger.warning("BleakClient.connect() finished but client is not connected.")
                    await self._cleanup_client(client)
                    return False

                # Discover writable characteristic
                target_char = self._discover_write_char(client)
                self._target_char = target_char

                # Send Turn ON command
                await client.write_gatt_char(self._target_char, make_turn_on_packet(), response=False)

                self.client = client
                self.bluetooth_off = False
                logger.info("Successfully connected to %s", self.address)
                return True

            except (BleakError, TimeoutError, asyncio.TimeoutError, Exception) as exc:
                msg = str(exc).lower()
                if "not turned on" in msg or "radio" in msg or await is_bluetooth_enabled() is False:
                    self.bluetooth_off = True
                logger.warning("Failed to connect to %s: %s", self.address, exc)
                await self._cleanup_client(client)
                return False

    def _discover_write_char(self, client: BleakClient) -> Any:
        """Discover suitable writable GATT characteristic or fallback to configured UUID."""
        services = getattr(client, "services", None)
        if not services:
            return self.char_uuid

        # First priority: matching configured char_uuid or 'fff3'
        for service in services:
            for char in getattr(service, "characteristics", []):
                props = getattr(char, "properties", [])
                uuid_str = str(getattr(char, "uuid", "")).lower()
                if "write-without-response" in props or "write" in props:
                    if self.char_uuid.lower() in uuid_str or "fff3" in uuid_str:
                        return char

        # Second priority: any writable characteristic
        for service in services:
            for char in getattr(service, "characteristics", []):
                props = getattr(char, "properties", [])
                if "write-without-response" in props or "write" in props:
                    return char

        return self.char_uuid

    async def _cleanup_client(self, client_to_clean: Optional[BleakClient] = None) -> None:
        """Safely disconnect and clear client references."""
        target = client_to_clean or self.client
        if target is not None:
            try:
                if getattr(target, "is_connected", False):
                    await target.disconnect()
            except Exception as exc:
                logger.debug("Exception while disconnecting client: %s", exc)

        if client_to_clean is None or client_to_clean == self.client:
            self.client = None
            self._target_char = None

    async def disconnect(self) -> None:
        """Disconnect cleanly from BLE device."""
        async with self._lock:
            await self._cleanup_client()
            logger.info("Disconnected from %s", self.address)

    async def send_color(self, r: Union[int, float], g: Union[int, float], b: Union[int, float]) -> bool:
        """Send RGB color packet to the light strip."""
        if not self.is_connected or self.client is None:
            return False

        packet = make_color_packet(r, g, b)
        target = self._target_char or self.char_uuid

        try:
            await self.client.write_gatt_char(target, packet, response=False)
            return True
        except Exception as exc:
            logger.warning("Error writing color packet to %s: %s", self.address, exc)
            await self._cleanup_client()
            return False

    async def ensure_connected(self) -> bool:
        """Ensure active connection, reconnecting if disconnected."""
        if self.is_connected:
            return True
        return await self.connect()
