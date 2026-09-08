"""Show current local weather on the Matrix Portal LED matrix."""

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
import weather as weatherlib

FETCH_SECONDS = 600
PAGE_SECONDS = 5
IP_API_URL = "http://ip-api.com/json/?fields=status,message,city,lat,lon,countryCode"

print("BOOT weather")

level = brightnesslib.from_settings()
print("BRIGHTNESS", level)

matrix = Matrix()
display = matrix.display
brightnesslib.apply_display(display, level)
print("PANEL", display.width, display.height)

group = displayio.Group()
city_label = label.Label(
    terminalio.FONT,
    color=brightnesslib.scale_color(weatherlib.CITY_COLOR, level),
    x=0,
    y=5,
    text="Weather",
)
line_label = label.Label(
    terminalio.FONT,
    color=brightnesslib.scale_color(weatherlib.HEADLINE_COLOR, level),
    x=1,
    y=15,
    text="Loading",
)
detail_label = label.Label(
    terminalio.FONT,
    color=brightnesslib.scale_color(weatherlib.DETAIL_COLOR, level),
    x=1,
    y=25,
    text="",
)
group.append(city_label)
group.append(line_label)
group.append(detail_label)
display.root_group = group

network = Network(status_neopixel=board.NEOPIXEL, debug=True)


def _fetch_json(url):
    gc.collect()
    response = network.fetch(url, timeout=20)
    try:
        if response.status_code != 200:
            raise RuntimeError("HTTP %s" % response.status_code)
        return response.json()
    finally:
        response.close()
        gc.collect()


def _location():
    city = os.getenv("WEATHER_CITY")
    lat = os.getenv("LATITUDE")
    lon = os.getenv("LONGITUDE")
    units_override = os.getenv("WEATHER_UNITS")
    if lat is not None and lon is not None:
        return {
            "city": city or "Local",
            "lat": float(lat),
            "lon": float(lon),
            "country_code": os.getenv("WEATHER_COUNTRY") or "",
            "units_override": units_override,
        }
    parsed = weatherlib.parse_ip_api(_fetch_json(IP_API_URL))
    parsed["units_override"] = units_override
    if city:
        parsed["city"] = city
    return parsed


def _open_meteo_url(lat, lon, units):
    temp_unit = "fahrenheit" if units == "imperial" else "celsius"
    wind_unit = "mph" if units == "imperial" else "kmh"
    return (
        "http://api.open-meteo.com/v1/forecast"
        "?latitude=%s&longitude=%s"
        "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        "&daily=temperature_2m_max,temperature_2m_min"
        "&forecast_days=1&temperature_unit=%s&wind_speed_unit=%s&timezone=auto"
        % (lat, lon, temp_unit, wind_unit)
    )


def _report():
    location = _location()
    units = weatherlib.units_for_country(
        location["country_code"], location.get("units_override")
    )
    payload = _fetch_json(_open_meteo_url(location["lat"], location["lon"], units))
    report = weatherlib.parse_open_meteo(payload, units)
    report["city"] = location["city"]
    report["units"] = units
    return report


def _show(report, page):
    city_label.text = weatherlib.truncate(report["city"], 12)
    line_label.text = weatherlib.headline(report)
    details = [weatherlib.detail_high_low(report), weatherlib.detail_wind_humidity(report)]
    details = [item for item in details if item]
    if not details:
        detail_label.text = ""
        return
    detail_label.text = weatherlib.truncate(details[page % len(details)], 10)


network.connect()
print("WIFI connected")

report = None
page = 0
last_fetch = 0
last_page = 0
verified = False

while True:
    now = time.monotonic()
    if report is None or (now - last_fetch) >= FETCH_SECONDS:
        try:
            line_label.text = "Updating"
            report = _report()
            page = 0
            _show(report, page)
            last_fetch = now
            last_page = now
            print(
                "\nVERIFY OK city=%s temp=%s brightness=%d%%"
                % (
                    report["city"],
                    weatherlib.temp_text(report["temp"], report["units"]),
                    brightnesslib.percent(level),
                )
            )
            verified = True
        except Exception as error:
            print("\nVERIFY FAIL reason=%s" % error)
            city_label.text = "Weather"
            line_label.text = "Error"
            detail_label.text = weatherlib.truncate(str(error), 10)
            if not verified:
                raise
            last_fetch = now
    elif report is not None and (now - last_page) >= PAGE_SECONDS:
        page = page + 1
        _show(report, page)
        last_page = now
    time.sleep(0.25)
