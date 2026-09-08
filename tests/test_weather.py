import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "weather"))
import weather


class WeatherParsingTests(unittest.TestCase):
    def test_wmo_clear_and_storm(self):
        self.assertEqual(weather.condition_from_wmo(0), "Clear")
        self.assertEqual(weather.condition_from_wmo(95), "Storm")
        self.assertEqual(weather.condition_from_wmo(61), "Rain")

    def test_units_default_to_us_imperial(self):
        self.assertEqual(weather.units_for_country("US"), "imperial")
        self.assertEqual(weather.units_for_country("GB"), "metric")
        self.assertEqual(weather.units_for_country("US", "metric"), "metric")

    def test_parse_ip_api(self):
        parsed = weather.parse_ip_api(
            {
                "status": "success",
                "city": "Minneapolis",
                "lat": 44.97,
                "lon": -93.26,
                "countryCode": "US",
            }
        )
        self.assertEqual(parsed["city"], "Minneapolis")
        self.assertEqual(parsed["country_code"], "US")

    def test_parse_open_meteo(self):
        report = weather.parse_open_meteo(
            {
                "current": {
                    "temperature_2m": 72.4,
                    "weather_code": 2,
                    "relative_humidity_2m": 45,
                    "wind_speed_10m": 8.2,
                },
                "daily": {
                    "temperature_2m_max": [81.1],
                    "temperature_2m_min": [64.6],
                },
            },
            "imperial",
        )
        self.assertEqual(report["condition"], "Clouds")
        self.assertEqual(weather.headline(report), "72F Clouds")
        self.assertEqual(weather.detail_high_low(report), "H81 L65")
        self.assertEqual(weather.detail_wind_humidity(report), "45% 8mph")


if __name__ == "__main__":
    unittest.main()
