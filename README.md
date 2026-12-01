# TOMATOVERSE — Smart Tomato Post-Harvest Intelligence Platform

> *"Every Crate Counts. Every Harvest Earns."*  
> Built for smallholder tomato farmers (< 2 hectares) starting in **Mysuru, Karnataka**, answering three core daily questions:
> 1. **Which crate should I sell first?**
> 2. **Where should I sell it (for highest net ₹ in hand)?**
> 3. **What should I do right now to prevent losses?**

---

## Preserved Existing Sensor Hardware & Bridge

Per project requirements, **all existing sensor firmware and sensor server code remain 100% untouched**:
- `iot/esp32/rootpulse_sensor.ino` — untouched
- `backend/` (Node.js MQTT + WebSocket sensor bridge on port `5001`) — untouched
- `frontend/src/hooks/useWebsocketTelemetry.js` & `frontend/src/pages/LiveSensorData.js` — untouched

**How TomatoVerse connects to the existing sensor stack:**
- Renamed in UI as **"Crate & Storage Sensor Bridge (Live ESP32)"**.
- `tomatoverse_backend/app/services/sensor_bridge.py` and `tomatoverse_frontend/src/hooks/useLiveStream.ts` listen to the `:5001` Node sensor bridge (`GET /api/telemetry/latest` & `ws://localhost:5001/ws`).
- Real hardware packets are tagged **`LIVE`** (`temperature` → crate ambient °C, `humidity` → crate RH %, `ldrPct` → sunlight exposure alert, `soilPct` → isolated **"Soil / Env Moisture – pre-harvest, optional"** card). Missing crate weight is **never** fabricated from soil/compaction readings.
- New HX711 + DHT22/SHT31 crate firmware is also provided in [`firmware/tomatoverse_crate_node.ino`](file:///d:/AGRIVERSE/firmware/tomatoverse_crate_node.ino) posting directly to `POST /ingest/reading` with `X-Device-Token` auth.

---

## Project Structure

- [`firmware/`](file:///d:/AGRIVERSE/firmware/) — TomatoVerse ESP32 crate node sketch (DHT22/SHT31 + HX711 + optional moisture), `config.h.example`, wiring diagram, and calibration guide.
- [`tomatoverse_backend/`](file:///d:/AGRIVERSE/tomatoverse_backend/) — Python FastAPI backend (ingestion, decision engine, market net-return, split-sale optimizer, rescue mode, storage advisor, inventory/loss, learning engine, grounded multilingual assistant, SSE stream, tests).
- [`tomatoverse_frontend/`](file:///d:/AGRIVERSE/tomatoverse_frontend/) — Mobile-first React + Vite + TypeScript + Tailwind PWA with Recharts, printable QR labels, Kannada/Hindi/English i18n, Web Speech API mic + TTS, and offline localStorage + Service Worker cache.
- [`data/`](file:///d:/AGRIVERSE/data/) — `shelf_life_rules.json` (every rule marked `"TO BE VERIFIED against ICAR/NHB/post-harvest literature"`), `sample_markets.json`, `sample_buyers.json`, `seed_demo.py`, `simulator.py`.
- [`docs/`](file:///d:/AGRIVERSE/docs/) — `ARCHITECTURE.md`, `IMPLEMENTED_VS_PLANNED.md`, `API_DOCS.md`, `DEMO_SCRIPT.md`, `firestore.rules`, `firestore.indexes.json`.

---

## One-Command Local Setup (Zero Keys Required)

### Option A: Windows One-Command Launcher
1. Copy `.env.example` to `.env` (optional; works with sensible local defaults).
2. Install frontend dependencies once:
   ```powershell
   cd tomatoverse_frontend
   npm install
   cd ..
   ```
3. Launch all 3 services (preserved `:5001` sensor bridge + `:8000` FastAPI + `:3000` Vite PWA):
   ```powershell
   npm start
   # or: .\start-tomatoverse.bat
   ```
   Or in two separate terminals:
   ```powershell
   # Terminal 1 (starts :5001 preserved sensor bridge + :8000 TOMATOVERSE FastAPI)
   cd backend && npm start

   # Terminal 2 (starts :3000 TOMATOVERSE frontend)
   cd frontend && npm start
   ```
4. Open **http://localhost:3000** and sign in with Password, Phone + OTP, or Create Account.

### Option B: Docker Compose
```bash
docker compose up --build
```

### Option C: Run Individual Services
```bash
# 1. FastAPI Backend (port 8000)
cd tomatoverse_backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2. Frontend PWA (port 5173)
cd tomatoverse_frontend
npm install
npm run dev
```

### Optional Sensor Simulator (Explicitly Flagged `SIMULATED`)
Toggle inside **Settings → Demo Sensor Simulator**, or run standalone:
```bash
python data/simulator.py --crate CRATE-MYS-001 --interval 15
```

---

## Running Unit & API Tests

```bash
# Run with pytest (if installed):
python -m pytest tomatoverse_backend/tests -v

# Or run with built-in zero-dependency runner:
python tomatoverse_backend/tests/run_tests.py
```

---

## Firebase Production Setup (Optional)

By default (`USE_FIREBASE=false`), the backend runs in **Local Emulator Mode** (`tomatoverse_backend/data_runtime/db.json`) so judges can test immediately without API keys. To switch to live Firebase Auth + Firestore:
1. Create a Firebase project and enable **Authentication** (Phone OTP + Email/Password) and **Firestore**.
2. Deploy security rules and indexes from [`docs/firestore.rules`](file:///d:/AGRIVERSE/docs/firestore.rules) and [`docs/firestore.indexes.json`](file:///d:/AGRIVERSE/docs/firestore.indexes.json).
3. Download a Firebase Admin service account JSON and set in `.env`:
   ```env
   USE_FIREBASE=true
   FIREBASE_CREDENTIALS_PATH=/path/to/serviceAccountKey.json
   ```

---

## Sensible Assumptions & Tech Stack Justifications

1. **Zero-Key Emulator Mode:** Mirrors all Firestore collections locally with identical `uid` isolation and role checks so evaluation works offline without cloud credentials.
2. **Deterministic QR SVG Component:** Implemented a dependency-free SVG matrix generator (`CrateQRModal.tsx`) so printable crate QR labels work offline and install fast without extra npm QR libraries.
3. **Greedy + Shared-Truck Consolidation Optimizer (`split_sale.py`):** Smallholders handle 3–25 crates at a time; coordinate-ascent over shared-vehicle trips solves deterministically in < 5 ms without C++ solver binary issues on Windows, while remaining replaceable by OR-Tools MILP for large FPO aggregations.
4. **Agmarknet Adapter:** Explicitly stubbed (`AgmarknetAdapter` raises `NotImplementedError`) so all demo prices remain clearly badged `SAMPLE`.
5. **Conservative Shelf-Life Guidance:** All rules in `data/shelf_life_rules.json` carry `"TO BE VERIFIED against ICAR/NHB/post-harvest literature"` and express shelf-life strictly as an `ESTIMATE` range with confidence level.
