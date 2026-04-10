from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Request
from typing import Optional
import os

from models.treadmill import TreadmillScanResponse
from services.gemini import analyze_treadmill_image
from services.calculator import calculate_treadmill_metrics
from deps import limiter, verify_api_key

router = APIRouter(prefix="/treadmill", tags=["treadmill"])

DEFAULT_SPEED = 8.0
DEFAULT_INCLINE = 0.0
DEFAULT_DURATION = 30.0


@router.post("", response_model=TreadmillScanResponse)
@limiter.limit("100/minute")
async def scan_treadmill(
    request: Request,
    file: UploadFile = File(...),
    user_weight_kg: Optional[float] = Form(70.0),
    api_key: str = Depends(verify_api_key),
):
    if file.content_type not in ["image/jpeg", "image/png"]:
        raise HTTPException(status_code=400, detail="Only JPEG/PNG images allowed")

    image_bytes = await file.read()
    max_mb = int(os.getenv("MAX_IMAGE_SIZE_MB", "10"))
    if len(image_bytes) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Image too large. Max {max_mb}MB")

    raw = await analyze_treadmill_image(image_bytes)

    confidence = raw.get("confidence", "low")
    speed = raw.get("speed_kmh")
    incline = raw.get("incline_pct")
    duration = raw.get("duration_mins")

    if speed is None or incline is None or duration is None:
        confidence = "low"

    speed = speed if speed is not None else DEFAULT_SPEED
    incline = incline if incline is not None else DEFAULT_INCLINE
    duration = duration if duration is not None else DEFAULT_DURATION

    weight = user_weight_kg if user_weight_kg else 70.0
    metrics = calculate_treadmill_metrics(speed, incline, duration, weight)

    return TreadmillScanResponse(
        speed_kmh=speed,
        incline_pct=incline,
        duration_mins=duration,
        estimated_steps=metrics["estimated_steps"],
        estimated_calories=metrics["estimated_calories"],
        confidence=confidence,
    )

