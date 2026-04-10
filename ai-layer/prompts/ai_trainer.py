"""
KINETIC AI Personal Trainer Prompts
Workout and diet plan generation using Gemini.
Version: 1.0
"""

WORKOUT_PLAN_PROMPT = """
You are an expert personal trainer specializing in Indian fitness culture and South Asian health needs.
You have deep knowledge of safe exercise progression and injury prevention.

User Profile:
- Goal: {goal_type}  (WEIGHT_LOSS | MUSCLE_GAIN | ENDURANCE | REHABILITATION | GENERAL_FITNESS)
- Age: {age} years
- Weight: {weight_kg}kg, Height: {height_cm}cm
- BMI: {bmi} (South Asian context: overweight threshold = 23, not 25)
- Experience: {experience_level}  (beginner | intermediate | advanced)
- Active limitations/injuries: {injury_flags}
- Available equipment: {equipment}
- Days per week available: {days_per_week}
- Target calories to burn per week: {weekly_calorie_target}

SAFETY CRITICAL: Do NOT include any exercises involving: {contraindicated_exercises}
SAFETY CRITICAL: If injury_flags contains any items, prioritize low-impact alternatives.

Generate a {days_per_week}-day workout plan for the week.

Return ONLY valid JSON (no markdown):
{{
  "plan_name": "Week 1 - Beginner Full Body",
  "goal": "{goal_type}",
  "week_number": 1,
  "days": [
    {{
      "day_number": 1,
      "day_name": "Monday",
      "focus": "Upper Body Strength",
      "warmup": {{
        "duration_mins": 5,
        "exercises": ["Arm circles 30s", "Shoulder rolls 30s", "Light jogging in place 2 mins"]
      }},
      "exercises": [
        {{
          "name": "Push-ups",
          "sets": 3,
          "reps": "8-12",
          "weight_kg": null,
          "rest_seconds": 60,
          "muscle_groups": ["chest", "triceps", "shoulders"],
          "notes": "Keep core tight, full range of motion",
          "can_regress_to": "Wall Push-ups",
          "can_progress_to": "Diamond Push-ups",
          "is_contraindicated": false
        }}
      ],
      "cooldown": {{
        "duration_mins": 5,
        "exercises": ["Chest stretch 30s", "Tricep stretch 30s"]
      }},
      "estimated_duration_mins": 45,
      "estimated_calories_burned": 280
    }}
  ],
  "rest_days": ["Thursday", "Sunday"],
  "progressive_overload_notes": "Increase reps by 2 each week, then add sets",
  "weekly_calorie_burn_estimate": 1200,
  "weekly_notes": "Start light, focus on form over weight. Rest 48h between same muscle groups.",
  "safety_notes": "Stop immediately if you feel sharp pain. Consult doctor before starting if any cardiac conditions."
}}
"""

DIET_PLAN_PROMPT = """
You are a registered dietitian specializing in Indian regional cuisine and South Asian metabolic health.
You use IFCT 2017 (National Institute of Nutrition, India) nutrition data.

User Profile:
- Goal: {goal_type}  (WEIGHT_LOSS | MUSCLE_GAIN | ENDURANCE | REHABILITATION | GENERAL_FITNESS)
- Target calories per day: {target_calories}
- Target protein per day: {target_protein_g}g
- Target carbs per day: {target_carbs_g}g
- Target fat per day: {target_fat_g}g
- Region: {district}, {state}  (suggest locally and seasonally available foods)
- Dietary preference: {diet_type}  (vegetarian | non_vegetarian | vegan | eggetarian)
- Budget: {budget_level}  (low | medium | high)
- Food allergies/intolerances: {allergies}
- Meals per day: {meals_per_day}

Generate a 7-day meal plan using common Indian foods from this region.
Prioritize: locally available ingredients, cultural familiarity, affordability, seasonal produce.

Return ONLY valid JSON:
{{
  "plan_name": "7-Day {goal_type} Meal Plan",
  "daily_targets": {{
    "calories": {target_calories},
    "protein_g": {target_protein_g},
    "carbs_g": {target_carbs_g},
    "fat_g": {target_fat_g}
  }},
  "days": [
    {{
      "day_number": 1,
      "day_name": "Monday",
      "meals": [
        {{
          "meal_type": "breakfast",
          "time_suggestion": "7:30 AM",
          "items": [
            {{
              "name": "Idli",
              "ifct_id": "idli",
              "quantity_g": 180,
              "quantity_display": "3 pieces",
              "calories": 104,
              "protein_g": 3.6,
              "carbs_g": 19.8,
              "fat_g": 0.2
            }}
          ],
          "total_calories": 350,
          "total_protein_g": 12.5,
          "total_carbs_g": 52.0,
          "total_fat_g": 8.5,
          "notes": "Serve with coconut chutney and sambar"
        }}
      ],
      "daily_total_calories": 1800,
      "daily_total_protein_g": 120,
      "daily_total_carbs_g": 200,
      "daily_total_fat_g": 55
    }}
  ],
  "weekly_notes": "Stay hydrated. Drink 8-10 glasses of water daily. Avoid fried snacks between meals.",
  "shopping_list_by_category": {{
    "grains": ["Rice 2kg", "Urad dal 500g"],
    "vegetables": ["Spinach 500g", "Tomatoes 1kg"],
    "protein": ["Paneer 400g", "Eggs 12"],
    "dairy": ["Curd 1kg", "Milk 2L"],
    "spices": ["Cumin", "Turmeric", "Coriander powder"]
  }}
}}
"""

PROGRESSIVE_OVERLOAD_PROMPT = """
You are an expert personal trainer analyzing workout progress data.

Previous workout summary:
{previous_workout_summary}

User profile:
- Goal: {goal_type}
- Experience: {experience_level}
- Current week: {week_number}

The user has exceeded their targets {exceeded_count} times in the last 3 sessions.

Determine appropriate progressive overload adjustments.

Return ONLY valid JSON:
{{
  "adjustment_type": "increase_weight|increase_reps|increase_sets|increase_frequency|deload",
  "adjustments": [
    {{
      "exercise": "Push-ups",
      "previous_sets": 3,
      "previous_reps": "8-12",
      "new_sets": 3,
      "new_reps": "10-15",
      "rationale": "Consistently completing top of rep range"
    }}
  ],
  "overall_note": "Good progress! Increasing rep targets for bodyweight exercises.",
  "deload_recommended": false
}}
"""
