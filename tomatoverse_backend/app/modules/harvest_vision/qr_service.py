from __future__ import annotations

import io
import qrcode
import qrcode.image.svg

from app.core.config import settings


def build_batch_qr_url(batch_id: str) -> str:
    return f"{settings.PUBLIC_APP_URL}/?batch={batch_id}"


def generate_batch_qr_svg(batch_id: str) -> str:
    url = build_batch_qr_url(batch_id)
    factory = qrcode.image.svg.SvgPathImage
    img = qrcode.make(url, image_factory=factory, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def extract_batch_id_from_scan(raw_code: str) -> str:
    text = raw_code.strip()
    if not text:
        return ""
    if "batch=" in text:
        part = text.split("batch=", 1)[1]
        return part.split("&", 1)[0].strip().upper()
    if text.upper().startswith("HARVESTIQ:") or text.upper().startswith("TOMATOVERSE:"):
        return text.split(":", 1)[1].strip().upper()
    return text.upper()
