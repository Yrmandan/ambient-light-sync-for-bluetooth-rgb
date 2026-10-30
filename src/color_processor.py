"""Color extraction, letterbox filtering, vibrancy adjustments, and EMA smoothing."""

import colorsys
from typing import Sequence, Tuple


class ColorProcessor:
    """Processes raw pixel frames to extract, adjust, and smooth dominant display color."""

    def __init__(self, alpha: float = 0.25, min_luminance: int = 30) -> None:
        """Initialize the ColorProcessor.

        Args:
            alpha: EMA smoothing factor (0.0 < alpha <= 1.0). Higher values respond faster.
            min_luminance: Minimum luminance threshold (r + g + b) for pixel inclusion.
        """
        self.alpha: float = alpha
        self.min_luminance: int = min_luminance
        self.current_color: Tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.initialized: bool = False

    def reset(self) -> None:
        """Reset the smoothing state and current color."""
        self.current_color = (0.0, 0.0, 0.0)
        self.initialized = False

    def process_frame(
        self,
        pixels: Sequence[Tuple[int, int, int]],
        mode: str = "vibrant",
        brightness: float = 1.0,
    ) -> Tuple[int, int, int]:
        """Process a frame of RGB pixels and return the smoothed target RGB color.

        Args:
            pixels: Sequence of (R, G, B) integer tuples.
            mode: Color mode, one of "vibrant", "balanced", or "cinema".
            brightness: Brightness scale factor in range [0.0, 1.0].

        Returns:
            Tuple of smoothed (R, G, B) integers clamped to [0, 255].
        """
        # Step 1: Letterbox / black exclusion
        filtered = [p for p in pixels if (p[0] + p[1] + p[2]) >= self.min_luminance]

        if not filtered:
            target_r, target_g, target_b = 0.0, 0.0, 0.0
        else:
            count = len(filtered)
            target_r = sum(p[0] for p in filtered) / count
            target_g = sum(p[1] for p in filtered) / count
            target_b = sum(p[2] for p in filtered) / count

        # Step 2: Mode adjustments
        norm_mode = mode.lower() if mode else "balanced"
        if norm_mode == "vibrant" and (target_r > 0.0 or target_g > 0.0 or target_b > 0.0):
            h, s, v = colorsys.rgb_to_hsv(
                target_r / 255.0, target_g / 255.0, target_b / 255.0
            )
            s = min(1.0, s * 1.35)
            r_boosted, g_boosted, b_boosted = colorsys.hsv_to_rgb(h, s, v)
            target_r, target_g, target_b = (
                r_boosted * 255.0,
                g_boosted * 255.0,
                b_boosted * 255.0,
            )

        # Step 3: Brightness scaling
        clamped_brightness = max(0.0, min(1.0, float(brightness)))
        target_r *= clamped_brightness
        target_g *= clamped_brightness
        target_b *= clamped_brightness

        target_r = max(0.0, min(255.0, target_r))
        target_g = max(0.0, min(255.0, target_g))
        target_b = max(0.0, min(255.0, target_b))

        # Step 4: EMA (Exponential Moving Average) smoothing
        if not self.initialized:
            self.current_color = (target_r, target_g, target_b)
            self.initialized = True
        else:
            new_r = self.alpha * target_r + (1.0 - self.alpha) * self.current_color[0]
            new_g = self.alpha * target_g + (1.0 - self.alpha) * self.current_color[1]
            new_b = self.alpha * target_b + (1.0 - self.alpha) * self.current_color[2]
            self.current_color = (new_r, new_g, new_b)

        return (
            max(0, min(255, int(round(self.current_color[0])))),
            max(0, min(255, int(round(self.current_color[1])))),
            max(0, min(255, int(round(self.current_color[2])))),
        )
