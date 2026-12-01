from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.core.config import load_platform_rules
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.schemas.models import (
    CompletedSaleCreate,
    TransportOptionCreateRequest,
    TransportRequestCreate,
    TransportStatusUpdate,
)

VALID_TRANSITIONS = {
    "Requested": {"Confirmed"},
    "Confirmed": {"In Transit"},
    "In Transit": {"Delivered"},
    "Delivered": set(),
}


def _logistics_assumptions() -> Dict[str, Any]:
    rules = load_platform_rules().get("smart_logistics", {})
    return rules.get(
        "assumptions",
        {
            "default_rate_per_km_inr": 18.0,
            "default_loading_charge_inr": 100.0,
            "default_other_charge_inr": 50.0,
            "round_trip_multiplier": 1.0,
            "compatible_route_max_distance_diff_km": 20.0,
            "pickup_window_default_hours": 4.0,
        },
    )


def estimate_transport_cost(
    distance_km: float,
    vehicle: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    assumptions = _logistics_assumptions()
    rate = float(vehicle["rate_per_km_inr"]) if vehicle else float(assumptions.get("default_rate_per_km_inr", 18.0))
    flat_fee = float(vehicle.get("flat_fee_inr", 0.0)) if vehicle else 0.0
    loading = float(vehicle.get("loading_charge_inr", assumptions.get("default_loading_charge_inr", 100.0))) if vehicle else float(assumptions.get("default_loading_charge_inr", 100.0))
    other = float(assumptions.get("default_other_charge_inr", 50.0))
    mult = float(assumptions.get("round_trip_multiplier", 1.0))

    distance_cost = round(distance_km * rate * mult, 2)
    total = round(distance_cost + flat_fee + loading + other, 2)
    return {
        "distance_km": round(distance_km, 2),
        "rate_per_km_inr": rate,
        "round_trip_multiplier": mult,
        "distance_cost_inr": distance_cost,
        "flat_fee_inr": round(flat_fee, 2),
        "loading_charge_inr": round(loading, 2),
        "other_charge_inr": round(other, 2),
        "total_estimated_cost_inr": total,
        "assumptions_source": "Settings (smart_logistics.assumptions)",
    }


def add_transport_option(
    payload: TransportOptionCreateRequest,
    uid: str,
    is_sample: bool = False,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    vehicle_type = payload.vehicle_type.strip()
    base_location = payload.base_location.strip()
    if len(vehicle_type) < 2:
        raise ValueError("Please enter a valid vehicle type (for example: Tata Ace or Tempo).")
    if len(base_location) < 2:
        raise ValueError("Please enter the vehicle's home place or base town.")

    vid = new_id("veh")
    now = utc_now_iso()
    source = "SAMPLE" if is_sample else "MANUAL"
    db.execute(
        """
        INSERT INTO transport_options (
            vehicle_id, uid, vehicle_type, capacity_kg, rate_per_km_inr, flat_fee_inr,
            loading_charge_inr, base_location, contact, available, source, is_sample, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
        """,
        (
            vid,
            uid,
            vehicle_type,
            round(payload.capacity_kg, 2),
            round(payload.rate_per_km_inr, 2),
            round(payload.flat_fee_inr, 2),
            round(payload.loading_charge_inr, 2),
            base_location,
            payload.contact.strip() if payload.contact else None,
            source,
            1 if is_sample else 0,
            now,
        ),
    )
    row = db.query_one("SELECT * FROM transport_options WHERE vehicle_id = ?", (vid,))
    if row:
        row["available"] = bool(row["available"])
        row["is_sample"] = bool(row["is_sample"])
    return row or {}


def list_transport_options(db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    rows = db.query_all("SELECT * FROM transport_options ORDER BY available DESC, capacity_kg ASC")
    for r in rows:
        r["available"] = bool(r["available"])
        r["is_sample"] = bool(r["is_sample"])
    return rows


def create_transport_request(
    payload: TransportRequestCreate,
    uid: str,
    role: str = "farmer",
    is_sample: bool = False,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    pickup = payload.pickup_location.strip()
    destination = payload.destination.strip()
    dest_district = payload.destination_district.strip()
    if len(pickup) < 2:
        raise ValueError("Please enter where the crop batch should be picked up.")
    if len(destination) < 2:
        raise ValueError("Please enter the destination market or buyer.")
    if len(dest_district) < 2:
        raise ValueError("Please enter the destination district.")
    if not _parse_iso_dt(payload.required_datetime):
        raise ValueError("Please choose a valid pick-up date and time.")

    batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,))
    if not batch:
        raise KeyError("Batch not found")
    if role != "admin" and batch["uid"] != uid:
        raise PermissionError("Access denied to this batch")
    if payload.quantity_kg > float(batch["remaining_weight_kg"]):
        raise ValueError(
            f"Requested weight ({payload.quantity_kg} kg) exceeds remaining batch inventory ({batch['remaining_weight_kg']} kg)"
        )

    vehicle = None
    if payload.vehicle_id:
        vehicle = db.query_one("SELECT * FROM transport_options WHERE vehicle_id = ?", (payload.vehicle_id,))
        if not vehicle:
            raise KeyError("Selected vehicle option not found")
        if not bool(vehicle.get("available", 1)):
            raise ValueError("The selected vehicle is currently unavailable. Please choose another vehicle.")
        if payload.quantity_kg > float(vehicle["capacity_kg"]):
            raise ValueError(
                f"Weight ({payload.quantity_kg} kg) exceeds the selected vehicle capacity ({vehicle['capacity_kg']} kg)"
            )

    breakdown = estimate_transport_cost(payload.estimated_distance_km, vehicle)
    req_id = new_id("treq")
    now = utc_now_iso()

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO transport_requests (
                request_id, uid, batch_id, pickup_location, destination, destination_district,
                quantity_kg, required_datetime, window_hours, requirements, vehicle_id,
                estimated_distance_km, estimated_cost_inr, cost_breakdown_json, status,
                is_sample, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Requested', ?, ?, ?)
            """,
            (
                req_id,
                batch["uid"],
                payload.batch_id,
                pickup,
                destination,
                dest_district,
                round(payload.quantity_kg, 2),
                payload.required_datetime,
                payload.window_hours,
                payload.requirements.strip() if payload.requirements else None,
                payload.vehicle_id,
                round(payload.estimated_distance_km, 2),
                breakdown["total_estimated_cost_inr"],
                json.dumps(breakdown),
                1 if is_sample else 0,
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO deliveries (delivery_id, request_id, batch_id, uid, status_from, status_to, notes, updated_by, updated_at)
            VALUES (?, ?, ?, ?, NULL, 'Requested', 'Transport request submitted', ?, ?)
            """,
            (new_id("del"), req_id, payload.batch_id, batch["uid"], uid, now),
        )

    return get_transport_request(req_id, db=db)


def _enrich_transport_request(row: Dict[str, Any], db: Database) -> Dict[str, Any]:
    row["cost_breakdown"] = json.loads(row.pop("cost_breakdown_json", "{}"))
    row["is_sample"] = bool(row.get("is_sample"))
    row["history"] = db.query_all("SELECT * FROM deliveries WHERE request_id = ? ORDER BY updated_at ASC", (row["request_id"],))
    batch = db.query_one("SELECT batch_name FROM batches WHERE batch_id = ?", (row["batch_id"],))
    row["batch_name"] = batch["batch_name"] if batch else None
    if row.get("vehicle_id"):
        veh = db.query_one(
            "SELECT vehicle_type, capacity_kg, rate_per_km_inr FROM transport_options WHERE vehicle_id = ?",
            (row["vehicle_id"],),
        )
        row["vehicle_type"] = veh["vehicle_type"] if veh else None
        row["vehicle_capacity_kg"] = veh["capacity_kg"] if veh else None
    else:
        row["vehicle_type"] = None
        row["vehicle_capacity_kg"] = None
    return row


def get_transport_request(request_id: str, db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    row = db.query_one("SELECT * FROM transport_requests WHERE request_id = ?", (request_id,))
    if not row:
        raise KeyError("Transport request not found")
    return _enrich_transport_request(row, db)


def list_transport_requests(uid: str, role: str = "farmer", db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    if role == "admin":
        rows = db.query_all("SELECT * FROM transport_requests ORDER BY created_at DESC")
    else:
        rows = db.query_all("SELECT * FROM transport_requests WHERE uid = ? ORDER BY created_at DESC", (uid,))
    return [_enrich_transport_request(r, db) for r in rows]


def transition_transport_status(
    request_id: str,
    payload: TransportStatusUpdate,
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    req = get_transport_request(request_id, db=db)
    if role != "admin" and req["uid"] != uid:
        raise PermissionError("Access denied")

    curr = req["status"]
    nxt = payload.status
    if nxt not in VALID_TRANSITIONS.get(curr, set()):
        allowed = sorted(VALID_TRANSITIONS.get(curr, set()))
        raise ValueError(f"Invalid status transition '{curr}' -> '{nxt}'. Allowed next states: {allowed}")

    now = utc_now_iso()
    with db.transaction() as conn:
        conn.execute(
            "UPDATE transport_requests SET status = ?, updated_at = ? WHERE request_id = ?",
            (nxt, now, request_id),
        )
        conn.execute(
            """
            INSERT INTO deliveries (delivery_id, request_id, batch_id, uid, status_from, status_to, notes, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id("del"), request_id, req["batch_id"], req["uid"], curr, nxt, payload.notes or f"Moved to {nxt}", uid, now),
        )

    return get_transport_request(request_id, db=db)


def _parse_iso_dt(dt_str: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except Exception:
        return None


def find_shared_delivery_matches(db: Optional[Database] = None) -> Dict[str, Any]:
    """
    Matches open (`Requested`) transport requests by:
      1. Compatible route (same destination or same district within detour threshold)
      2. Overlapping pickup time window
      3. Remaining vehicle capacity
    Shows shared cost per farmer (proportional to kg) vs solo trip cost.
    """
    db = db or get_db()
    assumptions = _logistics_assumptions()
    max_dist_diff = float(assumptions.get("compatible_route_max_distance_diff_km", 20.0))

    requests = db.query_all("SELECT * FROM transport_requests WHERE status = 'Requested' ORDER BY required_datetime ASC")
    vehicles = db.query_all("SELECT * FROM transport_options WHERE available = 1 ORDER BY capacity_kg DESC")

    groups: List[Dict[str, Any]] = []
    used = set()

    for i, r1 in enumerate(requests):
        if r1["request_id"] in used:
            continue
        dt1 = _parse_iso_dt(r1["required_datetime"])
        if not dt1:
            continue
        end1 = dt1 + timedelta(hours=float(r1.get("window_hours", 4.0)))

        # Pick vehicle: explicit vehicle on r1 or smallest available vehicle fitting r1
        veh = None
        if r1.get("vehicle_id"):
            veh = next((v for v in vehicles if v["vehicle_id"] == r1["vehicle_id"]), None)
        if not veh:
            fitting = [v for v in vehicles if float(v["capacity_kg"]) >= float(r1["quantity_kg"])]
            veh = fitting[-1] if fitting else None

        max_cap = float(veh["capacity_kg"]) if veh else 1000.0
        cluster = [r1]
        cluster_kg = float(r1["quantity_kg"])

        for r2 in requests[i + 1 :]:
            if r2["request_id"] in used:
                continue
            dt2 = _parse_iso_dt(r2["required_datetime"])
            if not dt2:
                continue
            end2 = dt2 + timedelta(hours=float(r2.get("window_hours", 4.0)))

            same_dest = r1["destination"].strip().lower() == r2["destination"].strip().lower()
            same_dist = r1["destination_district"].strip().lower() == r2["destination_district"].strip().lower()
            dist_ok = abs(float(r1["estimated_distance_km"]) - float(r2["estimated_distance_km"])) <= max_dist_diff
            window_overlap = max(dt1, dt2) <= min(end1, end2)
            cap_ok = (cluster_kg + float(r2["quantity_kg"])) <= max_cap

            if (same_dest or (same_dist and dist_ok)) and window_overlap and cap_ok:
                cluster.append(r2)
                cluster_kg += float(r2["quantity_kg"])

        if len(cluster) >= 2:
            for c in cluster:
                used.add(c["request_id"])
            max_distance = max(float(c["estimated_distance_km"]) for c in cluster)
            trip_est = estimate_transport_cost(max_distance, veh)
            shared_total_cost = trip_est["total_estimated_cost_inr"]

            members = []
            for c in cluster:
                solo_cost = float(c["estimated_cost_inr"])
                share_ratio = float(c["quantity_kg"]) / max(0.1, cluster_kg)
                shared_cost = round(shared_total_cost * share_ratio, 2)
                savings = round(solo_cost - shared_cost, 2)
                members.append({
                    "request_id": c["request_id"],
                    "batch_id": c["batch_id"],
                    "uid": c["uid"],
                    "pickup_location": c["pickup_location"],
                    "destination": c["destination"],
                    "quantity_kg": c["quantity_kg"],
                    "solo_cost_inr": solo_cost,
                    "shared_cost_inr": shared_cost,
                    "savings_inr": savings,
                })

            groups.append({
                "match_key": f"match_{cluster[0]['request_id']}",
                "route_corridor": f"{cluster[0]['destination_district']} -> {cluster[0]['destination']}",
                "vehicle": veh,
                "total_capacity_kg": max_cap,
                "combined_quantity_kg": round(cluster_kg, 2),
                "remaining_capacity_kg": round(max(0.0, max_cap - cluster_kg), 2),
                "total_trip_cost_inr": shared_total_cost,
                "cost_split_method": "Proportional by batch weight (kg)",
                "assumptions": trip_est,
                "members": members,
                "calculation_source": "ESTIMATE",
            })

    return {"matches": groups, "assumptions": assumptions}


def record_completed_sale(
    payload: CompletedSaleCreate,
    uid: str,
    role: str = "farmer",
    is_sample: bool = False,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """
    Atomically records a completed sale AND updates batch sold_weight_kg, remaining_weight_kg,
    status, and inventory_history in ONE SQLite transaction. Blocks overselling.
    """
    db = db or get_db()
    if payload.idempotency_key:
        existing = db.query_one("SELECT * FROM sales WHERE idempotency_key = ? AND uid = ?", (payload.idempotency_key, uid))
        if existing:
            batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (existing["batch_id"],))
            return {"sale": existing, "batch": batch, "idempotent_replay": True}

    sale_id = new_id("sale")
    now = utc_now_iso()

    with db.transaction() as conn:
        batch_row = conn.execute("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,)).fetchone()
        if not batch_row:
            raise KeyError("Batch not found")
        batch = dict(batch_row)
        if role != "admin" and batch["uid"] != uid:
            raise PermissionError("Access denied to this batch")

        remaining = float(batch["remaining_weight_kg"])
        if payload.quantity_kg > remaining + 1e-6:
            raise ValueError(
                f"Overselling blocked: tried to sell {payload.quantity_kg} kg, but only {remaining} kg remains in {payload.batch_id}."
            )

        gross = payload.quantity_kg * payload.price_per_kg_inr
        net_received = round(
            gross - payload.transport_cost_inr - payload.commission_inr - payload.quality_discount_inr,
            2,
        )

        conn.execute(
            """
            INSERT INTO sales (
                sale_id, uid, batch_id, buyer_or_market, target_type, target_id,
                quantity_kg, price_per_kg_inr, transport_cost_inr, commission_inr,
                quality_discount_inr, net_received_inr, delivery_id, idempotency_key,
                is_sample, sold_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sale_id,
                batch["uid"],
                payload.batch_id,
                payload.buyer_or_market.strip(),
                payload.target_type,
                payload.target_id,
                round(payload.quantity_kg, 2),
                round(payload.price_per_kg_inr, 2),
                round(payload.transport_cost_inr, 2),
                round(payload.commission_inr, 2),
                round(payload.quality_discount_inr, 2),
                net_received,
                payload.delivery_id,
                payload.idempotency_key,
                1 if is_sample else 0,
                now,
            ),
        )

        new_sold = round(float(batch["sold_weight_kg"]) + payload.quantity_kg, 2)
        new_rem = max(0.0, round(remaining - payload.quantity_kg, 2))
        new_status = "sold" if new_rem <= 0.01 else "partial"
        new_pub_qty = min(float(batch.get("published_quantity_kg") or 0.0), new_rem)
        new_pub = 0 if new_rem <= 0.01 else (1 if batch.get("published") and new_pub_qty > 0.01 else 0)

        conn.execute(
            """
            UPDATE batches
            SET sold_weight_kg = ?, remaining_weight_kg = ?, status = ?,
                published = ?, published_quantity_kg = ?, updated_at = ?
            WHERE batch_id = ?
            """,
            (new_sold, new_rem, new_status, new_pub, round(new_pub_qty, 2), now, payload.batch_id),
        )
        conn.execute(
            """
            INSERT INTO inventory_history (
                history_id, batch_id, uid, event_type, delta_kg, remaining_after_kg, reference_id, notes, created_at
            ) VALUES (?, ?, ?, 'sale', ?, ?, ?, ?, ?)
            """,
            (
                new_id("inv"),
                payload.batch_id,
                batch["uid"],
                -round(payload.quantity_kg, 2),
                new_rem,
                sale_id,
                f"Sold {payload.quantity_kg} kg to {payload.buyer_or_market} @ ₹{payload.price_per_kg_inr}/kg",
                now,
            ),
        )

    sale_doc = db.query_one("SELECT * FROM sales WHERE sale_id = ?", (sale_id,))
    updated_batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,))
    return {"sale": sale_doc, "batch": updated_batch, "idempotent_replay": False}


def list_sales(uid: str, role: str = "farmer", q: Optional[str] = None, db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    sql = """
        SELECT s.*, b.batch_name
        FROM sales s
        LEFT JOIN batches b ON s.batch_id = b.batch_id
        WHERE 1=1
    """
    params: List[Any] = []
    if role != "admin":
        sql += " AND s.uid = ?"
        params.append(uid)
    if q:
        like = f"%{q.lower()}%"
        sql += " AND (LOWER(s.batch_id) LIKE ? OR LOWER(s.buyer_or_market) LIKE ? OR LOWER(s.sale_id) LIKE ? OR LOWER(COALESCE(b.batch_name, '')) LIKE ?)"
        params.extend([like, like, like, like])
    sql += " ORDER BY s.sold_at DESC"
    rows = db.query_all(sql, tuple(params))
    for r in rows:
        r["is_sample"] = bool(r.get("is_sample"))
    return rows


def export_sales_and_deliveries_csv(uid: str, role: str = "farmer", db: Optional[Database] = None) -> str:
    db = db or get_db()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["record_type", "id", "batch_id", "target_or_destination", "quantity_kg", "price_per_kg_inr", "transport_inr", "commission_inr", "net_inr", "status", "timestamp"])

    for s in list_sales(uid=uid, role=role, db=db):
        w.writerow([
            "SALE",
            s["sale_id"],
            s["batch_id"],
            s["buyer_or_market"],
            s["quantity_kg"],
            s["price_per_kg_inr"],
            s["transport_cost_inr"],
            s["commission_inr"],
            s["net_received_inr"],
            "Completed",
            s["sold_at"],
        ])
    for r in list_transport_requests(uid=uid, role=role, db=db):
        w.writerow([
            "DELIVERY",
            r["request_id"],
            r["batch_id"],
            f"{r['pickup_location']} -> {r['destination']}",
            r["quantity_kg"],
            "",
            r["estimated_cost_inr"],
            "",
            "",
            r["status"],
            r["updated_at"],
        ])
    return out.getvalue()
