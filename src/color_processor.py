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

        norm_mode = mode.lower() if mode else "balanced"
        if not filtered:
            target_r, target_g, target_b = 0.0, 0.0, 0.0
        elif norm_mode == "vibrant":
            # Extract saturation statistics across all valid pixels
            sats = []
            for r, g, b in filtered:
                max_c = max(r, g, b)
                min_c = min(r, g, b)
                sat = (max_c - min_c) / (max_c + 1e-5)
                sats.append(sat)

            chromatic_count = sum(1 for s in sats if s > 0.20)
            chroma_ratio = chromatic_count / len(sats)

            # Adaptive base weight:
            # If screen is predominantly neutral (IDE, code editor, dark desktop),
            # use a solid base weight (0.28) so minor text/syntax tokens cannot
            # hijack the ambient color into random neon flashes.
            # If screen has genuine colorful scenes (games, videos), use low base weight (0.06).
            base_w = 0.28 if chroma_ratio < 0.15 else 0.06
            total_w = 0.0
            sum_r = sum_g = sum_b = 0.0
            for (r, g, b), s in zip(filtered, sats):
                weight = base_w + (1.0 - base_w) * (s ** 2.5)
                sum_r += r * weight
                sum_g += g * weight
                sum_b += b * weight
                total_w += weight

            target_r = sum_r / total_w
            target_g = sum_g / total_w
            target_b = sum_b / total_w

            # Boost saturation and brightness for chromatic scenes
            if target_r > 0.0 or target_g > 0.0 or target_b > 0.0:
                h, s, v = colorsys.rgb_to_hsv(
                    target_r / 255.0, target_g / 255.0, target_b / 255.0
                )
                if chroma_ratio < 0.10:
                    # Low chromatic content (IDE, text, terminal):
                    # Dampen saturation to stay calm and neutral
                    s = s * (chroma_ratio / 0.10)
                elif s > 0.001:
                    # Genuine colorful content: boost saturation up to 1.65x
                    boost = 1.0 + min(0.65, (chroma_ratio - 0.10) * 1.5)
                    s = min(1.0, s * boost)
                    v = min(1.0, v * 1.10)

                r_boosted, g_boosted, b_boosted = colorsys.hsv_to_rgb(h, s, v)
                target_r, target_g, target_b = (
                    r_boosted * 255.0,
                    g_boosted * 255.0,
                    b_boosted * 255.0,
                )
        elif norm_mode == "cinema":
            # Cinema mode: warm theatrical 3000K bias tone (deepens warm amber, cuts harsh cold LED blue)
            count = len(filtered)
            target_r = (sum(p[0] for p in filtered) / count) * 1.35
            target_g = (sum(p[1] for p in filtered) / count) * 0.95
            target_b = (sum(p[2] for p in filtered) / count) * 0.50
        else:
            # Balanced: natural unweighted screen average
            count = len(filtered)
            target_r = sum(p[0] for p in filtered) / count
            target_g = sum(p[1] for p in filtered) / count
            target_b = sum(p[2] for p in filtered) / count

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
