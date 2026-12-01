from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from app.core.config import DATA_DIR, settings
from app.core.logging_config import logger


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    uid TEXT PRIMARY KEY,
    phone TEXT UNIQUE,
    email TEXT UNIQUE,
    password_hash TEXT,
    name TEXT NOT NULL,
    village TEXT NOT NULL DEFAULT 'Mysuru',
    district TEXT NOT NULL DEFAULT 'Mysuru',
    language TEXT NOT NULL DEFAULT 'en',
    role TEXT NOT NULL DEFAULT 'farmer' CHECK (role IN ('farmer', 'buyer', 'admin')),
    default_market_id TEXT NOT NULL DEFAULT 'mysuru_apmc',
    moisture_sensor_type TEXT NOT NULL DEFAULT 'unconfigured',
    moisture_prompt_answered INTEGER NOT NULL DEFAULT 0,
    onboarding_complete INTEGER NOT NULL DEFAULT 0,
    transport_rate_override_inr_km REAL,
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS batches (
    batch_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    batch_name TEXT NOT NULL,
    variety TEXT NOT NULL DEFAULT 'arka_rakshak',
    harvest_date TEXT NOT NULL,
    quantity_crates INTEGER NOT NULL DEFAULT 1,
    initial_weight_kg REAL NOT NULL CHECK (initial_weight_kg > 0),
    remaining_weight_kg REAL NOT NULL CHECK (remaining_weight_kg >= 0),
    sold_weight_kg REAL NOT NULL DEFAULT 0.0,
    spoiled_weight_kg REAL NOT NULL DEFAULT 0.0,
    location TEXT NOT NULL DEFAULT 'Mysuru',
    ripeness_stage TEXT NOT NULL DEFAULT 'turning',
    grade TEXT NOT NULL DEFAULT 'B',
    grade_source TEXT NOT NULL DEFAULT 'MANUAL',
    defect_pct REAL NOT NULL DEFAULT 0.0,
    cv_confidence REAL,
    cv_summary TEXT,
    storage_type TEXT NOT NULL DEFAULT 'ventilated_shed',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'partial', 'sold', 'archived')),
    notes TEXT,
    idempotency_key TEXT UNIQUE,
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_batches_uid_status ON batches(uid, status);
CREATE INDEX IF NOT EXISTS idx_batches_harvest_date ON batches(harvest_date);

CREATE TABLE IF NOT EXISTS batch_edit_history (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    edited_by TEXT NOT NULL,
    changes_json TEXT NOT NULL,
    reason TEXT,
    edited_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE,
    FOREIGN KEY (edited_by) REFERENCES users(uid)
);
CREATE INDEX IF NOT EXISTS idx_batch_history_batch ON batch_edit_history(batch_id);

CREATE TABLE IF NOT EXISTS batch_images (
    image_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    uid TEXT NOT NULL,
    file_path TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    ripeness_stage TEXT,
    color_distribution_json TEXT NOT NULL,
    defect_pct REAL NOT NULL DEFAULT 0.0,
    blur_score REAL NOT NULL DEFAULT 0.0,
    brightness_score REAL NOT NULL DEFAULT 0.0,
    tomato_coverage_pct REAL NOT NULL DEFAULT 0.0,
    confidence REAL NOT NULL DEFAULT 0.0,
    manual_verification_required INTEGER NOT NULL DEFAULT 0,
    reasoning TEXT NOT NULL,
    final_grade TEXT NOT NULL DEFAULT 'B',
    grade_source TEXT NOT NULL DEFAULT 'ESTIMATE',
    uploaded_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE,
    FOREIGN KEY (uid) REFERENCES users(uid)
);
CREATE INDEX IF NOT EXISTS idx_batch_images_batch ON batch_images(batch_id);

CREATE TABLE IF NOT EXISTS qr_codes (
    qr_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL UNIQUE,
    payload_url TEXT NOT NULL,
    svg_data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    device_token_hash TEXT NOT NULL,
    sensor_type TEXT NOT NULL DEFAULT 'DHT22+HX711',
    temp_offset REAL NOT NULL DEFAULT 0.0,
    humidity_offset REAL NOT NULL DEFAULT 0.0,
    weight_tare REAL NOT NULL DEFAULT 0.0,
    weight_scale REAL NOT NULL DEFAULT 1.0,
    status TEXT NOT NULL DEFAULT 'registered',
    last_seen TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid)
);

-- Separate mapping table beside existing sensor readings (never modifies sensor tables)
CREATE TABLE IF NOT EXISTS device_batch_map (
    map_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    uid TEXT NOT NULL,
    crate_label TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    linked_at TEXT NOT NULL,
    unlinked_at TEXT,
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE,
    FOREIGN KEY (uid) REFERENCES users(uid)
);
CREATE INDEX IF NOT EXISTS idx_device_batch_active ON device_batch_map(device_id, active);
CREATE INDEX IF NOT EXISTS idx_batch_device_active ON device_batch_map(batch_id, active);

-- Existing sensor readings table (preserved format; read-only consumer in FreshGuard)
CREATE TABLE IF NOT EXISTS readings (
    reading_id TEXT PRIMARY KEY,
    uid TEXT,
    crate_id TEXT,
    device_id TEXT NOT NULL,
    temperature_c REAL,
    humidity_pct REAL,
    weight_kg REAL,
    moisture_pct REAL,
    light_pct REAL,
    source TEXT NOT NULL DEFAULT 'LIVE',
    is_valid INTEGER NOT NULL DEFAULT 1,
    validation_flags_json TEXT NOT NULL DEFAULT '[]',
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_readings_device_ts ON readings(device_id, recorded_at);

-- Separate simulated feed table for Admin TEST MODE (never pollutes real readings)
CREATE TABLE IF NOT EXISTS test_sensor_readings (
    reading_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    batch_id TEXT,
    device_id TEXT NOT NULL,
    temperature_c REAL,
    humidity_pct REAL,
    weight_kg REAL,
    moisture_pct REAL,
    light_pct REAL,
    source TEXT NOT NULL DEFAULT 'SIMULATED',
    is_valid INTEGER NOT NULL DEFAULT 1,
    validation_flags_json TEXT NOT NULL DEFAULT '[]',
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_test_readings_batch_ts ON test_sensor_readings(batch_id, recorded_at);

CREATE TABLE IF NOT EXISTS sensor_reading_refs (
    ref_id TEXT PRIMARY KEY,
    reading_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    source_table TEXT NOT NULL CHECK (source_table IN ('readings', 'test_sensor_readings')),
    linked_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sensor_refs_batch ON sensor_reading_refs(batch_id);

CREATE TABLE IF NOT EXISTS freshness_assessments (
    assessment_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    uid TEXT NOT NULL,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('Low', 'Medium', 'High')),
    days_left_min REAL NOT NULL,
    days_left_max REAL NOT NULL,
    confidence TEXT NOT NULL CHECK (confidence IN ('Low', 'Medium', 'High')),
    weighted_temp_c REAL,
    weighted_humidity_pct REAL,
    weight_loss_pct REAL NOT NULL DEFAULT 0.0,
    moisture_pct REAL,
    moisture_isolated_note TEXT,
    factors_json TEXT NOT NULL,
    actions_json TEXT NOT NULL,
    data_source TEXT NOT NULL,
    assessed_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_freshness_batch ON freshness_assessments(batch_id, assessed_at);

CREATE TABLE IF NOT EXISTS alert_thresholds (
    threshold_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL UNIQUE,
    temp_high_c REAL NOT NULL DEFAULT 30.0,
    temp_critical_c REAL NOT NULL DEFAULT 34.0,
    temp_low_c REAL NOT NULL DEFAULT 10.0,
    humidity_high_pct REAL NOT NULL DEFAULT 95.0,
    humidity_low_pct REAL NOT NULL DEFAULT 75.0,
    sudden_weight_drop_pct REAL NOT NULL DEFAULT 3.5,
    offline_minutes REAL NOT NULL DEFAULT 15.0,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    batch_id TEXT,
    device_id TEXT,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High')),
    message TEXT NOT NULL,
    source TEXT NOT NULL,
    dedup_key TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    acknowledged_by TEXT,
    acknowledged_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_alerts_uid_ack ON alerts(uid, acknowledged);
CREATE INDEX IF NOT EXISTS idx_alerts_dedup ON alerts(dedup_key, acknowledged);

CREATE TABLE IF NOT EXISTS mandis (
    market_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    district TEXT NOT NULL,
    distance_km REAL NOT NULL,
    transport_rate_per_km_inr REAL NOT NULL DEFAULT 18.0,
    flat_truck_cost_inr REAL NOT NULL DEFAULT 250.0,
    commission_pct REAL NOT NULL DEFAULT 4.0,
    capacity_kg REAL NOT NULL DEFAULT 1500.0,
    operating_hours TEXT NOT NULL DEFAULT '06:00 - 14:00',
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS market_prices (
    price_id TEXT PRIMARY KEY,
    market_id TEXT NOT NULL,
    variety TEXT NOT NULL DEFAULT 'all',
    grade TEXT NOT NULL CHECK (grade IN ('A', 'B', 'C')),
    price_per_kg_inr REAL NOT NULL CHECK (price_per_kg_inr >= 0),
    source TEXT NOT NULL CHECK (source IN ('SAMPLE', 'MANUAL', 'AGMARKNET')),
    recorded_at TEXT NOT NULL,
    entered_by TEXT,
    is_sample INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (market_id) REFERENCES mandis(market_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_market_prices_mkt_ts ON market_prices(market_id, grade, recorded_at);

CREATE TABLE IF NOT EXISTS buyers (
    buyer_id TEXT PRIMARY KEY,
    uid TEXT,
    name TEXT NOT NULL,
    buyer_type TEXT NOT NULL,
    contact TEXT NOT NULL,
    whatsapp TEXT,
    location TEXT NOT NULL,
    district TEXT NOT NULL,
    distance_km REAL NOT NULL DEFAULT 12.0,
    accepted_grades_json TEXT NOT NULL DEFAULT '["A","B"]',
    accepted_quantity_kg REAL NOT NULL DEFAULT 500.0,
    min_quantity_kg REAL NOT NULL DEFAULT 10.0,
    notes TEXT,
    source TEXT NOT NULL DEFAULT 'MANUAL',
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS offers (
    offer_id TEXT PRIMARY KEY,
    buyer_id TEXT NOT NULL,
    batch_id TEXT,
    grade TEXT NOT NULL DEFAULT 'B',
    variety TEXT NOT NULL DEFAULT 'all',
    price_per_kg_inr REAL NOT NULL CHECK (price_per_kg_inr > 0),
    quantity_kg REAL NOT NULL CHECK (quantity_kg > 0),
    valid_until TEXT NOT NULL,
    pickup_terms TEXT NOT NULL DEFAULT 'farm_pickup',
    delivery_cost_inr REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'accepted', 'expired', 'cancelled')),
    source TEXT NOT NULL DEFAULT 'MANUAL',
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (buyer_id) REFERENCES buyers(buyer_id) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_offers_status ON offers(status, grade);

CREATE TABLE IF NOT EXISTS recommendations (
    rec_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('SELL FIRST', 'SELL SOON', 'HOLD')),
    urgency_score REAL NOT NULL,
    net_return_score REAL NOT NULL,
    total_score REAL NOT NULL,
    best_market_or_buyer TEXT NOT NULL,
    best_target_type TEXT NOT NULL,
    best_target_id TEXT NOT NULL,
    when_to_sell TEXT NOT NULL,
    expected_net_inr REAL NOT NULL,
    expected_net_per_kg REAL NOT NULL,
    inputs_json TEXT NOT NULL,
    formula_steps_json TEXT NOT NULL,
    why_json TEXT NOT NULL,
    split_plan_json TEXT NOT NULL,
    baseline_nearest_inr REAL NOT NULL,
    extra_vs_baseline_inr REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'ESTIMATE',
    created_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_recs_uid_ts ON recommendations(uid, created_at);

CREATE TABLE IF NOT EXISTS transport_options (
    vehicle_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    vehicle_type TEXT NOT NULL,
    capacity_kg REAL NOT NULL CHECK (capacity_kg > 0),
    rate_per_km_inr REAL NOT NULL CHECK (rate_per_km_inr >= 0),
    flat_fee_inr REAL NOT NULL DEFAULT 0.0,
    loading_charge_inr REAL NOT NULL DEFAULT 100.0,
    base_location TEXT NOT NULL,
    contact TEXT,
    available INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL DEFAULT 'MANUAL',
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid)
);

CREATE TABLE IF NOT EXISTS shared_deliveries (
    shared_id TEXT PRIMARY KEY,
    vehicle_id TEXT,
    route_corridor TEXT NOT NULL,
    destination TEXT NOT NULL,
    pickup_window_start TEXT NOT NULL,
    pickup_window_end TEXT NOT NULL,
    total_capacity_kg REAL NOT NULL,
    used_capacity_kg REAL NOT NULL DEFAULT 0.0,
    total_trip_cost_inr REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    assumptions_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (vehicle_id) REFERENCES transport_options(vehicle_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS transport_requests (
    request_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    pickup_location TEXT NOT NULL,
    destination TEXT NOT NULL,
    destination_district TEXT NOT NULL,
    quantity_kg REAL NOT NULL CHECK (quantity_kg > 0),
    required_datetime TEXT NOT NULL,
    window_hours REAL NOT NULL DEFAULT 4.0,
    requirements TEXT,
    vehicle_id TEXT,
    estimated_distance_km REAL NOT NULL DEFAULT 15.0,
    estimated_cost_inr REAL NOT NULL DEFAULT 0.0,
    cost_breakdown_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Requested' CHECK (status IN ('Requested', 'Confirmed', 'In Transit', 'Delivered')),
    shared_delivery_id TEXT,
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE,
    FOREIGN KEY (vehicle_id) REFERENCES transport_options(vehicle_id) ON DELETE SET NULL,
    FOREIGN KEY (shared_delivery_id) REFERENCES shared_deliveries(shared_id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_transport_req_uid ON transport_requests(uid, status);

CREATE TABLE IF NOT EXISTS deliveries (
    delivery_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    uid TEXT NOT NULL,
    status_from TEXT,
    status_to TEXT NOT NULL,
    notes TEXT,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (request_id) REFERENCES transport_requests(request_id) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sales (
    sale_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    buyer_or_market TEXT NOT NULL,
    target_type TEXT NOT NULL DEFAULT 'mandi',
    target_id TEXT,
    quantity_kg REAL NOT NULL CHECK (quantity_kg > 0),
    price_per_kg_inr REAL NOT NULL CHECK (price_per_kg_inr >= 0),
    transport_cost_inr REAL NOT NULL DEFAULT 0.0,
    commission_inr REAL NOT NULL DEFAULT 0.0,
    quality_discount_inr REAL NOT NULL DEFAULT 0.0,
    net_received_inr REAL NOT NULL,
    delivery_id TEXT,
    idempotency_key TEXT UNIQUE,
    is_sample INTEGER NOT NULL DEFAULT 0,
    sold_at TEXT NOT NULL,
    FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sales_uid_ts ON sales(uid, sold_at);

CREATE TABLE IF NOT EXISTS inventory_history (
    history_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    uid TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('registered', 'sale', 'spoilage', 'adjustment')),
    delta_kg REAL NOT NULL,
    remaining_after_kg REAL NOT NULL,
    reference_id TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE CASCADE,
    FOREIGN KEY (uid) REFERENCES users(uid)
);
CREATE INDEX IF NOT EXISTS idx_inventory_history_batch ON inventory_history(batch_id, created_at);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assistant_logs (
    log_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL,
    language TEXT NOT NULL,
    question TEXT NOT NULL,
    intent TEXT NOT NULL,
    reply TEXT NOT NULL,
    grounded_data_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class Database:
    """Thread-safe SQLite database with safe migrations, FK enforcement, and atomic transactions."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or settings.DATABASE_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialized = False
        self.init_and_migrate()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self.connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def query_all(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self.connect()
            try:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def query_one(self, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self.connect()
            try:
                row = conn.execute(sql, params).fetchone()
                return dict(row) if row is not None else None
            finally:
                conn.close()

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self.transaction() as conn:
            cur = conn.execute(sql, params)
            return cur.rowcount

    def init_and_migrate(self) -> None:
        with self._lock:
            conn = self.connect()
            try:
                conn.executescript(SCHEMA_SQL)
                conn.commit()
            finally:
                conn.close()

            self._apply_migration("001_seed_core_users_and_mandis", self._migration_001_seed_core)
            self._apply_migration("002_import_legacy_json_users_and_sensors", self._migration_002_import_legacy)
            self._apply_migration("003_harvestiq_auth_publish_offers", self._migration_003_harvestiq)
            self._initialized = True

    def _apply_migration(self, version: str, fn: Any) -> None:
        existing = self.query_one("SELECT version FROM schema_migrations WHERE version = ?", (version,))
        if existing:
            return
        with self.transaction() as conn:
            fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, utc_now_iso()),
            )
        logger.info("Applied database migration: %s", version)

    def _migration_001_seed_core(self, conn: sqlite3.Connection) -> None:
        now = utc_now_iso()
        core_users = [
            (
                "admin-tomatoverse",
                "+919845000999",
                "admin@tomatoverse.local",
                _hash_secret("admin1234"),
                "KVK Agronomist Admin",
                "Mysuru HQ",
                "Mysuru",
                "en",
                "admin",
                "mysuru_apmc",
                "none",
                1,
                1,
                0,
                now,
            ),
            (
                "demo-farmer-mysuru",
                "+919845000111",
                "demo.farmer@tomatoverse.local",
                _hash_secret("farmer1234"),
                "Ramesh Gowda",
                "Varuna",
                "Mysuru",
                "en",
                "farmer",
                "mysuru_apmc",
                "unconfigured",
                0,
                1,
                0,
                now,
            ),
            (
                "demo-buyer-mysuru",
                "+919845000333",
                "buyer@tomatoverse.local",
                _hash_secret("buyer1234"),
                "Mysuru Fresh Wholesale",
                "Bandipalya",
                "Mysuru",
                "en",
                "buyer",
                "mysuru_apmc",
                "none",
                1,
                1,
                0,
                now,
            ),
        ]
        for u in core_users:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (
                    uid, phone, email, password_hash, name, village, district, language, role,
                    default_market_id, moisture_sensor_type, moisture_prompt_answered, onboarding_complete,
                    is_sample, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                u,
            )

        # Reference mandis (market directory; prices themselves are SAMPLE via Test Mode or MANUAL via entry)
        markets_path = DATA_DIR / "sample_markets.json"
        if markets_path.exists():
            with markets_path.open("r", encoding="utf-8") as f:
                markets_doc = json.load(f)
            for m in markets_doc.get("markets", []):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO mandis (
                        market_id, name, location, district, distance_km,
                        transport_rate_per_km_inr, flat_truck_cost_inr, commission_pct,
                        capacity_kg, operating_hours, is_sample, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        m["market_id"],
                        m["name"],
                        m.get("district", "Mysuru"),
                        m.get("district", "Mysuru"),
                        float(m.get("distance_km", 15.0)),
                        float(m.get("transport_rate_per_km_inr", 18.0)),
                        float(m.get("flat_truck_cost_inr", 250.0)),
                        float(m.get("commission_pct", 4.0)),
                        float(m.get("capacity_kg", 1500.0)),
                        m.get("operating_hours", "06:00 - 14:00"),
                        now,
                    ),
                )

        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value_json, updated_at) VALUES (?, ?, ?)",
            ("test_mode_enabled", json.dumps({"enabled": False, "updated_by": "system"}), now),
        )

    def _migration_002_import_legacy(self, conn: sqlite3.Connection) -> None:
        legacy_path = settings.LEGACY_JSON_PATH
        if not legacy_path.exists():
            return
        try:
            with legacy_path.open("r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as exc:
            logger.warning("Could not read legacy db.json during migration: %s", exc)
            return

        # 1. Preserve all existing users
        for uid, u in (raw.get("users") or {}).items():
            role = u.get("role", "farmer")
            if role not in ("farmer", "buyer", "admin"):
                role = "farmer"
            conn.execute(
                """
                INSERT OR IGNORE INTO users (
                    uid, phone, email, password_hash, name, village, district, language, role,
                    default_market_id, moisture_sensor_type, moisture_prompt_answered,
                    onboarding_complete, transport_rate_override_inr_km, is_sample, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    uid,
                    u.get("phone"),
                    u.get("email"),
                    u.get("password_hash"),
                    u.get("name") or "Farmer",
                    u.get("village") or "Mysuru",
                    u.get("district") or "Mysuru",
                    u.get("language") or "en",
                    role,
                    u.get("default_market_id") or "mysuru_apmc",
                    u.get("moisture_sensor_type") or "unconfigured",
                    1 if u.get("moisture_prompt_answered") else 0,
                    1 if u.get("onboarding_complete") else 0,
                    u.get("transport_rate_override_inr_km"),
                    u.get("created_at") or utc_now_iso(),
                ),
            )

        # 2. Preserve existing registered devices
        for did, d in (raw.get("devices") or {}).items():
            owner_uid = d.get("uid") or "demo-farmer-mysuru"
            if not conn.execute("SELECT 1 FROM users WHERE uid = ?", (owner_uid,)).fetchone():
                owner_uid = "demo-farmer-mysuru"
            conn.execute(
                """
                INSERT OR IGNORE INTO devices (
                    device_id, uid, device_token_hash, sensor_type,
                    temp_offset, humidity_offset, weight_tare, weight_scale,
                    status, last_seen, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    did,
                    owner_uid,
                    d.get("device_token_hash") or _hash_secret("tv_dev_demo_token_001"),
                    d.get("sensor_type") or "DHT22+HX711",
                    float(d.get("temp_offset") or 0.0),
                    float(d.get("humidity_offset") or 0.0),
                    float(d.get("weight_tare") or 0.0),
                    float(d.get("weight_scale") or 1.0),
                    d.get("status") or "registered",
                    d.get("last_seen"),
                    utc_now_iso(),
                ),
            )

        # 3. Preserve existing sensor readings cleanly (real readings -> readings; simulated -> test_sensor_readings)
        for rid, r in (raw.get("readings") or {}).items():
            src = r.get("source") or "LIVE"
            if src in ("SIMULATED", "SAMPLE"):
                continue  # Never pollute real sensor readings table with old sample/simulated entries
            conn.execute(
                """
                INSERT OR IGNORE INTO readings (
                    reading_id, uid, crate_id, device_id, temperature_c, humidity_pct,
                    weight_kg, moisture_pct, light_pct, source, is_valid, validation_flags_json, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    r.get("uid"),
                    r.get("crate_id"),
                    r.get("device_id") or "esp32-01",
                    r.get("temperature_c"),
                    r.get("humidity_pct"),
                    r.get("weight_kg"),
                    r.get("moisture_pct"),
                    r.get("light_pct"),
                    src,
                    1 if r.get("is_valid", True) else 0,
                    json.dumps(r.get("validation_flags") or []),
                    r.get("recorded_at") or utc_now_iso(),
                ),
            )

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    @staticmethod
    def _normalize_mobile(raw: Optional[str]) -> Optional[str]:
        if not raw:
            return None
        digits = "".join(ch for ch in str(raw) if ch.isdigit())
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        elif len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 10 and digits.isdigit():
            return digits
        return None

    def _migration_003_harvestiq(self, conn: sqlite3.Connection) -> None:
        # 1. Extend users table safely without deleting existing users
        self._ensure_column(conn, "users", "mobile_number", "TEXT")
        self._ensure_column(conn, "users", "state", "TEXT NOT NULL DEFAULT 'Karnataka'")
        self._ensure_column(conn, "users", "preferred_language", "TEXT NOT NULL DEFAULT 'en'")
        self._ensure_column(conn, "users", "failed_login_count", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column(conn, "users", "locked_until", "TEXT")
        self._ensure_column(conn, "users", "needs_mobile_setup", "INTEGER NOT NULL DEFAULT 0")

        # Normalize existing phones into 10-digit unique mobile_number; mark accounts missing valid mobile/bcrypt
        existing_users = conn.execute("SELECT uid, phone, password_hash, language FROM users").fetchall()
        seen_mobiles = set()
        for u in existing_users:
            norm = self._normalize_mobile(u["phone"])
            if norm and norm not in seen_mobiles:
                seen_mobiles.add(norm)
                needs_setup = 0 if u["password_hash"] else 1
                conn.execute(
                    "UPDATE users SET mobile_number = ?, preferred_language = COALESCE(?, 'en'), needs_mobile_setup = ? WHERE uid = ?",
                    (norm, u["language"], needs_setup, u["uid"]),
                )
            else:
                conn.execute(
                    "UPDATE users SET preferred_language = COALESCE(?, 'en'), needs_mobile_setup = 1 WHERE uid = ?",
                    (u["language"], u["uid"]),
                )

        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_mobile_unique ON users(mobile_number) WHERE mobile_number IS NOT NULL"
        )

        # 2. Sessions, password_reset_otps, login_rate_limits, notifications
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                uid TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_uid_revoked ON sessions(uid, revoked);

            CREATE TABLE IF NOT EXISTS password_reset_otps (
                otp_id TEXT PRIMARY KEY,
                mobile_number TEXT NOT NULL,
                otp_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 5,
                used INTEGER NOT NULL DEFAULT 0,
                last_sent_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_otp_mobile ON password_reset_otps(mobile_number, created_at);

            CREATE TABLE IF NOT EXISTS login_rate_limits (
                rate_key TEXT PRIMARY KEY,
                attempts INTEGER NOT NULL DEFAULT 0,
                window_start TEXT NOT NULL,
                locked_until TEXT
            );

            CREATE TABLE IF NOT EXISTS notifications (
                notification_id TEXT PRIMARY KEY,
                uid TEXT NOT NULL,
                type TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                reference_id TEXT,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (uid) REFERENCES users(uid) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_notifications_uid_read ON notifications(uid, is_read, created_at);
            """
        )

        # 3. Extend batches for Farmer Publish-for-Buyers
        self._ensure_column(conn, "batches", "published", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column(conn, "batches", "published_quantity_kg", "REAL NOT NULL DEFAULT 0.0")
        self._ensure_column(conn, "batches", "asking_price_per_kg_inr", "REAL")
        self._ensure_column(conn, "batches", "published_at", "TEXT")
        self._ensure_column(conn, "batches", "state", "TEXT NOT NULL DEFAULT 'Karnataka'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_published ON batches(published, remaining_weight_kg)")

        # 4. Upgrade offers table to support pending/accepted/rejected/countered/expired/cancelled & counter details
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(offers)").fetchall()}
        if "counter_price_per_kg_inr" not in cols:
            conn.executescript(
                """
                PRAGMA foreign_keys = OFF;
                CREATE TABLE offers_new (
                    offer_id TEXT PRIMARY KEY,
                    buyer_id TEXT NOT NULL,
                    buyer_uid TEXT,
                    farmer_uid TEXT,
                    batch_id TEXT,
                    grade TEXT NOT NULL DEFAULT 'B',
                    variety TEXT NOT NULL DEFAULT 'all',
                    price_per_kg_inr REAL NOT NULL CHECK (price_per_kg_inr > 0),
                    quantity_kg REAL NOT NULL CHECK (quantity_kg > 0),
                    valid_until TEXT NOT NULL,
                    pickup_terms TEXT NOT NULL DEFAULT 'farm_pickup',
                    delivery_cost_inr REAL NOT NULL DEFAULT 0.0,
                    note TEXT,
                    counter_price_per_kg_inr REAL,
                    counter_quantity_kg REAL,
                    counter_note TEXT,
                    status TEXT NOT NULL DEFAULT 'pending' CHECK (
                        status IN ('pending', 'open', 'accepted', 'rejected', 'countered', 'expired', 'cancelled')
                    ),
                    source TEXT NOT NULL DEFAULT 'MANUAL',
                    is_sample INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    FOREIGN KEY (buyer_id) REFERENCES buyers(buyer_id) ON DELETE CASCADE,
                    FOREIGN KEY (batch_id) REFERENCES batches(batch_id) ON DELETE SET NULL
                );
                INSERT INTO offers_new (
                    offer_id, buyer_id, batch_id, grade, variety, price_per_kg_inr, quantity_kg,
                    valid_until, pickup_terms, delivery_cost_inr, status, source, is_sample, created_at
                )
                SELECT
                    offer_id, buyer_id, batch_id, grade, variety, price_per_kg_inr, quantity_kg,
                    valid_until, pickup_terms, delivery_cost_inr,
                    CASE WHEN status = 'open' THEN 'pending' ELSE status END,
                    source, is_sample, created_at
                FROM offers;
                DROP TABLE offers;
                ALTER TABLE offers_new RENAME TO offers;
                CREATE INDEX IF NOT EXISTS idx_offers_status ON offers(status, grade);
                CREATE INDEX IF NOT EXISTS idx_offers_batch ON offers(batch_id, status);
                PRAGMA foreign_keys = ON;
                """
            )

    def reset_for_tests(self) -> None:
        with self._lock:
            if self.db_path.exists():
                self.db_path.unlink()
            wal = self.db_path.with_suffix(".db-wal")
            shm = self.db_path.with_suffix(".db-shm")
            if wal.exists():
                wal.unlink()
            if shm.exists():
                shm.unlink()
            # Avoid importing legacy user db during unit tests
            orig_legacy = settings.LEGACY_JSON_PATH
            try:
                settings.LEGACY_JSON_PATH = Path("__nonexistent_test_legacy__.json")
                self.init_and_migrate()
            finally:
                settings.LEGACY_JSON_PATH = orig_legacy


_DB_SINGLETON: Optional[Database] = None


def get_db() -> Database:
    global _DB_SINGLETON
    if _DB_SINGLETON is None:
        _DB_SINGLETON = Database()
    return _DB_SINGLETON


def set_db_for_tests(db: Database) -> None:
    global _DB_SINGLETON
    _DB_SINGLETON = db
