from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Optional

from app.db.store import LocalEmulatorStore, get_store, utc_now_iso
from app.schemas.models import LossCreate, SaleCreate


def record_sale(
    payload: SaleCreate,
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    crate = store.get("crates", payload.crate_id)
    if not crate or crate.get("uid") != uid:
        raise ValueError("Crate not found")

    gross = payload.sold_kg * payload.price_per_kg_inr
    net_received = round(gross - payload.transport_cost_inr - payload.commission_inr, 2)
    sale_id = store.new_id("sale")
    sale_doc = store.set(
        "sales",
        sale_id,
        {
            "sale_id": sale_id,
            "uid": uid,
            "crate_id": payload.crate_id,
            "batch_id": payload.batch_id or crate.get("batch_id"),
            "market_or_buyer": payload.market_or_buyer,
            "sold_kg": round(payload.sold_kg, 2),
            "price_per_kg_inr": round(payload.price_per_kg_inr, 2),
            "transport_cost_inr": round(payload.transport_cost_inr, 2),
            "commission_inr": round(payload.commission_inr, 2),
            "net_received_inr": net_received,
            "sold_at": utc_now_iso(),
        },
    )

    curr_w = float(crate.get("current_weight_kg") or crate.get("initial_weight_kg") or 0.0)
    remaining = max(0.0, round(curr_w - payload.sold_kg, 2))
    new_status = "sold" if remaining <= 0.5 else "active"
    store.update("crates", payload.crate_id, {"current_weight_kg": remaining, "status": new_status})

    batch_id = payload.batch_id or crate.get("batch_id")
    if batch_id and store.get("batches", batch_id):
        b = store.get("batches", batch_id)
        store.update(
            "batches",
            batch_id,
            {
                "sold_kg": round(float(b.get("sold_kg", 0.0)) + payload.sold_kg, 2),
                "remaining_kg": max(0.0, round(float(b.get("remaining_kg", 0.0)) - payload.sold_kg, 2)),
                "revenue_inr": round(float(b.get("revenue_inr", 0.0)) + net_received, 2),
            },
        )

    return sale_doc


def record_loss(
    payload: LossCreate,
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    crate = store.get("crates", payload.crate_id)
    if not crate or crate.get("uid") != uid:
        raise ValueError("Crate not found")

    est_loss = payload.estimated_loss_inr
    if est_loss is None:
        # Conservative Mysuru modal sample benchmark ₹22/kg if farmer doesn't enter custom price
        est_loss = round(payload.spoiled_kg * 22.0, 2)

    loss_id = store.new_id("loss")
    now = utc_now_iso()
    loss_doc = store.set(
        "losses",
        loss_id,
        {
            "loss_id": loss_id,
            "uid": uid,
            "crate_id": payload.crate_id,
            "batch_id": payload.batch_id or crate.get("batch_id"),
            "spoiled_kg": round(payload.spoiled_kg, 2),
            "estimated_loss_inr": round(est_loss, 2),
            "cause": payload.cause,
            "notes": payload.notes,
            "recorded_at": now,
            "audit_trail": [{"event": "created", "by": uid, "at": now, "spoiled_kg": payload.spoiled_kg}],
        },
    )

    curr_w = float(crate.get("current_weight_kg") or crate.get("initial_weight_kg") or 0.0)
    remaining = max(0.0, round(curr_w - payload.spoiled_kg, 2))
    store.update(
        "crates",
        payload.crate_id,
        {
            "current_weight_kg": remaining,
            "status": "spoiled" if remaining <= 0.5 else crate.get("status", "active"),
        },
    )

    batch_id = payload.batch_id or crate.get("batch_id")
    if batch_id and store.get("batches", batch_id):
        b = store.get("batches", batch_id)
        store.update(
            "batches",
            batch_id,
            {
                "spoiled_kg": round(float(b.get("spoiled_kg", 0.0)) + payload.spoiled_kg, 2),
                "remaining_kg": max(0.0, round(float(b.get("remaining_kg", 0.0)) - payload.spoiled_kg, 2)),
                "estimated_loss_inr": round(float(b.get("estimated_loss_inr", 0.0)) + est_loss, 2),
            },
        )

    return loss_doc


def export_farmer_csv(uid: str, store: Optional[LocalEmulatorStore] = None) -> str:
    store = store or get_store()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "record_type",
            "id",
            "crate_id",
            "batch_id",
            "market_or_cause",
            "kg",
            "price_or_loss_inr",
            "net_inr",
            "timestamp",
        ]
    )

    for c in store.list("crates", {"uid": uid}):
        writer.writerow(
            [
                "CRATE",
                c["crate_id"],
                c["crate_id"],
                c.get("batch_id", ""),
                f"{c.get('variety')} ({c.get('ripeness_stage')})",
                c.get("current_weight_kg", 0),
                "",
                "",
                c.get("created_at", ""),
            ]
        )

    for s in store.list("sales", {"uid": uid}):
        writer.writerow(
            [
                "SALE",
                s["sale_id"],
                s["crate_id"],
                s.get("batch_id", ""),
                s.get("market_or_buyer", ""),
                s.get("sold_kg", 0),
                s.get("price_per_kg_inr", 0),
                s.get("net_received_inr", 0),
                s.get("sold_at", ""),
            ]
        )

    for l in store.list("losses", {"uid": uid}):
        writer.writerow(
            [
                "LOSS",
                l["loss_id"],
                l["crate_id"],
                l.get("batch_id", ""),
                l.get("cause", ""),
                l.get("spoiled_kg", 0),
                l.get("estimated_loss_inr", 0),
                -float(l.get("estimated_loss_inr", 0)),
                l.get("recorded_at", ""),
            ]
        )

    return output.getvalue()
