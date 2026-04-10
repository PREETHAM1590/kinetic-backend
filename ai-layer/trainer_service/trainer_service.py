"""
KINETIC AI Trainer Service
Generates personalized workout and diet plans using Gemini AI.
"""
import json
import logging
from typing import Optional

from prompts.ai_trainer import WORKOUT_PLAN_PROMPT, DIET_PLAN_PROMPT, PROGRESSIVE_OVERLOAD_PROMPT
from health.south_asian_health import calculate_bmi, calculate_bmr, calculate_target_calories, calculate_macro_targets
from trainer_service.models import UserProfile, WorkoutPlan, DietPlan, CompletedWorkout

logger = logging.getLogger(__name__)


class AITrainerService:
    """
    Orchestrates Gemini AI calls to produce personalised workout and diet plans.

    Usage:
        client = genai.GenerativeModel("gemini-1.5-flash")
        service = AITrainerService(client)
        plan = await service.generate_workout_plan(user_profile)
    """

    def __init__(self, gemini_client) -> None:
        self.client = gemini_client
        self.model_name = "gemini-1.5-flash"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate_workout_plan(self, user_profile: UserProfile) -> WorkoutPlan:
        """Generate a personalised {days_per_week}-day workout plan via Gemini."""
        contraindicated = user_profile.all_contraindicated_exercises

        bmi_data = calculate_bmi(user_profile.weight_kg, user_profile.height_cm / 100)
        bmr = calculate_bmr(
            user_profile.weight_kg,
            user_profile.height_cm,
            user_profile.age,
            user_profile.is_male,
        )
        target_cal = calculate_target_calories(bmr, user_profile.goal_type)
        weekly_calorie_target = abs(target_cal - bmr) * user_profile.days_per_week

        prompt = WORKOUT_PLAN_PROMPT.format(
            goal_type=user_profile.goal_type,
            age=user_profile.age,
            weight_kg=user_profile.weight_kg,
            height_cm=user_profile.height_cm,
            bmi=bmi_data["bmi"],
            experience_level=user_profile.experience_level,
            injury_flags=(
                str([f"{i.body_part} ({i.severity})" for i in user_profile.injury_flags])
                if user_profile.injury_flags
                else "None"
            ),
            equipment=(
                ", ".join(user_profile.equipment)
                if user_profile.equipment
                else "bodyweight only"
            ),
            days_per_week=user_profile.days_per_week,
            weekly_calorie_target=round(weekly_calorie_target),
            contraindicated_exercises=(
                ", ".join(contraindicated) if contraindicated else "None"
            ),
        )

        response_text = await self._call_gemini(prompt)
        plan_data = self._parse_json_response(response_text)
        return WorkoutPlan(**plan_data)

    async def generate_diet_plan(self, user_profile: UserProfile) -> DietPlan:
        """Generate a personalised 7-day meal plan via Gemini."""
        bmr = calculate_bmr(
            user_profile.weight_kg,
            user_profile.height_cm,
            user_profile.age,
            user_profile.is_male,
        )
        target_calories = calculate_target_calories(bmr, user_profile.goal_type)
        macros = calculate_macro_targets(target_calories, user_profile.goal_type)

        prompt = DIET_PLAN_PROMPT.format(
            goal_type=user_profile.goal_type,
            target_calories=round(target_calories),
            target_protein_g=macros["protein_g"],
            target_carbs_g=macros["carbs_g"],
            target_fat_g=macros["fat_g"],
            district=user_profile.district,
            state=user_profile.state,
            diet_type=user_profile.diet_type,
            budget_level=user_profile.budget_level,
            allergies=(
                ", ".join(user_profile.allergies) if user_profile.allergies else "None"
            ),
            meals_per_day=user_profile.meals_per_day,
        )

        response_text = await self._call_gemini(prompt)
        plan_data = self._parse_json_response(response_text)
        return DietPlan(**plan_data)

    async def adjust_workout_for_progress(
        self,
        previous_workout: CompletedWorkout,
        user_profile: UserProfile,
    ) -> WorkoutPlan:
        """
        Progressive overload: if the user exceeded targets 3+ times,
        generate a harder plan; otherwise regenerate at the same level.
        """
        if previous_workout.exceeded_targets_count < 3:
            logger.info(
                "Not enough exceeded targets (%d/3) — regenerating at same level.",
                previous_workout.exceeded_targets_count,
            )
            return await self.generate_workout_plan(user_profile)

        summary = {
            "plan": previous_workout.plan_name,
            "exercises": [
                e.model_dump() for e in previous_workout.exercises_completed
            ],
            "avg_performance": previous_workout.average_performance_vs_target,
            "exceeded_count": previous_workout.exceeded_targets_count,
        }

        prompt = PROGRESSIVE_OVERLOAD_PROMPT.format(
            previous_workout_summary=json.dumps(summary, indent=2),
            goal_type=user_profile.goal_type,
            experience_level=user_profile.experience_level,
            week_number=2,
            exceeded_count=previous_workout.exceeded_targets_count,
        )

        response_text = await self._call_gemini(prompt)
        adjustments = self._parse_json_response(response_text)

        new_plan = await self.generate_workout_plan(user_profile)
        new_plan.progressive_overload_applied = adjustments
        return new_plan

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _call_gemini(self, prompt: str) -> str:
        """Send a prompt to Gemini and return the raw text response."""
        try:
            response = await self.client.generate_content_async(
                prompt,
                generation_config={
                    "temperature": 0.3,
                    "top_p": 0.8,
                    "max_output_tokens": 8192,
                },
            )
            return response.text
        except Exception as exc:
            logger.error("Gemini API call failed: %s", exc)
            raise

    @staticmethod
    def _parse_json_response(response_text: str) -> dict:
        """
        Parse JSON from a Gemini response, stripping markdown fences if present.
        Raises ValueError on unparseable output.
        """
        text = response_text.strip()

        # Strip ```json ... ``` or ``` ... ``` wrappers
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]

        text = text.strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            logger.error("JSON parse error: %s\nResponse snippet: %.500s", exc, text)
            raise ValueError(f"Invalid JSON response from Gemini: {exc}") from exc
