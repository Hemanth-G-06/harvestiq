from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Tuple

import cv2
import numpy as np

from app.core.config import load_platform_rules


@dataclass
class CVAssessmentResult:
    ripeness_stage: str
    color_distribution: Dict[str, float]
    defect_pct: float
    blur_score: float
    brightness_score: float
    tomato_coverage_pct: float
    confidence: float
    manual_verification_required: bool
    final_grade: str
    grade_source: str
    reasoning: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ripeness_stage": self.ripeness_stage,
            "color_distribution": self.color_distribution,
            "defect_pct": self.defect_pct,
            "blur_score": self.blur_score,
            "brightness_score": self.brightness_score,
            "tomato_coverage_pct": self.tomato_coverage_pct,
            "confidence": self.confidence,
            "manual_verification_required": self.manual_verification_required,
            "final_grade": self.final_grade,
            "grade_source": self.grade_source,
            "reasoning": self.reasoning,
        }


def analyze_tomato_image_bytes(image_bytes: bytes) -> CVAssessmentResult:
    """
    Classical Computer Vision quality & ripeness assessment using OpenCV HSV colour analysis
    and Laplacian sharpness. Zero fake AI / zero invented scores.
    """
    cfg = load_platform_rules().get("harvest_vision", {}).get("cv_thresholds", {})
    min_blur = float(cfg.get("min_blur_laplacian_var", 35.0))
    min_bright = float(cfg.get("min_brightness", 40.0))
    max_bright = float(cfg.get("max_brightness", 240.0))
    min_cov = float(cfg.get("min_tomato_pixel_pct", 12.0))
    min_conf = float(cfg.get("min_confidence_for_auto_grade", 0.55))
    grade_a_max_def = float(cfg.get("grade_a_max_defect_pct", 5.0))
    grade_b_max_def = float(cfg.get("grade_b_max_defect_pct", 15.0))

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None or bgr.size == 0:
        raise ValueError("Could not decode image file")

    h_img, w_img = bgr.shape[:2]
    max_dim = max(h_img, w_img)
    if max_dim > 640:
        scale = 640.0 / max_dim
        bgr = cv2.resize(bgr, (max(1, int(w_img * scale)), max(1, int(h_img * scale))), interpolation=cv2.INTER_AREA)

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    blur_score = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)
    brightness_score = round(float(np.mean(hsv[:, :, 2])), 2)

    H = hsv[:, :, 0]
    S = hsv[:, :, 1]
    V = hsv[:, :, 2]
    total_pixels = float(H.size)

    # Tomato hue candidates (red, pink, orange/turning, yellow-green/breaker, mature green)
    # Exclude low-saturation white/gray background and extreme dark shadows
    valid_fg = (S >= 45) & (V >= 35)

    red_mask = valid_fg & ((H <= 10) | (H >= 165)) & (S >= 70) & (V >= 45)
    pink_mask = valid_fg & (((H > 10) & (H <= 16)) | ((H >= 150) & (H < 165))) & (V >= 70)
    turning_mask = valid_fg & (H > 16) & (H <= 26) & (S >= 60) & (V >= 60)
    breaker_mask = valid_fg & (H > 26) & (H <= 34) & (S >= 50) & (V >= 50)
    green_mask = valid_fg & (H > 34) & (H <= 85) & (S >= 45) & (V >= 40)

    healthy_tomato_mask = red_mask | pink_mask | turning_mask | breaker_mask | green_mask

    # Dilate tomato mask slightly to include dark/brown spots located ON tomato surfaces
    kernel = np.ones((9, 9), np.uint8)
    tomato_region = cv2.dilate(healthy_tomato_mask.astype(np.uint8), kernel, iterations=2) > 0

    # Visible dark/brown/soft-looking patches inside tomato region
    dark_brown_mask = (
        tomato_region
        & (~healthy_tomato_mask)
        & (
            ((V < 78) & (S >= 18) & ((H <= 28) | (H >= 145)))
            | ((V < 52) & (S < 60))
        )
    )

    tomato_all_mask = healthy_tomato_mask | dark_brown_mask
    tomato_pixels = float(np.count_nonzero(tomato_all_mask))
    tomato_coverage_pct = round((tomato_pixels / total_pixels) * 100.0, 2) if total_pixels > 0 else 0.0

    issues = []
    if blur_score < min_blur:
        issues.append(f"image blurry (sharpness {blur_score:.1f} < {min_blur})")
    if brightness_score < min_bright:
        issues.append(f"image too dark (brightness {brightness_score:.1f} < {min_bright})")
    elif brightness_score > max_bright:
        issues.append(f"image overexposed (brightness {brightness_score:.1f} > {max_bright})")
    if tomato_coverage_pct < min_cov:
        issues.append(f"insufficient tomato area detected ({tomato_coverage_pct:.1f}% < {min_cov}%)")

    if tomato_pixels <= 0:
        color_dist = {"red": 0.0, "pink": 0.0, "turning": 0.0, "breaker": 0.0, "mature_green": 0.0}
        defect_pct = 0.0
    else:
        color_dist = {
            "red": round((float(np.count_nonzero(red_mask)) / tomato_pixels) * 100.0, 1),
            "pink": round((float(np.count_nonzero(pink_mask)) / tomato_pixels) * 100.0, 1),
            "turning": round((float(np.count_nonzero(turning_mask)) / tomato_pixels) * 100.0, 1),
            "breaker": round((float(np.count_nonzero(breaker_mask)) / tomato_pixels) * 100.0, 1),
            "mature_green": round((float(np.count_nonzero(green_mask)) / tomato_pixels) * 100.0, 1),
        }
        defect_pct = round((float(np.count_nonzero(dark_brown_mask)) / tomato_pixels) * 100.0, 1)

    # Determine ripeness stage from colour percentages
    stage_scores = {
        "red": color_dist["red"],
        "pink": color_dist["pink"],
        "turning": color_dist["turning"],
        "breaker": color_dist["breaker"],
        "mature_green": color_dist["mature_green"],
    }
    ripeness_stage = max(stage_scores.items(), key=lambda kv: kv[1])[0]
    if tomato_pixels > 0 and color_dist["red"] >= 50.0:
        ripeness_stage = "red"
    elif tomato_pixels > 0 and (color_dist["red"] + color_dist["pink"]) >= 55.0 and color_dist["pink"] >= 20.0:
        ripeness_stage = "pink"
    elif tomato_pixels > 0 and (color_dist["turning"] + color_dist["breaker"]) >= 45.0:
        ripeness_stage = "turning" if color_dist["turning"] >= color_dist["breaker"] else "breaker"

    # Transparent confidence score from measurable image quality metrics
    blur_factor = min(1.0, blur_score / max(1.0, min_blur * 2.0))
    if min_bright <= brightness_score <= max_bright:
        bright_factor = 1.0
    else:
        bright_factor = 0.35
    cov_factor = min(1.0, tomato_coverage_pct / max(1.0, min_cov * 2.5))
    confidence = round(max(0.05, min(0.98, 0.35 * blur_factor + 0.25 * bright_factor + 0.40 * cov_factor)), 2)

    manual_req = len(issues) > 0 or confidence < min_conf

    if manual_req:
        reason_tail = "; ".join(issues) if issues else f"confidence {confidence:.2f} below {min_conf}"
        reasoning = (
            f"Manual quality verification required ({reason_tail}). "
            f"Observed: {color_dist['red']}% red, {color_dist['pink']}% pink, {color_dist['turning']}% turning, "
            f"{color_dist['mature_green']}% green, {defect_pct}% dark/brown patches."
        )
        final_grade = "B"
        grade_source = "MANUAL"
    else:
        if defect_pct <= grade_a_max_def:
            final_grade = "A"
        elif defect_pct <= grade_b_max_def:
            final_grade = "B"
        else:
            final_grade = "C"
        grade_source = "ESTIMATE"
        reasoning = (
            f"{color_dist['red']}% red pixels, {color_dist['pink']}% pink, {color_dist['turning']}% turning, "
            f"{color_dist['mature_green']}% green, {defect_pct}% dark/brown patches; "
            f"tomato coverage {tomato_coverage_pct}%, sharpness {blur_score}, confidence {confidence:.2f} -> "
            f"Estimated stage '{ripeness_stage}', Grade {final_grade}."
        )

    return CVAssessmentResult(
        ripeness_stage=ripeness_stage,
        color_distribution=color_dist,
        defect_pct=defect_pct,
        blur_score=blur_score,
        brightness_score=brightness_score,
        tomato_coverage_pct=tomato_coverage_pct,
        confidence=confidence,
        manual_verification_required=manual_req,
        final_grade=final_grade,
        grade_source=grade_source,
        reasoning=reasoning,
    )
