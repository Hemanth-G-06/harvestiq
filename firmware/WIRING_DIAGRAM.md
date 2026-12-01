# TOMATOVERSE ESP32 Wiring Diagram & Hardware Notes

## 1. TomatoVerse Crate Node (`tomatoverse_crate_node.ino`)

| Component | ESP32 Pin | Notes |
|---|---|---|
| **DHT22** (Data) | GPIO 4 | 10 kΩ pull-up resistor between Data and 3.3V |
| **DHT22** (VCC / GND) | 3.3V / GND | — |
| **SHT31** (Optional, I2C) | GPIO 21 (SDA), GPIO 22 (SCL) | Uncomment `#define USE_SHT31` in sketch |
| **HX711** (DOUT / SCK) | GPIO 18 / GPIO 19 | Powered at 3.3V; connects to 4-wire load cell (E+, E-, A-, A+) |
| **Optional Moisture Sensor** | GPIO 34 (ADC1) | Only if `ENABLE_OPTIONAL_MOISTURE 1`; treated as pre-harvest/env unless configured |
| **Tare Button** | GPIO 0 (BOOT) | Hold on power-up or send `T` in Serial Monitor |

```
[Load Cell 50kg] ---> [HX711 Amp] --(DOUT=18, SCK=19)--> [ESP32]
[DHT22 / SHT31]  ---------------------------------------> [ESP32 GPIO 4 or I2C 21/22]
[Optional Probe] ---------------------------------------> [ESP32 GPIO 34]
```

## 2. Existing Preserved Sensor Node (`iot/esp32/rootpulse_sensor.ino`)

Your existing Agriverse360/RootPulse ESP32 firmware remains **completely unchanged**. When it publishes to `esp32/telemetry` (MQTT) or `http://<host>:5001/api/sensors/readings`, the TomatoVerse Sensor Bridge automatically ingests its `temperature`, `humidity`, `ldrPct` (sunlight exposure), and `soilPct` (mapped to the isolated *"Soil / Environment Moisture – pre-harvest, optional"* card) and tags them `LIVE`.
