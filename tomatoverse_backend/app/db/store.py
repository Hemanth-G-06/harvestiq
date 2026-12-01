from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import DATA_DIR, settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


class LocalEmulatorStore:
    """
    Zero-key local JSON-backed emulator mirroring the 13+ Firestore collections.
    Thread-safe and immediately ready for tests, offline demos, and judge evaluation.
    """

    COLLECTIONS = [
        "users",
        "devices",
        "crates",
        "batches",
        "readings",
        "alerts",
        "markets",
        "market_prices",
        "buyers",
        "recommendations",
        "actions",
        "sales",
        "losses",
        "outcomes",
        "rules_config",
        "assistant_logs",
    ]

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or settings.LOCAL_DB_PATH
        self._lock = threading.RLock()
        self._data: Dict[str, Dict[str, Dict[str, Any]]] = {c: {} for c in self.COLLECTIONS}
        self._load_or_initialize()

    def _load_or_initialize(self) -> None:
        with self._lock:
            if self.db_path.exists():
                raw = _load_json(self.db_path, {})
                for c in self.COLLECTIONS:
                    self._data[c] = raw.get(c, {})
                if not self._data["markets"] or not self._data["rules_config"]:
                    self._seed_reference_data()
                    self._persist()
            else:
                self._seed_reference_data()
                self._persist()

    def _seed_reference_data(self) -> None:
        rules = _load_json(DATA_DIR / "shelf_life_rules.json", {})
        if rules:
            self._data["rules_config"]["active"] = {
                "id": "active",
                **rules,
                "pending_adjustments": [],
                "updated_by": "system_seed",
                "updated_at": utc_now_iso(),
            }

        markets_doc = _load_json(DATA_DIR / "sample_markets.json", {"markets": [], "date": "2026-12-01"})
        for m in markets_doc.get("markets", []):
            mid = m["market_id"]
            self._data["markets"][mid] = m
            for grade, price in m.get("prices_by_grade", {}).items():
                pid = f"{mid}_{grade}"
                self._data["market_prices"][pid] = {
                    "price_id": pid,
                    "market_id": mid,
                    "variety": "all",
                    "grade": grade,
                    "price_per_kg_inr": price,
                    "date": markets_doc.get("date", utc_now_iso()[:10]),
                    "source": m.get("source", "SAMPLE"),
                }

        buyers_doc = _load_json(DATA_DIR / "sample_buyers.json", {"buyers": []})
        for b in buyers_doc.get("buyers", []):
            self._data["buyers"][b["buyer_id"]] = b

        # Seed default Demo Farmer & Admin profiles
        self._data["users"].setdefault(
            "demo-farmer-mysuru",
            {
                "uid": "demo-farmer-mysuru",
                "phone": "+919845000111",
                "email": "demo.farmer@tomatoverse.local",
                "name": "Ramesh Gowda",
                "village": "Varuna",
                "district": "Mysuru",
                "language": "en",
                "role": "farmer",
                "default_market_id": "mysuru_apmc",
                "moisture_sensor_type": "unconfigured",
                "moisture_prompt_answered": False,
                "onboarding_complete": True,
                "simulator_enabled": False,
                "created_at": utc_now_iso(),
            },
        )
        self._data["users"].setdefault(
            "admin-tomatoverse",
            {
                "uid": "admin-tomatoverse",
                "phone": "+919845000999",
                "email": "admin@tomatoverse.local",
                "name": "KVK Agronomist Admin",
                "village": "Mysuru HQ",
                "district": "Mysuru",
                "language": "en",
                "role": "admin",
                "default_market_id": "mysuru_apmc",
                "moisture_sensor_type": "none",
                "moisture_prompt_answered": True,
                "onboarding_complete": True,
                "simulator_enabled": False,
                "created_at": utc_now_iso(),
            },
        )

    def _persist(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.db_path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)
        tmp.replace(self.db_path)

    def reset_for_tests(self) -> None:
        with self._lock:
            self._data = {c: {} for c in self.COLLECTIONS}
            self._seed_reference_data()
            self._persist()

    def get(self, collection: str, doc_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            doc = self._data.get(collection, {}).get(doc_id)
            return json.loads(json.dumps(doc)) if doc is not None else None

    def set(self, collection: str, doc_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._data.setdefault(collection, {})[doc_id] = json.loads(json.dumps(data))
            self._persist()
            return self.get(collection, doc_id)  # type: ignore[return-value]

    def update(self, collection: str, doc_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            existing = self._data.get(collection, {}).get(doc_id)
            if existing is None:
                return None
            existing.update(json.loads(json.dumps(patch)))
            self._persist()
            return self.get(collection, doc_id)

    def delete(self, collection: str, doc_id: str) -> bool:
        with self._lock:
            if doc_id in self._data.get(collection, {}):
                del self._data[collection][doc_id]
                self._persist()
                return True
            return False

    def list(self, collection: str, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._data.get(collection, {}).values())
            if filters:
                filtered = []
                for item in items:
                    if all(item.get(k) == v for k, v in filters.items()):
                        filtered.append(item)
                items = filtered
            return json.loads(json.dumps(items))

    @staticmethod
    def new_id(prefix: str) -> str:
        return f"{prefix}_{uuid.uuid4().hex[:10]}"


_STORE_SINGLETON: Optional[LocalEmulatorStore] = None


def get_store() -> LocalEmulatorStore:
    global _STORE_SINGLETON
    if _STORE_SINGLETON is None:
        _STORE_SINGLETON = LocalEmulatorStore()
    return _STORE_SINGLETON
