"""Read CircuitPython serial until VERIFY OK, VERIFY FAIL, or a traceback."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from device import find_serial_port

CTRL_C = b"\x03"
CTRL_D = b"\x04"


def watch_serial(timeout: float = 20.0, reload_code: bool = True) -> int:
    try:
        import serial
    except ImportError:
        print("pyserial is required. Install it with: python -m pip install pyserial")
        return 1

    port_name = find_serial_port()
    print("Serial: %s" % port_name)

    connection = _open_serial(serial, port_name)
    try:
        if reload_code:
            _request_reload(connection)
        return _read_until_result(serial, connection, port_name, timeout)
    finally:
        try:
            connection.close()
        except Exception:
            pass


def _open_serial(serial_module, port_name: str):
    last_error = None
    for _ in range(10):
        try:
            connection = serial_module.Serial(port_name, 115200, timeout=0.5)
            time.sleep(0.2)
            connection.reset_input_buffer()
            return connection
        except serial_module.SerialException as error:
            last_error = error
            time.sleep(0.5)
    raise RuntimeError("Could not open serial port %s: %s" % (port_name, last_error))


def _request_reload(connection) -> None:
    connection.write(CTRL_C)
    connection.flush()
    time.sleep(0.25)
    connection.write(CTRL_C)
    connection.flush()
    time.sleep(0.5)
    connection.reset_input_buffer()
    connection.write(CTRL_D)
    connection.flush()


def _read_until_result(serial_module, connection, port_name: str, timeout: float) -> int:
    deadline = time.monotonic() + timeout
    buffer = ""
    traceback_lines = []
    while time.monotonic() < deadline:
        try:
            chunk = connection.read(256)
        except serial_module.SerialException:
            time.sleep(0.5)
            connection = _reopen_serial(serial_module, connection, port_name)
            continue
        if not chunk:
            continue
        text = chunk.decode("utf-8", errors="replace")
        sys.stdout.write(text)
        sys.stdout.flush()
        buffer += text.replace("\r\n", "\n").replace("\r", "\n")
        lines = buffer.split("\n")
        buffer = lines.pop()
        for line in lines:
            stripped = line.strip()
            if "VERIFY OK" in stripped:
                return 0
            if "VERIFY FAIL" in stripped:
                return 1
            if "Traceback (most recent call last):" in stripped:
                traceback_lines = [stripped]
                continue
            if traceback_lines:
                traceback_lines.append(stripped)
                if "KeyboardInterrupt" in stripped:
                    traceback_lines = []
                    continue
                if stripped.startswith("Press any key to enter the REPL"):
                    print("\nCircuitPython reported a traceback.")
                    return 1
    print("\nTimed out after %.1f seconds waiting for VERIFY OK." % timeout)
    return 1


def _reopen_serial(serial_module, connection, port_name: str):
    try:
        connection.close()
    except Exception:
        pass
    return _open_serial(serial_module, port_name)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Watch Matrix Portal serial output for VERIFY OK."
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="Seconds to wait. Default: 20.",
    )
    parser.add_argument(
        "--no-reload",
        action="store_true",
        help="Do not send Ctrl-C/Ctrl-D before reading.",
    )
    args = parser.parse_args(argv)
    return watch_serial(timeout=args.timeout, reload_code=not args.no_reload)


if __name__ == "__main__":
    sys.exit(main())
