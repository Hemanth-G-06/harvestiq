/*
  TOMATOVERSE - Smart Crate Post-Harvest Monitoring Node (ESP32 Firmware)
  Sensors:
    - Temperature & Humidity: DHT22 (default) OR SHT31 (define USE_SHT31)
    - Crate Weight: HX711 + 50kg/20kg Load Cell (with EEPROM tare & calibration)
    - Optional Moisture Sensor: Analog pin (isolated as pre-harvest/env unless configured in app)

  Security & Transport:
    - Wi-Fi credentials & X-Device-Token loaded from config.h (never hardcoded)
    - 30-second sampling interval, exponential retry/backoff on HTTP failures
    - HTTP POST /ingest/reading (Primary); optional MQTT publishing documented below

  NOTE: Existing RootPulse firmware (iot/esp32/rootpulse_sensor.ino) remains untouched
  and is also supported automatically via the TomatoVerse Sensor Bridge (:5001).
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include "HX711.h"
#include "config.h"

// Toggle sensor backend: uncomment USE_SHT31 if using SHT31 I2C instead of DHT22
// #define USE_SHT31

#ifdef USE_SHT31
  #include <Wire.h>
  #include "Adafruit_SHT31.h"
  Adafruit_SHT31 sht31 = Adafruit_SHT31();
#else
  #include <DHT.h>
  #define DHTPIN 4
  #define DHTTYPE DHT22
  DHT dht(DHTPIN, DHTTYPE);
#endif

// HX711 Load Cell Pins
#define HX711_DOUT 18
#define HX711_SCK  19

// Optional Moisture Probe Pin (set ENABLE_OPTIONAL_MOISTURE 1 in config.h if attached)
#define MOISTURE_ADC_PIN 34

// Serial Calibration Button (hold LOW on boot or send 'T' over Serial to tare)
#define TARE_BTN_PIN 0

HX711 scale;
Preferences prefs;

float calibrationFactor = DEFAULT_CALIBRATION_FACTOR; // e.g., 21450.0f for 1kg steps
const unsigned long SAMPLE_INTERVAL_MS = 30000;       // 30 seconds
unsigned long lastSampleMs = 0;

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("[WiFi] Connecting");
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 24) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WiFi] Connected! IP: %s\n", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("\n[WiFi] Connection timeout; will retry on next cycle.");
  }
}

void runInteractiveSerialMenu() {
  if (!Serial.available()) return;
  char cmd = Serial.read();
  if (cmd == 't' || cmd == 'T') {
    Serial.println("[HX711] Taring empty crate... keep scale empty!");
    scale.tare(15);
    Serial.println("[HX711] Tare complete.");
  } else if (cmd == 'c' || cmd == 'C') {
    Serial.println("[HX711] Place known 5.0 kg reference weight on crate, waiting 4s...");
    delay(4000);
    long raw = scale.get_value(15);
    calibrationFactor = (float)raw / 5.0f;
    scale.set_scale(calibrationFactor);
    prefs.begin("tomatoverse", false);
    prefs.putFloat("cal_factor", calibrationFactor);
    prefs.end();
    Serial.printf("[HX711] Saved new calibrationFactor = %.2f\n", calibrationFactor);
  }
}

bool postReadingWithRetry(const String& jsonPayload) {
  int maxRetries = 3;
  unsigned long backoffMs = 1500;

  for (int attempt = 1; attempt <= maxRetries; attempt++) {
    if (WiFi.status() != WL_CONNECTED) {
      connectWiFi();
    }
    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.setTimeout(6000);
      http.begin(BACKEND_INGEST_URL);
      http.addHeader("Content-Type", "application/json");
      http.addHeader("X-Device-Token", DEVICE_TOKEN);

      int code = http.POST(jsonPayload);
      String resp = http.getString();
      http.end();

      if (code >= 200 && code < 300) {
        Serial.printf("[HTTP] Success (%d): %s\n", code, resp.c_str());
        return true;
      }
      Serial.printf("[HTTP] Attempt %d failed (code=%d): %s\n", attempt, code, resp.c_str());
    } else {
      Serial.printf("[HTTP] Attempt %d skipped (WiFi disconnected)\n", attempt);
    }

    if (attempt < maxRetries) {
      Serial.printf("[Backoff] Waiting %lu ms before retry...\n", backoffMs);
      delay(backoffMs);
      backoffMs *= 2;
    }
  }
  return false;
}

void setup() {
  Serial.begin(115200);
  pinMode(TARE_BTN_PIN, INPUT_PULLUP);

#ifdef USE_SHT31
  Wire.begin();
  if (!sht31.begin(0x44)) {
    Serial.println("[SHT31] Sensor not detected on 0x44!");
  }
#else
  dht.begin();
#endif

  prefs.begin("tomatoverse", true);
  calibrationFactor = prefs.getFloat("cal_factor", DEFAULT_CALIBRATION_FACTOR);
  prefs.end();

  scale.begin(HX711_DOUT, HX711_SCK);
  scale.set_scale(calibrationFactor);
  delay(500);
  if (digitalRead(TARE_BTN_PIN) == LOW) {
    Serial.println("[Boot] Tare button held -> taring scale...");
    scale.tare(15);
  }

  connectWiFi();
  Serial.println("[TomatoVerse] Crate Node Ready. Send 'T' to tare, 'C' to calibrate with 5kg.");
}

void loop() {
  runInteractiveSerialMenu();

  unsigned long now = millis();
  if (lastSampleMs == 0 || (now - lastSampleMs >= SAMPLE_INTERVAL_MS)) {
    lastSampleMs = now;

    float tempC = NAN;
    float humPct = NAN;
#ifdef USE_SHT31
    tempC = sht31.readTemperature();
    humPct = sht31.readHumidity();
#else
    tempC = dht.readTemperature();
    humPct = dht.readHumidity();
#endif

    float weightKg = -1.0f;
    if (scale.is_ready()) {
      weightKg = scale.get_units(10);
      if (weightKg < 0.0f && weightKg > -0.15f) weightKg = 0.0f; // minor zero drift
    }

    StaticJsonDocument<384> doc;
    doc["device_id"] = DEVICE_ID;
    doc["crate_id"] = CRATE_ID;
    doc["source"] = "LIVE";

    if (!isnan(tempC)) doc["temperature_c"] = roundf(tempC * 10.0f) / 10.0f;
    if (!isnan(humPct)) doc["humidity_pct"] = roundf(humPct * 10.0f) / 10.0f;
    if (weightKg >= 0.0f) doc["weight_kg"] = roundf(weightKg * 100.0f) / 100.0f;

#if ENABLE_OPTIONAL_MOISTURE == 1
    int rawM = analogRead(MOISTURE_ADC_PIN);
    float moisturePct = constrain(map(rawM, 3100, 1400, 0, 100), 0, 100);
    doc["moisture_pct"] = moisturePct;
#endif

    String payload;
    serializeJson(doc, payload);
    Serial.println("[Sample] " + payload);
    postReadingWithRetry(payload);
  }

  delay(100);
}

/*
 * OPTIONAL MQTT TRANSPORT:
 * If deploying in a farm shed with an MQTT broker (e.g., Mosquitto on port 1883):
 *   1. Include <PubSubClient.h> and publish the exact JSON payload above to:
 *        topic: "tomatoverse/crates/" + String(CRATE_ID) + "/telemetry"
 *   2. Or use the existing RootPulse MQTT topic "esp32/telemetry" (the TomatoVerse
 *      Sensor Bridge automatically subscribes via the preserved :5001 bridge).
 */
