import contextlib
import io
import runpy
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps" / "baby_monitor"


class StopPolling(Exception):
    pass


class OutOfRetries(Exception):
    pass


def run_monitor(replies, until):
    replies = iter(replies)
    now = 0
    labels = []
    frames = {}
    requests = []
    closes = []
    discards = []

    def sleep(seconds):
        nonlocal now
        frames[now] = tuple(label.text for label in labels)
        now += seconds
        if now >= until:
            raise StopPolling

    def make_label(*args, **kwargs):
        result = SimpleNamespace(**kwargs)
        labels.append(result)
        return result

    class Response:
        headers = {"Date": "Tue, 08 Sep 2026 05:18:18 GMT"}

        def __init__(self, reply):
            self.status_code = reply if isinstance(reply, int) else 200
            self.reply = reply

        def __enter__(self):
            return self

        def __exit__(self, *error):
            closes.append(self.status_code)

        def json(self):
            return self.reply

    class Network:
        def __init__(self, **kwargs):
            pass

        def connect(self, max_attempts=10):
            if max_attempts != 1:
                raise AssertionError("Network.fetch must use one Wi-Fi connect attempt")

        def fetch(self, url, *, headers, timeout):
            self.connect()
            requests.append((now, url.rsplit("/", 1)[-1], timeout))
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return Response(reply)

    modules = {
        "time": SimpleNamespace(monotonic=lambda: now, sleep=sleep, localtime=time.gmtime),
        "board": SimpleNamespace(NEOPIXEL=object()),
        "displayio": SimpleNamespace(Group=list),
        "terminalio": SimpleNamespace(FONT=object()),
        "adafruit_connection_manager": SimpleNamespace(
            connection_manager_close_all=lambda: discards.append(now)
        ),
        "adafruit_display_text": SimpleNamespace(label=SimpleNamespace(Label=make_label)),
        "adafruit_matrixportal.matrix": SimpleNamespace(
            Matrix=lambda: SimpleNamespace(display=SimpleNamespace(width=64, height=32))
        ),
        "adafruit_matrixportal.network": SimpleNamespace(Network=Network),
        "adafruit_requests": SimpleNamespace(OutOfRetries=OutOfRetries),
    }
    settings = {
        "BABY_NAME": "Sam",
        "HASS_URL": "http://homeassistant.local:8123",
        "HASS_TOKEN": "test-token",
        "TEMPERATURE_ENTITY": "sensor.inside",
        "OUTSIDE_TEMPERATURE_ENTITY": "sensor.outside",
    }
    log = io.StringIO()
    with (
        patch.dict(sys.modules, modules),
        patch.dict("os.environ", settings, clear=True),
        patch.object(sys, "path", [str(APP), str(ROOT / "shared"), *sys.path]),
        contextlib.redirect_stdout(log),
    ):
        try:
            runpy.run_path(str(APP / "code.py"))
        except StopPolling:
            pass
    return SimpleNamespace(
        frames=frames, requests=requests, closes=closes, discards=discards, log=log.getvalue()
    )


def snapshot(sleep_state):
    return [
        {
            "state": sleep_state,
            "last_changed": "2026-09-08T05:18:00Z",
            "attributes": {
                "previous_start": "2026-09-08T04:00:00Z",
                "previous_duration": "PT1H17M30S",
            },
        },
        {"state": "none"},
        {"state": "75"},
        {"state": "68"},
    ]


class BabyMonitorNetworkTests(unittest.TestCase):
    def test_recovers_from_boot_and_mid_report_failures(self):
        result = run_monitor(
            [
                TimeoutError("ESP32 not responding"),
                *snapshot("active"),
                {"state": "none"},
                503,
                *snapshot("none"),
            ],
            until=35,
        )
        self.assertEqual(result.frames[0], ("Baby", "Retrying", "Network"))
        self.assertEqual(result.frames[2], ("Sam Sleeping", "18 seconds", "i75F o68F"))
        self.assertEqual(result.frames[32], ("Sam Sleeping", "48 seconds", "Stale"))
        self.assertEqual(result.frames[34], ("Sam is Awake", "48 seconds", "i75F o68F"))
        self.assertEqual(result.discards, [0, 32])
        self.assertEqual(result.closes.count(503), 1)
        self.assertTrue(all(timeout == 5 for _, _, timeout in result.requests))
        self.assertIn("sensor.sam_sleep: TimeoutError('ESP32 not responding')", result.log)
        self.assertIn("sensor.sam_nursing returned HTTP 503", result.log)
        self.assertNotIn("VERIFY FAIL", result.log)
        self.assertEqual(result.log.count("VERIFY OK"), 2)

    def test_persistent_outage_backs_off_and_caps_retry_delay(self):
        result = run_monitor([OutOfRetries("Repeated socket failures")] * 7, until=91)
        self.assertEqual([now for now, _, _ in result.requests], [0, 2, 6, 14, 30, 60, 90])

    def test_temperature_failures_do_not_block_status_updates(self):
        result = run_monitor(
            [
                *snapshot("active"),
                {"state": "none"},
                {"state": "nursing", "last_changed": "2026-09-08T05:18:00Z"},
                TimeoutError("timed out"),
                {"state": "68"},
                *snapshot("unavailable")[:3],
                404,
                *snapshot("none"),
            ],
            until=91,
        )
        self.assertEqual(result.frames[30], ("Sam Nursing", "18 seconds", "i-- o68F"))
        self.assertEqual(result.frames[60], ("Unknown", "--", "i75F o--"))
        self.assertEqual(result.frames[90], ("Sam is Awake", "48 seconds", "i75F o68F"))
        self.assertIn("Temperature unavailable: sensor.inside", result.log)
        self.assertIn("Temperature unavailable: sensor.outside returned HTTP 404", result.log)
        self.assertNotIn("VERIFY FAIL", result.log)

    def test_unauthorized_response_uses_regular_poll_interval(self):
        result = run_monitor([401, *snapshot("active")], until=31)
        self.assertEqual(result.frames[0], ("Baby", "Retrying", "HA Error"))
        self.assertIn("VERIFY FAIL reason=sensor.sam_sleep returned HTTP 401", result.log)
        self.assertEqual(result.requests[1][0], 30)
        self.assertEqual(result.closes, [401, 200, 200, 200, 200])
