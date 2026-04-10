from typing import List, Optional
from pydantic import BaseModel


class RegionHint(BaseModel):
    state: str
    district: str


class ScanRequest(BaseModel):
    region_hint: Optional[RegionHint] = None


class FoodResult(BaseModel):
    label: str
    confidence: float
    region_adjusted_name: str


class ScanResponse(BaseModel):
    results: List[FoodResult]
    region_hint: Optional[RegionHint] = None
