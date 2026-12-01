# TOMATOVERSE — System Architecture & Data Model

> **Tagline:** *"Every Crate Counts. Every Harvest Earns."*  
> **Target Users:** Smallholder tomato farmers (< 2 hectares) in Mysuru, Mandya, Hassan, and Bengaluru supply corridors.

---

## 1. Core Design Principles & Truthfulness Guarantees

1. **Zero Fabricated Metrics:** Every displayed number carries an explicit source badge:
   - `LIVE` — real packet from ESP32 hardware (either the existing preserved Agriverse360 ESP32 MQTT/WS bridge on `:5001` or the TomatoVerse crate ESP32 firmware posting to `/ingest/reading`).
   - `MANUAL` — farmer-entered values when hardware is offline or unavailable.
   - `SAMPLE` — seeded demonstration market prices, buyer directory, or demo crates.
   - `ESTIMATE` — computed by the rule-based Decision, Net-Return, or Learning engines (e.g., shelf-life range `"about 3 to 5 days"` with Low/Med/High confidence).
   - `SIMULATED` — explicitly flagged output from the optional simulator script (can be toggled off at any time).
2. **Existing Sensor Preservation:**
   - The existing ESP32 firmware ([iot/esp32/rootpulse_sensor.ino](file:///d:/AGRIVERSE/iot/esp32/rootpulse_sensor.ino)), Node.js MQTT/WebSocket sensor server ([backend/src/](file:///d:/AGRIVERSE/backend/src/index.js)), and legacy sensor UI ([frontend/src/pages/LiveSensorData.js](file:///d:/AGRIVERSE/frontend/src/pages/LiveSensorData.js)) remain **100% untouched**.
   - TomatoVerse connects to the existing sensor stream via a dedicated **Sensor Bridge Connector** (`sensor_bridge.py` on backend + WebSocket/SSE listener on frontend), renaming the feature to **Crate & Storage Sensor Bridge (Live ESP32)** while mapping temperature, humidity, light (`ldrPct` → sunlight exposure alert), and optional moisture (`soilPct` → *"Soil / Environment Moisture – pre-harvest, optional"*).
3. **Moisture Sensor Truthfulness:** Unknown moisture sensor probes are isolated into *"Soil / Environment Moisture – pre-harvest, optional"* and **never** alter tomato shelf-life or freshness unless the farmer explicitly configures a suitable post-harvest ambient/surface sensor type in Settings (prompted via a one-time setup question: *"What type of moisture sensor do you have?"*).

---

## 2. High-Level Architecture

```mermaid
flowchart LR
  subgraph Hardware["Hardware & Existing Sensor Layer (Preserved)"]
    ESP_OLD["Existing ESP32 (rootpulse_sensor.ino)\nMQTT esp32/telemetry + HTTP :5001"]
    ESP_NEW["TomatoVerse Crate ESP32 (/firmware)\nDHT22/SHT31 + HX711 + Optional Moisture"]
    NODE_BRIDGE["Existing Node Sensor Bridge (:5001)\nMQTT + WebSocket /ws + /api/telemetry/latest"]
  end

  subgraph Backend["TOMATOVERSE FastAPI Backend (:8000)"]
    INGEST["Ingestion & Validation\n(device-token auth, calibration, alerts)"]
    SBRIDGE["Sensor Bridge Poller\n(reads :5001 if active -> LIVE)"]
    DECISION["Decision Engine\n(shelf_life_rules.json -> range + Why?)"]
    MARKET["Market & Net-Return Engine\n(price - transport - commission - quality)"]
    SPLITSALE["Split-Sale Optimizer\n(deadline greedy + shared truck)"]
    RESCUE["Smart Rescue Engine\n(urgency score + buyer directory)"]
    ADVISOR["Storage Action Advisor\n(checklist + Done -> re-check verify)"]
    INV["Inventory & Loss + Learning Engine\n(outcomes, insights, bounded calibration)"]
    VOICE["Grounded Voice/Text Assistant\n(EN / KN / HI deterministic + optional LLM)"]
    STORE["Store Adapter\n(Firestore / Local JSON Emulator)"]
  end

  subgraph Frontend["TOMATOVERSE Mobile-First PWA (:5173)"]
    UI["React + Vite + TS + Tailwind\nSell-First Board, Waterfall, Rescue, Voice Mic"]
    SW["Service Worker + localStorage Cache\n(Offline resilience + Last-Known State)"]
  end

  ESP_OLD --> NODE_BRIDGE
  NODE_BRIDGE -->|"Live Stream (:5001)"| SBRIDGE
  ESP_NEW -->|"POST /ingest/reading (X-Device-Token)"| INGEST
  SBRIDGE --> INGEST
  INGEST --> STORE
  STORE --> DECISION & MARKET & SPLITSALE & RESCUE & ADVISOR & INV & VOICE
  DECISION & MARKET & SPLITSALE & RESCUE & ADVISOR & INV & VOICE -->|"REST + SSE (/events/stream)"| UI
  UI <--> SW
```

---

## 3. Data Model (13 Firestore Collections / Local Emulator Tables)

All farmer-owned documents carry `uid` and are isolated per farmer in `firestore.rules` and FastAPI auth middleware.

| Collection | Key Fields | Purpose |
|---|---|---|
| `users` | `uid`, `phone`, `email`, `name`, `village`, `district`, `language`, `role` (`farmer`/`admin`), `default_market_id`, `moisture_sensor_type`, `onboarding_complete` | Farmer profile, role, preferences & one-time moisture sensor type |
| `devices` | `device_id`, `uid`, `device_token_hash`, `crate_id`, `sensor_type` (`DHT22`/`SHT31`), `temp_offset`, `humidity_offset`, `weight_tare`, `weight_scale`, `last_seen`, `status` | Linked ESP32 hardware nodes & calibration offsets |
| `crates` | `crate_id`, `uid`, `batch_id`, `label`, `variety`, `ripeness_stage`, `harvest_date`, `initial_weight_kg`, `current_weight_kg`, `weight_source`, `device_id`, `farmer_damage_pct`, `storage_type`, `qr_payload`, `status` (`active`/`sold`/`spoiled`), `created_at` | Tracked tomato crates with QR identity |
| `batches` | `batch_id`, `uid`, `name`, `harvest_date`, `variety`, `total_crates`, `initial_kg`, `sold_kg`, `remaining_kg`, `spoiled_kg`, `revenue_inr`, `estimated_loss_inr` | Harvest batch inventory & loss rollup |
| `readings` | `reading_id`, `uid`, `crate_id`, `device_id`, `temperature_c`, `humidity_pct`, `weight_kg`, `moisture_pct`, `light_pct`, `source` (`LIVE`/`MANUAL`/`SIMULATED`), `is_valid`, `validation_flags`, `recorded_at` | Time-series telemetry with strict source tagging |
| `alerts` | `alert_id`, `uid`, `crate_id`, `type`, `severity`, `message`, `source`, `acknowledged`, `created_at` | Heat, humidity, dry air, sudden weight drop, sensor offline, implausible reading |
| `markets` | `market_id`, `name`, `district`, `distance_km`, `transport_rate_per_km`, `flat_truck_cost_inr`, `capacity_kg`, `commission_pct`, `operating_hours` | Regional mandis (Mysuru APMC, Yeshwanthpur, KR Market, Mandya, Hassan, Local Mandi) |
| `market_prices` | `price_id`, `market_id`, `variety`, `grade`, `price_per_kg_inr`, `date`, `source` (`SAMPLE`/`AGMARKNET`) | Daily modal/grade price records |
| `buyers` | `buyer_id`, `name`, `category` (`hotel`/`processor`/`retailer`/`fpo`), `district`, `distance_km`, `accepted_qualities`, `price_band_min`, `price_band_max`, `phone`, `whatsapp`, `source` | Seeded Rescue Mode alternative buyers (`SAMPLE`) |
| `recommendations` | `rec_id`, `uid`, `crate_id`, `category` (`SELL_FIRST`/`SELL_SOON`/`HOLD`), `shelf_life_min_days`, `shelf_life_max_days`, `risk`, `confidence`, `best_market_id`, `expected_net_inr`, `factors`, `created_at` | Saved decision snapshots for accuracy tracking |
| `actions` | `action_id`, `uid`, `crate_id`, `rule_key`, `title`, `priority`, `instructions`, `status` (`pending`/`done_verifying`/`worked`/`not_yet`), `baseline_temp`, `baseline_humidity`, `verified_temp`, `verified_humidity`, `completed_at`, `verified_at` | Storage Advisor checklist & before/after verification |
| `sales` | `sale_id`, `uid`, `crate_id`, `batch_id`, `market_or_buyer`, `sold_kg`, `price_per_kg_inr`, `transport_cost_inr`, `commission_inr`, `net_received_inr`, `sold_at` | Realized sales ledger |
| `losses` | `loss_id`, `uid`, `crate_id`, `batch_id`, `spoiled_kg`, `estimated_loss_inr`, `cause`, `recorded_at`, `audit_trail` | Spoilage/shrinkage ledger with audit history |
| `outcomes` | `outcome_id`, `uid`, `crate_id`, `rec_id`, `farmer_action`, `actual_shelf_life_days`, `actual_spoilage_pct`, `actual_price_per_kg`, `actual_transport_inr`, `recorded_at` | Closed-loop outcomes for Learning Engine calibration |
| `rules_config` | `version`, `rules`, `pending_adjustments`, `updated_by`, `updated_at` | Editable shelf-life rules + bounded admin-approved calibration proposals |
| `assistant_logs` | `log_id`, `uid`, `language`, `question`, `intent`, `reply`, `grounded_data`, `created_at` | Grounded voice/text interaction audit log |

---

## 4. Explicit Assumptions

1. **Zero-Key Local Execution:** Since Firebase service credentials and live Agmarknet keys may not be present during evaluation, the backend ships with a **Local JSON-persisted Emulator Mode** (`USE_FIREBASE=false` default) that mirrors Firestore collections, enforces identical `uid`/role checks, and supports one-tap `Demo farmer` + `Admin` sign-in. Flipping `USE_FIREBASE=true` activates Firebase Admin SDK verification & Firestore storage.
2. **Existing Sensor Bridge Compatibility:** The existing Node server (`localhost:5001`) emits `temperature`, `humidity`, `soilPct`, `ldrPct` without a load cell (`weight_kg`). When connected to TomatoVerse, `temperature`, `humidity`, `ldrPct` (sunlight exposure), and `soilPct` (isolated pre-harvest moisture) are marked `LIVE`, while crate `weight_kg` stays `MANUAL`/`SAMPLE` unless an HX711-equipped node posts `weight_kg` to `/ingest/reading`.
3. **Agmarknet Adapter:** Implemented as a clean `MarketDataAdapter` interface with `SampleMarketAdapter` active and `AgmarknetAdapter` explicitly stubbed (`NotImplementedError` / `status: "planned"`) to prevent fake live price claims.
4. **Split-Sale Optimizer:** Uses deterministic deadline-constrained greedy assignment with shared-vehicle trip consolidation and 2-opt/exact small-crate refinement (since smallholders typically manage 3–25 crates at once, exact/greedy+swap runs in < 5 ms with zero heavy solver binary issues on Windows, while keeping an optional `ortools` refinement hook documented).
5. **Tech Stack Additions Justified in README:** `qrcode.react` (or lightweight SVG QR generator) for printable crate QR labels; `pytest` + `httpx` for backend test suite; `vite-plugin-pwa` or custom service worker + web manifest for Android installability and offline caching.
