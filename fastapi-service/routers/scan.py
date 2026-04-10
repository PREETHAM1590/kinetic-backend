from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Request
from typing import Optional
import os

from models.scan import ScanResponse, FoodResult, RegionHint
from services.gemini import analyze_food_image
from deps import limiter, verify_api_key

router = APIRouter(prefix="/scan", tags=["scan"])


@router.post("", response_model=ScanResponse)
@limiter.limit("100/minute")
async def scan_food(
    request: Request,
    file: UploadFile = File(...),
    state: Optional[str] = Form(None),
    district: Optional[str] = Form(None),
    api_key: str = Depends(verify_api_key),
):
    if file.content_type not in ["image/jpeg", "image/png"]:
        raise HTTPException(status_code=400, detail="Only JPEG/PNG images allowed")

    image_bytes = await file.read()
    max_mb = int(os.getenv("MAX_IMAGE_SIZE_MB", "10"))
    if len(image_bytes) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Image too large. Max {max_mb}MB")

    region_hint = {"state": state, "district": district} if state else None
    result = await analyze_food_image(image_bytes, region_hint)

    region_model = RegionHint(state=state, district=district or "") if state else None

    return ScanResponse(
        results=[FoodResult(**r) for r in result["results"]],
        region_hint=region_model,
    )

