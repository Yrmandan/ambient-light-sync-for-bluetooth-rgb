"""High-speed screen grabber module using mss and Pillow.

Captures display frames and downsamples them to a low-resolution thumbnail
for real-time ambient color processing.
"""

import sys
import ctypes
from typing import Any, Optional
import warnings
import mss
from PIL import Image


def disable_captureblt() -> None:
    """Disable CAPTUREBLT in mss Windows GDI backend to eliminate mouse cursor flicker."""
    if sys.platform == "win32":
        try:
            import mss.windows.gdi as mss_gdi
            mss_gdi.CAPTUREBLT = 0
        except Exception:
            pass


def ensure_default_desktop() -> None:
    """Ensure the current thread is attached to the interactive 'default' desktop on Windows."""
    if sys.platform == "win32":
        try:
            user32 = ctypes.windll.user32
            # 0x10000000 is GENERIC_ALL
            h_default = user32.OpenDesktopW("default", 0, False, 0x10000000)
            if h_default:
                user32.SetThreadDesktop(h_default)
        except Exception:
            pass


def get_monitors() -> list[tuple[int, str]]:
    """Return a list of (monitor_index, label) tuples for connected displays."""
    ensure_default_desktop()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            with mss.mss() as sct:
                monitors = sct.monitors
                if not monitors:
                    return [(0, "All Displays")]
                result: list[tuple[int, str]] = []
                if len(monitors) > 2:
                    result.append((0, "All Displays (Combined)"))
                for idx in range(1, len(monitors)):
                    m = monitors[idx]
                    suffix = " - Primary" if idx == 1 else ""
                    result.append((idx, f"Display {idx} ({m['width']}x{m['height']}){suffix}"))
                if not result:
                    m = monitors[0]
                    result.append((0, f"Display 1 ({m['width']}x{m['height']})"))
                return result
    except Exception:
        return [(1, "Display 1 (Primary)")]


class ScreenGrabber:
    """Captures desktop screen frames and downsamples them to thumbnail dimensions.

    Uses DirectX / GDI screen capture via mss and fast downsampling via Pillow.
    """

    def __init__(
        self,
        target_width: int = 32,
        target_height: int = 18,
        monitor_index: int = 1,
    ) -> None:
        """Initialize ScreenGrabber.

        Args:
            target_width: Thumbnail width in pixels (default 32).
            target_height: Thumbnail height in pixels (default 18).
            monitor_index: Display index in mss.monitors (0=all, 1=primary, 2=secondary, etc.).
        """
        ensure_default_desktop()
        disable_captureblt()
        self.target_width: int = target_width
        self.target_height: int = target_height
        self.monitor_index: int = monitor_index
        self.monitor: dict[str, Any] = {"left": 0, "top": 0, "width": 1920, "height": 1080}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            self.sct: Optional[Any] = mss.mss()

        self.set_monitor(monitor_index)

    def set_monitor(self, monitor_index: int) -> None:
        """Select which monitor to capture (0=all combined, 1=primary, 2=secondary, ...)."""
        if self.sct is None:
            return
        monitors = self.sct.monitors
        if not monitors:
            self.monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
            self.monitor_index = 0
            return

        if 0 <= monitor_index < len(monitors):
            self.monitor = monitors[monitor_index]
            self.monitor_index = monitor_index
        else:
            fallback = 1 if len(monitors) > 1 else 0
            self.monitor = monitors[fallback]
            self.monitor_index = fallback

    def grab_thumbnail(self) -> list[tuple[int, int, int]]:
        """Grab a desktop frame and resize it to target thumbnail dimensions.

        Returns:
            List of (R, G, B) integer tuples of length (target_width * target_height).

        Raises:
            RuntimeError: If grab_thumbnail is called after the grabber is closed.
        """
        if self.sct is None:
            raise RuntimeError("ScreenGrabber is closed")

        # Capture raw desktop frame
        sct_img = self.sct.grab(self.monitor)
        w, h = sct_img.size
        tw, th = self.target_width, self.target_height

        raw = getattr(sct_img, "raw", getattr(sct_img, "bgra", None))
        if raw is not None:
            # Ultra-low latency (0.1ms) direct strided sampling: avoids full-frame PIL allocations
            step_x = w / float(tw)
            step_y = h / float(th)
            pixels: list[tuple[int, int, int]] = []
            for y in range(th):
                y_idx = int((y + 0.5) * step_y) * w
                for x in range(tw):
                    idx = (y_idx + int((x + 0.5) * step_x)) * 4
                    pixels.append((raw[idx + 2], raw[idx + 1], raw[idx]))
            return pixels

        # Fallback to PIL if raw bytes buffer is not directly accessible
        img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        thumbnail = img.resize(
            (self.target_width, self.target_height),
            resample=Image.Resampling.NEAREST,
        )

        if hasattr(thumbnail, "get_flattened_data"):
            return list(thumbnail.get_flattened_data())
        return list(thumbnail.getdata())

    def close(self) -> None:
        """Close the mss screen capture context and release resources."""
        if self.sct is not None:
            self.sct.close()
            self.sct = None

    def __enter__(self) -> "ScreenGrabber":
        """Enter context manager."""
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Exit context manager and release capture resources."""
        self.close()
