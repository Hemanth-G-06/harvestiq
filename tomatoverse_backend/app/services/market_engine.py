from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app.db.store import LocalEmulatorStore, get_store
from app.schemas.models import RiskLevel, SourceBadge


class MarketPriceAdapter(ABC):
    @abstractmethod
    def get_markets_with_prices(self, store: LocalEmulatorStore) -> List[Dict[str, Any]]:
        raise NotImplementedError


class SampleMarketAdapter(MarketPriceAdapter):
    """Active seeded Karnataka mandi dataset (explicitly labelled SAMPLE)."""

    def get_markets_with_prices(self, store: LocalEmulatorStore) -> List[Dict[str, Any]]:
        markets = store.list("markets")
        prices = store.list("market_prices")
        price_map: Dict[str, Dict[str, float]] = {}
        for p in prices:
            mid = p["market_id"]
            price_map.setdefault(mid, {})[p["grade"]] = float(p["price_per_kg_inr"])

        enriched = []
        for m in markets:
            mid = m["market_id"]
            m_copy = dict(m)
            if mid in price_map:
                m_copy["prices_by_grade"] = price_map[mid]
            m_copy["source"] = m_copy.get("source", SourceBadge.SAMPLE.value)
            enriched.append(m_copy)
        return enriched


class AgmarknetAdapter(MarketPriceAdapter):
    """
    Interface stub for future live Agmarknet / e-NAM market price feed integration.
    Explicitly raises NotImplementedError so no fake live prices are ever returned.
    """

    def get_markets_with_prices(self, store: LocalEmulatorStore) -> List[Dict[str, Any]]:
        raise NotImplementedError(
            "Agmarknet live feed adapter is not implemented yet. Using SampleMarketAdapter (SAMPLE)."
        )


def quality_discount_rate(risk: str, grade: str) -> float:
    base = {"Low": 0.0, "Medium": 0.05, "High": 0.14}.get(risk, 0.05)
    if grade == "C":
        base += 0.04
    return round(min(0.35, base), 3)


def compute_market_net_return(
    market: Dict[str, Any],
    weight_kg: float,
    grade: str = "B",
    risk: str = RiskLevel.MEDIUM.value,
    transport_rate_per_km: Optional[float] = None,
    flat_transport_override_inr: Optional[float] = None,
    shared_crates_in_trip: int = 1,
) -> Dict[str, Any]:
    prices = market.get("prices_by_grade", {})
    price_per_kg = float(prices.get(grade) or prices.get("B") or 20.0)
    gross_total = price_per_kg * weight_kg

    discount_rate = quality_discount_rate(risk, grade)
    quality_discount_total = gross_total * discount_rate
    quality_discount_per_kg = price_per_kg * discount_rate

    if flat_transport_override_inr is not None:
        trip_transport = float(flat_transport_override_inr)
    elif transport_rate_per_km is not None:
        trip_transport = float(market["distance_km"]) * float(transport_rate_per_km)
    else:
        trip_transport = float(market.get("flat_truck_cost_inr") or (float(market["distance_km"]) * float(market.get("transport_rate_per_km_inr", 18.0))))

    transport_total = trip_transport / max(1, shared_crates_in_trip)
    transport_per_kg = transport_total / weight_kg

    commission_pct = float(market.get("commission_pct", 4.0))
    commission_total = gross_total * (commission_pct / 100.0)
    commission_per_kg = price_per_kg * (commission_pct / 100.0)

    net_total = gross_total - quality_discount_total - transport_total - commission_total
    net_per_kg = net_total / weight_kg

    return {
        "market_id": market["market_id"],
        "market_name": market["name"],
        "district": market.get("district", ""),
        "distance_km": float(market["distance_km"]),
        "grade": grade,
        "weight_kg": round(weight_kg, 2),
        "shared_crates_in_trip": shared_crates_in_trip,
        "gross_price_per_kg": round(price_per_kg, 2),
        "gross_total_inr": round(gross_total, 2),
        "quality_discount_pct": round(discount_rate * 100.0, 1),
        "quality_discount_per_kg": round(quality_discount_per_kg, 2),
        "quality_discount_total_inr": round(quality_discount_total, 2),
        "transport_per_kg": round(transport_per_kg, 2),
        "transport_total_inr": round(transport_total, 2),
        "commission_pct": commission_pct,
        "commission_per_kg": round(commission_per_kg, 2),
        "commission_total_inr": round(commission_total, 2),
        "net_return_per_kg": round(net_per_kg, 2),
        "net_return_total_inr": round(net_total, 2),
        "price_source": market.get("source", SourceBadge.SAMPLE.value),
        "calculation_source": SourceBadge.ESTIMATE.value,
        "waterfall": [
            {"step": "Market Price", "per_kg": round(price_per_kg, 2), "total_inr": round(gross_total, 2)},
            {"step": "Transport", "per_kg": round(-transport_per_kg, 2), "total_inr": round(-transport_total, 2)},
            {"step": "Commission", "per_kg": round(-commission_per_kg, 2), "total_inr": round(-commission_total, 2)},
            {"step": "Quality Discount", "per_kg": round(-quality_discount_per_kg, 2), "total_inr": round(-quality_discount_total, 2)},
            {"step": "Net You Keep", "per_kg": round(net_per_kg, 2), "total_inr": round(net_total, 2)},
        ],
    }


def rank_markets_for_load(
    weight_kg: float,
    grade: str = "B",
    risk: str = RiskLevel.MEDIUM.value,
    transport_rate_per_km: Optional[float] = None,
    flat_transport_override_inr: Optional[float] = None,
    shared_crates_in_trip: int = 1,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    adapter = SampleMarketAdapter()
    markets = adapter.get_markets_with_prices(store)

    ranked = [
        compute_market_net_return(
            m,
            weight_kg=weight_kg,
            grade=grade,
            risk=risk,
            transport_rate_per_km=transport_rate_per_km,
            flat_transport_override_inr=flat_transport_override_inr,
            shared_crates_in_trip=shared_crates_in_trip,
        )
        for m in markets
    ]
    ranked.sort(key=lambda x: x["net_return_total_inr"], reverse=True)

    best_net = ranked[0] if ranked else None
    highest_gross = max(ranked, key=lambda x: x["gross_price_per_kg"]) if ranked else None

    highest_price_not_best_net = False
    warning_reason = None
    if best_net and highest_gross and best_net["market_id"] != highest_gross["market_id"]:
        diff = round(best_net["net_return_total_inr"] - highest_gross["net_return_total_inr"], 2)
        highest_price_not_best_net = True
        warning_reason = (
            f"{highest_gross['market_name']} has the highest headline price (₹{highest_gross['gross_price_per_kg']}/kg), "
            f"but transport (₹{highest_gross['transport_total_inr']}) + {highest_gross['commission_pct']}% commission "
            f"leaves ₹{diff:.0f} LESS net profit than {best_net['market_name']}!"
        )

    return {
        "ranked_markets": ranked,
        "best_market": best_net,
        "highest_gross_market": highest_gross,
        "highest_price_not_best_net": highest_price_not_best_net,
        "highest_price_warning": warning_reason,
        "price_source": SourceBadge.SAMPLE.value,
        "agmarknet_status": "stub_not_implemented",
    }
