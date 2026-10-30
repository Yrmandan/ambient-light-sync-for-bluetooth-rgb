import colorsys
import pytest
from src.color_processor import ColorProcessor


def test_init_defaults():
    processor = ColorProcessor()
    assert processor.alpha == 0.25
    assert processor.min_luminance == 30
    assert processor.current_color == (0.0, 0.0, 0.0)
    assert processor.initialized is False


def test_init_custom_params():
    processor = ColorProcessor(alpha=0.5, min_luminance=50)
    assert processor.alpha == 0.5
    assert processor.min_luminance == 50
    assert processor.current_color == (0.0, 0.0, 0.0)
    assert processor.initialized is False


def test_letterbox_black_exclusion():
    """Verify that pixels below min_luminance are excluded from average calculation."""
    processor = ColorProcessor(min_luminance=30)
    # 2 black / dark letterbox pixels (r+g+b < 30)
    # 2 bright colored pixels: (100, 150, 200)
    pixels = [
        (0, 0, 0),        # sum = 0
        (8, 8, 8),        # sum = 24 < 30
        (100, 150, 200),  # sum = 450 >= 30
        (100, 150, 200),  # sum = 450 >= 30
    ]
    result = processor.process_frame(pixels, mode="balanced", brightness=1.0)
    # Expected: average of only the 2 colored pixels -> (100, 150, 200)
    assert result == (100, 150, 200)


def test_pure_black_and_below_luminance():
    """Verify pure black or low-luminance screens return (0, 0, 0)."""
    processor = ColorProcessor(min_luminance=30)
    dark_pixels = [(0, 0, 0), (5, 5, 5), (9, 9, 9)]
    result = processor.process_frame(dark_pixels, mode="balanced", brightness=1.0)
    assert result == (0, 0, 0)
    assert processor.current_color == (0.0, 0.0, 0.0)


def test_empty_pixels_list():
    """Verify empty pixel input returns (0, 0, 0) safely without division by zero."""
    processor = ColorProcessor()
    result = processor.process_frame([], mode="balanced", brightness=1.0)
    assert result == (0, 0, 0)


def test_vibrant_mode_boosts_saturation():
    """Verify vibrant mode increases HSV saturation compared to balanced mode."""
    pixels = [(180, 120, 80)]  # Non-grayscale, moderate saturation

    proc_balanced = ColorProcessor()
    res_balanced = proc_balanced.process_frame(pixels, mode="balanced")

    proc_vibrant = ColorProcessor()
    res_vibrant = proc_vibrant.process_frame(pixels, mode="vibrant")

    # Convert both to HSV to compare saturation
    _, s_balanced, _ = colorsys.rgb_to_hsv(
        res_balanced[0] / 255.0, res_balanced[1] / 255.0, res_balanced[2] / 255.0
    )
    _, s_vibrant, _ = colorsys.rgb_to_hsv(
        res_vibrant[0] / 255.0, res_vibrant[1] / 255.0, res_vibrant[2] / 255.0
    )

    assert s_vibrant > s_balanced
    assert s_vibrant <= 1.0


def test_vibrant_mode_grayscale():
    """Verify vibrant mode on neutral gray produces neutral gray (saturation 0)."""
    pixels = [(100, 100, 100)]
    processor = ColorProcessor()
    result = processor.process_frame(pixels, mode="vibrant")
    assert result == (100, 100, 100)


def test_vibrant_mode_ide_neutral_stability():
    """Verify vibrant mode suppresses random neon flashes when scrolling text/code."""
    # 98% dark grey background + 2% bright yellow keyword
    pixels = [(32, 33, 36)] * 98 + [(234, 179, 8)] * 2
    processor = ColorProcessor()
    res = processor.process_frame(pixels, mode="vibrant")
    # Should stay calm and neutral, not turn into saturated yellow
    _, s, _ = colorsys.rgb_to_hsv(res[0] / 255.0, res[1] / 255.0, res[2] / 255.0)
    assert s < 0.15


def test_cinema_and_balanced_modes():
    """Verify cinema mode applies warm ambient shift compared to balanced mode."""
    pixels = [(120, 140, 160)]
    proc_balanced = ColorProcessor()
    proc_cinema = ColorProcessor()

    res_balanced = proc_balanced.process_frame(pixels, mode="balanced")
    res_cinema = proc_cinema.process_frame(pixels, mode="cinema")

    assert res_balanced == (120, 140, 160)
    assert res_cinema[0] > res_balanced[0]  # Warmer red channel
    assert res_cinema[2] < res_balanced[2]  # Reduced harsh blue channel


def test_brightness_scaling():
    """Verify brightness scaling at 1.0, 0.5, 0.0 and out-of-range clamping."""
    pixels = [(200, 100, 50)]

    proc1 = ColorProcessor()
    assert proc1.process_frame(pixels, mode="balanced", brightness=1.0) == (200, 100, 50)

    proc2 = ColorProcessor()
    assert proc2.process_frame(pixels, mode="balanced", brightness=0.5) == (100, 50, 25)

    proc3 = ColorProcessor()
    assert proc3.process_frame(pixels, mode="balanced", brightness=0.0) == (0, 0, 0)

    # Clamping tests
    proc4 = ColorProcessor()
    assert proc4.process_frame(pixels, mode="balanced", brightness=1.5) == (200, 100, 50)

    proc5 = ColorProcessor()
    assert proc5.process_frame(pixels, mode="balanced", brightness=-0.5) == (0, 0, 0)


def test_ema_smoothing_progression():
    """Verify EMA smoothing: first frame jumps immediately, subsequent frames blend."""
    processor = ColorProcessor(alpha=0.5)

    # Frame 1: Jump directly to (100, 100, 100)
    f1 = processor.process_frame([(100, 100, 100)], mode="balanced")
    assert f1 == (100, 100, 100)
    assert processor.initialized is True
    assert processor.current_color == (100.0, 100.0, 100.0)

    # Frame 2: Target is (200, 200, 200). With alpha=0.5:
    # 0.5 * 200 + 0.5 * 100 = 150
    f2 = processor.process_frame([(200, 200, 200)], mode="balanced")
    assert f2 == (150, 150, 150)
    assert processor.current_color == (150.0, 150.0, 150.0)

    # Frame 3: Target is (200, 200, 200). With alpha=0.5:
    # 0.5 * 200 + 0.5 * 150 = 175
    f3 = processor.process_frame([(200, 200, 200)], mode="balanced")
    assert f3 == (175, 175, 175)
    assert processor.current_color == (175.0, 175.0, 175.0)


def test_reset_functionality():
    """Verify reset() clears current_color and un-initializes smoothing."""
    processor = ColorProcessor(alpha=0.25)
    processor.process_frame([(200, 200, 200)], mode="balanced")
    assert processor.initialized is True
    assert processor.current_color == (200.0, 200.0, 200.0)

    processor.reset()
    assert processor.initialized is False
    assert processor.current_color == (0.0, 0.0, 0.0)

    # Subsequent frame should jump immediately to new color rather than smooth from (200, 200, 200)
    result = processor.process_frame([(50, 50, 50)], mode="balanced")
    assert result == (50, 50, 50)
    assert processor.current_color == (50.0, 50.0, 50.0)


def test_vibrant_mode_on_black_screen():
    """Verify vibrant mode does not throw error or produce non-zero color on black screen."""
    processor = ColorProcessor()
    result = processor.process_frame([(0, 0, 0)], mode="vibrant")
    assert result == (0, 0, 0)


def test_none_or_unknown_mode_defaults_safely():
    """Verify None or unknown mode falls back gracefully without exception."""
    processor = ColorProcessor()
    result = processor.process_frame([(100, 120, 140)], mode=None)
    assert result == (100, 120, 140)

    processor.reset()
    result2 = processor.process_frame([(100, 120, 140)], mode="unknown_mode")
    assert result2 == (100, 120, 140)


def test_calibrate_hardware_color():
    """Verify hardware calibration corrects for Green/Blue diode dominance."""
    from src.color_processor import calibrate_hardware_color

    # White balance: (255, 255, 255) must reduce green and blue so it doesn't look blue-cyan
    cal_white = calibrate_hardware_color(255, 255, 255)
    assert cal_white[0] == 255
    assert cal_white[1] < 100  # Green attenuated
    assert cal_white[2] < 100  # Blue attenuated

    # Yellow: (255, 255, 0) must reduce green so it doesn't look neon lime
    cal_yellow = calibrate_hardware_color(255, 255, 0)
    assert cal_yellow[0] == 255
    assert 40 <= cal_yellow[1] <= 65
    assert cal_yellow[2] == 0

    # Primaries untouched when pure
    assert calibrate_hardware_color(255, 0, 0) == (255, 0, 0)
    assert calibrate_hardware_color(0, 255, 0) == (0, 255, 0)
    assert calibrate_hardware_color(0, 0, 255) == (0, 0, 255)

    # Disabled calibration returns exact values
    assert calibrate_hardware_color(255, 255, 255, enabled=False) == (255, 255, 255)


