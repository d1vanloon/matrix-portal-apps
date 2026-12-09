import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
import brightness


class BrightnessTests(unittest.TestCase):
    def test_parse_percent_and_default(self):
        self.assertEqual(brightness.parse(None), 0.5)
        self.assertEqual(brightness.parse("40%"), 0.4)
        self.assertEqual(brightness.parse("40"), 0.4)
        self.assertEqual(brightness.parse("0.4"), 0.4)
        self.assertEqual(brightness.parse("100%"), 1.0)
        self.assertEqual(brightness.parse("nope"), 0.5)

    def test_from_settings_uses_brightness_key(self):
        values = {brightness.SETTING_NAME: "25%"}
        self.assertEqual(brightness.from_settings(values.get), 0.25)

    def test_scale_color_at_forty_percent(self):
        self.assertEqual(brightness.scale_color(0xFFFFFF, 0.4), 0x666666)
        self.assertEqual(brightness.percent(0.4), 40)

    def test_apply_display_sets_attribute(self):
        class FakeDisplay:
            brightness = 1.0

        display = FakeDisplay()
        self.assertEqual(brightness.apply_display(display, 0.4), 0.4)
        self.assertEqual(display.brightness, 0.4)


if __name__ == "__main__":
    unittest.main()
