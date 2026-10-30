"""Main coordinator and orchestrator for the Bluetooth RGB Ambient Screen Sync app.

Coordinates display capture, color processing, BLE communication, and system tray UI.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.ble_controller import BLEController
    from src.color_processor import ColorProcessor
    from src.screen_grabber import ScreenGrabber
    from src.tray_app import AppState, TrayApp

try:
    from src.ble_controller import BLEController
except ImportError:  # pragma: no cover
    BLEController = None  # type: ignore

try:
    from src.screen_grabber import ScreenGrabber, ensure_default_desktop
except ImportError:  # pragma: no cover
    ScreenGrabber = None  # type: ignore
    def ensure_default_desktop(): pass

try:
    from src.color_processor import ColorProcessor
except ImportError:  # pragma: no cover
    ColorProcessor = None  # type: ignore

try:
    from src.tray_app import AppState, TrayApp
except ImportError:  # pragma: no cover
    AppState = None  # type: ignore
    TrayApp = None  # type: ignore

logger = logging.getLogger(__name__)


async def ambient_sync_loop(
    state: AppState,
    ble: BLEController,
    grabber: ScreenGrabber,
    processor: ColorProcessor,
    target_fps: float = 8.0,
    reconnect_interval: float = 3.0,
    on_state_change: Optional[Callable[[], None]] = None,
) -> None:
    """Core background async loop that coordinates screen capture, color processing, and BLE updates.

    Args:
        state: Shared AppState holding sync controls and status flags.
        ble: BLEController instance managing communication with the LED strip.
        grabber: ScreenGrabber instance capturing desktop thumbnails.
        processor: ColorProcessor instance calculating smoothed RGB values.
        target_fps: Target update rate in Hz (default ~15.0).
        reconnect_interval: Minimum seconds between automatic BLE reconnection attempts.
        on_state_change: Optional callback invoked when connection state changes.
    """
    frame_duration = 1.0 / target_fps if target_fps > 0 else 0.05
    last_reconnect_attempt = 0.0
    turned_off = False
    last_connected_status: Optional[bool] = None

    def notify_status() -> None:
        nonlocal last_connected_status
        if state.is_connected != last_connected_status:
            last_connected_status = state.is_connected
            if on_state_change is not None:
                try:
                    on_state_change()
                except Exception:
                    pass

    try:
        while not state.should_exit:
            loop_start = time.monotonic()

            # Handle user requested reconnect from tray
            if getattr(state, "request_reconnect", False):
                state.request_reconnect = False
                last_reconnect_attempt = time.monotonic()
                try:
                    await ble.connect()
                except Exception as e:
                    logger.warning("BLE connection request failed: %s", e)
                state.is_connected = bool(ble.is_connected)
                notify_status()

            # Sync connection state
            state.is_connected = bool(ble.is_connected)
            notify_status()

            if not ble.is_connected:
                now = time.monotonic()
                if now - last_reconnect_attempt >= reconnect_interval:
                    last_reconnect_attempt = now
                    try:
                        await ble.connect()
                    except Exception as e:
                        logger.warning("Periodic BLE reconnect failed: %s", e)
                    state.is_connected = bool(ble.is_connected)
                    notify_status()

                await asyncio.sleep(frame_duration)
                continue

            # Light strip is connected
            if state.active:
                turned_off = False
                try:
                    pixels = grabber.grab_thumbnail()
                    r, g, b = processor.process_frame(
                        pixels,
                        mode=state.mode,
                        brightness=state.brightness,
                    )
                    order = getattr(state, "color_order", "RGB").upper()
                    if order == "BGR":
                        r, g, b = b, g, r
                    elif order == "GRB":
                        r, g, b = g, r, b
                    elif order == "RBG":
                        r, g, b = r, b, g
                    await ble.send_color(r, g, b)
                except Exception as e:
                    logger.warning("Error during active sync cycle: %s", e)
                state.is_connected = bool(ble.is_connected)
            else:
                # Inactive / Paused: turn off strip once while paused
                if not turned_off:
                    try:
                        await ble.send_color(0, 0, 0)
                    except Exception as e:
                        logger.warning("Error turning off strip in inactive state: %s", e)
                    turned_off = True

            elapsed = time.monotonic() - loop_start
            delay = max(0.0, frame_duration - elapsed)
            await asyncio.sleep(delay)

    finally:
        # Exit cleanup: send off color and disconnect if connected, and release grabber
        try:
            if ble.is_connected:
                try:
                    await ble.send_color(0, 0, 0)
                except Exception as e:
                    logger.warning("Error sending off signal during shutdown: %s", e)
                try:
                    await ble.disconnect()
                except Exception as e:
                    logger.warning("Error disconnecting BLE during shutdown: %s", e)
        except Exception as e:
            logger.warning("Error during BLE cleanup: %s", e)

        try:
            grabber.close()
        except Exception as e:
            logger.warning("Error closing ScreenGrabber: %s", e)


def main() -> None:
    """Main entrypoint for the ambient screen sync desktop application.

    Initializes AppState, BLEController, ScreenGrabber, ColorProcessor,
    starts the background asyncio sync loop, and runs the TrayApp UI on the main thread.
    """
    global BLEController, ScreenGrabber, ColorProcessor, AppState, TrayApp, ensure_default_desktop
    if BLEController is None:
        from src.ble_controller import BLEController
    if ScreenGrabber is None:
        from src.screen_grabber import ScreenGrabber, ensure_default_desktop
    if ColorProcessor is None:
        from src.color_processor import ColorProcessor
    if AppState is None or TrayApp is None:
        from src.tray_app import AppState, TrayApp

    ensure_default_desktop()
    state = AppState()
    ble = BLEController()
    processor = ColorProcessor(alpha=0.70)

    def on_tray_exit() -> None:
        state.should_exit = True

    tray_app = TrayApp(state, on_exit_callback=on_tray_exit)

    def run_worker() -> None:
        ensure_default_desktop()
        grabber = ScreenGrabber()
        asyncio.run(
            ambient_sync_loop(
                state,
                ble,
                grabber,
                processor,
                on_state_change=tray_app.update_menu,
            )
        )

    worker_thread = threading.Thread(
        target=run_worker,
        name="AmbientSyncWorker",
        daemon=True,
    )
    worker_thread.start()

    try:
        tray_app.run()
    finally:
        state.should_exit = True
        worker_thread.join(timeout=5.0)


if __name__ == "__main__":
    main()
