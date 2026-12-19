"""Tests for ScreenGrabber module."""

from unittest.mock import MagicMock, patch
import pytest
from PIL import Image

from src.screen_grabber import ScreenGrabber


class FakeScreenShot:
    """Mock for mss screenshot object."""

    def __init__(self, width: int, height: int, bgra_bytes: bytes):
        self.size = (width, height)
        self.width = width
        self.height = height
        self.bgra = bgra_bytes


@pytest.fixture
def mock_mss():
    with patch("src.screen_grabber.mss.mss") as mock_mss_ctor:
        mock_instance = MagicMock()
        # Default mock monitors: [0] is all, [1] is primary
        mock_instance.monitors = [
            {"left": 0, "top": 0, "width": 3840, "height": 1080},
            {"left": 0, "top": 0, "width": 1920, "height": 1080},
            {"left": 1920, "top": 0, "width": 1920, "height": 1080},
        ]
        mock_mss_ctor.return_value = mock_instance
        yield mock_instance


def test_init_defaults(mock_mss):
    """Test ScreenGrabber initializes with default 32x18 and primary monitor."""
    grabber = ScreenGrabber()
    assert grabber.target_width == 32
    assert grabber.target_height == 18
    assert grabber.monitor == mock_mss.monitors[1]
    assert grabber.sct == mock_mss


def test_init_custom_dimensions(mock_mss):
    """Test ScreenGrabber initializes with custom width and height."""
    grabber = ScreenGrabber(target_width=64, target_height=36)
    assert grabber.target_width == 64
    assert grabber.target_height == 36


def test_init_single_monitor(mock_mss):
    """Test ScreenGrabber falls back to monitor[0] if only 1 monitor detected."""
    mock_mss.monitors = [{"left": 0, "top": 0, "width": 1920, "height": 1080}]
    grabber = ScreenGrabber()
    assert grabber.monitor == mock_mss.monitors[0]


def test_init_empty_monitors(mock_mss):
    """Test ScreenGrabber provides default monitor fallback if monitors list is empty."""
    mock_mss.monitors = []
    grabber = ScreenGrabber()
    assert grabber.monitor == {"left": 0, "top": 0, "width": 1920, "height": 1080}


def test_grab_thumbnail_returns_rgb_tuples(mock_mss):
    """Test grab_thumbnail returns list of (r, g, b) tuples of correct size and value."""
    # Create a 4x4 image in BGRA: B=10, G=20, R=30, A=255 -> RGB should be (30, 20, 10)
    width, height = 4, 4
    pixel_bgra = bytes([10, 20, 30, 255])
    raw_data = pixel_bgra * (width * height)
    mock_mss.grab.return_value = FakeScreenShot(width, height, raw_data)

    grabber = ScreenGrabber(target_width=2, target_height=2)
    pixels = grabber.grab_thumbnail()

    # Should call grab with the monitor
    mock_mss.grab.assert_called_once_with(grabber.monitor)

    # Output dimensions: 2 * 2 = 4 pixels
    assert len(pixels) == 4
    for px in pixels:
        assert isinstance(px, tuple)
        assert len(px) == 3
        # Should match RGB (30, 20, 10)
        assert px == (30, 20, 10)


def test_grab_thumbnail_default_dimensions(mock_mss):
    """Test grab_thumbnail with default dimensions returns 32*18=576 pixels."""
    width, height = 32, 18
    # Solid blue in BGRA: B=255, G=0, R=0, A=255 -> RGB should be (0, 0, 255)
    pixel_bgra = bytes([255, 0, 0, 255])
    raw_data = pixel_bgra * (width * height)
    mock_mss.grab.return_value = FakeScreenShot(width, height, raw_data)

    grabber = ScreenGrabber()
    pixels = grabber.grab_thumbnail()

    assert len(pixels) == 32 * 18
    assert all(px == (0, 0, 255) for px in pixels)


def test_close_and_idempotency(mock_mss):
    """Test close closes the underlying mss instance and is idempotent."""
    grabber = ScreenGrabber()
    grabber.close()
    mock_mss.close.assert_called_once()
    assert grabber.sct is None

    # Second close should be safe and no-op
    grabber.close()
    assert mock_mss.close.call_count == 1


def test_grab_after_close_raises_runtime_error(mock_mss):
    """Test calling grab_thumbnail after close raises RuntimeError."""
    grabber = ScreenGrabber()
    grabber.close()
    with pytest.raises(RuntimeError, match="ScreenGrabber is closed"):
        grabber.grab_thumbnail()


def test_context_manager(mock_mss):
    """Test context manager enters and exits cleanly."""
    with ScreenGrabber() as grabber:
        assert grabber.sct is not None
        assert grabber.target_width == 32
    # After exiting block, close should have been called
    mock_mss.close.assert_called_once()
    assert grabber.sct is None


def test_live_screen_grabber_optional():
    """Optional live test: verifies live grab works if a physical desktop is accessible."""
    import mss
    from mss.exception import ScreenShotError

    try:
        with ScreenGrabber(target_width=8, target_height=6) as grabber:
            pixels = grabber.grab_thumbnail()
            assert len(pixels) == 48
            for px in pixels:
                assert len(px) == 3
                assert all(0 <= c <= 255 for c in px)
    except ScreenShotError:
        pytest.skip("Physical desktop not available in headless/service environment.")


def test_multi_monitor_selection(mock_mss):
    """Test ScreenGrabber supports selecting secondary monitor or all combined, with fallback."""
    grabber_2 = ScreenGrabber(monitor_index=2)
    assert grabber_2.monitor_index == 2
    assert grabber_2.monitor == mock_mss.monitors[2]

    grabber_2.set_monitor(0)
    assert grabber_2.monitor_index == 0
    assert grabber_2.monitor == mock_mss.monitors[0]

    # Out-of-range monitor falls back to primary (1)
    grabber_2.set_monitor(99)
    assert grabber_2.monitor_index == 1
    assert grabber_2.monitor == mock_mss.monitors[1]


def test_get_monitors_lists_all_displays(mock_mss):
    """Test get_monitors returns All Displays + individual displays when >1 monitor."""
    from src.screen_grabber import get_monitors
    mock_mss.__enter__.return_value = mock_mss
    monitors = get_monitors()
    assert monitors[0][0] == 0
    assert "All Displays" in monitors[0][1]
    assert monitors[1][0] == 1
    assert monitors[2][0] == 2
