import asyncio
import os
import subprocess
import sys
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from src.main import ambient_sync_loop, main


class DummyState:
    def __init__(self):
        self.active = True
        self.mode = "vibrant"
        self.brightness = 1.0
        self.is_connected = False
        self.should_exit = False
        self.request_reconnect = False


def run_async(coro):
    return asyncio.run(coro)


def test_normal_sync_cycle():
    state = DummyState()
    state.active = True
    state.mode = "vibrant"
    state.brightness = 1.0

    ble = MagicMock()
    ble.is_connected = True
    ble.connect = AsyncMock(return_value=True)
    ble.disconnect = AsyncMock()

    call_count = 0

    async def mock_send_color(r, g, b):
        nonlocal call_count
        call_count += 1
        if call_count >= 2:
            state.should_exit = True
        return True

    ble.send_color = AsyncMock(side_effect=mock_send_color)

    grabber = MagicMock()
    fake_pixels = [(255, 0, 0), (0, 255, 0)]
    grabber.grab_thumbnail.return_value = fake_pixels

    processor = MagicMock()
    processor.process_frame.return_value = (100, 150, 200)

    run_async(ambient_sync_loop(state, ble, grabber, processor, target_fps=100.0))

    # Verification
    assert grabber.grab_thumbnail.call_count >= 2
    processor.process_frame.assert_called_with(fake_pixels, mode="vibrant", brightness=1.0)
    ble.send_color.assert_any_call(100, 150, 200)
    # Check cleanup on exit: should send off (0, 0, 0), disconnect, and close grabber
    ble.send_color.assert_called_with(0, 0, 0)
    ble.disconnect.assert_awaited_once()
    grabber.close.assert_called_once()
    assert state.is_connected is True


def test_inactive_paused_cycle():
    state = DummyState()
    state.active = False
    state.is_connected = True

    ble = MagicMock()
    ble.is_connected = True
    ble.connect = AsyncMock()
    ble.disconnect = AsyncMock()

    iteration = 0

    async def mock_send_color(r, g, b):
        nonlocal iteration
        iteration += 1
        return True

    ble.send_color = AsyncMock(side_effect=mock_send_color)

    grabber = MagicMock()
    processor = MagicMock()

    loop_count = 0

    async def mock_sleep(delay):
        nonlocal loop_count
        loop_count += 1
        if loop_count >= 3:
            state.should_exit = True

    with patch("asyncio.sleep", side_effect=mock_sleep):
        run_async(ambient_sync_loop(state, ble, grabber, processor, target_fps=100.0))

    # While inactive, grab_thumbnail and process_frame must NOT be called
    grabber.grab_thumbnail.assert_not_called()
    processor.process_frame.assert_not_called()

    # send_color should be called once when entering inactive state (0, 0, 0),
    # plus once on loop exit cleanup (0, 0, 0)
    assert ble.send_color.call_count == 2
    ble.send_color.assert_called_with(0, 0, 0)


def test_reconnect_request():
    state = DummyState()
    state.request_reconnect = True
    state.is_connected = False

    ble = MagicMock()
    ble.is_connected = False
    ble.disconnect = AsyncMock()

    async def mock_connect():
        ble.is_connected = True
        return True

    ble.connect = AsyncMock(side_effect=mock_connect)

    async def mock_send_color(r, g, b):
        state.should_exit = True
        return True

    ble.send_color = AsyncMock(side_effect=mock_send_color)

    grabber = MagicMock()
    grabber.grab_thumbnail.return_value = [(0, 0, 0)]
    processor = MagicMock()
    processor.process_frame.return_value = (50, 50, 50)

    run_async(ambient_sync_loop(state, ble, grabber, processor, target_fps=100.0))

    # request_reconnect should have been reset to False
    assert state.request_reconnect is False
    ble.connect.assert_awaited()
    assert state.is_connected is True


def test_periodic_reconnect_when_disconnected():
    state = DummyState()
    state.is_connected = False

    ble = MagicMock()
    ble.is_connected = False
    ble.connect = AsyncMock(return_value=False)
    ble.disconnect = AsyncMock()
    ble.send_color = AsyncMock()

    grabber = MagicMock()
    processor = MagicMock()

    sleep_count = 0

    async def mock_sleep(delay):
        nonlocal sleep_count
        sleep_count += 1
        if sleep_count >= 2:
            state.should_exit = True

    with patch("asyncio.sleep", side_effect=mock_sleep):
        run_async(ambient_sync_loop(state, ble, grabber, processor, target_fps=100.0, reconnect_interval=0.0))

    ble.connect.assert_awaited()
    # When disconnected, should not attempt to grab or send color
    grabber.grab_thumbnail.assert_not_called()
    processor.process_frame.assert_not_called()
    assert ble.send_color.call_count == 0  # Not even exit cleanup since is_connected is False
    grabber.close.assert_called_once()


def test_exception_handling_in_loop():
    state = DummyState()
    state.active = True
    state.is_connected = True

    ble = MagicMock()
    ble.is_connected = True
    ble.connect = AsyncMock()
    ble.disconnect = AsyncMock(side_effect=RuntimeError("BLE disconnect error"))
    ble.send_color = AsyncMock(side_effect=RuntimeError("BLE write error"))

    grabber = MagicMock()
    grabber.grab_thumbnail.return_value = [(255, 255, 255)]
    grabber.close.side_effect = RuntimeError("Grabber close error")

    processor = MagicMock()
    processor.process_frame.return_value = (255, 255, 255)

    sleep_count = 0

    async def mock_sleep(delay):
        nonlocal sleep_count
        sleep_count += 1
        if sleep_count >= 2:
            state.should_exit = True

    with patch("asyncio.sleep", side_effect=mock_sleep):
        # Should not crash despite exceptions in send_color, disconnect, and close
        run_async(ambient_sync_loop(state, ble, grabber, processor, target_fps=100.0))

    assert grabber.close.called
    assert ble.disconnect.called


def test_main_wires_and_terminates():
    mock_state = DummyState()
    mock_ble = MagicMock()
    mock_grabber = MagicMock()
    mock_processor = MagicMock()
    mock_tray = MagicMock()

    created_thread = None

    class MockThread:
        def __init__(self, target=None, name=None, daemon=None):
            self.target = target
            self.name = name
            self.daemon = daemon
            self.started = False
            self.joined = False
            nonlocal created_thread
            created_thread = self

        def start(self):
            self.started = True

        def join(self, timeout=None):
            self.joined = True

    with patch("src.main.AppState", return_value=mock_state), \
         patch("src.main.BLEController", return_value=mock_ble), \
         patch("src.main.ScreenGrabber", return_value=mock_grabber), \
         patch("src.main.ColorProcessor", return_value=mock_processor), \
         patch("src.main.TrayApp", return_value=mock_tray), \
         patch("threading.Thread", side_effect=MockThread):

        # When tray.run is called, simulate tray closing
        def mock_tray_run():
            pass

        mock_tray.run.side_effect = mock_tray_run

        main()

        assert created_thread is not None
        assert created_thread.started is True
        assert created_thread.joined is True
        assert mock_tray.run.called
        assert mock_state.should_exit is True


def test_run_ambient_pyw():
    pyw_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "run_ambient.pyw")
    assert os.path.isfile(pyw_path)

    with open(pyw_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "from src.main import main" in content
    assert "main()" in content

    # Test executing run_ambient with mocked main
    with patch("src.main.main") as mock_main:
        with open(pyw_path, "r", encoding="utf-8") as f:
            code = compile(f.read(), "run_ambient.pyw", "exec")
            globs = {"__name__": "__main__", "__file__": pyw_path}
            exec(code, globs)
        mock_main.assert_called_once()


def test_start_ambient_bat():
    bat_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "start_ambient.bat")
    assert os.path.isfile(bat_path)

    with open(bat_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "@echo off" in content
    assert "start" in content
    assert "pythonw" in content
    assert "run_ambient.pyw" in content
