from __future__ import annotations

"""
TOMATOVERSE Crate Sensor Simulator (explicitly tagged SIMULATED).
Posts simulated temperature, humidity, and slight moisture-shrink weight drift
to POST /ingest/reading every 15 seconds until stopped.
"""

import argparse
import os
import random
import time
import httpx


def run_simulator(api_base: str, device_token: str, crate_id: str, interval_s: int = 15) -> None:
    weight = 24.3
    print(f"[SIMULATOR] Starting SIMULATED telemetry -> {api_base}/ingest/reading for {crate_id}")
    while True:
        temp = round(random.uniform(27.5, 33.8), 1)
        hum = round(random.uniform(66.0, 91.0), 1)
        weight = round(max(18.0, weight - random.uniform(0.01, 0.04)), 2)
        payload = {
            "device_id": "esp32-crate-01",
            "crate_id": crate_id,
            "temperature_c": temp,
            "humidity_pct": hum,
            "weight_kg": weight,
            "light_pct": round(random.uniform(25.0, 82.0), 1),
            "source": "SIMULATED",
        }
        try:
            resp = httpx.post(
                f"{api_base.rstrip('/')}/ingest/reading",
                json=payload,
                headers={"X-Device-Token": device_token},
                timeout=5.0,
            )
            print(f"[SIMULATOR] {resp.status_code} -> T={temp}°C H={hum}% W={weight}kg (SIMULATED)")
        except Exception as exc:
            print(f"[SIMULATOR] Error: {exc}")
        time.sleep(interval_s)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TOMATOVERSE SIMULATED telemetry generator")
    parser.add_argument("--api", default=os.getenv("TOMATOVERSE_API_URL", "http://localhost:8000"))
    parser.add_argument("--token", default=os.getenv("DEVICE_TOKEN", "tv_dev_demo_token_001"))
    parser.add_argument("--crate", default="CRATE-MYS-001")
    parser.add_argument("--interval", type=int, default=15)
    args = parser.parse_args()
    run_simulator(args.api, args.token, args.crate, args.interval)
