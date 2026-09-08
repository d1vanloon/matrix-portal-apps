"""Show Hello World on the Matrix Portal LED matrix."""

import time
import terminalio
from adafruit_display_text import label
from adafruit_matrixportal.matrix import Matrix

import brightness as brightnesslib

TEXT_COLOR = 0x00FF00

print("BOOT hello-world")

try:
    level = brightnesslib.from_settings()
    print("BRIGHTNESS", level)

    matrix = Matrix()
    display = matrix.display
    brightnesslib.apply_display(display, level)
    print("PANEL", display.width, display.height)

    text = "Hello\nWorld"
    text_area = label.Label(
        terminalio.FONT,
        text=text,
        color=brightnesslib.scale_color(TEXT_COLOR, level),
    )
    text_area.x = 1
    text_area.y = 4
    display.root_group = text_area

    print(
        "VERIFY OK text=Hello World brightness=%d%%"
        % brightnesslib.percent(level)
    )
except Exception as error:
    print("VERIFY FAIL reason=%s" % error)
    raise

while True:
    time.sleep(1)
