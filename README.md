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
- `BRIGHTNESS` is panel brightness (`40%`, `40`, or `0.4`). Default is 40%.

HUB75 cannot PWM-dim. `shared/brightness.py` scales RGB colors. Deploy copies `shared/` onto the board with every app.

## Shared board files

Deploy copies app files onto `CIRCUITPY` and records them in `.deployed-app.json`. The next deploy removes only those previous app files unless you pass `--clean`.

These stay on the board:

- `settings.toml` (Wi-Fi and other credentials)
- `secrets.py` if present
- `lib/`
- `boot_out.txt`
- CircuitPython USB metadata (`.fseventsd`, `.metadata_never_index`, `.Trashes`)

Do not put credentials in app `code.py`. Keep them in `settings.toml` on the device.
