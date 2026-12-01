# HX711 & Sensor Calibration Guide

## 1. HX711 Crate Scale Tare & Calibration
1. Flash `tomatoverse_crate_node.ino` with `config.h` configured.
2. Open Arduino Serial Monitor at `115200` baud.
3. Place the **empty plastic tomato crate** on the load cell platform.
4. Send `T` in Serial Monitor (or hold the `BOOT` button during reset). Wait for `[HX711] Tare complete.`
5. Place a **known 5.0 kg weight** (e.g., a 5 L water can) inside the crate.
6. Send `C` in Serial Monitor. The firmware waits 4 seconds, averages 15 readings, computes `calibrationFactor`, and saves it permanently in ESP32 NVS `Preferences`.

## 2. Software Offsets in TomatoVerse Settings
- In the TomatoVerse web app under **Settings -> Sensors & Calibration**, you can fine-tune per-device `temp_offset` (°C) and `humidity_offset` (%) against a reference hygrometer without reflashing the ESP32.
- All readings outside physical sensor limits (`temp < -5°C or > 65°C`, `humidity < 0% or > 100%`, `weight < 0.1 kg or > 150 kg`) are automatically flagged as **implausible**, generate an alert, and are excluded from shelf-life calculations.
