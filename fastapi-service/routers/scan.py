from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Request
from typing import Optional
import os

from models.scan import ScanResponse, FoodResult, RegionHint
from services.gemini import analyze_food_image
from services import ifct_lookup
from deps import limiter, verify_api_key

router = APIRouter(prefix="/scan", tags=["scan"])

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


@router.post("", response_model=ScanResponse)
@limiter.limit("100/minute")
async def scan_food(
    request: Request,
    file: UploadFile = File(...),
    state: Optional[str] = Form(None),
    district: Optional[str] = Form(None),
    api_key: str = Depends(verify_api_key),
):
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images allowed")

    image_bytes = await file.read()
    max_mb = int(os.getenv("MAX_IMAGE_SIZE_MB", "10"))
    if len(image_bytes) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Image too large. Max {max_mb}MB")

    region_hint = {"state": state, "district": district} if state else None
    result = await analyze_food_image(image_bytes, region_hint)

    region_model = RegionHint(state=state, district=district or "") if state else None

    enriched: list[FoodResult] = []
    for raw in result.get("results", []):
        label = raw.get("label", "")
        gemini_cal = float(raw.get("calories_per_100g", 0))
        portion = float(raw.get("portion_g", 0)) or ifct_lookup.default_portion_g(label)

        nutrition = ifct_lookup.enrich(label, gemini_cal, portion)

        enriched.append(FoodResult(
            label=label,
            confidence=float(raw.get("confidence", 0)),
            region_adjusted_name=raw.get("region_adjusted_name", label),
            **nutrition,
        ))

    return ScanResponse(results=enriched, region_hint=region_model)


