from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytest

from app.modules.harvest_optimizer.service import generate_optimizer_plan
from app.modules.harvest_vision.service import register_batch
from app.modules.mandi_connect.service import add_manual_price, register_buyer, submit_offer
from app.modules.smart_logistics.service import (
    add_transport_option,
    create_transport_request,
    export_sales_and_deliveries_csv,
    find_shared_delivery_matches,
    record_completed_sale,
    transition_transport_status,
)
from app.schemas.models import (
    BatchCreateRequest,
    BuyerCreateRequest,
    CompletedSaleCreate,
    ManualMarketPriceRequest,
    OfferCreateRequest,
    RipenessStage,
    TransportOptionCreateRequest,
    TransportRequestCreate,
    TransportStatusUpdate,
)


def test_optimizer_ranking_split_sale_and_logistics_atomic_inventory(db):
    today = datetime.now(timezone.utc).date()
    # Batch 1: Red, harvested 2 days ago (urgent SELL FIRST)
    b1 = register_batch(
        BatchCreateRequest(
            batch_name="Urgent Red Lot",
            variety="naati_local",
            harvest_date=(today - timedelta(days=2)).isoformat(),
            quantity_crates=4,
            initial_weight_kg=100.0,
            location="Varuna",
            ripeness_stage=RipenessStage.RED,
            grade="B",
            defect_pct=16.0,
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )["batch"]

    # Batch 2: Mature Green, harvested today (HOLD)
    b2 = register_batch(
        BatchCreateRequest(
            batch_name="Fresh Green Lot",
            variety="arka_rakshak",
            harvest_date=today.isoformat(),
            quantity_crates=4,
            initial_weight_kg=100.0,
            location="Varuna",
            ripeness_stage=RipenessStage.GREEN,
            grade="A",
            defect_pct=0.0,
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )["batch"]

    # Add mandi prices + capped high-paying buyer offer (60 kg < 100 kg -> triggers split sale!)
    add_manual_price(ManualMarketPriceRequest(market_id="local_mandi", grade="A", price_per_kg_inr=18.0), entered_by="demo-farmer-mysuru", db=db)
    add_manual_price(ManualMarketPriceRequest(market_id="local_mandi", grade="B", price_per_kg_inr=16.0), entered_by="demo-farmer-mysuru", db=db)
    add_manual_price(ManualMarketPriceRequest(market_id="mysuru_apmc", grade="A", price_per_kg_inr=28.0), entered_by="demo-farmer-mysuru", db=db)
    add_manual_price(ManualMarketPriceRequest(market_id="mysuru_apmc", grade="B", price_per_kg_inr=24.0), entered_by="demo-farmer-mysuru", db=db)

    buyer = register_buyer(
        BuyerCreateRequest(
            name="Kuvempunagar Fresh",
            buyer_type="retailer",
            contact="+919845000444",
            location="Mysuru",
            district="Mysuru",
            distance_km=8.0,
            accepted_grades=["A", "B"],
            accepted_quantity_kg=60.0,
        ),
        uid="demo-buyer-mysuru",
        db=db,
    )
    submit_offer(
        OfferCreateRequest(
            buyer_id=buyer["buyer_id"],
            grade="B",
            price_per_kg_inr=27.0,
            quantity_kg=60.0,
            valid_until=(today + timedelta(days=2)).isoformat(),
            pickup_terms="farm_pickup",
        ),
        db=db,
    )

    user = db.query_one("SELECT * FROM users WHERE uid = ?", ("demo-farmer-mysuru",))
    opt = generate_optimizer_plan(user=user, db=db, persist=True)
    recs = opt["recommendations"]
    assert len(recs) == 2
    assert recs[0]["batch_id"] == b1["batch_id"]
    assert recs[0]["category"] == "SELL FIRST"
    assert recs[1]["category"] == "HOLD"
    assert len(recs[0]["split_plan"]) >= 2  # Split between buyer offer (60 kg) and Mysuru APMC (40 kg)
    assert opt["summary"]["extra_vs_baseline_inr"] > 0
    assert len(recs[0]["calculation"]["formula_steps"]) >= 4

    # SmartLogistics: vehicle option, two compatible requests -> shared delivery match
    veh = add_transport_option(
        TransportOptionCreateRequest(
            vehicle_type="Tata Ace",
            capacity_kg=500.0,
            rate_per_km_inr=16.0,
            loading_charge_inr=100.0,
            base_location="Mysuru",
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )
    req_dt = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    tr1 = create_transport_request(
        TransportRequestCreate(
            batch_id=b1["batch_id"],
            pickup_location="Varuna",
            destination="Mysuru APMC (Bandipalya)",
            destination_district="Mysuru",
            quantity_kg=60.0,
            required_datetime=req_dt,
            estimated_distance_km=14.0,
            vehicle_id=veh["vehicle_id"],
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )
    tr2 = create_transport_request(
        TransportRequestCreate(
            batch_id=b2["batch_id"],
            pickup_location="Varuna",
            destination="Mysuru APMC (Bandipalya)",
            destination_district="Mysuru",
            quantity_kg=80.0,
            required_datetime=req_dt,
            estimated_distance_km=16.0,
            vehicle_id=veh["vehicle_id"],
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )
    matches = find_shared_delivery_matches(db=db)["matches"]
    assert len(matches) == 1
    assert matches[0]["members"][0]["shared_cost_inr"] < matches[0]["members"][0]["solo_cost_inr"]

    # Status transition: valid vs invalid
    with pytest.raises(ValueError):
        transition_transport_status(tr1["request_id"], TransportStatusUpdate(status="Delivered"), uid="demo-farmer-mysuru", db=db)

    tr1 = transition_transport_status(tr1["request_id"], TransportStatusUpdate(status="Confirmed"), uid="demo-farmer-mysuru", db=db)
    tr1 = transition_transport_status(tr1["request_id"], TransportStatusUpdate(status="In Transit"), uid="demo-farmer-mysuru", db=db)
    tr1 = transition_transport_status(tr1["request_id"], TransportStatusUpdate(status="Delivered"), uid="demo-farmer-mysuru", db=db)
    assert tr1["status"] == "Delivered"
    assert len(tr1["history"]) == 4

    # Completed sale updates inventory atomically & blocks overselling
    sale_res = record_completed_sale(
        CompletedSaleCreate(
            batch_id=b1["batch_id"],
            buyer_or_market="Kuvempunagar Fresh",
            quantity_kg=60.0,
            price_per_kg_inr=27.0,
            transport_cost_inr=0.0,
            commission_inr=0.0,
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )
    assert sale_res["batch"]["sold_weight_kg"] == 60.0
    assert sale_res["batch"]["remaining_weight_kg"] == 40.0
    assert sale_res["batch"]["status"] == "partial"

    with pytest.raises(ValueError, match="Overselling blocked"):
        record_completed_sale(
            CompletedSaleCreate(
                batch_id=b1["batch_id"],
                buyer_or_market="Mysuru APMC",
                quantity_kg=45.0,
                price_per_kg_inr=24.0,
            ),
            uid="demo-farmer-mysuru",
            db=db,
        )

    csv_text = export_sales_and_deliveries_csv(uid="demo-farmer-mysuru", db=db)
    assert b1["batch_id"] in csv_text
    assert "SALE" in csv_text
