# TOMATOVERSE REST & SSE API Reference

Base URL: `http://localhost:8000` (OpenAPI interactive docs available at `/docs`).

## Auth & Onboarding
- `POST /auth/demo-farmer` — One-tap Demo Farmer login + seeds 4 Mysuru crates (`SAMPLE` tagged).
- `POST /auth/demo-admin` — Admin agronomist login.
- `POST /auth/phone/request-otp` / `POST /auth/phone/verify-otp` — Phone + OTP authentication (Local emulator OTP: `123456`).
- `POST /auth/email` — Email/password login or signup.
- `GET /me` · `PATCH /me/onboarding` — Read/update farmer profile, language, default market, and moisture sensor type.

## Sensor Ingestion & Preserved Bridge
- `POST /ingest/reading` (`X-Device-Token` header) — ESP32 telemetry ingestion with calibration offsets, plausibility bounds, and threshold alerts.
- `POST /readings/manual` — Manual farmer entry when hardware is offline (`MANUAL` badge).
- `GET /sensor-bridge/status` — Status of connection to untouched `:5001` Node sensor bridge (`Crate & Storage Sensor Bridge`).
- `POST /simulator/toggle?enabled=true|false` — Switchable `SIMULATED` sensor stream.
- `GET /devices` · `POST /devices` · `PATCH /devices/{device_id}/calibration` — Register ESP32 devices and adjust temp/humidity/tare offsets.

## Crates, Shelf-Life & Recommendations
- `GET /crates` · `POST /crates` · `PATCH /crates/{crate_id}` · `DELETE /crates/{crate_id}`
- `GET /crates/{crate_id}/status` — Shelf-life range (`ESTIMATE`), risk, confidence, grade, and plain-language `"Why?"` factors.
- `GET /crates/{crate_id}/readings` — Time-series readings.
- `GET /recommendations/sell-first` — Ranked Sell-First Board (`SELL_FIRST` / `SELL_SOON` / `HOLD`).
- `GET /alerts` · `POST /alerts/{alert_id}/ack`

## Markets, Split-Sale, Rescue & Storage Advisor
- `GET /markets` — Regional Karnataka markets (`SAMPLE`, Agmarknet adapter explicitly stubbed).
- `POST /markets/net-return` — Net return per kg & total ₹ with waterfall breakdown and highest-price warning.
- `GET /plan/split-sale` — Deadline-constrained + shared-vehicle trip optimizer vs nearest-market baseline.
- `GET /rescue/{crate_id}` — Urgency-scored local buyers (`SAMPLE`) with `tel:` & `wa.me` links + Rescue Plan.
- `GET /advisor/{crate_id}` · `POST /advisor/actions/{action_id}/done` · `POST /advisor/actions/{action_id}/verify`

## Inventory, Losses, Learning, Voice & Export
- `GET /batches` · `POST /batches` · `POST /sales` · `POST /losses`
- `POST /outcomes` — Record realized shelf-life, spoilage %, price, and transport cost.
- `GET /analytics/summary` — Revenue, loss %, top loss causes, prediction accuracy, money saved, and gated Loss Pattern Insight.
- `POST /assistant/ask` — Grounded multilingual (`en`, `kn`, `hi`) decision assistant.
- `GET /export/csv` — Download crates, sales, and losses CSV.
- `GET /events/stream?token=...` — Real-time Server-Sent Events stream.
