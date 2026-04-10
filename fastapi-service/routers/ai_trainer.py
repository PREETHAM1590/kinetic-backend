"""
KINETIC FastAPI Router — AI Trainer Endpoints

Routes:
  POST /ai-trainer/workout-plan  → generate personalised weekly workout plan
  POST /ai-trainer/diet-plan     → generate personalised 7-day meal plan
  POST /ai-trainer/adjust-plan   → progressive-overload adjustment
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional

import logging

import google.generativeai as genai
from fastapi import APIRouter, Depends, HTTPException, Request
from deps import limiter, verify_api_key
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai-trainer", tags=["AI Trainer"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ai_layer_path() -> str:
    return os.path.join(os.path.dirname(__file__), "..", "..", "ai-layer")


def get_gemini_client():
    """FastAPI dependency — configure and return a Gemini GenerativeModel."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY not configured")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-1.5-flash")


def _import_trainer():
    """Lazy-import the AI layer so the router doesn't break if the layer isn't
    installed as a package (path manipulation at request time)."""
    ai_path = _ai_layer_path()
    if ai_path not in sys.path:
        sys.path.insert(0, ai_path)
    from trainer_service.trainer_service import AITrainerService  # noqa: PLC0415
    from trainer_service.models import UserProfile, InjuryFlag, CompletedWorkout  # noqa: PLC0415
    return AITrainerService, UserProfile, InjuryFlag, CompletedWorkout


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class InjuryFlagRequest(BaseModel):
    body_part: str
    severity: str = Field(..., pattern="^(mild|moderate|severe)$")
    contraindicated_exercises: List[str] = []


class WorkoutPlanRequest(BaseModel):
    goal_type: str = Field(
        ...,
        description="WEIGHT_LOSS | MUSCLE_GAIN | ENDURANCE | REHABILITATION | GENERAL_FITNESS",
    )
    age: int = Field(..., ge=13, le=100)
    weight_kg: float = Field(..., gt=20, lt=300)
    height_cm: float = Field(..., gt=100, lt=250)
    is_male: bool
    experience_level: str = Field(default="beginner", pattern="^(beginner|intermediate|advanced)$")
    injury_flags: List[InjuryFlagRequest] = []
    equipment: List[str] = []
    days_per_week: int = Field(default=3, ge=1, le=7)
    district: str = "Mumbai"
    state: str = "Maharashtra"
    diet_type: str = "vegetarian"
    budget_level: str = "medium"
    allergies: List[str] = []
    meals_per_day: int = Field(default=3, ge=2, le=6)


class DietPlanRequest(BaseModel):
    goal_type: str = Field(
        ...,
        description="WEIGHT_LOSS | MUSCLE_GAIN | ENDURANCE | REHABILITATION | GENERAL_FITNESS",
    )
    age: int = Field(..., ge=13, le=100)
    weight_kg: float = Field(..., gt=20, lt=300)
    height_cm: float = Field(..., gt=100, lt=250)
    is_male: bool
    experience_level: str = Field(default="beginner", pattern="^(beginner|intermediate|advanced)$")
    injury_flags: List[InjuryFlagRequest] = []
    equipment: List[str] = []
    days_per_week: int = Field(default=3, ge=1, le=7)
    district: str = Field(..., description="User district for regional meal suggestions")
    state: str = Field(..., description="User state for regional meal suggestions")
    diet_type: str = "vegetarian"
    budget_level: str = "medium"
    allergies: List[str] = []
    meals_per_day: int = Field(default=3, ge=2, le=6)


class AdjustPlanRequest(BaseModel):
    previous_workout: Dict[str, Any] = Field(
        ..., description="Serialised CompletedWorkout object"
    )
    user_profile: WorkoutPlanRequest


# ---------------------------------------------------------------------------
# Shared helper — build UserProfile + InjuryFlags from a request model
# ---------------------------------------------------------------------------

def _build_profile(request: WorkoutPlanRequest | DietPlanRequest):
    AITrainerService, UserProfile, InjuryFlag, CompletedWorkout = _import_trainer()
    injury_flags = [InjuryFlag(**f.model_dump()) for f in request.injury_flags]
    profile_data = request.model_dump(exclude={"injury_flags"})
    profile = UserProfile(**profile_data, injury_flags=injury_flags)
    return AITrainerService, UserProfile, InjuryFlag, CompletedWorkout, profile


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/workout-plan",
    summary="Generate a personalised weekly workout plan",
    response_description="WorkoutPlan JSON",
)
@limiter.limit("20/minute")
async def generate_workout_plan(
    request: Request,
    body: WorkoutPlanRequest,
    api_key: str = Depends(verify_api_key),
    gemini_client=Depends(get_gemini_client),
) -> Dict[str, Any]:
    """
    Generate a {days_per_week}-day workout plan tailored to the user's goal,
    experience level, injury flags, and available equipment.
    """
    try:
        AITrainerService, *_, profile = _build_profile(body)
        service = AITrainerService(gemini_client)
        plan = await service.generate_workout_plan(profile)
        return plan.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("generate_workout_plan error: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error") from exc


@router.post(
    "/diet-plan",
    summary="Generate a personalised 7-day meal plan",
    response_description="DietPlan JSON",
)
@limiter.limit("20/minute")
async def generate_diet_plan(
    request: Request,
    body: DietPlanRequest,
    api_key: str = Depends(verify_api_key),
    gemini_client=Depends(get_gemini_client),
) -> Dict[str, Any]:
    """
    Generate a regionally-appropriate 7-day Indian meal plan aligned with
    the user's calorie/macro targets and dietary preferences.
    """
    try:
        AITrainerService, *_, profile = _build_profile(body)
        service = AITrainerService(gemini_client)
        plan = await service.generate_diet_plan(profile)
        return plan.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("generate_diet_plan error: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error") from exc


@router.post(
    "/adjust-plan",
    summary="Adjust workout plan for progressive overload",
    response_description="Updated WorkoutPlan JSON",
)
@limiter.limit("20/minute")
async def adjust_plan_for_progress(
    request: Request,
    body: AdjustPlanRequest,
    api_key: str = Depends(verify_api_key),
    gemini_client=Depends(get_gemini_client),
) -> Dict[str, Any]:
    """
    If the user exceeded targets 3+ times in the previous workout session,
    Gemini generates progressive overload adjustments and returns a harder plan.
    Otherwise, returns a fresh plan at the same level.
    """
    try:
        AITrainerService, UserProfile, InjuryFlag, CompletedWorkout, profile = _build_profile(
            body.user_profile
        )
        completed = CompletedWorkout(**body.previous_workout)
        service = AITrainerService(gemini_client)
        plan = await service.adjust_workout_for_progress(completed, profile)
        return plan.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("adjust_plan error: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error") from exc
