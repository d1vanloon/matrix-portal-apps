import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "baby_monitor"))
import baby_monitor


class BabyMonitorTests(unittest.TestCase):
    def test_entity_ids_from_baby_name(self):
        self.assertEqual(baby_monitor.sleep_entity_id("Sam"), "sensor.sam_sleep")
        self.assertEqual(baby_monitor.nursing_entity_id("Sam"), "sensor.sam_nursing")

    def test_status_priority(self):
        self.assertEqual(baby_monitor.status_from_entities("active", "none"), "Sleeping")
        self.assertEqual(baby_monitor.status_from_entities("none", "active"), "Nursing")
        self.assertEqual(baby_monitor.status_from_entities("active", "paused"), "Nursing")
        self.assertEqual(baby_monitor.status_from_entities("none", "none"), "Awake")
        self.assertEqual(baby_monitor.status_from_entities("unknown", "nursing"), "Nursing")
        self.assertEqual(baby_monitor.status_from_entities("sleeping", "unavailable"), "Sleeping")

    def test_unknown_status_when_inactivity_cannot_be_confirmed(self):
        for state in (None, "", "unknown", "unavailable", "unexpected"):
            with self.subTest(state=state):
                self.assertEqual(baby_monitor.status_from_entities(state, "none"), "Unknown")
                self.assertEqual(baby_monitor.status_from_entities("none", state), "Unknown")

    def test_status_text_fits_panel(self):
        self.assertEqual(baby_monitor.status_text("Sam", "Awake"), "Sam is Awake")
        self.assertEqual(baby_monitor.status_text("Sam", "Sleeping"), "Sam Sleeping")
        self.assertEqual(baby_monitor.status_text("Sam", "Nursing"), "Sam Nursing")

    def test_format_elapsed(self):
        self.assertEqual(baby_monitor.format_elapsed(5), "5 seconds")
        self.assertEqual(baby_monitor.format_elapsed(15 * 60), "15 minutes")
        self.assertEqual(baby_monitor.format_elapsed(2 * 3600 + 45 * 60), "2h 45 mins")
        self.assertEqual(baby_monitor.format_elapsed(3600), "1 hr")

    def test_temp_fahrenheit_and_celsius(self):
        self.assertEqual(baby_monitor.temp_text("75.31", "\xb0F"), "75F")
        self.assertEqual(baby_monitor.temp_text("22", "\xb0C"), "72F")

    def test_temps_text_labels_inside_and_outside(self):
        inside = {"state": "75.31", "attributes": {"unit_of_measurement": "\xb0F"}}
        outside = {"state": "68.018", "attributes": {"unit_of_measurement": "\xb0F"}}
        self.assertEqual(baby_monitor.temps_text(inside, outside), "i75F o68F")
        wide = {"state": "101.4", "attributes": {"unit_of_measurement": "\xb0F"}}
        self.assertEqual(baby_monitor.temps_text(wide, outside), "i101F o68F")
        cold = {"state": "-10.2", "attributes": {"unit_of_measurement": "\xb0F"}}
        self.assertEqual(baby_monitor.temps_text(wide, cold), "i101 o-10")

    def test_temps_text_preserves_each_available_reading(self):
        usable = {"state": "22", "attributes": {"unit_of_measurement": "\xb0C"}}
        for sensor in (None, {"state": "unavailable"}, {"state": "nan"}, {"state": "inf"}):
            with self.subTest(sensor=sensor):
                self.assertEqual(baby_monitor.temps_text(usable, sensor), "i72F o--")
                self.assertEqual(baby_monitor.temps_text(sensor, usable), "i-- o72F")
        self.assertEqual(baby_monitor.temps_text(None, None), "i-- o--")

    def test_parse_iso8601_matches_datetime(self):
        stamp = "2026-09-08T03:24:48.477000+00:00"
        expected = datetime.datetime(2026, 9, 8, 3, 24, 48, tzinfo=datetime.timezone.utc)
        self.assertEqual(baby_monitor.parse_iso8601(stamp), int(expected.timestamp()))

    def test_parse_http_date(self):
        expected = datetime.datetime(2026, 9, 8, 5, 18, 18, tzinfo=datetime.timezone.utc)
        self.assertEqual(
            baby_monitor.parse_http_date("Tue, 08 Sep 2026 05:18:18 GMT"),
            int(expected.timestamp()),
        )

    def test_parse_sleeping_report(self):
        sleep = {
            "state": "active",
            "last_changed": "2026-09-08T03:24:48.462521+00:00",
            "attributes": {"current_start": "2026-09-08T03:24:48.477000+00:00"},
            "_http_date": "Tue, 08 Sep 2026 05:18:18 GMT",
        }
        nursing = {
            "state": "none",
            "last_changed": "2026-09-07T20:33:52.981262+00:00",
            "attributes": {},
        }
        inside = {
            "state": "75.31",
            "attributes": {"unit_of_measurement": "\xb0F"},
        }
        outside = {
            "state": "68.018",
            "attributes": {"unit_of_measurement": "\xb0F"},
        }
        report = baby_monitor.parse_report("Sam", sleep, nursing, inside, outside)
        self.assertEqual(report["status"], "Sleeping")
        self.assertEqual(report["status_text"], "Sam Sleeping")
        self.assertEqual(report["temp_text"], "i75F o68F")
        self.assertEqual(report["elapsed_text"], "1 hr 53 mins")

    def test_awake_elapsed_uses_backdated_sleep_end(self):
        sleep = {
            "state": "none",
            "last_changed": "2026-09-08T04:35:00+00:00",
            "attributes": {
                "previous_start": "2026-09-07T21:45:00-05:00",
                "previous_duration": "PT39M48S",
            },
            "_http_date": "Tue, 08 Sep 2026 05:18:18 GMT",
        }
        nursing = {
            "state": "none",
            "last_changed": "2026-09-08T04:50:00+00:00",
            "attributes": {},
        }
        inside = {
            "state": "75.31",
            "attributes": {"unit_of_measurement": "\xb0F"},
        }
        outside = {
            "state": "68.018",
            "attributes": {"unit_of_measurement": "\xb0F"},
        }
        report = baby_monitor.parse_report("Sam", sleep, nursing, inside, outside)
        self.assertEqual(report["status"], "Awake")
        self.assertEqual(report["start_iso"], "2026-09-08T03:24:48+00:00")
        self.assertEqual(report["elapsed_text"], "1 hr 53 mins")

    def test_awake_elapsed_is_unavailable_without_a_valid_sleep_end(self):
        sleep = {
            "state": "none",
            "last_changed": "2026-09-08T04:35:00+00:00",
        }
        nursing = {"state": "none"}
        for attributes in (
            {},
            {"previous_start": "2026-09-08T02:45:00+00:00"},
            {"previous_start": "2026-09-08T02:45:00+00:00", "previous_duration": "PT"},
            {"previous_start": "unknown", "previous_duration": "PT39M48S"},
        ):
            with self.subTest(attributes=attributes):
                sleep["attributes"] = attributes
                report = baby_monitor.parse_report("Sam", sleep, nursing, None)
                self.assertEqual(report["status"], "Awake")
                self.assertEqual(report["elapsed_text"], "--")


if __name__ == "__main__":
    unittest.main()
