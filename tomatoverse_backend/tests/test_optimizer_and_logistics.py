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


def test_smart_logistics_validation_and_enrichment(db):
    import asyncio
    import httpx
    from app.core.config import settings
    from app.main import app
    from app.modules.smart_logistics.service import list_sales, list_transport_requests

    settings.ENABLE_SENSOR_BRIDGE_POLL = False

    def call_api(method: str, url: str, **kwargs):
        async def _call():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, url, **kwargs)
        return asyncio.run(_call())

    # Register a fresh farmer user via auth API
    reg = call_api(
        "POST",
        "/auth/register",
        json={
            "full_name": "Kaveri Farmer",
            "mobile_number": "9845112233",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mandya",
            "state": "Karnataka",
            "role": "farmer",
            "preferred_language": "en",
        },
    )
    assert reg.status_code == 200
    uid = reg.json()["user"]["uid"]
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    today = datetime.now(timezone.utc).date()
    batch = register_batch(
        BatchCreateRequest(
            batch_name="Plot 2 Onion Harvest",
            variety="naati_local",
            harvest_date=today.isoformat(),
            quantity_crates=4,
            initial_weight_kg=80.0,
            location="Mandya",
            ripeness_stage=RipenessStage.TURNING,
            grade="A",
            defect_pct=0.0,
        ),
        uid=uid,
        db=db,
    )["batch"]

    # Whitespace-only vehicle fields rejected via HTTP API
    bad_veh = call_api(
        "POST",
        "/smart-logistics/options",
        headers=headers,
        json={
            "vehicle_type": "   ",
            "capacity_kg": 300.0,
            "rate_per_km_inr": 15.0,
            "loading_charge_inr": 50.0,
            "base_location": "Mandya",
        },
    )
    assert bad_veh.status_code == 400

    veh_res = call_api(
        "POST",
        "/smart-logistics/options",
        headers=headers,
        json={
            "vehicle_type": "Mini Tempo",
            "capacity_kg": 50.0,
            "rate_per_km_inr": 20.0,
            "loading_charge_inr": 100.0,
            "base_location": "Mandya",
            "contact": "9876543210",
        },
    )
    assert veh_res.status_code == 200
    veh = veh_res.json()["option"]

    # Rejects invalid pickup date/time
    bad_dt = call_api(
        "POST",
        "/smart-logistics/requests",
        headers=headers,
        json={
            "batch_id": batch["batch_id"],
            "pickup_location": "Mandya Farm",
            "destination": "Mysuru APMC",
            "destination_district": "Mysuru",
            "quantity_kg": 40.0,
            "required_datetime": "not-a-date",
            "estimated_distance_km": 20.0,
        },
    )
    assert bad_dt.status_code == 400

    # Rejects weight > vehicle capacity
    over_cap = call_api(
        "POST",
        "/smart-logistics/requests",
        headers=headers,
        json={
            "batch_id": batch["batch_id"],
            "pickup_location": "Mandya Farm",
            "destination": "Mysuru APMC",
            "destination_district": "Mysuru",
            "quantity_kg": 60.0,
            "required_datetime": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
            "estimated_distance_km": 20.0,
            "vehicle_id": veh["vehicle_id"],
        },
    )
    assert over_cap.status_code == 400
    assert "capacity" in over_cap.json()["detail"].lower()

    # Valid booking via HTTP API enriches batch_name and vehicle_type
    req_dt = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    created_res = call_api(
        "POST",
        "/smart-logistics/requests",
        headers=headers,
        json={
            "batch_id": batch["batch_id"],
            "pickup_location": "Mandya Farm",
            "destination": "Mysuru APMC",
            "destination_district": "Mysuru",
            "quantity_kg": 40.0,
            "required_datetime": req_dt,
            "estimated_distance_km": 20.0,
            "vehicle_id": veh["vehicle_id"],
            "requirements": "Morning pick-up",
        },
    )
    assert created_res.status_code == 200
    created = created_res.json()["request"]
    assert created["batch_name"] == "Plot 2 Onion Harvest"
    assert created["vehicle_type"] == "Mini Tempo"
    assert created["status"] == "Requested"
    assert created["estimated_cost_inr"] == 550.0  # 20*20 + 100 + 50

    # Status transition via HTTP API
    conf_res = call_api(
        "PATCH",
        f"/smart-logistics/requests/{created['request_id']}/status",
        headers=headers,
        json={"status": "Confirmed"},
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["request"]["status"] == "Confirmed"

    # Invalid skip transition via HTTP API
    bad_trans = call_api(
        "PATCH",
        f"/smart-logistics/requests/{created['request_id']}/status",
        headers=headers,
        json={"status": "Delivered"},
    )
    assert bad_trans.status_code == 400

    # Cost estimate endpoint
    res_ok = call_api("GET", f"/smart-logistics/cost-estimate?distance_km=14&vehicle_id={veh['vehicle_id']}", headers=headers)
    assert res_ok.status_code == 200
    est = res_ok.json()["estimate"]
    assert est["distance_km"] == 14.0
    assert est["rate_per_km_inr"] == 20.0
    assert est["total_estimated_cost_inr"] == 430.0  # 14*20 + 100 + 50

    res_missing = call_api("GET", "/smart-logistics/cost-estimate?distance_km=14&vehicle_id=veh_does_not_exist", headers=headers)
    assert res_missing.status_code == 404

    # Completed sale via HTTP API & overselling guard
    sale_res = call_api(
        "POST",
        "/smart-logistics/sales",
        headers=headers,
        json={
            "batch_id": batch["batch_id"],
            "buyer_or_market": "Mysuru APMC",
            "quantity_kg": 30.0,
            "price_per_kg_inr": 22.0,
            "transport_cost_inr": 150.0,
            "commission_inr": 30.0,
        },
    )
    assert sale_res.status_code == 200
    assert sale_res.json()["batch"]["remaining_weight_kg"] == 50.0

    sales_list = call_api("GET", "/smart-logistics/sales?q=Onion", headers=headers)
    assert sales_list.status_code == 200
    assert len(sales_list.json()["sales"]) == 1
    assert sales_list.json()["sales"][0]["batch_name"] == "Plot 2 Onion Harvest"

    csv_res = call_api("GET", "/smart-logistics/export/csv", headers=headers)
    assert csv_res.status_code == 200
    assert batch["batch_id"] in csv_res.text
