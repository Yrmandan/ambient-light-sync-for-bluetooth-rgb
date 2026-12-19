"""Unit tests for System Tray UI & App State."""

import threading
import time
from unittest.mock import MagicMock, patch
import pytest
from PIL import Image

from src.tray_app import AppState, create_icon, TrayApp


# ============================================================================
# AppState Tests
# ============================================================================

def test_app_state_defaults():
    """AppState initializes with expected default values."""
    state = AppState()
    assert state.active is True
    assert state.mode == "vibrant"
    assert state.brightness == 1.0
    assert state.is_connected is False
    assert state.should_exit is False
    assert state.request_reconnect is False


def test_app_state_custom_initialization():
    """AppState accepts custom initial values."""
    state = AppState(
        active=False,
        mode="cinema",
        brightness=0.5,
        is_connected=True,
        should_exit=True,
        request_reconnect=True,
    )
    assert state.active is False
    assert state.mode == "cinema"
    assert state.brightness == 0.5
    assert state.is_connected is True
    assert state.should_exit is True
    assert state.request_reconnect is True


def test_app_state_mutations():
    """AppState properties can be mutated safely."""
    state = AppState()

    state.active = False
    assert state.active is False

    state.mode = "balanced"
    assert state.mode == "balanced"

    state.mode = "CINEMA"
    assert state.mode == "cinema"

    state.brightness = 0.75
    assert state.brightness == 0.75

    state.is_connected = True
    assert state.is_connected is True

    state.should_exit = True
    assert state.should_exit is True

    state.request_reconnect = True
    assert state.request_reconnect is True


def test_app_state_thread_safety():
    """AppState handles heavy concurrent reads and writes across threads."""
    state = AppState()
    num_threads = 8
    iterations_per_thread = 500
    errors = []

    def worker(worker_id: int):
        try:
            modes = ["vibrant", "balanced", "cinema"]
            brightness_levels = [1.0, 0.75, 0.5, 0.25]
            for i in range(iterations_per_thread):
                # Mutate
                state.active = (i % 2 == 0)
                state.mode = modes[(i + worker_id) % len(modes)]
                state.brightness = brightness_levels[(i + worker_id) % len(brightness_levels)]
                state.is_connected = (i % 3 == 0)
                state.request_reconnect = (i % 5 == 0)
                state.should_exit = False

                # Read
                _ = state.active
                _ = state.mode
                _ = state.brightness
                _ = state.is_connected
                _ = state.request_reconnect
                _ = state.should_exit
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)
        assert not t.is_alive(), "Worker thread timed out"

    assert len(errors) == 0, f"Thread errors encountered: {errors}"
    assert state.mode in ["vibrant", "balanced", "cinema"]
    assert state.brightness in [1.0, 0.75, 0.5, 0.25]


# ============================================================================
# create_icon Tests
# ============================================================================

def test_create_icon_defaults():
    """create_icon produces a 64x64 RGBA image with valid colors."""
    img = create_icon()
    assert isinstance(img, Image.Image)
    assert img.size == (64, 64)
    assert img.mode == "RGBA"

    # Ensure image contains non-transparent pixels
    extrema = img.getextrema()
    # Alpha channel extrema should have max > 0
    assert extrema[3][1] > 0


def test_create_icon_custom_params():
    """create_icon handles custom dimensions and RGB colors."""
    color = (0, 128, 255)
    size = (32, 32)
    img = create_icon(color=color, size=size)
    assert isinstance(img, Image.Image)
    assert img.size == size
    assert img.mode == "RGBA"

    # Center pixel should have non-zero alpha and color components
    center_pixel = img.getpixel((16, 16))
    assert center_pixel[3] > 0


def test_create_icon_boundary_colors():
    """create_icon handles black, white, and out-of-bound colors cleanly."""
    img_black = create_icon(color=(0, 0, 0))
    assert img_black.size == (64, 64)

    img_white = create_icon(color=(255, 255, 255))
    assert img_white.size == (64, 64)

    # Clamping out-of-range colors
    img_clamped = create_icon(color=(-50, 300, 128))
    assert img_clamped.size == (64, 64)


def test_tray_app_create_icon_access():
    """create_icon is accessible on TrayApp class and instance."""
    img_cls = TrayApp.create_icon((120, 100, 80))
    assert isinstance(img_cls, Image.Image)

    state = AppState()
    app = TrayApp(state)
    img_inst = app.create_icon((120, 100, 80))
    assert isinstance(img_inst, Image.Image)


# ============================================================================
# TrayApp Tests
# ============================================================================

def _find_menu_item(menu, title_substring: str):
    """Helper to locate a menu item by substring match on text."""
    for item in menu.items:
        text = item.text
        if callable(text):
            text = text(item)
        if title_substring.lower() in str(text).lower():
            return item
    return None


def test_tray_app_initialization():
    """TrayApp creates pystray icon with proper attributes and menu."""
    state = AppState()
    exit_mock = MagicMock()
    app = TrayApp(state, on_exit_callback=exit_mock)

    assert app.state is state
    assert app.on_exit_callback is exit_mock
    assert app.icon is not None
    assert app.icon.name.startswith("DeskSync")
    assert app.icon.title == "DeskSync"
    assert app.icon.menu is not None


def test_tray_app_status_item_dynamic_display():
    """Status menu item dynamically reflects connected/disconnected state."""
    state = AppState()
    app = TrayApp(state)

    status_item = _find_menu_item(app.icon.menu, "Status")
    assert status_item is not None
    assert status_item.enabled is False

    # Default is disconnected
    assert "Disconnected" in status_item.text

    # Set connected
    state.is_connected = True
    assert "Connected" in status_item.text

    # Back to disconnected
    state.is_connected = False
    assert "Disconnected" in status_item.text


def test_tray_app_update_menu_call():
    """update_menu calls icon.update_menu safely."""
    state = AppState()
    app = TrayApp(state)
    app.icon.update_menu = MagicMock()
    app.update_menu()
    app.icon.update_menu.assert_called_once()


def test_tray_app_active_syncing_toggle():
    """Clicking 'Active / Syncing' toggles state.active."""
    state = AppState()
    app = TrayApp(state)

    active_item = _find_menu_item(app.icon.menu, "Active")
    assert active_item is not None
    assert active_item.checked is True

    # Simulate click on the menu item
    active_item(app.icon)
    assert state.active is False
    assert active_item.checked is False

    # Simulate another click
    active_item(app.icon)
    assert state.active is True
    assert active_item.checked is True


def test_tray_app_mode_submenu_and_actions():
    """Mode submenu allows switching between Vibrant, Balanced, Cinema."""
    state = AppState()
    app = TrayApp(state)

    mode_parent = _find_menu_item(app.icon.menu, "Mode")
    assert mode_parent is not None
    assert mode_parent.submenu is not None

    vibrant_item = _find_menu_item(mode_parent.submenu, "Vibrant")
    balanced_item = _find_menu_item(mode_parent.submenu, "Balanced")
    cinema_item = _find_menu_item(mode_parent.submenu, "Cinema")

    assert vibrant_item is not None
    assert balanced_item is not None
    assert cinema_item is not None

    # Initial state is vibrant
    assert vibrant_item.checked is True
    assert balanced_item.checked is False
    assert cinema_item.checked is False

    # Switch to Balanced
    balanced_item(app.icon)
    assert state.mode == "balanced"
    assert vibrant_item.checked is False
    assert balanced_item.checked is True
    assert cinema_item.checked is False

    # Switch to Cinema
    cinema_item(app.icon)
    assert state.mode == "cinema"
    assert vibrant_item.checked is False
    assert balanced_item.checked is False
    assert cinema_item.checked is True

    # Switch back to Vibrant
    vibrant_item(app.icon)
    assert state.mode == "vibrant"
    assert vibrant_item.checked is True
    assert balanced_item.checked is False
    assert cinema_item.checked is False


def test_tray_app_brightness_submenu_and_actions():
    """Brightness submenu allows switching between 100%, 75%, 50%, 25%."""
    state = AppState()
    app = TrayApp(state)

    bright_parent = _find_menu_item(app.icon.menu, "Brightness")
    assert bright_parent is not None
    assert bright_parent.submenu is not None

    b100 = _find_menu_item(bright_parent.submenu, "100")
    b75 = _find_menu_item(bright_parent.submenu, "75")
    b50 = _find_menu_item(bright_parent.submenu, "50")
    b25 = _find_menu_item(bright_parent.submenu, "25")

    assert b100 is not None
    assert b75 is not None
    assert b50 is not None
    assert b25 is not None

    # Initial state is 100%
    assert b100.checked is True
    assert b75.checked is False
    assert b50.checked is False
    assert b25.checked is False

    # Switch to 50%
    b50(app.icon)
    assert state.brightness == 0.5
    assert b100.checked is False
    assert b50.checked is True

    # Switch to 25%
    b25(app.icon)
    assert state.brightness == 0.25
    assert b25.checked is True
    assert b50.checked is False

    # Switch to 75%
    b75(app.icon)
    assert state.brightness == 0.75
    assert b75.checked is True

    # Switch to 100%
    b100(app.icon)
    assert state.brightness == 1.0
    assert b100.checked is True


def test_tray_app_reconnect_action():
    """Clicking 'Reconnect Now' sets state.request_reconnect = True."""
    state = AppState()
    app = TrayApp(state)

    reconnect_item = _find_menu_item(app.icon.menu, "Reconnect")
    assert reconnect_item is not None
    assert state.request_reconnect is False

    reconnect_item(app.icon)
    assert state.request_reconnect is True


def test_tray_app_exit_action():
    """Clicking 'Exit' sets should_exit, calls on_exit_callback, and stops icon."""
    state = AppState()
    exit_mock = MagicMock()
    app = TrayApp(state, on_exit_callback=exit_mock)

    stop_mock = MagicMock()
    app.icon.stop = stop_mock

    exit_item = _find_menu_item(app.icon.menu, "Exit")
    assert exit_item is not None
    assert state.should_exit is False

    exit_item(app.icon)
    assert state.should_exit is True
    exit_mock.assert_called_once()
    stop_mock.assert_called_once()


def test_tray_app_exit_without_callback():
    """Clicking 'Exit' when on_exit_callback is None sets should_exit and stops icon."""
    state = AppState()
    app = TrayApp(state, on_exit_callback=None)

    stop_mock = MagicMock()
    app.icon.stop = stop_mock

    exit_item = _find_menu_item(app.icon.menu, "Exit")
    exit_item(app.icon)

    assert state.should_exit is True
    stop_mock.assert_called_once()


def test_tray_app_exit_handles_callback_exception():
    """Exit still stops icon and sets should_exit if callback raises."""
    state = AppState()
    failing_callback = MagicMock(side_effect=RuntimeError("callback failure"))
    app = TrayApp(state, on_exit_callback=failing_callback)

    stop_mock = MagicMock()
    app.icon.stop = stop_mock

    exit_item = _find_menu_item(app.icon.menu, "Exit")
    exit_item(app.icon)

    assert state.should_exit is True
    failing_callback.assert_called_once()
    stop_mock.assert_called_once()


def test_tray_app_update_icon():
    """update_icon updates the icon attribute on pystray.Icon."""
    state = AppState()
    app = TrayApp(state)

    old_icon = app.icon.icon
    app.update_icon((0, 255, 0))
    new_icon = app.icon.icon

    assert new_icon is not old_icon
    assert isinstance(new_icon, Image.Image)


def test_tray_app_run_and_stop():
    """run() calls icon.run() and stop() calls icon.stop()."""
    state = AppState()
    app = TrayApp(state)

    run_mock = MagicMock()
    stop_mock = MagicMock()
    app.icon.run = run_mock
    app.icon.stop = stop_mock

    app.run()
    run_mock.assert_called_once()

    app.stop()
    stop_mock.assert_called_once()


def test_tray_app_fps_mode_selection():
    """Verify selecting Capture Rate options updates state.fps_mode."""
    state = AppState()
    app = TrayApp(state)

    rate_parent = _find_menu_item(app.icon.menu, "Capture Rate")
    assert rate_parent is not None
    assert rate_parent.submenu is not None

    q15 = _find_menu_item(rate_parent.submenu, "Quality")
    p5 = _find_menu_item(rate_parent.submenu, "Performance")
    assert q15 is not None
    assert p5 is not None

    # Default is performance
    assert state.fps_mode == "performance"
    assert p5.checked is True

    # Switch to quality
    q15(app.icon)
    assert state.fps_mode == "quality"
    assert q15.checked is True


def test_tray_app_lighting_source_selection():
    """Verify selecting Lighting Source updates sync_mode and static_color."""
    state = AppState()
    app = TrayApp(state)

    source_parent = _find_menu_item(app.icon.menu, "Lighting Source")
    assert source_parent is not None
    assert source_parent.submenu is not None

    static_parent = _find_menu_item(source_parent.submenu, "Static Color")
    assert static_parent is not None
    assert static_parent.submenu is not None

    red_item = _find_menu_item(static_parent.submenu, "Red")
    assert red_item is not None

    red_item(app.icon)
    assert state.sync_mode == "static"
    assert state.static_color == (255, 0, 0)
    assert state.active is True


def test_app_state_effect_speed():
    """Verify effect_speed property in AppState."""
    state = AppState()
    assert state.effect_speed == 1.0

    state.effect_speed = 2.5
    assert state.effect_speed == 2.5

    # Clamping
    state.effect_speed = 0.01
    assert state.effect_speed == 0.1
    state.effect_speed = 99.0
    assert state.effect_speed == 10.0


def test_tray_app_open_control_panel():
    """Verify Open Control Panel menu item exists and invokes ControlPanel."""
    state = AppState()
    app = TrayApp(state)

    cp_item = _find_menu_item(app.icon.menu, "Open Control Panel...")
    assert cp_item is not None

    with patch("src.control_panel.ControlPanel.open_panel") as mock_open:
        cp_item(app.icon)
        mock_open.assert_called_once_with(state)


def test_tray_app_extended_effects():
    """Verify Candle, Police, and Party effect menu items."""
    state = AppState()
    app = TrayApp(state)

    source_parent = _find_menu_item(app.icon.menu, "Lighting Source")
    effects_parent = _find_menu_item(source_parent.submenu, "Effects")

    candle_item = _find_menu_item(effects_parent.submenu, "Candle / Flame Flicker")
    police_item = _find_menu_item(effects_parent.submenu, "Police Pursuit")
    party_item = _find_menu_item(effects_parent.submenu, "Party Lights")

    assert candle_item is not None
    assert police_item is not None
    assert party_item is not None

    candle_item(app.icon)
    assert state.sync_mode == "candle"

    police_item(app.icon)
    assert state.sync_mode == "police"

    party_item(app.icon)
    assert state.sync_mode == "party"


def test_tray_app_effect_speed_selection():
    """Verify Effect Speed submenu updates state.effect_speed."""
    state = AppState()
    app = TrayApp(state)

    source_parent = _find_menu_item(app.icon.menu, "Lighting Source")
    effects_parent = _find_menu_item(source_parent.submenu, "Effects")
    speed_parent = _find_menu_item(effects_parent.submenu, "Effect Speed")
    assert speed_parent is not None

    hyper_item = _find_menu_item(speed_parent.submenu, "Hyper (2.5x)")
    assert hyper_item is not None

    hyper_item(app.icon)
    assert state.effect_speed == 2.5



def test_tray_app_display_and_update_menu():
    """Verify Display / Screen submenu and Check for Updates menu item exist."""
    state = AppState()
    fake_monitors = [(0, "All Displays (Combined)"), (1, "Display 1 - Primary"), (2, "Display 2")]
    with patch("src.screen_grabber.get_monitors", return_value=fake_monitors):
        app = TrayApp(state)
        display_parent = _find_menu_item(app.icon.menu, "Display / Screen")
        assert display_parent is not None
        d2_item = _find_menu_item(display_parent.submenu, "Display 2")
        assert d2_item is not None
        d2_item(app.icon)
        assert state.monitor_index == 2

        update_item = _find_menu_item(app.icon.menu, "Check for Updates")
        assert update_item is not None
