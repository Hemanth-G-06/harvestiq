from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.db.database import Database, get_db, new_id, utc_now_iso


class MarketPriceProvider(ABC):
    provider_name: str

    @abstractmethod
    def get_latest_prices(
        self,
        db: Database,
        market_id: Optional[str] = None,
        district: Optional[str] = None,
        grade: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError


class SampleProvider(MarketPriceProvider):
    provider_name = "SAMPLE"

    def get_latest_prices(
        self,
        db: Database,
        market_id: Optional[str] = None,
        district: Optional[str] = None,
        grade: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT mp.*, m.name AS market_name, m.location, m.district, m.distance_km,
                   m.transport_rate_per_km_inr, m.flat_truck_cost_inr, m.commission_pct
            FROM market_prices mp
            JOIN mandis m ON m.market_id = mp.market_id
            WHERE mp.source = 'SAMPLE'
        """
        params: List[Any] = []
        if market_id:
            sql += " AND mp.market_id = ?"
            params.append(market_id)
        if district:
            sql += " AND LOWER(m.district) LIKE ?"
            params.append(f"%{district.lower()}%")
        if grade:
            sql += " AND mp.grade = ?"
            params.append(grade.upper())
        sql += " ORDER BY mp.recorded_at DESC"
        rows = db.query_all(sql, tuple(params))
        return _dedup_latest_by_market_grade(rows)


class ManualProvider(MarketPriceProvider):
    provider_name = "MANUAL"

    def get_latest_prices(
        self,
        db: Database,
        market_id: Optional[str] = None,
        district: Optional[str] = None,
        grade: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT mp.*, m.name AS market_name, m.location, m.district, m.distance_km,
                   m.transport_rate_per_km_inr, m.flat_truck_cost_inr, m.commission_pct
            FROM market_prices mp
            JOIN mandis m ON m.market_id = mp.market_id
            WHERE mp.source = 'MANUAL'
        """
        params: List[Any] = []
        if market_id:
            sql += " AND mp.market_id = ?"
            params.append(market_id)
        if district:
            sql += " AND LOWER(m.district) LIKE ?"
            params.append(f"%{district.lower()}%")
        if grade:
            sql += " AND mp.grade = ?"
            params.append(grade.upper())
        sql += " ORDER BY mp.recorded_at DESC"
        rows = db.query_all(sql, tuple(params))
        return _dedup_latest_by_market_grade(rows)

    def add_price(
        self,
        db: Database,
        market_id: str,
        grade: str,
        price_per_kg_inr: float,
        variety: str,
        entered_by: str,
        recorded_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        mandi = db.query_one("SELECT * FROM mandis WHERE market_id = ?", (market_id,))
        if not mandi:
            raise KeyError(f"Market '{market_id}' not found")
        pid = new_id("mp")
        ts = recorded_at or utc_now_iso()
        db.execute(
            """
            INSERT INTO market_prices (price_id, market_id, variety, grade, price_per_kg_inr, source, recorded_at, entered_by, is_sample)
            VALUES (?, ?, ?, ?, ?, 'MANUAL', ?, ?, 0)
            """,
            (pid, market_id, variety, grade.upper(), round(price_per_kg_inr, 2), ts, entered_by),
        )
        return db.query_one("SELECT * FROM market_prices WHERE price_id = ?", (pid,)) or {}


class AgmarknetProvider(MarketPriceProvider):
    """
    Explicitly marked not connected until Agmarknet / e-NAM API credentials and endpoint are verified.
    Never fabricates live market prices.
    """

    provider_name = "AGMARKNET"

    def status(self) -> Dict[str, Any]:
        configured = bool(settings.AGMARKNET_API_KEY and settings.AGMARKNET_API_URL)
        return {
            "provider": "AgmarknetProvider",
            "connected": False,
            "configured": configured,
            "status": "not_connected",
            "message": "Not connected: live Agmarknet/e-NAM feed requires verified API credentials and source endpoint.",
        }

    def get_latest_prices(
        self,
        db: Database,
        market_id: Optional[str] = None,
        district: Optional[str] = None,
        grade: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        return []


def _dedup_latest_by_market_grade(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    latest: List[Dict[str, Any]] = []
    for r in rows:
        key = (r["market_id"], r["grade"])
        if key not in seen:
            seen.add(key)
            latest.append(r)
    return latest
