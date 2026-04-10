from typing import Optional
from pydantic import BaseModel


class TreadmillScanRequest(BaseModel):
    user_weight_kg: Optional[float] = 70.0


class TreadmillScanResponse(BaseModel):
    speed_kmh: float
    incline_pct: float
    duration_mins: float
    estimated_steps: int
    estimated_calories: int
    confidence: str  # "high" | "medium" | "low"
