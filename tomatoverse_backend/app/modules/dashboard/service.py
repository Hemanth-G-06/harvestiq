from __future__ import annotations

from typing import Any, Dict, Optional

from app.db.database import Database, get_db
from app.modules.fresh_guard.risk_engine import assess_batch_freshness
from app.modules.fresh_guard.sensor_reader import is_test_mode_enabled
from app.modules.harvest_optimizer.service import generate_optimizer_plan
from app.services.sensor_bridge import bridge_state


def get_dashboard_summary(user: Dict[str, Any], db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    uid = user["uid"]
    is_admin = user["role"] == "admin"

    if is_admin:
        active_batches = db.query_all("SELECT * FROM batches WHERE status IN ('active', 'partial') ORDER BY created_at DESC")
        open_alerts = db.query_all("SELECT * FROM alerts WHERE acknowledged = 0 ORDER BY created_at DESC LIMIT 20")
        pending_deliveries = db.query_all(
            "SELECT * FROM transport_requests WHERE status IN ('Requested', 'Confirmed', 'In Transit') ORDER BY created_at DESC LIMIT 10"
        )
        recent_sales = db.query_all("SELECT * FROM sales ORDER BY sold_at DESC LIMIT 10")
    else:
        active_batches = db.query_all(
            "SELECT * FROM batches WHERE uid = ? AND status IN ('active', 'partial') ORDER BY created_at DESC",
            (uid,),
        )
        open_alerts = db.query_all(
            "SELECT * FROM alerts WHERE uid = ? AND acknowledged = 0 ORDER BY created_at DESC LIMIT 20",
            (uid,),
        )
        pending_deliveries = db.query_all(
            "SELECT * FROM transport_requests WHERE uid = ? AND status IN ('Requested', 'Confirmed', 'In Transit') ORDER BY created_at DESC LIMIT 10",
            (uid,),
        )
        recent_sales = db.query_all("SELECT * FROM sales WHERE uid = ? ORDER BY sold_at DESC LIMIT 10", (uid,))

    for a in open_alerts:
        a["acknowledged"] = bool(a.get("acknowledged"))

    total_remaining_kg = round(sum(float(b["remaining_weight_kg"]) for b in active_batches), 2)

    # FreshGuard live sensor reading summary (from real readings or linked batch assessments)
    assessments = [assess_batch_freshness(b, user=user, db=db, persist=False) for b in active_batches]
    latest_live = db.query_one("SELECT * FROM readings WHERE source = 'LIVE' AND is_valid = 1 ORDER BY recorded_at DESC LIMIT 1")
    latest_sim = (
        db.query_one("SELECT * FROM test_sensor_readings WHERE is_valid = 1 ORDER BY recorded_at DESC LIMIT 1")
        if is_test_mode_enabled(db)
        else None
    )

    sensor_summary: Dict[str, Any] = {
        "temperature_c": None,
        "humidity_pct": None,
        "source": "OFFLINE",
        "status_message": "Offline, no sensor readings received yet",
        "recorded_at": None,
        "bridge_connected": bridge_state.connected,
    }
    if latest_live:
        # Check connection status from assessments or timestamp
        conn_st = next((a["connection_status"] for a in assessments if a.get("latest_temp_c") is not None), "Offline")
        sensor_summary = {
            "temperature_c": latest_live["temperature_c"],
            "humidity_pct": latest_live["humidity_pct"],
            "source": "LIVE" if conn_st in ("Online", "Delayed") else "OFFLINE",
            "status_message": (
                f"Online · Last reading at {latest_live['recorded_at']}"
                if conn_st in ("Online", "Delayed")
                else f"Offline, last reading at {latest_live['recorded_at']}"
            ),
            "recorded_at": latest_live["recorded_at"],
            "bridge_connected": bridge_state.connected,
        }
    elif latest_sim:
        sensor_summary = {
            "temperature_c": latest_sim["temperature_c"],
            "humidity_pct": latest_sim["humidity_pct"],
            "source": "SIMULATED",
            "status_message": f"Test Mode Simulated · {latest_sim['recorded_at']}",
            "recorded_at": latest_sim["recorded_at"],
            "bridge_connected": bridge_state.connected,
        }

    # Top recommendation from HarvestOptimizer
    opt = generate_optimizer_plan(user=user, db=db, persist=False)
    top_rec = opt["recommendations"][0] if opt["recommendations"] else None

    return {
        "active_batches_count": len(active_batches),
        "remaining_kg_total": total_remaining_kg,
        "sensor_summary": sensor_summary,
        "open_alerts_count": len(open_alerts),
        "open_alerts": open_alerts[:5],
        "top_recommendation": top_rec,
        "optimizer_headline": opt["summary"]["headline"],
        "pending_deliveries_count": len(pending_deliveries),
        "pending_deliveries": pending_deliveries,
        "recent_sales_count": len(recent_sales),
        "recent_sales": recent_sales,
        "test_mode_enabled": is_test_mode_enabled(db),
        "assessments": assessments,
    }
