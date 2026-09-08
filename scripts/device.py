"""Locate a CircuitPython CIRCUITPY drive and USB serial port."""

from __future__ import annotations

import os
import string
import sys
from pathlib import Path

ADAFRUIT_VID = 0x239A
MATRIXPORTAL_M4_PID = 0x80CA

PROTECTED_FILE_NAMES = {
    "settings.toml",
    "secrets.py",
    "boot_out.txt",
}

PROTECTED_DIR_NAMES = {
    "lib",
    "System Volume Information",
}

KEEP_ON_CLEAN_FILES = {
    "settings.toml",
    "secrets.py",
    "boot_out.txt",
    ".deployed-app.json",
    ".metadata_never_index",
    ".Trashes",
}

KEEP_ON_CLEAN_DIRS = {
    "lib",
    "System Volume Information",
    ".fseventsd",
}


def find_circuitpy() -> Path:
    """Return the mounted CIRCUITPY path.

    Checks CIRCUITPY_PATH first, then volume labels, then boot_out.txt.
    """
    env_path = os.environ.get("CIRCUITPY_PATH")
    if env_path:
        path = Path(env_path)
        if _looks_like_circuitpy(path):
            return path
        raise FileNotFoundError(
            "CIRCUITPY_PATH is set to %s but that is not a CircuitPython drive." % path
        )

    matches = []
    for candidate in _candidate_mounts():
        if _looks_like_circuitpy(candidate):
            matches.append(candidate)

    unique = []
    seen = set()
    for match in matches:
        key = str(match.resolve()) if match.exists() else str(match)
        if key not in seen:
            seen.add(key)
            unique.append(match)

    if len(unique) == 1:
        return unique[0]
    if not unique:
        raise FileNotFoundError(
            "No CIRCUITPY drive found. Plug in the Matrix Portal M4 over USB."
        )
    raise RuntimeError(
        "Multiple CIRCUITPY drives found: %s. Set CIRCUITPY_PATH." %
        ", ".join(str(path) for path in unique)
    )


def find_serial_port() -> str:
    """Return the CircuitPython USB serial device name."""
    env_port = os.environ.get("CIRCUITPY_SERIAL")
    if env_port:
        return env_port

    try:
        from serial.tools import list_ports
    except ImportError as error:
        raise RuntimeError(
            "pyserial is required to auto-detect the serial port. "
            "Install it with: python -m pip install pyserial"
        ) from error

    ports = list(list_ports.comports())
    adafruit = [port for port in ports if port.vid == ADAFRUIT_VID]
    matrix = [port for port in adafruit if port.pid == MATRIXPORTAL_M4_PID]
    chosen = matrix or adafruit
    if len(chosen) == 1:
        return chosen[0].device
    if not chosen:
        raise FileNotFoundError(
            "No Adafruit USB serial port found. Is the Matrix Portal connected?"
        )
    raise RuntimeError(
        "Multiple Adafruit serial ports found: %s. Set CIRCUITPY_SERIAL." %
        ", ".join(port.device for port in chosen)
    )


def is_protected(relative_path: Path) -> bool:
    """Return True if a CIRCUITPY relative path must not be deleted."""
    parts = relative_path.parts
    if not parts:
        return True
    if parts[0] in KEEP_ON_CLEAN_DIRS or parts[0] in PROTECTED_DIR_NAMES:
        return True
    if len(parts) == 1 and (
        parts[0] in PROTECTED_FILE_NAMES or parts[0] in KEEP_ON_CLEAN_FILES
    ):
        return True
    return False


def should_keep_on_clean(name: str) -> bool:
    """Return True if a top-level CIRCUITPY name stays during --clean."""
    return name in KEEP_ON_CLEAN_FILES or name in KEEP_ON_CLEAN_DIRS


def _looks_like_circuitpy(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    boot_out = path / "boot_out.txt"
    if not boot_out.exists():
        return False
    try:
        text = boot_out.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "CircuitPython" in text


def _candidate_mounts():
    if sys.platform == "win32":
        yield from _windows_labeled_drives("CIRCUITPY")
        yield from _windows_all_drives()
        return

    user = os.environ.get("USER") or os.environ.get("USERNAME") or "user"
    for path in (
        Path("/Volumes/CIRCUITPY"),
        Path("/media") / user / "CIRCUITPY",
        Path("/run/media") / user / "CIRCUITPY",
    ):
        yield path


def _windows_labeled_drives(label: str):
    import ctypes

    kernel32 = ctypes.windll.kernel32
    volume_name = ctypes.create_unicode_buffer(261)
    mask = kernel32.GetLogicalDrives()
    for index, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << index):
            continue
        root = letter + ":\\"
        if kernel32.GetVolumeInformationW(root, volume_name, 261, None, None, None, None, 0):
            if volume_name.value.upper() == label.upper():
                yield Path(root)


def _windows_all_drives():
    import ctypes

    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    for index, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << index):
            continue
        yield Path(letter + ":\\")
