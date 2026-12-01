from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image
import io

from app.core.config import load_platform_rules, settings
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.harvest_vision.cv_engine import analyze_tomato_image_bytes
from app.modules.harvest_vision.qr_service import build_batch_qr_url, extract_batch_id_from_scan, generate_batch_qr_svg
from app.schemas.models import BatchCreateRequest, BatchUpdateRequest, ManualGradeRequest

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def _generate_unique_batch_id(conn: Any, harvest_date: str) -> str:
    date_part = harvest_date.replace("-", "")[:8]
    if len(date_part) != 8 or not date_part.isdigit():
        date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    for _ in range(15):
        suffix = secrets.token_hex(2).upper()
        candidate = f"TV-{date_part}-{suffix}"
        exists = conn.execute("SELECT 1 FROM batches WHERE batch_id = ?", (candidate,)).fetchone()
        if not exists:
            return candidate
    raise RuntimeError("Could not generate unique batch ID")


def register_batch(
    payload: BatchCreateRequest,
    uid: str,
    db: Optional[Database] = None,
    is_sample: bool = False,
) -> Dict[str, Any]:
    db = db or get_db()

    if payload.idempotency_key:
        existing_idem = db.query_one(
            "SELECT * FROM batches WHERE idempotency_key = ? AND uid = ?",
            (payload.idempotency_key, uid),
        )
        if existing_idem:
            return get_batch_detail(existing_idem["batch_id"], uid=uid, role="admin", db=db)

    # Prevent accidental duplicate submission with identical name, variety, harvest_date, weight for same user
    dup = db.query_one(
        """
        SELECT batch_id FROM batches
        WHERE uid = ? AND LOWER(batch_name) = LOWER(?) AND harvest_date = ? AND variety = ?
              AND ABS(initial_weight_kg - ?) < 0.01 AND status != 'archived'
        """,
        (uid, payload.batch_name.strip(), payload.harvest_date, payload.variety, payload.initial_weight_kg),
    )
    if dup:
        raise ValueError(f"Duplicate batch already exists ({dup['batch_id']}) with same name, harvest date, variety, and weight.")

    now = utc_now_iso()
    user_row = db.query_one("SELECT state FROM users WHERE uid = ?", (uid,))
    batch_state = payload.state or (user_row["state"] if user_row and user_row.get("state") else "Karnataka")
    with db.transaction() as conn:
        batch_id = _generate_unique_batch_id(conn, payload.harvest_date)
        grade_src = "SAMPLE" if is_sample else "MANUAL"
        conn.execute(
            """
            INSERT INTO batches (
                batch_id, uid, batch_name, variety, harvest_date, quantity_crates,
                initial_weight_kg, remaining_weight_kg, sold_weight_kg, spoiled_weight_kg,
                location, state, ripeness_stage, grade, grade_source, defect_pct, storage_type,
                status, notes, idempotency_key, is_sample, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                uid,
                payload.batch_name.strip(),
                payload.variety,
                payload.harvest_date,
                payload.quantity_crates,
                round(payload.initial_weight_kg, 2),
                round(payload.initial_weight_kg, 2),
                payload.location.strip(),
                batch_state,
                payload.ripeness_stage.value,
                payload.grade,
                grade_src,
                round(payload.defect_pct, 2),
                payload.storage_type,
                payload.notes,
                payload.idempotency_key,
                1 if is_sample else 0,
                now,
                now,
            ),
        )

        qr_id = new_id("qr")
        qr_url = build_batch_qr_url(batch_id)
        qr_svg = generate_batch_qr_svg(batch_id)
        conn.execute(
            "INSERT INTO qr_codes (qr_id, batch_id, payload_url, svg_data, created_at) VALUES (?, ?, ?, ?, ?)",
            (qr_id, batch_id, qr_url, qr_svg, now),
        )

        conn.execute(
            """
            INSERT INTO inventory_history (
                history_id, batch_id, uid, event_type, delta_kg, remaining_after_kg, reference_id, notes, created_at
            ) VALUES (?, ?, ?, 'registered', ?, ?, ?, ?, ?)
            """,
            (
                new_id("inv"),
                batch_id,
                uid,
                round(payload.initial_weight_kg, 2),
                round(payload.initial_weight_kg, 2),
                batch_id,
                f"Batch registered ({payload.quantity_crates} crates)",
                now,
            ),
        )

    return get_batch_detail(batch_id, uid=uid, role="admin", db=db)


def list_batches(
    uid: str,
    role: str = "farmer",
    q: Optional[str] = None,
    variety: Optional[str] = None,
    location: Optional[str] = None,
    harvest_date: Optional[str] = None,
    grade: Optional[str] = None,
    status: Optional[str] = None,
    db: Optional[Database] = None,
) -> List[Dict[str, Any]]:
    db = db or get_db()
    sql = "SELECT * FROM batches WHERE 1=1"
    params: List[Any] = []
    if role != "admin":
        sql += " AND uid = ?"
        params.append(uid)
    if variety:
        sql += " AND variety = ?"
        params.append(variety)
    if location:
        sql += " AND LOWER(location) LIKE ?"
        params.append(f"%{location.lower()}%")
    if harvest_date:
        sql += " AND harvest_date = ?"
        params.append(harvest_date)
    if grade:
        sql += " AND grade = ?"
        params.append(grade.upper())
    if status:
        sql += " AND status = ?"
        params.append(status)
    if q:
        like = f"%{q.lower()}%"
        sql += " AND (LOWER(batch_id) LIKE ? OR LOWER(batch_name) LIKE ? OR LOWER(variety) LIKE ? OR LOWER(location) LIKE ?)"
        params.extend([like, like, like, like])

    sql += " ORDER BY created_at DESC"
    rows = db.query_all(sql, tuple(params))
    for r in rows:
        r["is_sample"] = bool(r.get("is_sample"))
        qr = db.query_one("SELECT qr_id, payload_url FROM qr_codes WHERE batch_id = ?", (r["batch_id"],))
        r["qr"] = qr
        latest_img = db.query_one(
            "SELECT image_id, manual_verification_required, confidence, reasoning, uploaded_at FROM batch_images WHERE batch_id = ? ORDER BY uploaded_at DESC LIMIT 1",
            (r["batch_id"],),
        )
        r["latest_image"] = latest_img
    return rows


def get_batch_detail(
    batch_id: str,
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    clean_id = extract_batch_id_from_scan(batch_id)
    row = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (clean_id,))
    if not row:
        raise KeyError("Batch not found")
    if role != "admin" and row["uid"] != uid:
        raise PermissionError("Access denied to this batch")

    row["is_sample"] = bool(row.get("is_sample"))
    qr = db.query_one("SELECT * FROM qr_codes WHERE batch_id = ?", (clean_id,))
    images = db.query_all("SELECT * FROM batch_images WHERE batch_id = ? ORDER BY uploaded_at DESC", (clean_id,))
    for img in images:
        img["color_distribution"] = json.loads(img.pop("color_distribution_json", "{}"))
        img["manual_verification_required"] = bool(img.get("manual_verification_required"))
        img["image_url"] = f"/harvest-vision/images/{img['image_id']}"

    history = db.query_all("SELECT * FROM batch_edit_history WHERE batch_id = ? ORDER BY edited_at DESC", (clean_id,))
    for h in history:
        h["changes"] = json.loads(h.pop("changes_json", "{}"))

    inv_history = db.query_all("SELECT * FROM inventory_history WHERE batch_id = ? ORDER BY created_at DESC", (clean_id,))
    device_link = db.query_one(
        "SELECT * FROM device_batch_map WHERE batch_id = ? AND active = 1 ORDER BY linked_at DESC LIMIT 1",
        (clean_id,),
    )

    return {
        "batch": row,
        "qr": qr,
        "images": images,
        "edit_history": history,
        "inventory_history": inv_history,
        "linked_device": device_link,
    }


def update_batch(
    batch_id: str,
    payload: BatchUpdateRequest,
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    detail = get_batch_detail(batch_id, uid=uid, role=role, db=db)
    existing = detail["batch"]

    updates: Dict[str, Any] = {}
    raw_patch = payload.model_dump(exclude_none=True)
    reason = raw_patch.pop("reason", None)
    for k, v in raw_patch.items():
        val = v.value if hasattr(v, "value") else v
        if existing.get(k) != val:
            updates[k] = val

    if not updates:
        return detail

    if "grade" in updates:
        updates["grade_source"] = "MANUAL"

    changes = {k: {"from": existing.get(k), "to": v} for k, v in updates.items()}
    now = utc_now_iso()
    updates["updated_at"] = now

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    params = list(updates.values()) + [batch_id]

    with db.transaction() as conn:
        conn.execute(f"UPDATE batches SET {set_clause} WHERE batch_id = ?", tuple(params))
        conn.execute(
            """
            INSERT INTO batch_edit_history (id, batch_id, edited_by, changes_json, reason, edited_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id("bedit"), batch_id, uid, json.dumps(changes), reason or "User edit", now),
        )

    return get_batch_detail(batch_id, uid=uid, role=role, db=db)


def publish_batch_for_buyers(
    batch_id: str,
    published: bool,
    published_quantity_kg: Optional[float],
    asking_price_per_kg_inr: Optional[float],
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    detail = get_batch_detail(batch_id, uid=uid, role=role, db=db)
    batch = detail["batch"]
    remaining = float(batch["remaining_weight_kg"])
    now = utc_now_iso()

    if published:
        if remaining <= 0:
            raise ValueError("Cannot publish a sold-out batch (0 kg remaining)")
        pub_qty = round(published_quantity_kg if published_quantity_kg is not None else remaining, 2)
        if pub_qty > remaining:
            raise ValueError(f"Published quantity ({pub_qty} kg) cannot exceed remaining weight ({remaining} kg)")
        if asking_price_per_kg_inr is None or asking_price_per_kg_inr <= 0:
            raise ValueError("Asking price (₹/kg) is required when publishing for buyers")
        db.execute(
            """
            UPDATE batches
            SET published = 1, published_quantity_kg = ?, asking_price_per_kg_inr = ?,
                published_at = ?, updated_at = ?
            WHERE batch_id = ?
            """,
            (pub_qty, round(asking_price_per_kg_inr, 2), now, now, batch_id),
        )
    else:
        db.execute(
            "UPDATE batches SET published = 0, published_quantity_kg = 0.0, updated_at = ? WHERE batch_id = ?",
            (now, batch_id),
        )

    return get_batch_detail(batch_id, uid=uid, role=role, db=db)


def process_batch_image_upload(
    batch_id: str,
    filename: str,
    content_type: str,
    file_bytes: bytes,
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    detail = get_batch_detail(batch_id, uid=uid, role=role, db=db)
    batch = detail["batch"]

    max_mb = float(load_platform_rules().get("harvest_vision", {}).get("cv_thresholds", {}).get("max_image_size_mb", 5.0))
    if not file_bytes:
        raise ValueError("Uploaded image file is empty")
    if len(file_bytes) > int(max_mb * 1024 * 1024):
        raise ValueError(f"Image exceeds maximum allowed size of {max_mb} MB")
    if content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise ValueError(f"Unsupported image type '{content_type}'. Allowed: JPEG, PNG, WEBP")

    # Verify actual image binary via Pillow
    try:
        with Image.open(io.BytesIO(file_bytes)) as im:
            im.verify()
            fmt = (im.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise ValueError(f"Invalid image format '{fmt}'")
    except Exception as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}") from exc

    cv_res = analyze_tomato_image_bytes(file_bytes)

    image_id = new_id("img")
    ext = ".jpg" if "jpeg" in content_type or "jpg" in content_type else ".png" if "png" in content_type else ".webp"
    rel_dir = Path("batches") / batch_id
    save_dir = settings.UPLOAD_DIR / rel_dir
    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / f"{image_id}{ext}"
    save_path.write_bytes(file_bytes)
    sha = hashlib.sha256(file_bytes).hexdigest()
    now = utc_now_iso()

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO batch_images (
                image_id, batch_id, uid, file_path, original_filename, content_type, file_size_bytes, sha256,
                ripeness_stage, color_distribution_json, defect_pct, blur_score, brightness_score,
                tomato_coverage_pct, confidence, manual_verification_required, reasoning, final_grade,
                grade_source, uploaded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                image_id,
                batch_id,
                uid,
                str(rel_dir / f"{image_id}{ext}"),
                filename or f"{image_id}{ext}",
                content_type,
                len(file_bytes),
                sha,
                cv_res.ripeness_stage,
                json.dumps(cv_res.color_distribution),
                cv_res.defect_pct,
                cv_res.blur_score,
                cv_res.brightness_score,
                cv_res.tomato_coverage_pct,
                cv_res.confidence,
                1 if cv_res.manual_verification_required else 0,
                cv_res.reasoning,
                cv_res.final_grade,
                cv_res.grade_source,
                now,
            ),
        )

        # Only auto-update batch ripeness/grade if CV did NOT require manual verification
        if not cv_res.manual_verification_required:
            conn.execute(
                """
                UPDATE batches SET ripeness_stage = ?, grade = ?, grade_source = ?, defect_pct = ?,
                                   cv_confidence = ?, cv_summary = ?, updated_at = ?
                WHERE batch_id = ?
                """,
                (
                    cv_res.ripeness_stage,
                    cv_res.final_grade,
                    "ESTIMATE",
                    cv_res.defect_pct,
                    cv_res.confidence,
                    cv_res.reasoning,
                    now,
                    batch_id,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE batches SET cv_confidence = ?, cv_summary = ?, updated_at = ?
                WHERE batch_id = ?
                """,
                (cv_res.confidence, cv_res.reasoning, now, batch_id),
            )

    return {
        "image_id": image_id,
        "image_url": f"/harvest-vision/images/{image_id}",
        "assessment": cv_res.to_dict(),
        "batch": get_batch_detail(batch_id, uid=uid, role=role, db=db)["batch"],
    }


def apply_manual_grade(
    batch_id: str,
    payload: ManualGradeRequest,
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    detail = get_batch_detail(batch_id, uid=uid, role=role, db=db)
    existing = detail["batch"]
    now = utc_now_iso()

    ripeness = payload.ripeness_stage.value if payload.ripeness_stage else existing["ripeness_stage"]
    defect = payload.defect_pct if payload.defect_pct is not None else existing["defect_pct"]
    changes = {
        "grade": {"from": existing["grade"], "to": payload.grade},
        "grade_source": {"from": existing["grade_source"], "to": "MANUAL"},
        "ripeness_stage": {"from": existing["ripeness_stage"], "to": ripeness},
        "defect_pct": {"from": existing["defect_pct"], "to": defect},
    }

    with db.transaction() as conn:
        conn.execute(
            """
            UPDATE batches
            SET grade = ?, grade_source = 'MANUAL', ripeness_stage = ?, defect_pct = ?,
                cv_summary = COALESCE(?, cv_summary), updated_at = ?
            WHERE batch_id = ?
            """,
            (payload.grade, ripeness, defect, payload.notes, now, batch_id),
        )
        conn.execute(
            """
            INSERT INTO batch_edit_history (id, batch_id, edited_by, changes_json, reason, edited_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id("bedit"), batch_id, uid, json.dumps(changes), payload.notes or "Manual quality verification", now),
        )

    return get_batch_detail(batch_id, uid=uid, role=role, db=db)


def publish_batch_for_buyers(
    batch_id: str,
    published: bool,
    published_quantity_kg: Optional[float],
    asking_price_per_kg_inr: Optional[float],
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    detail = get_batch_detail(batch_id, uid=uid, role=role, db=db)
    batch = detail["batch"]
    remaining = float(batch["remaining_weight_kg"])
    now = utc_now_iso()

    if published:
        if remaining <= 0:
            raise ValueError("Cannot publish a sold-out batch (0 kg remaining)")
        pub_qty = round(published_quantity_kg if published_quantity_kg is not None else remaining, 2)
        if pub_qty > remaining:
            raise ValueError(f"Published quantity ({pub_qty} kg) cannot exceed remaining weight ({remaining} kg)")
        if asking_price_per_kg_inr is None or asking_price_per_kg_inr <= 0:
            raise ValueError("Asking price (₹/kg) is required when publishing for buyers")
        db.execute(
            """
            UPDATE batches
            SET published = 1, published_quantity_kg = ?, asking_price_per_kg_inr = ?,
                published_at = ?, updated_at = ?
            WHERE batch_id = ?
            """,
            (pub_qty, round(asking_price_per_kg_inr, 2), now, now, batch_id),
        )
    else:
        db.execute(
            "UPDATE batches SET published = 0, published_quantity_kg = 0.0, updated_at = ? WHERE batch_id = ?",
            (now, batch_id),
        )

    return get_batch_detail(batch_id, uid=uid, role=role, db=db)
