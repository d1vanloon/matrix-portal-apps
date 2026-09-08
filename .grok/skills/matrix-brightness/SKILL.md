---
name: matrix-brightness
description: >
  Use the shared Matrix Portal brightness helper for LED colors. HUB75 cannot
  PWM-dim; scale RGB values. Trigger when adding or editing Matrix Portal apps,
  displayio labels, palettes, pixel colors, BRIGHTNESS, display.brightness,
  dimming, or LED color. Use when the user runs /matrix-brightness.
---

# Matrix brightness

HUB75 / `rgbmatrix` `display.brightness` is on or off. Visible dimming is color scaling.

## Required module

`shared/brightness.py` is the only brightness implementation. `scripts/deploy.py` copies `shared/` onto CIRCUITPY as `brightness.py`. Apps import it with `import brightness`.

Do not add a second parser or scaler in an app. Do not copy this module into `apps/`.

## Every app that draws pixels

1. `import brightness`
2. `level = brightness.from_settings()` once at startup
3. `brightness.apply_display(display, level)` after creating the matrix display
4. Pass every designed-at-full-brightness color through `brightness.scale_color(color, level)` before it reaches a Label, Palette, Bitmap, shape, or NeoPixel

Designed colors stay at full brightness in source (for example `0x00FF00`). Scale at use.

## Settings

Read `brightness.SETTING_NAME` via `from_settings()`. If that key is missing from device `settings.toml`, add `BRIGHTNESS = "50%"` without removing other keys. Parse rules and the default live in `shared/brightness.py`.

## New apps

Same import and scale path as `apps/hello-world/code.py` and `apps/weather/code.py`. Include `brightness=N%` in `VERIFY OK` using `brightness.percent(level)`.
