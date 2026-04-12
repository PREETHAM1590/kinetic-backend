from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Request
from typing import Optional
import os
import re

from models.scan import ScanResponse, FoodResult, RegionHint
from services.gemini import analyze_food_image
from services import ifct_lookup
from deps import limiter, verify_auth, log_audit_event, validate_image_magic_bytes, AuthContext

router = APIRouter(prefix="/scan", tags=["scan"])

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
_STATE_RE = re.compile(r"^[A-Za-z][A-Za-z\s.-]{1,49}$")
_DISTRICT_RE = re.compile(r"^[A-Za-z][A-Za-z\s.-]{1,59}$")
_LABEL_SEPARATORS_RE = re.compile(r"[\s\-/.:]+")
_LABEL_SANITIZE_RE = re.compile(r"[^a-z0-9_]+")
_LABEL_DUP_UNDERSCORE_RE = re.compile(r"_+")


def _clean_region_field(value: Optional[str], pattern: re.Pattern[str]) -> Optional[str]:
    if not value:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    return candidate if pattern.fullmatch(candidate) else None


def _safe_float(value: object, default: float, minimum: float, maximum: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    if parsed < minimum:
        return minimum
    if parsed > maximum:
        return maximum
    return parsed


def _canonicalize_label(value: object) -> str:
    candidate = str(value or "").strip().lower()
    if not candidate:
        return ""

    candidate = _LABEL_SEPARATORS_RE.sub("_", candidate)
    candidate = _LABEL_SANITIZE_RE.sub("_", candidate)
    candidate = _LABEL_DUP_UNDERSCORE_RE.sub("_", candidate).strip("_")

    if not candidate or len(candidate) > 64:
        return ""
    return candidate


def _sanitize_display_name(value: object, fallback: str) -> str:
    candidate = str(value or "").replace("\n", " ").replace("\r", " ").strip()
    if not candidate:
        return fallback
    return candidate[:100]


@router.post("", response_model=ScanResponse)
@limiter.limit("100/minute")
async def scan_food(
    request: Request,
    file: UploadFile = File(...),
    state: Optional[str] = Form(None),
    district: Optional[str] = Form(None),
    auth: AuthContext = Depends(verify_auth),
):
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images allowed")

    image_bytes = await file.read()
    max_mb = int(os.getenv("MAX_IMAGE_SIZE_MB", "10"))
    if len(image_bytes) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Image too large. Max {max_mb}MB")

    # Validate actual file contents, not just the Content-Type header
    validate_image_magic_bytes(image_bytes, _ALLOWED_CONTENT_TYPES)

    safe_state = _clean_region_field(state, _STATE_RE)
    safe_district = _clean_region_field(district, _DISTRICT_RE) if safe_state else None

    region_hint = {"state": safe_state, "district": safe_district} if safe_state else None

    try:
        result = await analyze_food_image(image_bytes, region_hint)
        log_audit_event("/scan", auth, success=True, extra={"state": safe_state, "district": safe_district})
    except Exception:
        log_audit_event("/scan", auth, success=False)
        raise

    region_model = RegionHint(state=safe_state, district=safe_district or "") if safe_state else None

    enriched: list[FoodResult] = []
    for raw in result.get("results", []):
        canonical_label = _canonicalize_label(raw.get("label", ""))
        if not canonical_label:
            continue

        confidence = _safe_float(raw.get("confidence", 0), default=0.0, minimum=0.0, maximum=1.0)
        gemini_cal = _safe_float(raw.get("calories_per_100g", 0), default=0.0, minimum=0.0, maximum=2000.0)
        suggested_portion = _safe_float(raw.get("portion_g", 0), default=0.0, minimum=0.0, maximum=3000.0)
        portion = suggested_portion or ifct_lookup.default_portion_g(canonical_label)

        nutrition = ifct_lookup.enrich(canonical_label, gemini_cal, portion)

        display_source = raw.get("region_adjusted_name") or raw.get("label") or canonical_label

        enriched.append(FoodResult(
            label=canonical_label,
            confidence=confidence,
            region_adjusted_name=_sanitize_display_name(display_source, canonical_label),
            **nutrition,
        ))

    return ScanResponse(results=enriched, region_hint=region_model)