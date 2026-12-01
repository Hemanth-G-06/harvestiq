from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.modules.harvest_vision.qr_service import extract_batch_id_from_scan
from app.modules.harvest_vision.service import (
    apply_manual_grade,
    get_batch_detail,
    list_batches,
    process_batch_image_upload,
    register_batch,
    update_batch,
)
from app.schemas.models import BatchCreateRequest, BatchUpdateRequest, ManualGradeRequest, RipenessStage


def _make_tomato_png(bgr_color=(25, 30, 220), defect=False, dark=False, blurry=False) -> bytes:
    img = np.full((240, 240, 3), 230 if not dark else 10, dtype=np.uint8)
    if not dark:
        cv2.circle(img, (120, 120), 78, bgr_color, -1)
        cv2.circle(img, (95, 95), 14, (40, 45, 245), -1)
        if defect:
            # Dark brown patch on tomato surface
            cv2.circle(img, (135, 130), 32, (20, 35, 45), -1)
    if blurry:
        img = cv2.GaussianBlur(img, (41, 41), 18)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_batch_registration_unique_id_duplicate_and_edit_history(db):
    req = BatchCreateRequest(
        batch_name="Plot-A Morning",
        variety="arka_rakshak",
        harvest_date="2026-12-01",
        quantity_crates=4,
        initial_weight_kg=100.0,
        location="Varuna, Mysuru",
        idempotency_key="idem-hv-01",
    )
    res1 = register_batch(req, uid="demo-farmer-mysuru", db=db)
    bid = res1["batch"]["batch_id"]
    assert bid.startswith("TV-20261201-")
    assert res1["qr"]["payload_url"].endswith(f"/?batch={bid}")
    assert "<svg" in res1["qr"]["svg_data"]
    assert extract_batch_id_from_scan(res1["qr"]["payload_url"]) == bid
    assert extract_batch_id_from_scan(bid) == bid

    # Idempotency replay returns same batch
    res_replay = register_batch(req, uid="demo-farmer-mysuru", db=db)
    assert res_replay["batch"]["batch_id"] == bid

    # Duplicate without same idempotency_key raises ValueError
    dup_req = BatchCreateRequest(
        batch_name="Plot-A Morning",
        variety="arka_rakshak",
        harvest_date="2026-12-01",
        quantity_crates=4,
        initial_weight_kg=100.0,
        location="Varuna, Mysuru",
    )
    with pytest.raises(ValueError):
        register_batch(dup_req, uid="demo-farmer-mysuru", db=db)

    # Search & Edit History
    found = list_batches(uid="demo-farmer-mysuru", q="Plot-A", db=db)
    assert len(found) == 1
    updated = update_batch(
        bid,
        BatchUpdateRequest(location="Nanjangud Rd", reason="Moved to shaded shed"),
        uid="demo-farmer-mysuru",
        db=db,
    )
    assert updated["batch"]["location"] == "Nanjangud Rd"
    assert len(updated["edit_history"]) == 1
    assert updated["edit_history"][0]["reason"] == "Moved to shaded shed"


def test_cv_hsv_assessment_and_manual_verification_fallback(db):
    b = register_batch(
        BatchCreateRequest(
            batch_name="CV Test Lot",
            variety="naati_local",
            harvest_date="2026-12-01",
            quantity_crates=2,
            initial_weight_kg=50.0,
            location="Mysuru",
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )
    bid = b["batch"]["batch_id"]

    # 1. Clean red tomato -> auto grade A, ripeness red, ESTIMATE
    good_png = _make_tomato_png(bgr_color=(25, 30, 220), defect=False)
    res_good = process_batch_image_upload(bid, "good.png", "image/png", good_png, uid="demo-farmer-mysuru", db=db)
    assert res_good["assessment"]["manual_verification_required"] is False
    assert res_good["assessment"]["ripeness_stage"] == "red"
    assert res_good["assessment"]["final_grade"] == "A"
    assert res_good["assessment"]["color_distribution"]["red"] >= 50.0

    # 2. Dark / low-confidence image -> Manual quality verification required
    dark_png = _make_tomato_png(dark=True)
    res_dark = process_batch_image_upload(bid, "dark.png", "image/png", dark_png, uid="demo-farmer-mysuru", db=db)
    assert res_dark["assessment"]["manual_verification_required"] is True
    assert "Manual quality verification required" in res_dark["assessment"]["reasoning"]

    # 3. Farmer manually overrides grade -> MANUAL badge
    manual = apply_manual_grade(
        bid,
        ManualGradeRequest(grade="B", ripeness_stage=RipenessStage.PINK, defect_pct=6.0, notes="Checked by farmer"),
        uid="demo-farmer-mysuru",
        db=db,
    )
    assert manual["batch"]["grade"] == "B"
    assert manual["batch"]["grade_source"] == "MANUAL"

    # 4. Invalid file type rejected
    with pytest.raises(ValueError):
        process_batch_image_upload(bid, "bad.txt", "text/plain", b"not an image", uid="demo-farmer-mysuru", db=db)
