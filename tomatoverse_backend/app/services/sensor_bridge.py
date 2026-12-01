from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings
from app.db.store import get_store
from app.schemas.models import ReadingIngest, SourceBadge
from app.services.events import event_bus
from app.services.ingestion import process_reading_ingest


class ExistingSensorBridgeState:
    def __init__(self) -> None:
        self.connected: bool = False
        self.last_polled_at: Optional[str] = None
        self.last_source_ts: Optional[str] = None
        self.last_payload: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None


bridge_state = ExistingSensorBridgeState()


def normalize_existing_node_payload(raw: Dict[str, Any]) -> Optional[ReadingIngest]:
    """
    Maps telemetry from the untouched existing Agriverse360/RootPulse Node sensor server (:5001)
    into TomatoVerse ReadingIngest WITHOUT altering the existing ESP32 or Node sensor code.

    - temperature -> temperature_c
    - humidity -> humidity_pct
    - ldrPct -> light_pct (used for sunlight exposure check)
    - soilPct -> moisture_pct (isolated as Soil / Environment Moisture - pre-harvest, optional)
    - weight_kg -> ONLY set if actually sent; NEVER fabricated from soil/compaction!
    """
    if not raw:
        return None
    telem = raw.get("telemetry") if "telemetry" in raw else raw
    if not isinstance(telem, dict):
        return None

    # Ignore Node server's static initial_default placeholder unless real MQTT/ESP32 data arrived
    src = raw.get("source")
    if src == "initial_default":
        return None

    temp = telem.get("temperature")
    hum = telem.get("humidity")
    soil = telem.get("soilPct")
    ldr = telem.get("ldrPct")
    device_id = str(telem.get("deviceId") or "esp32-01")
    ts = str(telem.get("timestamp") or "")

    if temp is None and hum is None and soil is None and ldr is None:
        return None

    return ReadingIngest(
        device_id=device_id,
        temperature_c=float(temp) if temp is not None else None,
        humidity_pct=float(hum) if hum is not None else None,
        weight_kg=float(telem["weight_kg"]) if telem.get("weight_kg") is not None else None,
        moisture_pct=float(soil) if soil is not None else None,
        light_pct=float(ldr) if ldr is not None else None,
        source=SourceBadge.LIVE,
        recorded_at=ts or None,
    )


async def poll_existing_sensor_bridge_once() -> Optional[Dict[str, Any]]:
    url = f"{settings.EXISTING_SENSOR_BRIDGE_URL.rstrip('/')}/api/telemetry/latest"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                bridge_state.connected = False
                bridge_state.error = f"HTTP {resp.status_code}"
                return None
            data = resp.json()
            bridge_state.connected = True
            bridge_state.error = None
            bridge_state.last_payload = data

            ingest_model = normalize_existing_node_payload(data)
            if not ingest_model:
                return None

            ts_marker = str(ingest_model.recorded_at or "")
            if ts_marker and ts_marker == bridge_state.last_source_ts:
                return None
            bridge_state.last_source_ts = ts_marker

            store = get_store()
            # Route to registered device owner or demo-farmer-mysuru if device is linked
            dev = store.get("devices", ingest_model.device_id)
            target_uid = dev["uid"] if dev else "demo-farmer-mysuru"
            result = process_reading_ingest(ingest_model, uid=target_uid, device=dev, store=store)
            await event_bus.publish(target_uid, "reading", result["reading"])
            return result
    except Exception as exc:
        bridge_state.connected = False
        bridge_state.error = str(exc)
        return None


async def sensor_bridge_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        await poll_existing_sensor_bridge_once()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            continue
