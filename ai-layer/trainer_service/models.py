"""
KINETIC AI Trainer — Pydantic v2 Models
Data models for workout plans, diet plans, and user profiles.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class GoalType(str, Enum):
    WEIGHT_LOSS = "WEIGHT_LOSS"
    MUSCLE_GAIN = "MUSCLE_GAIN"
    ENDURANCE = "ENDURANCE"
    REHABILITATION = "REHABILITATION"
    GENERAL_FITNESS = "GENERAL_FITNESS"


class ExperienceLevel(str, Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class InjurySeverity(str, Enum):
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class DietType(str, Enum):
    VEGETARIAN = "vegetarian"
    NON_VEGETARIAN = "non_vegetarian"
    VEGAN = "vegan"
    EGGETARIAN = "eggetarian"


class BudgetLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class MealType(str, Enum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"
    PRE_WORKOUT = "pre_workout"
    POST_WORKOUT = "post_workout"


# ---------------------------------------------------------------------------
# Injury / Safety
# ---------------------------------------------------------------------------

class InjuryFlag(BaseModel):
    """Represents a user's active injury or physical limitation."""
    body_part: str = Field(..., description="Affected body part (e.g. 'knee', 'lower_back')")
    severity: InjurySeverity = Field(..., description="Injury severity level")
    contraindicated_exercises: List[str] = Field(
        default_factory=list,
        description="Exercises that must be avoided due to this injury"
    )


# ---------------------------------------------------------------------------
# User Profile
# ---------------------------------------------------------------------------

class UserProfile(BaseModel):
    """Complete user profile used for AI plan generation."""
    goal_type: GoalType
    age: int = Field(..., ge=13, le=100, description="User age in years")
    weight_kg: float = Field(..., gt=20, lt=300, description="User weight in kilograms")
    height_cm: float = Field(..., gt=100, lt=250, description="User height in centimetres")
    is_male: bool = Field(..., description="Biological sex for BMR calculation (true = male)")
    experience_level: ExperienceLevel = ExperienceLevel.BEGINNER
    injury_flags: List[InjuryFlag] = Field(default_factory=list)
    equipment: List[str] = Field(
        default_factory=list,
        description="Available equipment (empty list = bodyweight only)"
    )
    days_per_week: int = Field(default=3, ge=1, le=7)
    district: str = Field(default="Mumbai", description="User's district for regional context")
    state: str = Field(default="Maharashtra", description="User's state for regional context")
    diet_type: DietType = DietType.VEGETARIAN
    budget_level: BudgetLevel = BudgetLevel.MEDIUM
    allergies: List[str] = Field(default_factory=list, description="Food allergies or intolerances")
    meals_per_day: int = Field(default=3, ge=2, le=6)

    @model_validator(mode="after")
    def compute_bmi(self) -> "UserProfile":
        """BMI is computed automatically — not a user-supplied field."""
        return self

    @property
    def bmi(self) -> float:
        height_m = self.height_cm / 100
        return round(self.weight_kg / (height_m ** 2), 1)

    @property
    def all_contraindicated_exercises(self) -> List[str]:
        """Flat list of all contraindicated exercises across all injury flags."""
        result: List[str] = []
        for flag in self.injury_flags:
            result.extend(flag.contraindicated_exercises)
        return result


# ---------------------------------------------------------------------------
# Workout Plan Models
# ---------------------------------------------------------------------------

class WarmupCooldown(BaseModel):
    duration_mins: int = Field(..., ge=1)
    exercises: List[str] = Field(default_factory=list)


class Exercise(BaseModel):
    """A single exercise within a workout day."""
    name: str
    sets: int = Field(..., ge=1)
    reps: str = Field(..., description="Rep range as string e.g. '8-12' or '15'")
    weight_kg: Optional[float] = Field(default=None, description="Load in kg; null = bodyweight")
    rest_seconds: int = Field(default=60, ge=0)
    muscle_groups: List[str] = Field(default_factory=list)
    notes: Optional[str] = None
    can_regress_to: Optional[str] = Field(default=None, description="Easier alternative")
    can_progress_to: Optional[str] = Field(default=None, description="Harder progression")
    is_contraindicated: bool = Field(
        default=False,
        description="True if this exercise was flagged as unsafe for this user"
    )


class WorkoutDay(BaseModel):
    """A single training day within a workout plan."""
    day_number: int = Field(..., ge=1, le=7)
    day_name: str
    focus: str = Field(..., description="Training focus e.g. 'Upper Body Strength'")
    warmup: WarmupCooldown
    exercises: List[Exercise]
    cooldown: WarmupCooldown
    estimated_duration_mins: int = Field(..., ge=5)
    estimated_calories_burned: int = Field(..., ge=0)


class WorkoutPlan(BaseModel):
    """Full weekly workout plan generated by AI Trainer."""
    plan_name: str
    goal: GoalType
    week_number: int = Field(default=1, ge=1)
    days: List[WorkoutDay]
    rest_days: List[str] = Field(default_factory=list)
    progressive_overload_notes: Optional[str] = None
    weekly_calorie_burn_estimate: int = Field(..., ge=0)
    weekly_notes: Optional[str] = None
    safety_notes: Optional[str] = None
    progressive_overload_applied: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Populated when plan was adjusted for progressive overload"
    )


# ---------------------------------------------------------------------------
# Diet / Meal Plan Models
# ---------------------------------------------------------------------------

class MealItem(BaseModel):
    """A single food item within a meal."""
    name: str
    ifct_id: str = Field(..., description="IFCT 2017 snake_case identifier")
    quantity_g: float = Field(..., gt=0, description="Quantity in grams")
    quantity_display: str = Field(..., description="Human-readable quantity e.g. '3 pieces'")
    calories: float = Field(..., ge=0)
    protein_g: float = Field(..., ge=0)
    carbs_g: float = Field(..., ge=0)
    fat_g: float = Field(..., ge=0)
    fiber_g: Optional[float] = Field(default=None, ge=0)
    sodium_mg: Optional[float] = Field(default=None, ge=0)


class Meal(BaseModel):
    """A single meal (breakfast / lunch / dinner / snack)."""
    meal_type: MealType
    time_suggestion: Optional[str] = Field(default=None, description="e.g. '7:30 AM'")
    items: List[MealItem]
    total_calories: float = Field(..., ge=0)
    total_protein_g: float = Field(..., ge=0)
    total_carbs_g: float = Field(..., ge=0)
    total_fat_g: float = Field(..., ge=0)
    notes: Optional[str] = None

    @field_validator("items")
    @classmethod
    def items_not_empty(cls, v: List[MealItem]) -> List[MealItem]:
        if not v:
            raise ValueError("A meal must contain at least one item")
        return v


class DietDay(BaseModel):
    """A single day within a 7-day meal plan."""
    day_number: int = Field(..., ge=1, le=7)
    day_name: str
    meals: List[Meal]
    daily_total_calories: float = Field(..., ge=0)
    daily_total_protein_g: float = Field(..., ge=0)
    daily_total_carbs_g: float = Field(..., ge=0)
    daily_total_fat_g: float = Field(..., ge=0)


class DailyTargets(BaseModel):
    calories: float = Field(..., ge=0)
    protein_g: float = Field(..., ge=0)
    carbs_g: float = Field(..., ge=0)
    fat_g: float = Field(..., ge=0)


class DietPlan(BaseModel):
    """Full 7-day meal plan generated by AI Trainer."""
    plan_name: str
    daily_targets: DailyTargets
    days: List[DietDay]
    weekly_notes: Optional[str] = None
    shopping_list_by_category: Dict[str, List[str]] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Progress Tracking
# ---------------------------------------------------------------------------

class ExercisePerformance(BaseModel):
    """Records how a user performed on a single exercise."""
    exercise_name: str
    sets_completed: int = Field(..., ge=0)
    reps_completed: str = Field(..., description="Actual reps completed e.g. '12, 11, 10'")
    weight_kg_used: Optional[float] = None
    exceeded_target: bool = False
    notes: Optional[str] = None


class CompletedWorkout(BaseModel):
    """Summary of a completed workout session used for progressive overload logic."""
    date: str = Field(..., description="ISO 8601 date string e.g. '2025-01-15'")
    plan_name: str
    exercises_completed: List[ExercisePerformance] = Field(default_factory=list)
    average_performance_vs_target: float = Field(
        ...,
        ge=0.0,
        description="1.0 = met targets exactly, >1.0 = exceeded targets"
    )
    exceeded_targets_count: int = Field(
        ...,
        ge=0,
        description="Number of exercises where user exceeded the target reps/weight"
    )
    duration_mins: Optional[int] = None
    calories_burned: Optional[int] = None
    notes: Optional[str] = None
