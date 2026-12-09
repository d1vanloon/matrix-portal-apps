"""Show Huckleberry baby status on the Matrix Portal LED matrix."""

import gc
import os
import time
import board
import displayio
import terminalio
from adafruit_connection_manager import connection_manager_close_all
from adafruit_display_text import label
from adafruit_matrixportal.matrix import Matrix
from adafruit_matrixportal.network import Network
from adafruit_requests import OutOfRetries

import brightness as brightnesslib
import baby_monitor as baby_monitorlib

FETCH_SECONDS = 30
RETRY_SECONDS = 2
REQUEST_TIMEOUT = 5

print("BOOT baby_monitor")

level = brightnesslib.from_settings()
print("BRIGHTNESS", level)

matrix = Matrix()
display = matrix.display
brightnesslib.apply_display(display, level)
print("PANEL", display.width, display.height)

group = displayio.Group()
status_label = label.Label(
    terminalio.FONT,
    color=brightnesslib.scale_color(baby_monitorlib.STATUS_COLOR[baby_monitorlib.AWAKE], level),
    x=0,
    y=5,
    text="Baby",
)
duration_label = label.Label(
    terminalio.FONT,
    color=brightnesslib.scale_color(baby_monitorlib.DURATION_COLOR, level),
    x=1,
    y=15,
    text="Loading",
)
temp_label = label.Label(
    terminalio.FONT,
    color=brightnesslib.scale_color(baby_monitorlib.TEMP_COLOR, level),
    x=1,
    y=25,
    text="",
)
group.append(status_label)
group.append(duration_label)
group.append(temp_label)
display.root_group = group


class BabyMonitorNetwork(Network):
    def connect(self, max_attempts=1):
        # Network.fetch calls connect itself. Let the poll loop handle repeat attempts.
        super().connect(max_attempts=max_attempts)


class RefreshError(Exception):
    def __init__(self, message, retryable=False):
        super().__init__(message)
        self.retryable = retryable


network = BabyMonitorNetwork(status_neopixel=board.NEOPIXEL)


def _required(name):
    value = os.getenv(name)
    if not value:
        raise RefreshError("missing %s" % name)
    return value


def _http_date(response):
    for key, value in response.headers.items():
        if key.lower() == "date":
            return value
    return None


def _discard_sockets():
    try:
        connection_manager_close_all()
    except (OSError, RuntimeError) as error:
        print("Socket cleanup failed: %r" % error)


def _fetch_json(base, headers, entity_id):
    url = "%s/api/states/%s" % (base, entity_id)
    gc.collect()
    complete = False
    try:
        with network.fetch(url, headers=headers, timeout=REQUEST_TIMEOUT) as response:
            status = response.status_code
            if status != 200:
                raise RefreshError(
                    "%s returned HTTP %d" % (entity_id, status),
                    retryable=status == 408 or 500 <= status < 600,
                )
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("state"), str):
                raise ValueError("expected an entity object with a state")
            payload["_http_date"] = _http_date(response)
        complete = True
    except (OSError, RuntimeError, OutOfRetries) as error:
        # The requests library can wrap the more descriptive socket exception.
        cause = getattr(error, "__cause__", None)
        detail = "%r (%r)" % (error, cause) if cause else repr(error)
        raise RefreshError("%s: %s" % (entity_id, detail), retryable=True) from error
    except ValueError as error:
        raise RefreshError("%s: %s" % (entity_id, error)) from error
    finally:
        # Response.close can return a socket with an unread body to the pool.
        if not complete:
            _discard_sockets()
        gc.collect()
    return payload


def _fetch_temperature(base, headers, setting):
    entity_id = os.getenv(setting)
    if entity_id:
        try:
            return _fetch_json(base, headers, entity_id)
        except RefreshError as error:
            print("Temperature unavailable: %s" % error)
    return None


def _report():
    baby = _required("BABY_NAME")
    base = _required("HASS_URL").rstrip("/")
    headers = {"Authorization": "Bearer %s" % _required("HASS_TOKEN")}
    sleep = _fetch_json(base, headers, baby_monitorlib.sleep_entity_id(baby))
    nursing = _fetch_json(base, headers, baby_monitorlib.nursing_entity_id(baby))
    inside = _fetch_temperature(base, headers, "TEMPERATURE_ENTITY")
    outside = _fetch_temperature(base, headers, "OUTSIDE_TEMPERATURE_ENTITY")
    try:
        return baby_monitorlib.parse_report(baby, sleep, nursing, inside, outside)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
        raise RefreshError("Invalid Home Assistant sensor data: %s" % error) from error


def _elapsed_now(report, fetched_at):
    elapsed = report.get("elapsed")
    if elapsed is None:
        return None
    return elapsed + (time.monotonic() - fetched_at)


def _show(report, elapsed, stale):
    status_label.text = baby_monitorlib.truncate(report["status_text"], 12)
    status_label.color = brightnesslib.scale_color(report["color"], level)
    duration_label.text = baby_monitorlib.truncate(
        baby_monitorlib.format_elapsed(elapsed), 12
    )
    temp_label.text = "Stale" if stale else baby_monitorlib.truncate(report["temp_text"], 10)

report = None
fetched_at = 0
next_fetch = 0
retry_delay = RETRY_SECONDS
stale = False

while True:
    now = time.monotonic()
    if now >= next_fetch:
        try:
            report = _report()
        except RefreshError as error:
            delay = retry_delay if error.retryable else FETCH_SECONDS
            next_fetch = time.monotonic() + delay
            retry_delay = min(delay * 2, FETCH_SECONDS) if error.retryable else RETRY_SECONDS
            print(
                "\n%s reason=%s retry_in=%ds"
                % ("POLL RETRY" if error.retryable else "VERIFY FAIL", error, delay)
            )
            stale = True
            if report is None:
                duration_label.text = "Retrying"
                temp_label.text = "Network" if error.retryable else "HA Error"
        else:
            fetched_at = time.monotonic()
            next_fetch = fetched_at + FETCH_SECONDS
            retry_delay = RETRY_SECONDS
            stale = False
            print(
                "\nVERIFY OK name=%s status=%s temp=%s brightness=%d%%"
                % (
                    report["name"],
                    report["status"],
                    report["temp_text"],
                    brightnesslib.percent(level),
                )
            )
    if report is not None:
        _show(report, _elapsed_now(report, fetched_at), stale)
    time.sleep(0.25)
