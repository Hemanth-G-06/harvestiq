# HARVESTIQ REST & SSE API Reference

Base URL: `http://localhost:8000` (OpenAPI interactive docs available at `/docs`).

## Auth, Roles & Profile Security
- `GET /auth/states` — Official Indian States & Union Territories dropdown list.
- `POST /auth/register` — 10-digit mobile + bcrypt password registration with explicit `role` (`farmer` | `buyer`).
- `POST /auth/login` — Mobile + password + role check (`httpOnly` cookie + Bearer token), rate-limited with 5-attempt lockout.
- `POST /auth/logout` — Revokes server-side session & clears cookie.
- `POST /auth/forgot-password/request|verify|reset` — Single-use hashed 6-digit OTP reset flow (`SmsProvider` + Dev Mode banner).
- `GET /me` · `PATCH /settings/profile` · `POST /settings/change-password` · `POST /settings/change-mobile/request-otp|verify`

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
