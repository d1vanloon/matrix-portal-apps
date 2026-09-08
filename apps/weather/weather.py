"""Parse location and weather payloads for the Matrix Portal weather app."""


def condition_from_wmo(code):
    """Return a short label for an Open-Meteo WMO weather code."""
    code = int(code)
    if code == 0:
        return "Clear"
    if code <= 3:
        return "Clouds"
    if code in (45, 48):
        return "Fog"
    if code <= 57:
        return "Drizzle"
    if code <= 67:
        return "Rain"
    if code <= 77:
        return "Snow"
    if code <= 82:
        return "Showers"
    if code <= 86:
        return "Snow"
    return "Storm"


def units_for_country(country_code, override=None):
    if override in ("imperial", "metric"):
        return override
    if country_code == "US":
        return "imperial"
    return "metric"


CITY_COLOR = 0xFFFFFF
HEADLINE_COLOR = 0x00FF88
DETAIL_COLOR = 0x8899AA


def truncate(text, length):
    text = "" if text is None else str(text)
    if len(text) <= length:
        return text
    return text[:length]


def temp_text(temp, units):
    suffix = "F" if units == "imperial" else "C"
    return "%d%s" % (int(round(float(temp))), suffix)


def parse_ip_api(data):
    if not data or data.get("status") != "success":
        message = "ip-api failed"
        if data:
            message = data.get("message") or message
        raise ValueError(message)
    if data.get("lat") is None or data.get("lon") is None:
        raise ValueError("ip-api missing coordinates")
    city = data.get("city") or "Local"
    return {
        "city": city,
        "lat": data["lat"],
        "lon": data["lon"],
        "country_code": data.get("countryCode") or "",
    }


def parse_open_meteo(data, units):
    current = data["current"]
    daily = data.get("daily") or {}
    high = _first(daily.get("temperature_2m_max"))
    low = _first(daily.get("temperature_2m_min"))
    return {
        "temp": current["temperature_2m"],
        "condition": condition_from_wmo(current["weather_code"]),
        "humidity": current.get("relative_humidity_2m"),
        "wind": current.get("wind_speed_10m"),
        "high": high,
        "low": low,
        "units": units,
    }


def headline(report):
    return "%s %s" % (
        temp_text(report["temp"], report["units"]),
        truncate(report["condition"], 7),
    )


def detail_high_low(report):
    if report.get("high") is None or report.get("low") is None:
        return None
    return "H%d L%d" % (
        int(round(float(report["high"]))),
        int(round(float(report["low"]))),
    )


def detail_wind_humidity(report):
    parts = []
    if report.get("humidity") is not None:
        parts.append("%d%%" % int(round(float(report["humidity"]))))
    if report.get("wind") is not None:
        suffix = "mph" if report["units"] == "imperial" else "kmh"
        parts.append("%d%s" % (int(round(float(report["wind"]))), suffix))
    if not parts:
        return None
    return " ".join(parts)


def _first(values):
    if not values:
        return None
    return values[0]
