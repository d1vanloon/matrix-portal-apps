# Matrix Portal Apps

CircuitPython apps for an Adafruit Matrix Portal M4. Each app lives in `apps/`. Deploy one app at a time with the host script. The script finds the `CIRCUITPY` drive and USB serial port automatically.

## Deploy

```text
python -m pip install -r requirements-dev.txt
python scripts/deploy.py --list
python scripts/deploy.py hello-world
python scripts/deploy.py weather --clean --install-libs --verify --timeout 90
```

`--verify` waits on serial for `VERIFY OK`. It fails on `VERIFY FAIL` or a traceback.

`--clean` deletes leftover files on the board. It keeps `settings.toml`, `lib/`, `boot_out.txt`, and USB metadata.

`--install-libs` replaces `lib/` with the latest circup packages listed in the app `requirements.txt`.

```text
python scripts/serial_watch.py
```

Override autodetection with `CIRCUITPY_PATH` or `CIRCUITPY_SERIAL` if needed.

## Weather

`weather` looks up the board's public IP, then fetches current conditions from Open-Meteo over HTTP.

Optional `settings.toml` keys, all unused unless you set them:

- `LATITUDE` and `LONGITUDE` skip IP geolocation
- `WEATHER_CITY` overrides the displayed name
- `WEATHER_UNITS` is `imperial` or `metric`
- `BRIGHTNESS` is panel brightness (`50%`, `50`, or `0.5`). Default is 50%.

HUB75 cannot PWM-dim. `shared/brightness.py` scales RGB colors. Deploy copies `shared/` onto the board with every app.

## Baby monitor

`baby_monitor` reads Huckleberry sleep and nursing sensors from Home Assistant, plus indoor and outdoor temperature entities.

Required `settings.toml` keys:

- `HASS_URL` and `HASS_TOKEN` for the Home Assistant REST API
- `BABY_NAME` to build `sensor.{name}_sleep` and `sensor.{name}_nursing`

Optional `settings.toml` keys:

- `TEMPERATURE_ENTITY` for the indoor temperature, displayed in Fahrenheit
- `OUTSIDE_TEMPERATURE_ENTITY` for the outdoor temperature, displayed in Fahrenheit
- `BRIGHTNESS` is panel brightness (`50%`, `50`, or `0.5`). Default is 50%.

The panel displays `--` for an unavailable temperature. It displays `Unknown` when neither
activity is confirmed and Home Assistant cannot confirm both sensors are inactive.

## Shared board files

Deploy copies app files onto `CIRCUITPY` and records them in `.deployed-app.json`. The next deploy removes only those previous app files unless you pass `--clean`.

These stay on the board:

- `settings.toml` (Wi-Fi and other credentials)
- `secrets.py` if present
- `lib/`
- `boot_out.txt`
- CircuitPython USB metadata (`.fseventsd`, `.metadata_never_index`, `.Trashes`)

Do not put credentials in app `code.py`. Keep them in `settings.toml` on the device.
