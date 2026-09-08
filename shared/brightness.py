"""Scale RGB colors for Matrix Portal brightness.

HUB75 / rgbmatrix brightness is on or off. Dim by scaling color values.
"""

try:
    import os
except ImportError:
    os = None

SETTING_NAME = "BRIGHTNESS"
DEFAULT = 0.5


def parse(value, default=DEFAULT):
    """Return 0.0-1.0 from a settings value.

    Accepts 40, 40%, or 0.4. Missing or invalid values use default.
    """
    if value is None:
        return default
    text = str(value).strip().lower()
    if not text:
        return default
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        number = float(text)
    except ValueError:
        return default
    if percent or number > 1:
        number = number / 100.0
    if number < 0:
        return 0.0
    if number > 1:
        return 1.0
    return number


def from_settings(getenv=None):
    """Read BRIGHTNESS from settings.toml via os.getenv."""
    if getenv is None:
        if os is None:
            return DEFAULT
        getenv = os.getenv
    return parse(getenv(SETTING_NAME))


def scale_color(color, brightness):
    """Return an RGB int with each channel multiplied by brightness."""
    red = int(((color >> 16) & 0xFF) * brightness)
    green = int(((color >> 8) & 0xFF) * brightness)
    blue = int((color & 0xFF) * brightness)
    return (red << 16) | (green << 8) | blue


def percent(brightness):
    return round(float(brightness) * 100)


def apply_display(display, brightness):
    """Set display.brightness if the attribute exists. Still scale colors."""
    if display is not None and hasattr(display, "brightness"):
        display.brightness = brightness
    return brightness
