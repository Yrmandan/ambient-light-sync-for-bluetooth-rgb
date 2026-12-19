"""System Tray Application and App State management for Ambient Screen Sync."""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import uuid
import webbrowser
from typing import Any, Callable, Optional
from PIL import Image, ImageDraw
import pystray


class AppState:
    """Thread-safe state container for ambient screen sync."""

    def __init__(
        self,
        active: bool = True,
        mode: str = "vibrant",
        brightness: float = 1.0,
        is_connected: bool = False,
        should_exit: bool = False,
        request_reconnect: bool = False,
        color_order: str = "RGB",
        fps_mode: str = "performance",
        sync_mode: str = "screen",
        static_color: tuple[int, int, int] = (255, 255, 255),
        effect_speed: float = 1.0,
        color_calibration: bool = True,
        calibration_green_gain: float = 0.232,
        calibration_blue_gain: float = 0.355,
        monitor_index: int = 1,
    ) -> None:
        self._lock = threading.Lock()
        self._active: bool = bool(active)
        self._mode: str = str(mode).strip().lower()
        self._brightness: float = float(brightness)
        self._is_connected: bool = bool(is_connected)
        self._should_exit: bool = bool(should_exit)
        self._request_reconnect: bool = bool(request_reconnect)
        self._color_order: str = str(color_order).upper().strip()
        self._fps_mode: str = str(fps_mode).lower().strip()
        self._sync_mode: str = str(sync_mode).lower().strip()
        self._static_color: tuple[int, int, int] = tuple(int(c) for c in static_color[:3])
        self._effect_speed: float = float(effect_speed)
        self._color_calibration: bool = bool(color_calibration)
        self._calibration_green_gain: float = float(calibration_green_gain)
        self._calibration_blue_gain: float = float(calibration_blue_gain)
        self._monitor_index: int = int(monitor_index)

    @property
    def monitor_index(self) -> int:
        with self._lock:
            return self._monitor_index

    @monitor_index.setter
    def monitor_index(self, value: int) -> None:
        with self._lock:
            self._monitor_index = max(0, int(value))

    @property
    def color_calibration(self) -> bool:
        with self._lock:
            return self._color_calibration

    @color_calibration.setter
    def color_calibration(self, value: bool) -> None:
        with self._lock:
            self._color_calibration = bool(value)

    @property
    def calibration_green_gain(self) -> float:
        with self._lock:
            return self._calibration_green_gain

    @calibration_green_gain.setter
    def calibration_green_gain(self, value: float) -> None:
        with self._lock:
            self._calibration_green_gain = max(0.01, min(1.0, float(value)))

    @property
    def calibration_blue_gain(self) -> float:
        with self._lock:
            return self._calibration_blue_gain

    @calibration_blue_gain.setter
    def calibration_blue_gain(self, value: float) -> None:
        with self._lock:
            self._calibration_blue_gain = max(0.01, min(1.0, float(value)))

    @property
    def effect_speed(self) -> float:
        with self._lock:
            return self._effect_speed

    @effect_speed.setter
    def effect_speed(self, value: float) -> None:
        with self._lock:
            self._effect_speed = max(0.1, min(10.0, float(value)))

    @property
    def fps_mode(self) -> str:
        with self._lock:
            return self._fps_mode

    @fps_mode.setter
    def fps_mode(self, value: str) -> None:
        with self._lock:
            self._fps_mode = str(value).lower().strip()

    @property
    def sync_mode(self) -> str:
        with self._lock:
            return self._sync_mode

    @sync_mode.setter
    def sync_mode(self, value: str) -> None:
        with self._lock:
            self._sync_mode = str(value).lower().strip()

    @property
    def static_color(self) -> tuple[int, int, int]:
        with self._lock:
            return self._static_color

    @static_color.setter
    def static_color(self, value: tuple[int, int, int]) -> None:
        with self._lock:
            self._static_color = (int(value[0]), int(value[1]), int(value[2]))

    @property
    def color_order(self) -> str:
        with self._lock:
            return self._color_order

    @color_order.setter
    def color_order(self, value: str) -> None:
        with self._lock:
            self._color_order = str(value).upper().strip()

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    @active.setter
    def active(self, value: bool) -> None:
        with self._lock:
            self._active = bool(value)

    @property
    def mode(self) -> str:
        with self._lock:
            return self._mode

    @mode.setter
    def mode(self, value: str) -> None:
        with self._lock:
            self._mode = str(value).strip().lower()

    @property
    def brightness(self) -> float:
        with self._lock:
            return self._brightness

    @brightness.setter
    def brightness(self, value: float) -> None:
        with self._lock:
            self._brightness = float(value)

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._is_connected

    @is_connected.setter
    def is_connected(self, value: bool) -> None:
        with self._lock:
            self._is_connected = bool(value)

    @property
    def should_exit(self) -> bool:
        with self._lock:
            return self._should_exit

    @should_exit.setter
    def should_exit(self, value: bool) -> None:
        with self._lock:
            self._should_exit = bool(value)

    @property
    def request_reconnect(self) -> bool:
        with self._lock:
            return self._request_reconnect

    @request_reconnect.setter
    def request_reconnect(self, value: bool) -> None:
        with self._lock:
            self._request_reconnect = bool(value)


def create_icon(
    color: tuple[int, int, int] = (255, 200, 0),
    size: tuple[int, int] = (64, 64),
) -> Image.Image:
    """Generate a clean glowing bulb/orb tray icon.

    Args:
        color: (R, G, B) tuple representing icon color.
        size: (width, height) pixel dimensions of icon.

    Returns:
        RGBA PIL.Image.Image icon.
    """
    width, height = size
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    r = max(0, min(255, int(color[0])))
    g = max(0, min(255, int(color[1])))
    b = max(0, min(255, int(color[2])))

    padding = max(2, min(width, height) // 16)
    x0, y0 = padding, padding
    x1, y1 = width - padding, height - padding

    # Outer bulb / orb
    draw.ellipse(
        [x0, y0, x1, y1],
        fill=(r, g, b, 255),
        outline=(255, 255, 255, 200),
        width=max(1, min(width, height) // 16),
    )

    # Highlight glare
    hl_pad_x = padding + width // 5
    hl_pad_y = padding + height // 5
    hl_size = max(2, min(width, height) // 4)
    hl_r = min(255, r + 60)
    hl_g = min(255, g + 60)
    hl_b = min(255, b + 60)
    draw.ellipse(
        [hl_pad_x, hl_pad_y, hl_pad_x + hl_size, hl_pad_y + hl_size],
        fill=(hl_r, hl_g, hl_b, 200),
    )

    return image


class TrayApp:
    """Windows System Tray interface for Lotus Ambient Sync."""

    create_icon = staticmethod(create_icon)

    def __init__(
        self,
        state: AppState,
        on_exit_callback: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.state = state
        self.on_exit_callback = on_exit_callback
        self._bt_popup_open = False
        self._update_checking = False
        self.icon = self._build_icon()

    def _build_icon(self) -> pystray.Icon:
        menu = pystray.Menu(
            pystray.MenuItem(
                lambda it: f"Status: {'Connected' if self.state.is_connected else 'Disconnected'}",
                action=None,
                enabled=False,
            ),
            pystray.MenuItem(
                "Open Control Panel...",
                self._open_control_panel,
                default=True,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Active / Syncing",
                self._on_toggle_active,
                checked=lambda it: self.state.active,
            ),
            pystray.MenuItem(
                "Lighting Source",
                pystray.Menu(
                    pystray.MenuItem(
                        "Screen Sync (Ambilight)",
                        self._make_sync_mode_action("screen"),
                        checked=lambda it: self.state.sync_mode == "screen",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "Static Color",
                        pystray.Menu(
                            pystray.MenuItem(
                                "Open Color Palette Panel...",
                                self._open_control_panel,
                            ),
                            pystray.MenuItem(
                                "Pick Custom Color...",
                                self._open_color_picker,
                            ),
                            pystray.Menu.SEPARATOR,
                            pystray.MenuItem(
                                "Red",
                                self._make_static_color_action((255, 0, 0)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (255, 0, 0),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Green",
                                self._make_static_color_action((0, 255, 0)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (0, 255, 0),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Blue",
                                self._make_static_color_action((0, 0, 255)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (0, 0, 255),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Cyan",
                                self._make_static_color_action((0, 255, 255)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (0, 255, 255),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Yellow",
                                self._make_static_color_action((255, 230, 0)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (255, 230, 0),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Purple",
                                self._make_static_color_action((200, 0, 255)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (200, 0, 255),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Warm White",
                                self._make_static_color_action((255, 180, 100)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (255, 180, 100),
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Cool White",
                                self._make_static_color_action((255, 255, 255)),
                                checked=lambda it: self.state.sync_mode == "static" and self.state.static_color == (255, 255, 255),
                                radio=True,
                            ),
                        ),
                    ),
                    pystray.MenuItem(
                        "Effects",
                        pystray.Menu(
                            pystray.MenuItem(
                                "Rainbow Cycle",
                                self._make_sync_mode_action("cycle"),
                                checked=lambda it: self.state.sync_mode == "cycle",
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Pulse (Breathing)",
                                self._make_sync_mode_action("pulse"),
                                checked=lambda it: self.state.sync_mode == "pulse",
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Strobe (Flash)",
                                self._make_sync_mode_action("strobe"),
                                checked=lambda it: self.state.sync_mode == "strobe",
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Candle / Flame Flicker",
                                self._make_sync_mode_action("candle"),
                                checked=lambda it: self.state.sync_mode == "candle",
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Police Pursuit",
                                self._make_sync_mode_action("police"),
                                checked=lambda it: self.state.sync_mode == "police",
                                radio=True,
                            ),
                            pystray.MenuItem(
                                "Party Lights",
                                self._make_sync_mode_action("party"),
                                checked=lambda it: self.state.sync_mode == "party",
                                radio=True,
                            ),
                            pystray.Menu.SEPARATOR,
                            pystray.MenuItem(
                                "Effect Speed",
                                pystray.Menu(
                                    pystray.MenuItem(
                                        "Slow (0.5x)",
                                        self._make_speed_action(0.5),
                                        checked=lambda it: abs(getattr(self.state, "effect_speed", 1.0) - 0.5) < 1e-2,
                                        radio=True,
                                    ),
                                    pystray.MenuItem(
                                        "Normal (1.0x)",
                                        self._make_speed_action(1.0),
                                        checked=lambda it: abs(getattr(self.state, "effect_speed", 1.0) - 1.0) < 1e-2,
                                        radio=True,
                                    ),
                                    pystray.MenuItem(
                                        "Fast (1.5x)",
                                        self._make_speed_action(1.5),
                                        checked=lambda it: abs(getattr(self.state, "effect_speed", 1.0) - 1.5) < 1e-2,
                                        radio=True,
                                    ),
                                    pystray.MenuItem(
                                        "Hyper (2.5x)",
                                        self._make_speed_action(2.5),
                                        checked=lambda it: abs(getattr(self.state, "effect_speed", 1.0) - 2.5) < 1e-2,
                                        radio=True,
                                    ),
                                ),
                            ),
                        ),
                    ),
                ),
            ),
            pystray.MenuItem(
                "Display / Screen",
                pystray.Menu(self._build_display_menu_items),
            ),
            pystray.MenuItem(
                "Capture Rate",
                pystray.Menu(
                    pystray.MenuItem(
                        "Quality (30 FPS - Ultra Low Latency)",
                        self._make_fps_action("quality"),
                        checked=lambda it: self.state.fps_mode in ("quality", "30fps", "30"),
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "15 FPS (High Quality)",
                        self._make_fps_action("15fps"),
                        checked=lambda it: self.state.fps_mode in ("15fps", "15"),
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "Balanced (10 FPS)",
                        self._make_fps_action("balanced"),
                        checked=lambda it: self.state.fps_mode in ("balanced", "10fps", "10"),
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "Performance (5 FPS - Low CPU)",
                        self._make_fps_action("performance"),
                        checked=lambda it: self.state.fps_mode in ("performance", "5fps", "5"),
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "1 FPS (Eco / Idle)",
                        self._make_fps_action("1fps"),
                        checked=lambda it: self.state.fps_mode in ("1fps", "1", "eco"),
                        radio=True,
                    ),
                ),
            ),
            pystray.MenuItem(
                "Mode",
                pystray.Menu(
                    pystray.MenuItem(
                        "Vibrant",
                        self._make_mode_action("vibrant"),
                        checked=lambda it: self.state.mode == "vibrant",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "Balanced",
                        self._make_mode_action("balanced"),
                        checked=lambda it: self.state.mode == "balanced",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "Cinema",
                        self._make_mode_action("cinema"),
                        checked=lambda it: self.state.mode == "cinema",
                        radio=True,
                    ),
                ),
            ),
            pystray.MenuItem(
                "Brightness",
                pystray.Menu(
                    pystray.MenuItem(
                        "100%",
                        self._make_brightness_action(1.0),
                        checked=lambda it: abs(self.state.brightness - 1.0) < 1e-3,
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "75%",
                        self._make_brightness_action(0.75),
                        checked=lambda it: abs(self.state.brightness - 0.75) < 1e-3,
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "50%",
                        self._make_brightness_action(0.50),
                        checked=lambda it: abs(self.state.brightness - 0.50) < 1e-3,
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "25%",
                        self._make_brightness_action(0.25),
                        checked=lambda it: abs(self.state.brightness - 0.25) < 1e-3,
                        radio=True,
                    ),
                ),
            ),
            pystray.MenuItem(
                "Color Sequence",
                pystray.Menu(
                    pystray.MenuItem(
                        "BGR (Fix Red/Blue)",
                        self._make_order_action("BGR"),
                        checked=lambda it: self.state.color_order == "BGR",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "RGB (Standard)",
                        self._make_order_action("RGB"),
                        checked=lambda it: self.state.color_order == "RGB",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "GRB",
                        self._make_order_action("GRB"),
                        checked=lambda it: self.state.color_order == "GRB",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "RBG",
                        self._make_order_action("RBG"),
                        checked=lambda it: self.state.color_order == "RBG",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "BRG",
                        self._make_order_action("BRG"),
                        checked=lambda it: self.state.color_order == "BRG",
                        radio=True,
                    ),
                ),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Reconnect Now",
                self._on_reconnect,
            ),
            pystray.MenuItem(
                "Check for Updates...",
                self._on_check_updates,
            ),
            pystray.MenuItem(
                "Exit",
                self._on_exit,
            ),
        )

        return pystray.Icon(
            name=f"DeskSync_{uuid.uuid4().hex}",
            icon=create_icon(),
            title="DeskSync",
            menu=menu,
        )

    def _open_control_panel(self, icon=None, item=None) -> None:
        try:
            from src.control_panel import ControlPanel
            ControlPanel.open_panel(self.state)
        except Exception:
            pass

    def _make_speed_action(self, speed: float):
        def _action(icon=None, item=None):
            self.state.effect_speed = speed
        return _action

    def _on_toggle_active(self, icon=None, item=None) -> None:
        self.state.active = not self.state.active

    def _make_mode_action(self, mode: str):
        def _action(icon=None, item=None):
            self.state.mode = mode
        return _action

    def _make_brightness_action(self, brightness: float):
        def _action(icon=None, item=None):
            self.state.brightness = brightness
        return _action

    def _make_order_action(self, order: str):
        def _action(icon=None, item=None):
            self.state.color_order = order
        return _action

    def _make_fps_action(self, fps_mode: str):
        def _action(icon=None, item=None):
            self.state.fps_mode = fps_mode
        return _action

    def _make_sync_mode_action(self, sync_mode: str):
        def _action(icon=None, item=None):
            self.state.sync_mode = sync_mode
            self.state.active = True
        return _action

    def _make_static_color_action(self, color: tuple[int, int, int]):
        def _action(icon=None, item=None):
            self.state.static_color = color
            self.state.sync_mode = "static"
            self.state.active = True
        return _action

    def _open_color_picker(self, icon=None, item=None):
        def _pick():
            try:
                import tkinter as tk
                from tkinter import colorchooser
                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                curr = self.state.static_color
                hex_init = f"#{curr[0]:02x}{curr[1]:02x}{curr[2]:02x}"
                result = colorchooser.askcolor(title="Choose Light Strip Color", initialcolor=hex_init)
                root.destroy()
                if result and result[0]:
                    r, g, b = int(result[0][0]), int(result[0][1]), int(result[0][2])
                    self.state.static_color = (r, g, b)
                    self.state.sync_mode = "static"
                    self.state.active = True
            except Exception:
                pass
        threading.Thread(target=_pick, daemon=True).start()

    def _build_display_menu_items(self) -> list[pystray.MenuItem]:
        from src.screen_grabber import get_monitors
        items = []
        for idx, label in get_monitors():
            items.append(
                pystray.MenuItem(
                    label,
                    self._make_monitor_action(idx),
                    checked=lambda it, m_idx=idx: self.state.monitor_index == m_idx,
                    radio=True,
                )
            )
        return items

    def _make_monitor_action(self, monitor_index: int):
        def _action(icon=None, item=None):
            self.state.monitor_index = monitor_index
        return _action

    def _on_check_updates(self, icon=None, item=None) -> None:
        if self._update_checking:
            return
        self._update_checking = True

        def _check():
            try:
                import tkinter as tk
                from tkinter import messagebox
                from src.updater import APP_VERSION, check_for_updates, download_and_apply_update

                info = check_for_updates()
                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                if info is None:
                    messagebox.showinfo(
                        "DeskSync Updates",
                        f"You are running the latest version (v{APP_VERSION}).",
                        parent=root,
                    )
                    root.destroy()
                elif getattr(sys, "frozen", False):
                    proceed = messagebox.askyesno(
                        "DeskSync Update Available",
                        f"DeskSync {info['version']} is available (current: v{APP_VERSION}).\n\n"
                        "Download and install now? DeskSync will restart automatically.",
                        parent=root,
                    )
                    root.destroy()
                    if proceed:
                        download_and_apply_update(info["url"], info["name"], self._on_exit)
                else:
                    open_page = messagebox.askyesno(
                        "DeskSync Update Available",
                        f"DeskSync {info['version']} is available on GitHub (current: v{APP_VERSION}).\n\n"
                        "Open the release page in your browser?",
                        parent=root,
                    )
                    root.destroy()
                    if open_page and info.get("html_url"):
                        webbrowser.open(info["html_url"])
            except Exception as exc:
                try:
                    import tkinter as tk
                    from tkinter import messagebox
                    root = tk.Tk()
                    root.withdraw()
                    root.attributes("-topmost", True)
                    messagebox.showerror(
                        "DeskSync Update Error",
                        f"Could not check for updates:\n{exc}",
                        parent=root,
                    )
                    root.destroy()
                except Exception:
                    pass
            finally:
                self._update_checking = False

        threading.Thread(target=_check, daemon=True).start()

    def show_bluetooth_off_popup(self) -> None:
        """Show a one-shot popup prompting the user to turn on Bluetooth."""
        if self._bt_popup_open:
            return
        self._bt_popup_open = True

        def _prompt():
            try:
                import tkinter as tk
                from tkinter import messagebox
                from src.ble_controller import enable_bluetooth

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                turn_on = messagebox.askyesno(
                    "DeskSync — Bluetooth is Turned Off",
                    "Your PC's Bluetooth is currently turned off.\n"
                    "DeskSync needs Bluetooth to control your RGB light strip.\n\n"
                    "Turn on Bluetooth now?",
                    parent=root,
                )
                root.destroy()
                if turn_on:
                    turned_on = asyncio.run(enable_bluetooth())
                    if turned_on:
                        self.state.request_reconnect = True
                    elif sys.platform == "win32":
                        os.startfile("ms-settings:bluetooth")
            except Exception:
                pass
            finally:
                self._bt_popup_open = False

        threading.Thread(target=_prompt, daemon=True).start()

    def _on_reconnect(self, icon=None, item=None) -> None:
        self.state.request_reconnect = True

    def _on_exit(self, icon=None, item=None) -> None:
        self.state.should_exit = True
        if self.on_exit_callback is not None:
            try:
                self.on_exit_callback()
            except Exception:
                pass
        self.stop()

    def run(self) -> None:
        """Run the pystray main loop."""
        self.icon.run()

    def stop(self) -> None:
        """Stop the pystray main loop and remove icon."""
        self.icon.stop()

    def update_icon(self, color: tuple[int, int, int]) -> None:
        """Update system tray icon with current ambient color."""
        self.icon.icon = create_icon(color)

    def update_menu(self) -> None:
        """Update system tray menu to reflect dynamic state changes."""
        try:
            self.icon.update_menu()
        except Exception:
            pass
