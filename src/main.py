"""Main coordinator and orchestrator for the Bluetooth RGB Ambient Screen Sync app.

Coordinates display capture, color processing, BLE communication, and system tray UI.
"""

from __future__ import annotations

import asyncio
import colorsys
import logging
import math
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


def boost_process_priority() -> None:
    """Elevate process priority and disable Windows 11 EcoQoS Power Throttling."""
    import sys
    if sys.platform == "win32":
        try:
            import ctypes
            import ctypes.wintypes
            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            h_proc = kernel32.GetCurrentProcess()

            # Set HIGH_PRIORITY_CLASS (0x0080) so screen grab and BLE are never starved by games
            kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.wintypes.DWORD]
            kernel32.SetPriorityClass.restype = ctypes.wintypes.BOOL
            kernel32.SetPriorityClass(h_proc, 0x0080)

            # Disable Windows 11 EcoQoS / Power Throttling
            class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
                _fields_ = [
                    ("Version", ctypes.wintypes.DWORD),
                    ("ControlMask", ctypes.wintypes.DWORD),
                    ("StateMask", ctypes.wintypes.DWORD),
                ]
            kernel32.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.wintypes.DWORD]
            kernel32.SetProcessInformation.restype = ctypes.wintypes.BOOL
            throttling = PROCESS_POWER_THROTTLING_STATE(1, 0x1, 0)
            kernel32.SetProcessInformation(h_proc, 4, ctypes.byref(throttling), ctypes.sizeof(throttling))
        except Exception:
            pass


async def ambient_sync_loop(
    state: AppState,
    ble: BLEController,
    grabber: ScreenGrabber,
    processor: ColorProcessor,
    target_fps: float = 25.0,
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
    frame_duration = 1.0 / target_fps if target_fps > 0 else 0.04
    grab_interval = 0.12 if target_fps <= 30.0 else frame_duration
    last_grab_time = 0.0
    current_color: Optional[tuple[float, float, float]] = None
    target_color: tuple[float, float, float] = (0.0, 0.0, 0.0)
    last_sent_color: Optional[tuple[int, int, int]] = None
    last_sent_time = 0.0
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
                    now = time.monotonic()
                    sync_mode = getattr(state, "sync_mode", "screen").lower()
                    speed = getattr(state, "effect_speed", 1.0)
                    if sync_mode == "static":
                        sc = getattr(state, "static_color", (255, 255, 255))
                        b = state.brightness
                        target_color = (float(sc[0]) * b, float(sc[1]) * b, float(sc[2]) * b)
                        step = 1.0  # Instant response on hover / color picking
                    elif sync_mode == "cycle":
                        hue = (time.monotonic() * speed / 5.0) % 1.0
                        r_c, g_c, b_c = colorsys.hsv_to_rgb(hue, 1.0, state.brightness)
                        target_color = (r_c * 255.0, g_c * 255.0, b_c * 255.0)
                        step = 0.65
                    elif sync_mode == "strobe":
                        on = int(time.monotonic() * 6.0 * speed) % 2 == 0
                        sc = getattr(state, "static_color", (255, 255, 255))
                        b = state.brightness
                        target_color = (float(sc[0]) * b, float(sc[1]) * b, float(sc[2]) * b) if on else (0.0, 0.0, 0.0)
                        step = 1.0
                    elif sync_mode == "pulse":
                        phase = (math.sin(time.monotonic() * 2.5 * speed) + 1.0) / 2.0
                        factor = (0.10 + 0.90 * (phase ** 1.5)) * state.brightness
                        sc = getattr(state, "static_color", (255, 255, 255))
                        target_color = (float(sc[0]) * factor, float(sc[1]) * factor, float(sc[2]) * factor)
                        step = 0.65
                    elif sync_mode == "candle":
                        t = time.monotonic() * speed
                        flicker = 0.70 + 0.15 * math.sin(t * 7.3) + 0.10 * math.sin(t * 13.7) + 0.05 * math.sin(t * 29.1)
                        flicker = max(0.35, min(1.0, flicker)) * state.brightness
                        target_color = (255.0 * flicker, 115.0 * flicker, 15.0 * flicker)
                        step = 0.85
                    elif sync_mode == "police":
                        cycle_pos = (time.monotonic() * 3.5 * speed) % 2.0
                        b = state.brightness * 255.0
                        if cycle_pos < 1.0:
                            sub = int(cycle_pos * 8) % 2
                            target_color = (b, 0.0, 0.0) if sub == 0 else (0.0, 0.0, 0.0)
                        else:
                            sub = int((cycle_pos - 1.0) * 8) % 2
                            target_color = (0.0, 0.0, b) if sub == 0 else (0.0, 0.0, 0.0)
                        step = 1.0
                    elif sync_mode == "party":
                        hue = (int(time.monotonic() * 3.0 * speed) * 0.14) % 1.0
                        r_c, g_c, b_c = colorsys.hsv_to_rgb(hue, 1.0, state.brightness)
                        target_color = (r_c * 255.0, g_c * 255.0, b_c * 255.0)
                        step = 0.90
                    else:
                        fps_mode = str(getattr(state, "fps_mode", "quality")).lower()
                        if fps_mode in ("30fps", "30", "quality"):
                            active_interval = 0.033  # ~30 FPS (Ultra-low latency gaming)
                            base_step = 0.80        # Instant 35-45ms response!
                        elif fps_mode in ("15fps", "15"):
                            active_interval = 0.066  # ~15 FPS (High Quality)
                            base_step = 0.70
                        elif fps_mode in ("10fps", "10", "balanced"):
                            active_interval = 0.100  # ~10 FPS (Balanced)
                            base_step = 0.65
                        elif fps_mode in ("5fps", "5", "performance"):
                            active_interval = 0.200  # ~5 FPS (Low CPU)
                            base_step = 0.85
                        elif fps_mode in ("1fps", "1", "eco"):
                            active_interval = 1.000  # ~1 FPS (Eco / Minimal CPU)
                            base_step = 0.95
                        else:
                            active_interval = 0.033
                            base_step = 0.80

                        curr_interval = 0.0 if target_fps > 30.0 else min(active_interval, grab_interval)
                        if (now - last_grab_time) >= curr_interval:
                            last_grab_time = now
                            pixels = grabber.grab_thumbnail()
                            tr, tg, tb = processor.process_frame(
                                pixels,
                                mode=state.mode,
                                brightness=state.brightness,
                            )
                            target_color = (float(tr), float(tg), float(tb))

                        if current_color is None:
                            current_color = target_color

                        # Adaptive smoothing: smooth subtle shifts, accelerate large scene cuts
                        delta = max(
                            abs(target_color[0] - current_color[0]),
                            abs(target_color[1] - current_color[1]),
                            abs(target_color[2] - current_color[2]),
                        )
                        if delta < 1.0:
                            # Deadband: prevent micro-flicker on near-static screens
                            step = 1.0
                            target_color = current_color
                        elif delta > 40.0:
                            # Accelerate on scene changes/flashes so latency stays near 0
                            step = min(0.95, base_step + (delta - 40.0) / 120.0)
                        else:
                            step = base_step

                    if current_color is None:
                        current_color = target_color

                    if current_color is not None:
                        cr = current_color[0] + (target_color[0] - current_color[0]) * step
                        cg = current_color[1] + (target_color[1] - current_color[1]) * step
                        cb = current_color[2] + (target_color[2] - current_color[2]) * step
                        current_color = (cr, cg, cb)

                        out_r = int(round(cr))
                        out_g = int(round(cg))
                        out_b = int(round(cb))

                        # Apply hardware color calibration to balance physical LED lumens
                        if getattr(state, "color_calibration", False):
                            from src.color_processor import calibrate_hardware_color
                            gg = getattr(state, "calibration_green_gain", 0.232)
                            bg = getattr(state, "calibration_blue_gain", 0.355)
                            out_r, out_g, out_b = calibrate_hardware_color(out_r, out_g, out_b, green_gain=gg, blue_gain=bg)

                        order = getattr(state, "color_order", "RGB").upper()
                        if order == "BGR":
                            out_r, out_g, out_b = out_b, out_g, out_r
                        elif order == "GRB":
                            out_r, out_g, out_b = out_g, out_r, out_b
                        elif order == "RBG":
                            out_r, out_g, out_b = out_r, out_b, out_g
                        elif order == "BRG":
                            out_r, out_g, out_b = out_b, out_r, out_g
                        elif order == "GBR":
                            out_r, out_g, out_b = out_g, out_b, out_r

                        if (out_r, out_g, out_b) != last_sent_color or (now - last_sent_time) >= 1.5:
                            last_sent_color = (out_r, out_g, out_b)
                            last_sent_time = now
                            await ble.send_color(out_r, out_g, out_b)
                except Exception as e:
                    logger.warning("Error during active sync cycle: %s", e)
                state.is_connected = bool(ble.is_connected)
            else:
                current_color = None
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
    boost_process_priority()
    state = AppState(fps_mode="quality")
    ble = BLEController()
    processor = ColorProcessor(alpha=0.85)

    def on_tray_exit() -> None:
        state.should_exit = True

    tray_app = TrayApp(state, on_exit_callback=on_tray_exit)

    def run_worker() -> None:
        ensure_default_desktop()
        boost_process_priority()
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
