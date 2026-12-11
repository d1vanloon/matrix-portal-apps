"""Parse Home Assistant Huckleberry and temperature payloads."""

import re
import time

AWAKE = "Awake"
NURSING = "Nursing"
SLEEPING = "Sleeping"
UNKNOWN = "Unknown"

STATUS_COLOR = {
    AWAKE: 0xFFCC33,
    NURSING: 0xFF77AA,
    SLEEPING: 0x6699FF,
    UNKNOWN: 0xFFFFFF,
}
DURATION_COLOR = 0xFFFFFF
TEMP_COLOR = 0x00FF88

_SLEEP_DURATION = re.compile(r"^P([0-9]+D)?(T([0-9]+H)?([0-9]+M)?([0-9]+S)?)?$")

_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}


def slugify(name):
    text = "" if name is None else str(name).strip().lower()
    out = []
    prev_underscore = False
    for char in text:
        if "a" <= char <= "z" or "0" <= char <= "9":
            out.append(char)
            prev_underscore = False
        elif not prev_underscore:
            out.append("_")
            prev_underscore = True
    return "".join(out).strip("_")


def sleep_entity_id(name):
    return "sensor.%s_sleep" % slugify(name)


def nursing_entity_id(name):
    return "sensor.%s_nursing" % slugify(name)


def truncate(text, length):
    text = "" if text is None else str(text)
    if len(text) <= length:
        return text
    return text[:length]


def status_from_entities(sleep_state, nursing_state):
    nursing = (nursing_state or "").strip().lower()
    sleep = (sleep_state or "").strip().lower()
    if nursing in ("active", "paused", "nursing"):
        return NURSING
    if sleep in ("active", "paused", "sleeping"):
        return SLEEPING
    if sleep == nursing == "none":
        return AWAKE
    return UNKNOWN


def status_text(name, status):
    if status == UNKNOWN:
        return UNKNOWN
    name = "" if name is None else str(name).strip()
    full = "%s is %s" % (name, status)
    if len(full) <= 12:
        return full
    compact = "%s %s" % (name, status)
    if len(compact) <= 12:
        return compact
    return truncate(compact, 12)


def format_elapsed(seconds):
    try:
        total = int(seconds)
    except (TypeError, ValueError):
        return "--"
    if total < 0:
        total = 0
    if total < 60:
        if total == 1:
            return "1 second"
        return "%d seconds" % total
    minutes = total // 60
    if minutes < 60:
        if minutes == 1:
            return "1 minute"
        return "%d minutes" % minutes
    hours = minutes // 60
    mins = minutes % 60
    if mins == 0:
        if hours == 1:
            return "1 hr"
        return "%d hrs" % hours
    if hours == 1:
        if mins == 1:
            return "1 hr 1 min"
        return "1 hr %d mins" % mins
    text = "%d hrs %d mins" % (hours, mins)
    if len(text) <= 12:
        return text
    return "%dh %d mins" % (hours, mins)


def fahrenheit(state, unit=None):
    value = float(state)
    unit_text = ("" if unit is None else str(unit)).replace("\xb0", "").replace(" ", "")
    unit_text = unit_text.upper()
    if unit_text == "C":
        value = value * 9.0 / 5.0 + 32.0
    return int(round(value))


def temp_text(state, unit=None):
    return "%dF" % fahrenheit(state, unit)


def _temperature_reading(entity):
    try:
        state = (entity or {}).get("state")
        return str(fahrenheit(state, _attr(entity, "unit_of_measurement")))
    except (TypeError, ValueError, ArithmeticError, AttributeError):
        return "--"


def temps_text(inside_entity, outside_entity):
    inside = _temperature_reading(inside_entity)
    outside = _temperature_reading(outside_entity)
    inside_unit = "" if inside == "--" else "F"
    outside_unit = "" if outside == "--" else "F"
    labeled = "i%s%s o%s%s" % (inside, inside_unit, outside, outside_unit)
    if len(labeled) <= 10:
        return labeled
    return "i%s o%s" % (inside, outside)


def parse_iso8601(text):
    if not text:
        return None
    raw = str(text).strip()
    if raw.endswith("Z") or raw.endswith("z"):
        raw = raw[:-1] + "+00:00"
    t_idx = raw.find("T")
    if t_idx < 0:
        raise ValueError("invalid iso8601")
    tz_idx = -1
    tz_sign = 1
    plus = raw.rfind("+")
    minus = raw.rfind("-")
    if plus > t_idx:
        tz_idx = plus
        tz_sign = 1
    elif minus > t_idx:
        tz_idx = minus
        tz_sign = -1
    if tz_idx == -1:
        body = raw
        tz_hours = 0
        tz_minutes = 0
    else:
        body = raw[:tz_idx]
        zone = raw[tz_idx + 1 :].replace(":", "")
        tz_hours = int(zone[:2]) if zone else 0
        tz_minutes = int(zone[2:4]) if len(zone) >= 4 else 0
    if "." in body:
        body = body.split(".", 1)[0]
    date_part, time_part = body.split("T")
    year, month, day = (int(part) for part in date_part.split("-"))
    bits = time_part.split(":")
    hour = int(bits[0])
    minute = int(bits[1]) if len(bits) > 1 else 0
    second = int(float(bits[2])) if len(bits) > 2 else 0
    unix = _unix_utc(year, month, day, hour, minute, second)
    unix -= tz_sign * (tz_hours * 3600 + tz_minutes * 60)
    return unix


def parse_http_date(text):
    if not text:
        return None
    parts = str(text).replace(",", "").split()
    if len(parts) < 5:
        raise ValueError("invalid http date")
    if parts[1].isdigit():
        day = int(parts[1])
        month = _MONTHS[parts[2][:3]]
        year = int(parts[3])
        clock = parts[4]
    else:
        day = int(parts[0])
        month = _MONTHS[parts[1][:3]]
        year = int(parts[2])
        clock = parts[3]
    hour, minute, second = (int(part) for part in clock.split(":"))
    return _unix_utc(year, month, day, hour, minute, second)


def _previous_sleep_end_iso(sleep_entity):
    start = _attr(sleep_entity, "previous_start")
    duration = _attr(sleep_entity, "previous_duration")
    if not start or not isinstance(duration, str):
        return None

    match = _SLEEP_DURATION.match(duration)
    if match is None or duration == "P" or duration.endswith("T"):
        return None

    try:
        seconds = 0
        for group, scale in ((1, 86400), (3, 3600), (4, 60), (5, 1)):
            part = match.group(group)
            if part:
                seconds += int(part[:-1]) * scale
        end_unix = parse_iso8601(start) + seconds
        # CircuitPython's localtime converts Unix timestamps in UTC.
        utc_time = getattr(time, "gmtime", time.localtime)
        end = utc_time(end_unix)
    except (ValueError, TypeError, IndexError, OverflowError):
        return None
    return "%04d-%02d-%02dT%02d:%02d:%02d+00:00" % end[:6]


def start_iso(status, sleep_entity, nursing_entity):
    if status == UNKNOWN:
        return None
    if status == NURSING:
        return _attr(nursing_entity, "current_start") or (nursing_entity or {}).get(
            "last_changed"
        )
    if status == SLEEPING:
        return _attr(sleep_entity, "current_start") or (sleep_entity or {}).get(
            "last_changed"
        )
    return _previous_sleep_end_iso(sleep_entity)


def parse_report(
    name,
    sleep_entity,
    nursing_entity,
    inside_entity,
    outside_entity=None,
    now_unix=None,
):
    status = status_from_entities(
        (sleep_entity or {}).get("state"),
        (nursing_entity or {}).get("state"),
    )
    started = start_iso(status, sleep_entity, nursing_entity)
    if now_unix is None:
        now_unix = _now_unix(sleep_entity, nursing_entity, inside_entity, outside_entity)
    start_unix = parse_iso8601(started) if started else None
    elapsed = None
    if start_unix is not None and now_unix is not None:
        elapsed = now_unix - start_unix
    return {
        "name": name,
        "status": status,
        "status_text": status_text(name, status),
        "start_iso": started,
        "start_unix": start_unix,
        "now_unix": now_unix,
        "elapsed": elapsed,
        "elapsed_text": format_elapsed(elapsed),
        "temp_text": temps_text(inside_entity, outside_entity),
        "color": STATUS_COLOR[status],
    }


def _attr(entity, key):
    if not entity:
        return None
    attributes = entity.get("attributes") or {}
    return attributes.get(key)


def _now_unix(sleep_entity, nursing_entity, inside_entity, outside_entity=None):
    entities = (inside_entity, outside_entity, sleep_entity, nursing_entity)
    for entity in entities:
        header = (entity or {}).get("_http_date")
        if header:
            try:
                return parse_http_date(header)
            except (ValueError, KeyError, TypeError, IndexError):
                continue
    latest = None
    for entity in entities:
        stamp = (entity or {}).get("last_updated") or (entity or {}).get("last_changed")
        try:
            unix = parse_iso8601(stamp) if stamp else None
        except (ValueError, TypeError, IndexError):
            continue
        if unix is not None and (latest is None or unix > latest):
            latest = unix
    return latest


def _is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _unix_utc(year, month, day, hour, minute, second):
    mdays = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    leap_days = 0
    for prior in range(1970, year):
        if _is_leap(prior):
            leap_days += 1
    days = (year - 1970) * 365 + leap_days + mdays[month - 1] + (day - 1)
    if month > 2 and _is_leap(year):
        days += 1
    return days * 86400 + hour * 3600 + minute * 60 + second
