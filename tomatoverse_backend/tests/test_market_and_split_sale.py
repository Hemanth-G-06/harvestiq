from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    import pytest
except ImportError:  # pragma: no cover
    class _DummyPytest:
        @staticmethod
        def fixture(fn):
            return fn
    pytest = _DummyPytest()
from app.db.store import LocalEmulatorStore
from app.services.market_engine import AgmarknetAdapter, compute_market_net_return, rank_markets_for_load
from app.services.split_sale import optimize_split_sale_plan


@pytest.fixture
def store(tmp_path):
    s = LocalEmulatorStore(db_path=tmp_path / "test_db.json")
    s.reset_for_tests()
    return s


def test_net_return_math_and_highest_price_warning(store):
    # For a single 25kg crate, Bengaluru Yeshwanthpur has highest sticker price (₹32/kg Grade A)
    # but ₹2050 truck cost makes its net return NEGATIVE compared to Mysuru APMC!
    res = rank_markets_for_load(weight_kg=25.0, grade="A", risk="Low", shared_crates_in_trip=1, store=store)
    assert res["highest_price_not_best_net"] is True
    assert res["highest_gross_market"]["market_id"] == "bengaluru_yeshwanthpur"
    assert res["best_market"]["market_id"] != "bengaluru_yeshwanthpur"
    assert res["best_market"]["net_return_total_inr"] > res["highest_gross_market"]["net_return_total_inr"]

    # Check waterfall arithmetic exactness
    best = res["best_market"]
    expected_net = round(
        best["gross_total_inr"]
        - best["transport_total_inr"]
        - best["commission_total_inr"]
        - best["quality_discount_total_inr"],
        2,
    )
    assert abs(best["net_return_total_inr"] - expected_net) < 0.05


def test_agmarknet_adapter_stub_does_not_fabricate(store):
    adapter = AgmarknetAdapter()
    raised = False
    try:
        adapter.get_markets_with_prices(store)
    except NotImplementedError:
        raised = True
    assert raised is True


def test_split_sale_optimizer_beats_nearest_market_baseline(store):
    today = datetime.now(timezone.utc).date().isoformat()
    yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()

    for idx, (stage, hdate) in enumerate(
        [("pink", yesterday), ("turning", yesterday), ("turning", today), ("breaker", today)], start=1
    ):
        store.set(
            "crates",
            f"CRATE-OPT-{idx}",
            {
                "crate_id": f"CRATE-OPT-{idx}",
                "uid": "demo-farmer-mysuru",
                "label": f"Crate {idx}",
                "variety": "arka_rakshak",
                "ripeness_stage": stage,
                "harvest_date": hdate,
                "initial_weight_kg": 25.0,
                "current_weight_kg": 25.0,
                "farmer_damage_pct": 0.0,
                "status": "active",
            },
        )

    plan = optimize_split_sale_plan("demo-farmer-mysuru", store=store)
    assert len(plan["plan"]) == 4
    assert plan["combined_net_return_inr"] >= plan["baseline_nearest_market_inr"]
    assert plan["extra_earned_inr"] >= 0
