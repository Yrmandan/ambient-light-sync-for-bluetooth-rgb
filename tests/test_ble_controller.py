import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from src.ble_controller import (
    BLEController,
    make_color_packet,
    make_turn_on_packet,
)
from bleak import BleakError


def test_make_color_packet_standard():
    packet = make_color_packet(255, 0, 128)
    expected = bytearray([0x7E, 0x00, 0x05, 0x03, 0xFF, 0x00, 0x80, 0x00, 0xEF])
    assert packet == expected


def test_make_color_packet_clamping_and_rounding():
    # Negative values clamped to 0, values > 255 clamped to 255
    packet = make_color_packet(-10, 300, 127.6)
    expected = bytearray([0x7E, 0x00, 0x05, 0x03, 0, 255, 128, 0x00, 0xEF])
    assert packet == expected


def test_make_turn_on_packet():
    packet = make_turn_on_packet()
    expected = bytearray([0x7E, 0x04, 0x04, 0xF0, 0x00, 0x01, 0xFF, 0x00, 0xEF])
    assert packet == expected


def test_ble_controller_init_defaults():
    controller = BLEController()
    assert controller.address == "BE:37:0C:00:3F:54"
    assert controller.char_uuid == "0000fff3-0000-1000-8000-00805f9b34fb"
    assert controller.is_connected is False
    assert controller.client is None


def test_ble_controller_init_custom():
    controller = BLEController(address="11:22:33:44:55:66", char_uuid="custom-uuid")
    assert controller.address == "11:22:33:44:55:66"
    assert controller.char_uuid == "custom-uuid"


def test_ble_controller_connect_success():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.connect = AsyncMock(return_value=True)
        mock_client.write_gatt_char = AsyncMock()
        mock_client.services = None

        with patch("src.ble_controller.BleakClient", return_value=mock_client) as mock_bleak_class:
            result = await controller.connect()
            assert result is True
            assert controller.is_connected is True
            mock_bleak_class.assert_called_once()
            mock_client.connect.assert_awaited_once()
            mock_client.write_gatt_char.assert_awaited_once_with(
                controller.char_uuid,
                make_turn_on_packet(),
                response=False,
            )

    asyncio.run(run())


def test_ble_controller_connect_with_service_discovery():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.connect = AsyncMock(return_value=True)
        mock_client.write_gatt_char = AsyncMock()

        # Mock GATT service structure
        mock_char1 = MagicMock()
        mock_char1.uuid = "00002a00-0000-1000-8000-00805f9b34fb"
        mock_char1.properties = ["read"]

        mock_char2 = MagicMock()
        mock_char2.uuid = "0000fff3-0000-1000-8000-00805f9b34fb"
        mock_char2.properties = ["write-without-response", "write"]

        mock_service = MagicMock()
        mock_service.uuid = "0000fff0-0000-1000-8000-00805f9b34fb"
        mock_service.characteristics = [mock_char1, mock_char2]

        mock_client.services = [mock_service]

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is True
            mock_client.write_gatt_char.assert_awaited_once_with(
                mock_char2,
                make_turn_on_packet(),
                response=False,
            )

    asyncio.run(run())


def test_ble_controller_connect_already_connected():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        controller.client = mock_client

        with patch("src.ble_controller.BleakClient") as mock_bleak_class:
            result = await controller.connect()
            assert result is True
            mock_bleak_class.assert_not_called()

    asyncio.run(run())


def test_ble_controller_connect_failure_bleak_error():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.connect = AsyncMock(side_effect=BleakError("Device unreachable"))
        mock_client.disconnect = AsyncMock()

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is False
            assert controller.is_connected is False
            assert controller.client is None

    asyncio.run(run())


def test_ble_controller_connect_failure_timeout():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.connect = AsyncMock(side_effect=asyncio.TimeoutError())
        mock_client.disconnect = AsyncMock()

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is False
            assert controller.is_connected is False
            assert controller.client is None

    asyncio.run(run())


def test_ble_controller_connect_failure_on_turn_on():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.connect = AsyncMock(return_value=True)
        mock_client.write_gatt_char = AsyncMock(side_effect=BleakError("Write failed"))
        mock_client.disconnect = AsyncMock()
        mock_client.services = None

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is False
            assert controller.is_connected is False
            mock_client.disconnect.assert_awaited()

    asyncio.run(run())


def test_ble_controller_disconnect_when_connected():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.disconnect = AsyncMock()
        controller.client = mock_client

        await controller.disconnect()
        mock_client.disconnect.assert_awaited_once()
        assert controller.client is None
        assert controller.is_connected is False

    asyncio.run(run())


def test_ble_controller_disconnect_when_already_disconnected():
    async def run():
        controller = BLEController()
        assert controller.is_connected is False
        # Should not raise any error
        await controller.disconnect()
        assert controller.client is None

    asyncio.run(run())


def test_ble_controller_disconnect_handles_exception():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.disconnect = AsyncMock(side_effect=Exception("Failed to disconnect"))
        controller.client = mock_client

        # Should swallow exception cleanly and reset state
        await controller.disconnect()
        assert controller.client is None
        assert controller.is_connected is False

    asyncio.run(run())


def test_ble_controller_send_color_success():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.write_gatt_char = AsyncMock()
        controller.client = mock_client

        success = await controller.send_color(255, 100, 50)
        assert success is True
        mock_client.write_gatt_char.assert_awaited_once_with(
            controller.char_uuid,
            make_color_packet(255, 100, 50),
            response=False,
        )

    asyncio.run(run())


def test_ble_controller_send_color_when_disconnected():
    async def run():
        controller = BLEController()
        assert controller.is_connected is False

        success = await controller.send_color(255, 0, 0)
        assert success is False

    asyncio.run(run())


def test_ble_controller_send_color_write_failure_marks_disconnected():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.write_gatt_char = AsyncMock(side_effect=BleakError("Connection broken"))
        mock_client.disconnect = AsyncMock()
        controller.client = mock_client

        success = await controller.send_color(0, 255, 0)
        assert success is False
        assert controller.client is None
        assert controller.is_connected is False

    asyncio.run(run())


def test_ble_controller_ensure_connected_when_already_connected():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        controller.client = mock_client

        with patch.object(controller, "connect", AsyncMock()) as mock_connect:
            connected = await controller.ensure_connected()
            assert connected is True
            mock_connect.assert_not_called()

    asyncio.run(run())


def test_ble_controller_ensure_connected_when_disconnected():
    async def run():
        controller = BLEController()
        assert controller.is_connected is False

        with patch.object(controller, "connect", AsyncMock(return_value=True)) as mock_connect:
            connected = await controller.ensure_connected()
            assert connected is True
            mock_connect.assert_awaited_once()

    asyncio.run(run())


def test_ble_controller_ensure_connected_when_reconnect_fails():
    async def run():
        controller = BLEController()
        assert controller.is_connected is False

        with patch.object(controller, "connect", AsyncMock(return_value=False)) as mock_connect:
            connected = await controller.ensure_connected()
            assert connected is False
            mock_connect.assert_awaited_once()

    asyncio.run(run())


def test_ble_controller_connect_client_not_connected_after_connect():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = False
        mock_client.connect = AsyncMock(return_value=False)
        mock_client.disconnect = AsyncMock()

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is False
            assert controller.is_connected is False

    asyncio.run(run())


def test_ble_controller_discover_write_char_fallback_any_writable():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.connect = AsyncMock(return_value=True)
        mock_client.write_gatt_char = AsyncMock()

        # Service with writable char that doesn't match fff3
        mock_char = MagicMock()
        mock_char.uuid = "0000aaaa-0000-1000-8000-00805f9b34fb"
        mock_char.properties = ["write"]

        mock_service = MagicMock()
        mock_service.characteristics = [mock_char]
        mock_client.services = [mock_service]

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is True
            mock_client.write_gatt_char.assert_awaited_once_with(
                mock_char,
                make_turn_on_packet(),
                response=False,
            )

    asyncio.run(run())


def test_ble_controller_discover_write_char_fallback_uuid_when_no_writable():
    async def run():
        controller = BLEController()
        mock_client = MagicMock()
        mock_client.is_connected = True
        mock_client.connect = AsyncMock(return_value=True)
        mock_client.write_gatt_char = AsyncMock()

        # Service with only read chars
        mock_char = MagicMock()
        mock_char.uuid = "0000aaaa-0000-1000-8000-00805f9b34fb"
        mock_char.properties = ["read"]

        mock_service = MagicMock()
        mock_service.characteristics = [mock_char]
        mock_client.services = [mock_service]

        with patch("src.ble_controller.BleakClient", return_value=mock_client):
            result = await controller.connect()
            assert result is True
            mock_client.write_gatt_char.assert_awaited_once_with(
                controller.char_uuid,
                make_turn_on_packet(),
                response=False,
            )

    asyncio.run(run())


def test_ble_controller_on_disconnected_callback():
    controller = BLEController()
    mock_client = MagicMock()
    mock_client.is_connected = True
    controller.client = mock_client
    assert controller.is_connected is True

    # Trigger callback
    controller._on_disconnected(mock_client)
    assert controller.is_connected is False
    assert controller.client is None


def test_ble_controller_bluetooth_off_sets_flag():
    async def run():
        controller = BLEController()
        with patch("src.ble_controller.is_bluetooth_enabled", AsyncMock(return_value=False)):
            result = await controller.connect()
            assert result is False
            assert controller.bluetooth_off is True

    asyncio.run(run())
