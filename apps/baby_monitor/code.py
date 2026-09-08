"""Show Huckleberry baby status on the Matrix Portal LED matrix."""

import gc
import os
import time
import board
import displayio
import terminalio
from adafruit_display_text import label
from adafruit_matrixportal.matrix import Matrix
from adafruit_matrixportal.network import Network

import brightness as brightnesslib
import baby_monitor as baby_monitorlib

FETCH_SECONDS = 30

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

network = Network(status_neopixel=board.NEOPIXEL, debug=True)


def _required(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError("missing %s" % name)
    return value


def _header(response, name):
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    want = name.lower()
    try:
        for key, value in headers.items():
            if str(key).lower() == want:
                return value
    except Exception:
        return None
    return None


def _headers():
    return {
        "Authorization": "Bearer %s" % _required("HASS_TOKEN"),
        "Content-Type": "application/json",
    }


def _fetch_json(url):
    gc.collect()
    response = network.fetch(url, headers=_headers(), timeout=20)
    try:
        if response.status_code != 200:
            raise RuntimeError("HTTP %s" % response.status_code)
        payload = response.json()
        payload["_http_date"] = _header(response, "Date")
        return payload
    finally:
        response.close()
        gc.collect()


def _report():
    baby = _required("BABY_NAME")
    base = _required("HASS_URL").rstrip("/")
    inside_id = _required("TEMPERATURE_ENTITY")
    outside_id = _required("OUTSIDE_TEMPERATURE_ENTITY")
    sleep = _fetch_json("%s/api/states/%s" % (base, baby_monitorlib.sleep_entity_id(baby)))
    nursing = _fetch_json(
        "%s/api/states/%s" % (base, baby_monitorlib.nursing_entity_id(baby))
    )
    inside = _fetch_json("%s/api/states/%s" % (base, inside_id))
    outside = _fetch_json("%s/api/states/%s" % (base, outside_id))
    return baby_monitorlib.parse_report(baby, sleep, nursing, inside, outside)


def _elapsed_now(report, fetched_at):
    elapsed = report.get("elapsed")
    if elapsed is None:
        return None
    return elapsed + (time.monotonic() - fetched_at)


def _show(report, elapsed):
    status_label.text = baby_monitorlib.truncate(report["status_text"], 12)
    status_label.color = brightnesslib.scale_color(report["color"], level)
    duration_label.text = baby_monitorlib.truncate(
        baby_monitorlib.format_elapsed(elapsed), 12
    )
    temp_label.text = baby_monitorlib.truncate(report["temp_text"], 10)


network.connect()
print("WIFI connected")

report = None
fetched_at = 0
last_fetch = 0
verified = False

while True:
    now = time.monotonic()
    if report is None or (now - last_fetch) >= FETCH_SECONDS:
        try:
            report = _report()
            fetched_at = time.monotonic()
            last_fetch = fetched_at
            _show(report, _elapsed_now(report, fetched_at))
            print(
                "\nVERIFY OK name=%s status=%s temp=%s brightness=%d%%"
                % (
                    report["name"],
                    report["status"],
                    report["temp_text"],
                    brightnesslib.percent(level),
                )
            )
            verified = True
        except Exception as error:
            print("\nVERIFY FAIL reason=%s" % error)
            status_label.text = "Baby"
            duration_label.text = "Error"
            temp_label.text = baby_monitorlib.truncate(str(error), 10)
            if not verified:
                raise
            last_fetch = now
    elif report is not None:
        _show(report, _elapsed_now(report, fetched_at))
    time.sleep(0.25)
