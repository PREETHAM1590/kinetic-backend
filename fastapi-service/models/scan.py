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
    # Nutrition (IFCT 2017 authoritative data when available)
    ifct_id: str = ""
    calories_per_100g: float = 0.0
    calories_per_serving: float = 0.0
    portion_g: float = 150.0
    protein_g: float = 0.0
    carbs_g: float = 0.0
    fat_g: float = 0.0
    fiber_g: float = 0.0


class ScanResponse(BaseModel):
    results: List[FoodResult]
    region_hint: Optional[RegionHint] = None

