"""System Tray Application and App State management for Ambient Screen Sync."""

from __future__ import annotations

import threading
import uuid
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
        color_order: str = "BGR",
    ) -> None:
        self._lock = threading.Lock()
        self._active: bool = bool(active)
        self._mode: str = str(mode).strip().lower()
        self._brightness: float = float(brightness)
        self._is_connected: bool = bool(is_connected)
        self._should_exit: bool = bool(should_exit)
        self._request_reconnect: bool = bool(request_reconnect)
        self._color_order: str = str(color_order).upper().strip()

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
        self.icon = self._build_icon()

    def _build_icon(self) -> pystray.Icon:
        menu = pystray.Menu(
            pystray.MenuItem(
                lambda it: f"Status: {'Connected' if self.state.is_connected else 'Disconnected'}",
                action=None,
                enabled=False,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Active / Syncing",
                self._on_toggle_active,
                checked=lambda it: self.state.active,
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
                ),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Reconnect Now",
                self._on_reconnect,
            ),
            pystray.MenuItem(
                "Exit",
                self._on_exit,
            ),
        )

        return pystray.Icon(
            name=f"LotusAmbientSync_{uuid.uuid4().hex}",
            icon=create_icon(),
            title="Lotus Ambient Sync",
            menu=menu,
        )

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
