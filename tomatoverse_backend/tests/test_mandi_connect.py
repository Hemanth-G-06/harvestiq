from __future__ import annotations

from app.modules.mandi_connect.providers import AgmarknetProvider
from app.modules.mandi_connect.service import (
    add_manual_price,
    calculate_net_return_comparison,
    get_price_history,
    list_mandis_and_prices,
    register_buyer,
    submit_offer,
)
from app.schemas.models import BuyerCreateRequest, ManualMarketPriceRequest, OfferCreateRequest


def test_mandiconnect_providers_offers_and_net_return_math(db):
    # 1. Agmarknet stub explicitly reports not connected and returns []
    ag = AgmarknetProvider()
    assert ag.status()["connected"] is False
    assert ag.status()["status"] == "not_connected"
    assert ag.get_latest_prices(db) == []

    # 2. Add MANUAL prices: Bengaluru has higher headline price (₹29/kg) but Mysuru APMC (₹26/kg) gives higher NET
    add_manual_price(ManualMarketPriceRequest(market_id="mysuru_apmc", grade="B", price_per_kg_inr=26.0), entered_by="demo-farmer-mysuru", db=db)
    add_manual_price(ManualMarketPriceRequest(market_id="bengaluru_kr", grade="B", price_per_kg_inr=29.0), entered_by="demo-farmer-mysuru", db=db)

    mkts = list_mandis_and_prices(location="Mysuru", db=db)
    mys_mkt = next(m for m in mkts["mandis"] if m["market_id"] == "mysuru_apmc")
    assert mys_mkt["prices"]["B"]["source"] == "MANUAL"

    hist = get_price_history(market_id="mysuru_apmc", db=db)
    assert len(hist) == 1

    # 3. Net-return math check for 100 kg Grade B Medium risk (4% + 4% = 8% quality discount)
    comp = calculate_net_return_comparison(quantity_kg=100.0, grade="B", risk_level="Medium", db=db)
    assert comp["highest_price_option"]["target_id"] == "bengaluru_kr"
    assert comp["best_net_option"]["target_id"] == "mysuru_apmc"
    assert comp["highest_price_not_best_net"] is True
    assert "LESS net return" in comp["highest_price_warning"]

    # Verify exact math on Mysuru APMC: gross 2600, transport 210, comm 4%=104, disc 8%=208 => 2078.0
    mys = comp["best_net_option"]
    assert mys["gross_total_inr"] == 2600.0
    assert mys["transport_cost_inr"] == 210.0
    assert mys["commission_inr"] == 104.0
    assert mys["quality_discount_inr"] == 208.0
    assert mys["net_return_total_inr"] == 2078.0

    # 4. Register buyer & submit farm-pickup offer
    buyer = register_buyer(
        BuyerCreateRequest(
            name="Hotel Annapurna",
            buyer_type="hotel",
            contact="+918212400222",
            location="Mysuru",
            district="Mysuru",
            distance_km=10.0,
            accepted_grades=["A", "B"],
            accepted_quantity_kg=150.0,
        ),
        uid="demo-buyer-mysuru",
        db=db,
    )
    offer = submit_offer(
        OfferCreateRequest(
            buyer_id=buyer["buyer_id"],
            grade="B",
            price_per_kg_inr=27.0,
            quantity_kg=60.0,
            valid_until="2026-12-05",
            pickup_terms="farm_pickup",
        ),
        db=db,
    )
    assert offer["buyer_id"] == buyer["buyer_id"]

    comp2 = calculate_net_return_comparison(quantity_kg=100.0, grade="B", risk_level="Low", db=db)
    assert any(o["target_type"] == "buyer_offer" for o in comp2["options"])
