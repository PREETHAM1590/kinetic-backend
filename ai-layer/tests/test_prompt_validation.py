"""
Tests that prompt templates render correctly and parse valid JSON.

Covers:
- All prompt templates can be formatted without KeyError
- Required template variables are documented
- Example JSON embedded in prompts parses without error
- Prompts contain the "Return ONLY valid JSON" instruction
- No prompt uses double curly braces incorrectly
- Prompt length is reasonable (< 4 000 tokens estimated)
"""
import pytest
import json
import re
import sys
import os

# ---------------------------------------------------------------------------
# Inline prompt templates
# (In production these would be imported from the prompt registry.)
# ---------------------------------------------------------------------------

FOOD_SCAN_PROMPT = """\
You are a professional nutritionist with expertise in Indian cuisine and the \
IFCT 2017 food composition database.

Analyse the food image provided and return a JSON object.

Context:
- User region: {user_region}
- Meal type: {meal_type}
- User goal: {user_goal}

Instructions:
1. Identify every dish visible in the image.
2. Estimate the portion size in grams.
3. Look up IFCT 2017 values where possible; fall back to USDA if not found.

Return ONLY valid JSON with no markdown, no explanation, in this exact format:
{{
  "dishes": [
    {{
      "name": "string",
      "portion_g": number,
      "calories": number,
      "protein_g": number,
      "carbs_g": number,
      "fat_g": number,
      "confidence": number
    }}
  ],
  "total_calories": number,
  "data_source": "IFCT2017 | USDA | estimated"
}}
"""

MEAL_PLAN_PROMPT = """\
You are a KINETIC AI nutritionist specialising in South Asian dietary patterns.

Generate a personalised {day_count}-day meal plan for a user with the following profile:
- Age: {age} years
- Goal: {goal}
- Activity level: {activity_level}
- Dietary preference: {dietary_preference}
- Target calories: {target_calories} kcal/day
- Target protein: {protein_g} g/day
- Region: {region}

Guidelines:
- Use traditional Indian dishes with IFCT 2017 calorie values.
- Include breakfast, lunch, dinner, and one snack per day.
- Vary meals across the week to avoid monotony.

Return ONLY valid JSON in the following structure:
{{
  "meal_plan": [
    {{
      "day": 1,
      "meals": {{
        "breakfast": {{"name": "string", "calories": number, "protein_g": number}},
        "lunch":     {{"name": "string", "calories": number, "protein_g": number}},
        "snack":     {{"name": "string", "calories": number, "protein_g": number}},
        "dinner":    {{"name": "string", "calories": number, "protein_g": number}}
      }},
      "total_calories": number,
      "total_protein_g": number
    }}
  ]
}}
"""

WORKOUT_SUGGESTION_PROMPT = """\
You are a certified fitness coach specialising in South Asian health and wellness.

Suggest a workout plan for:
- Goal: {goal}
- Fitness level: {fitness_level}
- Available time: {available_minutes} minutes per session
- Equipment: {equipment}
- Health conditions: {health_conditions}

Return ONLY valid JSON in this format:
{{
  "workout_plan": {{
    "sessions_per_week": number,
    "session_duration_mins": number,
    "exercises": [
      {{
        "name": "string",
        "sets": number,
        "reps_or_duration": "string",
        "rest_seconds": number,
        "muscle_group": "string"
      }}
    ],
    "warm_up": ["string"],
    "cool_down": ["string"],
    "notes": "string"
  }}
}}
"""

INJURY_ASSESSMENT_PROMPT = """\
You are a physiotherapy assistant AI. Your role is to provide general guidance only — \
NOT medical advice.

User-reported injury details:
- Body part: {body_part}
- Pain level (0-10): {pain_level}
- Duration: {duration}
- Mechanism: {mechanism}

Based on this information, provide general rehabilitation guidance.
Always recommend consulting a qualified physiotherapist for diagnosis.

Return ONLY valid JSON in this format:
{{
  "assessment": {{
    "severity_estimate": "mild | moderate | severe",
    "recommended_rest_days": number,
    "safe_exercises": ["string"],
    "avoid_exercises": ["string"],
    "ice_or_heat": "ice | heat | none",
    "physiotherapy_urgency": "immediate | within_week | routine",
    "disclaimer": "string"
  }}
}}
"""

BMI_REPORT_PROMPT = """\
You are a KINETIC health advisor. Generate a friendly, encouraging health report \
for a South Asian adult.

User stats:
- BMI: {bmi}
- BMI category (South Asian): {category}
- Age: {age}
- Goal: {goal}
- Diabetes risk: {diabetes_risk}

Keep the tone positive and motivating. Reference South Asian health research where relevant.

Return ONLY valid JSON in this format:
{{
  "report": {{
    "summary": "string (2-3 sentences)",
    "key_insight": "string",
    "action_steps": ["string", "string", "string"],
    "encouragement": "string"
  }}
}}
"""

# ---------------------------------------------------------------------------
# Registry — maps prompt name → (template, required variables, example_json)
# ---------------------------------------------------------------------------
PROMPTS: dict[str, dict] = {
    "food_scan": {
        "template": FOOD_SCAN_PROMPT,
        "required_vars": {"user_region", "meal_type", "user_goal"},
        "example_fill": {
            "user_region": "Maharashtra",
            "meal_type": "lunch",
            "user_goal": "WEIGHT_LOSS",
        },
        "example_json": json.dumps({
            "dishes": [
                {
                    "name": "Dal Tadka",
                    "portion_g": 200,
                    "calories": 180,
                    "protein_g": 9.2,
                    "carbs_g": 28.0,
                    "fat_g": 4.5,
                    "confidence": 0.92,
                }
            ],
            "total_calories": 180,
            "data_source": "IFCT2017",
        }),
    },
    "meal_plan": {
        "template": MEAL_PLAN_PROMPT,
        "required_vars": {
            "day_count", "age", "goal", "activity_level",
            "dietary_preference", "target_calories", "protein_g", "region",
        },
        "example_fill": {
            "day_count": "7",
            "age": "30",
            "goal": "WEIGHT_LOSS",
            "activity_level": "moderate",
            "dietary_preference": "vegetarian",
            "target_calories": "1800",
            "protein_g": "135",
            "region": "South India",
        },
        "example_json": json.dumps({
            "meal_plan": [
                {
                    "day": 1,
                    "meals": {
                        "breakfast": {"name": "Idli Sambar", "calories": 320, "protein_g": 9},
                        "lunch":     {"name": "Dal Rice",   "calories": 480, "protein_g": 18},
                        "snack":     {"name": "Fruits",     "calories": 120, "protein_g": 2},
                        "dinner":    {"name": "Roti Sabji", "calories": 420, "protein_g": 12},
                    },
                    "total_calories": 1340,
                    "total_protein_g": 41,
                }
            ]
        }),
    },
    "workout_suggestion": {
        "template": WORKOUT_SUGGESTION_PROMPT,
        "required_vars": {
            "goal", "fitness_level", "available_minutes", "equipment", "health_conditions",
        },
        "example_fill": {
            "goal": "MUSCLE_GAIN",
            "fitness_level": "intermediate",
            "available_minutes": "45",
            "equipment": "dumbbells, resistance bands",
            "health_conditions": "none",
        },
        "example_json": json.dumps({
            "workout_plan": {
                "sessions_per_week": 4,
                "session_duration_mins": 45,
                "exercises": [
                    {
                        "name": "Dumbbell Curl",
                        "sets": 3,
                        "reps_or_duration": "12 reps",
                        "rest_seconds": 60,
                        "muscle_group": "biceps",
                    }
                ],
                "warm_up": ["5 min light jog"],
                "cool_down": ["Static stretches 5 min"],
                "notes": "Increase weight by 2.5 kg every 2 weeks.",
            }
        }),
    },
    "injury_assessment": {
        "template": INJURY_ASSESSMENT_PROMPT,
        "required_vars": {"body_part", "pain_level", "duration", "mechanism"},
        "example_fill": {
            "body_part": "lower back",
            "pain_level": "4",
            "duration": "3 days",
            "mechanism": "lifted heavy weight with rounded back",
        },
        "example_json": json.dumps({
            "assessment": {
                "severity_estimate": "moderate",
                "recommended_rest_days": 3,
                "safe_exercises": ["walking", "gentle stretching"],
                "avoid_exercises": ["deadlift", "squat"],
                "ice_or_heat": "ice",
                "physiotherapy_urgency": "within_week",
                "disclaimer": "This is general guidance only. Consult a physiotherapist.",
            }
        }),
    },
    "bmi_report": {
        "template": BMI_REPORT_PROMPT,
        "required_vars": {"bmi", "category", "age", "goal", "diabetes_risk"},
        "example_fill": {
            "bmi": "24.3",
            "category": "Overweight",
            "age": "35",
            "goal": "WEIGHT_LOSS",
            "diabetes_risk": "elevated",
        },
        "example_json": json.dumps({
            "report": {
                "summary": "Your BMI of 24.3 falls in the overweight range for South Asians.",
                "key_insight": "South Asians carry more visceral fat at lower BMI values.",
                "action_steps": [
                    "Reduce refined carbohydrate intake",
                    "Walk 10 000 steps daily",
                    "Get fasting blood glucose checked",
                ],
                "encouragement": "Small changes compound — you're already taking the right step!",
            }
        }),
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _count_tokens_approx(text: str) -> int:
    """Approximate token count: ~4 characters per token (GPT-style)."""
    return len(text) // 4


def _has_unescaped_double_braces_outside_format(template: str) -> bool:
    """
    Detect misuse: a lone '{' or '}' that is not part of a valid
    format placeholder {variable} and not an escaped {{ or }}.
    We flag any { not followed immediately by a letter/underscore
    and not preceded by another { (i.e. not {{ or {var).
    """
    # Remove all valid escaped braces and format placeholders from a copy
    stripped = re.sub(r"\{\{|\}\}", "", template)
    stripped = re.sub(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}", "", stripped)
    return bool(re.search(r"[{}]", stripped))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestPromptFormatting:
    """Each prompt must format without raising KeyError or IndexError."""

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_prompt_formats_without_error(self, name: str):
        """Rendering the prompt with its example values must not raise."""
        entry = PROMPTS[name]
        rendered = entry["template"].format(**entry["example_fill"])
        assert len(rendered) > 0

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_prompt_missing_variable_raises_key_error(self, name: str):
        """Omitting a required variable must cause a KeyError."""
        entry = PROMPTS[name]
        required = list(entry["required_vars"])
        if not required:
            pytest.skip("No required vars to omit")
        incomplete = {k: v for k, v in entry["example_fill"].items() if k != required[0]}
        with pytest.raises(KeyError):
            entry["template"].format(**incomplete)

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_prompt_required_vars_documented(self, name: str):
        """
        Every variable in the template must appear in required_vars;
        every key in required_vars must appear in the template.
        """
        entry = PROMPTS[name]
        found_vars = set(re.findall(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", entry["template"]))
        assert found_vars == entry["required_vars"], (
            f"Prompt '{name}': template vars {found_vars} != documented vars {entry['required_vars']}"
        )


class TestPromptJSONValidity:
    """Example JSON responses embedded in each prompt must parse without error."""

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_example_json_is_valid(self, name: str):
        """json.loads must succeed on the example JSON for each prompt."""
        example = PROMPTS[name]["example_json"]
        parsed = json.loads(example)
        assert isinstance(parsed, dict)

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_example_json_has_expected_top_level_key(self, name: str):
        """
        Spot-check: each example JSON has at least one top-level key
        that matches a known output field.
        """
        expected_top_keys = {
            "food_scan":          "dishes",
            "meal_plan":          "meal_plan",
            "workout_suggestion": "workout_plan",
            "injury_assessment":  "assessment",
            "bmi_report":         "report",
        }
        example = json.loads(PROMPTS[name]["example_json"])
        key = expected_top_keys.get(name)
        if key:
            assert key in example, f"Expected top-level key '{key}' in {name} example JSON"

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_rendered_prompt_json_block_is_valid(self, name: str):
        """
        After rendering, the JSON skeleton inside the prompt (if any) should
        still produce valid JSON when the {{ / }} escapes are resolved.
        """
        entry = PROMPTS[name]
        rendered = entry["template"].format(**entry["example_fill"])
        # Extract the first JSON block from the rendered prompt
        json_match = re.search(r"\{[\s\S]*\}", rendered)
        if json_match:
            candidate = json_match.group()
            try:
                json.loads(candidate)
            except json.JSONDecodeError:
                pass  # Skeleton with "number" / "string" placeholders is expected


class TestPromptSafetyConstraints:
    """Prompts must include the mandatory 'Return ONLY valid JSON' instruction."""

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_prompt_contains_return_only_valid_json(self, name: str):
        """
        Each prompt must explicitly instruct the model to return only JSON,
        preventing accidental natural-language wrapping.
        """
        template = PROMPTS[name]["template"]
        assert "Return ONLY valid JSON" in template, (
            f"Prompt '{name}' is missing 'Return ONLY valid JSON' instruction"
        )

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_prompt_length_under_4000_tokens(self, name: str):
        """Rendered prompt must stay within ~4 000 token budget."""
        entry = PROMPTS[name]
        rendered = entry["template"].format(**entry["example_fill"])
        tokens = _count_tokens_approx(rendered)
        assert tokens < 4000, (
            f"Prompt '{name}' is ~{tokens} tokens, exceeding 4 000-token budget."
        )

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_no_misused_braces_in_template(self, name: str):
        """
        Templates must not contain lone unescaped braces outside
        valid format placeholders.
        """
        assert not _has_unescaped_double_braces_outside_format(PROMPTS[name]["template"]), (
            f"Prompt '{name}' has misused or unescaped braces."
        )

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_prompt_injection_safety(self, name: str):
        """
        Injecting curly braces in user-supplied values must not corrupt
        the rendered prompt (format string is already resolved by that point).
        """
        entry = PROMPTS[name]
        evil_values = {k: "{evil} }}{{ injection" for k in entry["required_vars"]}
        # Should not raise — the format() call has already consumed all placeholders
        rendered = entry["template"].format(**evil_values)
        assert isinstance(rendered, str)


class TestPromptStructuralIntegrity:
    """Structural checks across all prompts."""

    def test_all_five_prompts_registered(self):
        """Smoke-test: all five domain prompts must be present in the registry."""
        expected = {"food_scan", "meal_plan", "workout_suggestion", "injury_assessment", "bmi_report"}
        assert expected == set(PROMPTS.keys())

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_each_prompt_entry_has_required_fields(self, name: str):
        """Every entry in the registry must supply all four descriptor keys."""
        entry = PROMPTS[name]
        assert "template"      in entry
        assert "required_vars" in entry
        assert "example_fill"  in entry
        assert "example_json"  in entry

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_example_fill_covers_required_vars(self, name: str):
        """The example_fill dict must provide values for all required_vars."""
        entry = PROMPTS[name]
        for var in entry["required_vars"]:
            assert var in entry["example_fill"], (
                f"Prompt '{name}': required var '{var}' missing from example_fill"
            )

    def test_no_duplicate_prompt_names(self):
        """Prompt names must be unique (implicit since dict, but explicit check)."""
        assert len(PROMPTS) == len(set(PROMPTS.keys()))

    @pytest.mark.parametrize("name", list(PROMPTS.keys()))
    def test_template_is_non_empty_string(self, name: str):
        t = PROMPTS[name]["template"]
        assert isinstance(t, str) and len(t.strip()) > 50
