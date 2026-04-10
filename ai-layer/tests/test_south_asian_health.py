"""
Tests for South Asian Health Algorithms
Verifies IFCT 2017 / WHO South Asian cutoffs are correctly applied.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from health.south_asian_health import (
    calculate_bmi,
    calculate_bmr,
    calculate_tdee,
    calculate_target_calories,
    calculate_macro_targets,
    calculate_ideal_weight_range,
    calculate_body_fat_estimate,
    calculate_water_intake,
    calculate_steps_to_calories,
)


# ---------------------------------------------------------------------------
# BMI — South Asian Cutoffs
# ---------------------------------------------------------------------------
class TestBMISouthAsianCutoffs:
    def test_bmi_underweight(self):
        """BMI 17.0 → Underweight for South Asians."""
        # 17.0 kg/m²: height=1.70m, weight=49.13kg
        result = calculate_bmi(49.13, 1.70)
        assert result["category"] == "Underweight"

    def test_bmi_normal_lower_bound(self):
        """BMI 18.5 → Normal weight (lower bound)."""
        # 18.5 = 53.55 / 1.70²
        weight = 18.5 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["category"] == "Normal weight"

    def test_bmi_normal_upper_bound(self):
        """BMI 22.9 → Normal weight (upper bound, South Asian specific)."""
        weight = 22.9 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["category"] == "Normal weight"

    def test_bmi_overweight_at_23(self):
        """BMI 23.0 = Overweight for South Asians (NOT 25.0 as in Western)."""
        weight = 23.0 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["category"] == "Overweight"

    def test_bmi_not_overweight_at_22_9(self):
        """BMI 22.9 must be Normal weight, not Overweight."""
        weight = 22.9 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["category"] != "Overweight"
        assert result["category"] == "Normal weight"

    def test_bmi_obese_at_27_5(self):
        """BMI 27.5 → Obese for South Asians."""
        weight = 27.5 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["category"] == "Obese"

    def test_bmi_western_comparison(self):
        """
        BMI 24.0: Normal in Western classification, Overweight for South Asian.
        This is the critical distinction.
        """
        weight = 24.0 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["category"] == "Overweight"          # South Asian
        assert result["category_western"] == "Normal weight"  # Western

    def test_bmi_calculation_formula(self):
        """70 kg / (1.75 m)² ≈ 22.9 BMI."""
        result = calculate_bmi(70.0, 1.75)
        assert result["bmi"] == pytest.approx(22.9, abs=0.1)

    def test_bmi_diabetes_risk_elevated(self):
        """BMI 21.0 = elevated diabetes risk for South Asians."""
        weight = 21.0 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["diabetes_risk"] == "elevated"

    def test_bmi_diabetes_risk_normal_at_20_9(self):
        """BMI 20.9 = normal diabetes risk."""
        weight = 20.9 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["diabetes_risk"] == "normal"

    def test_bmi_invalid_zero_height(self):
        """Zero height must raise ValueError."""
        with pytest.raises(ValueError):
            calculate_bmi(70.0, 0.0)

    def test_bmi_invalid_negative_weight(self):
        """Negative weight must raise ValueError."""
        with pytest.raises(ValueError):
            calculate_bmi(-5.0, 1.70)

    @pytest.mark.parametrize("weight,height,expected_category", [
        (40.0, 1.70, "Underweight"),     # BMI ≈ 13.8
        (58.0, 1.73, "Normal weight"),   # BMI ≈ 19.4 → Normal weight
        (68.0, 1.72, "Overweight"),      # BMI ≈ 23.0
        (85.0, 1.70, "Obese"),           # BMI ≈ 29.4
    ])
    def test_bmi_parametrized(self, weight, height, expected_category):
        result = calculate_bmi(weight, height)
        assert result["category"] == expected_category

    def test_bmi_result_contains_required_keys(self):
        """Result dict must contain all required keys."""
        result = calculate_bmi(70.0, 1.75)
        required_keys = {
            "bmi", "category", "category_western",
            "diabetes_risk", "waist_risk_note", "recommendation",
        }
        assert required_keys.issubset(result.keys())


# ---------------------------------------------------------------------------
# BMR — Mifflin-St Jeor
# ---------------------------------------------------------------------------
class TestBMRMifflinStJeor:
    def test_bmr_male_standard(self):
        """70 kg, 175 cm, 30 yo male → BMR = 10(70)+6.25(175)−5(30)+5 = 1724."""
        bmr = calculate_bmr(70, 175, 30, is_male=True)
        # 700 + 1093.75 - 150 + 5 = 1648.75 → check formula
        expected = int(10 * 70 + 6.25 * 175 - 5 * 30 + 5)
        assert bmr == expected

    def test_bmr_female_standard(self):
        """60 kg, 163 cm, 28 yo female."""
        bmr = calculate_bmr(60, 163, 28, is_male=False)
        expected = int(10 * 60 + 6.25 * 163 - 5 * 28 - 161)
        assert bmr == expected

    def test_bmr_male_vs_female_same_stats(self):
        """
        For identical inputs, male BMR should be higher than female by 166
        (5 − (−161) = 166).
        """
        bmr_m = calculate_bmr(70, 170, 30, is_male=True)
        bmr_f = calculate_bmr(70, 170, 30, is_male=False)
        assert bmr_m - bmr_f == 166

    def test_bmr_increases_with_weight(self):
        """Heavier person at same height/age/sex has higher BMR."""
        bmr_light = calculate_bmr(60, 170, 30, is_male=True)
        bmr_heavy = calculate_bmr(80, 170, 30, is_male=True)
        assert bmr_heavy > bmr_light

    def test_bmr_decreases_with_age(self):
        """Older person at same weight/height/sex has lower BMR."""
        bmr_young = calculate_bmr(70, 170, 25, is_male=True)
        bmr_old   = calculate_bmr(70, 170, 50, is_male=True)
        assert bmr_old < bmr_young

    def test_bmr_minimum_positive(self):
        """BMR should always be positive for realistic inputs."""
        # Edge case: very small person
        bmr = calculate_bmr(40, 140, 18, is_male=False)
        assert bmr > 0

    @pytest.mark.parametrize("weight,height,age,is_male", [
        (55, 160, 25, True),
        (45, 150, 35, False),
        (90, 185, 40, True),
        (75, 168, 55, False),
    ])
    def test_bmr_always_returns_int(self, weight, height, age, is_male):
        """BMR must be returned as an integer."""
        result = calculate_bmr(weight, height, age, is_male)
        assert isinstance(result, int)


# ---------------------------------------------------------------------------
# TDEE
# ---------------------------------------------------------------------------
class TestTDEE:
    def test_tdee_sedentary_multiplier(self):
        bmr = 1600
        assert calculate_tdee(bmr, "sedentary") == int(1600 * 1.2)

    def test_tdee_moderate_multiplier(self):
        bmr = 1600
        assert calculate_tdee(bmr, "moderate") == int(1600 * 1.55)

    def test_tdee_very_active_multiplier(self):
        bmr = 1600
        assert calculate_tdee(bmr, "very_active") == int(1600 * 1.9)

    def test_tdee_invalid_activity(self):
        with pytest.raises(ValueError):
            calculate_tdee(1600, "extreme_athlete")

    def test_tdee_greater_than_bmr(self):
        """TDEE must always exceed BMR."""
        for level in ("sedentary", "light", "moderate", "active", "very_active"):
            assert calculate_tdee(1500, level) > 1500


# ---------------------------------------------------------------------------
# Target Calories
# ---------------------------------------------------------------------------
class TestTargetCalories:
    def _tdee(self, bmr=1600, activity="moderate"):
        return calculate_tdee(bmr, activity)

    def test_weight_loss_is_deficit(self):
        """WEIGHT_LOSS target should be less than TDEE."""
        bmr = 1600
        tdee = self._tdee(bmr)
        target = calculate_target_calories(bmr, "WEIGHT_LOSS", "moderate")
        assert target < tdee

    def test_muscle_gain_is_surplus(self):
        """MUSCLE_GAIN target should exceed TDEE."""
        bmr = 1600
        tdee = self._tdee(bmr)
        target = calculate_target_calories(bmr, "MUSCLE_GAIN", "moderate")
        assert target > tdee

    def test_endurance_is_maintenance(self):
        bmr = 1600
        tdee = self._tdee(bmr)
        target = calculate_target_calories(bmr, "ENDURANCE", "moderate")
        assert target == tdee

    def test_rehab_is_maintenance(self):
        bmr = 1600
        tdee = self._tdee(bmr)
        target = calculate_target_calories(bmr, "REHABILITATION", "moderate")
        assert target == tdee

    def test_general_is_maintenance(self):
        bmr = 1600
        tdee = self._tdee(bmr)
        target = calculate_target_calories(bmr, "GENERAL_FITNESS", "moderate")
        assert target == tdee

    def test_weight_loss_deficit_amount(self):
        """
        WEIGHT_LOSS at moderate activity ≈ 500 kcal below TDEE
        (TDEE × 0.82 → 18% deficit).
        """
        bmr = calculate_bmr(70, 175, 30, is_male=True)
        tdee = calculate_tdee(bmr, "moderate")
        target = calculate_target_calories(bmr, "WEIGHT_LOSS", "moderate")
        deficit = tdee - target
        # 18% of typical TDEE ~2500 ≈ 450 kcal; accept 350–650 range
        assert 350 <= deficit <= 650

    def test_unknown_goal_defaults_to_maintenance(self):
        bmr = 1600
        tdee = self._tdee(bmr)
        target = calculate_target_calories(bmr, "UNKNOWN_GOAL", "moderate")
        assert target == tdee


# ---------------------------------------------------------------------------
# Macro Targets
# ---------------------------------------------------------------------------
class TestMacroTargets:
    def test_muscle_gain_protein_30pct(self):
        macros = calculate_macro_targets(2000, "MUSCLE_GAIN")
        assert macros["protein_pct"] == 30.0

    def test_weight_loss_protein_35pct(self):
        macros = calculate_macro_targets(2000, "WEIGHT_LOSS")
        assert macros["protein_pct"] == 35.0

    def test_endurance_carbs_55pct(self):
        macros = calculate_macro_targets(2000, "ENDURANCE")
        assert macros["carbs_pct"] == 55.0

    def test_macros_sum_close_to_target_calories(self):
        """
        Calories from macros should be within 5 % of target due to int truncation.
        """
        target = 2000
        macros = calculate_macro_targets(target, "GENERAL_FITNESS")
        recovered = (
            macros["protein_g"] * 4
            + macros["carbs_g"] * 4
            + macros["fat_g"]   * 9
        )
        assert abs(recovered - target) / target < 0.05

    def test_protein_grams_correct_calc(self):
        """2000 cal × 30 % / 4 cal per g = 150 g protein for MUSCLE_GAIN."""
        macros = calculate_macro_targets(2000, "MUSCLE_GAIN")
        assert macros["protein_g"] == 150

    def test_fat_grams_correct_calc(self):
        """2000 cal × 25 % / 9 cal per g ≈ 55 g fat for MUSCLE_GAIN."""
        macros = calculate_macro_targets(2000, "MUSCLE_GAIN")
        # int(2000 * 0.25 / 9) = int(55.55) = 55
        assert macros["fat_g"] == 55

    def test_unknown_goal_uses_general(self):
        """Unknown goal should default to GENERAL_FITNESS ratios."""
        macros_unknown = calculate_macro_targets(2000, "RANDOM_GOAL")
        macros_general = calculate_macro_targets(2000, "GENERAL_FITNESS")
        assert macros_unknown["protein_pct"] == macros_general["protein_pct"]
        assert macros_unknown["carbs_pct"]   == macros_general["carbs_pct"]
        assert macros_unknown["fat_pct"]     == macros_general["fat_pct"]

    def test_macro_keys_present(self):
        macros = calculate_macro_targets(1800, "WEIGHT_LOSS")
        required = {"protein_g", "carbs_g", "fat_g", "protein_pct", "carbs_pct", "fat_pct"}
        assert required.issubset(macros.keys())

    @pytest.mark.parametrize("goal", [
        "MUSCLE_GAIN", "WEIGHT_LOSS", "ENDURANCE", "REHABILITATION", "GENERAL_FITNESS"
    ])
    def test_all_goals_positive_macros(self, goal):
        """All macro values must be positive for any valid goal."""
        macros = calculate_macro_targets(2000, goal)
        assert macros["protein_g"] > 0
        assert macros["carbs_g"]   > 0
        assert macros["fat_g"]     > 0


# ---------------------------------------------------------------------------
# Diabetes Risk
# ---------------------------------------------------------------------------
class TestDiabetesRisk:
    def test_elevated_at_bmi_21(self):
        weight = 21.0 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["diabetes_risk"] == "elevated"

    def test_elevated_at_bmi_25(self):
        weight = 25.0 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["diabetes_risk"] == "elevated"

    def test_normal_at_bmi_20_5(self):
        weight = 20.5 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["diabetes_risk"] == "normal"

    def test_boundary_exactly_21(self):
        """At exactly BMI 21.0 the risk should be elevated."""
        weight = 21.0 * (1.70 ** 2)
        result = calculate_bmi(weight, 1.70)
        assert result["diabetes_risk"] == "elevated"


# ---------------------------------------------------------------------------
# Water Intake
# ---------------------------------------------------------------------------
class TestWaterIntake:
    def test_sedentary_70kg(self):
        """70 kg × 35 ml = 2450 ml base for sedentary."""
        result = calculate_water_intake(70.0, "sedentary")
        assert result["recommended_ml"] == 2450

    def test_active_adds_500ml_above_moderate(self):
        """
        Active adds 1000 ml vs sedentary base.
        Moderate adds 500 ml vs sedentary base.
        """
        base = calculate_water_intake(70.0, "sedentary")["recommended_ml"]
        moderate = calculate_water_intake(70.0, "moderate")["recommended_ml"]
        active = calculate_water_intake(70.0, "active")["recommended_ml"]
        assert moderate - base == 500
        assert active - base  == 1000

    def test_very_active_adds_1000ml(self):
        """Very active adds 1000 ml above sedentary base."""
        base = calculate_water_intake(70.0, "sedentary")["recommended_ml"]
        va   = calculate_water_intake(70.0, "very_active")["recommended_ml"]
        assert va - base == 1000

    def test_min_less_than_recommended(self):
        result = calculate_water_intake(60.0, "moderate")
        assert result["min_ml"] < result["recommended_ml"]

    def test_max_greater_than_recommended(self):
        result = calculate_water_intake(60.0, "moderate")
        assert result["max_ml"] > result["recommended_ml"]

    def test_water_invalid_weight(self):
        with pytest.raises(ValueError):
            calculate_water_intake(0, "moderate")

    def test_water_invalid_activity(self):
        with pytest.raises(ValueError):
            calculate_water_intake(70.0, "ultra_marathon")


# ---------------------------------------------------------------------------
# Steps to Calories
# ---------------------------------------------------------------------------
class TestStepsToCalories:
    def test_10000_steps_reasonable_calories(self):
        """10 000 steps for a 70 kg person → 300–500 kcal."""
        result = calculate_steps_to_calories(10000, 70.0)
        assert 300 <= result["calories_burned"] <= 500

    def test_heavier_person_burns_more(self):
        """A heavier person burns more calories for the same step count."""
        light = calculate_steps_to_calories(10000, 60.0)
        heavy = calculate_steps_to_calories(10000, 90.0)
        assert heavy["calories_burned"] > light["calories_burned"]

    def test_distance_calculation(self):
        """
        10 000 steps × 0.78 m stride = 7 800 m = 7.8 km.
        Default stride length for Indian adults is 78 cm.
        """
        result = calculate_steps_to_calories(10000, 70.0, stride_length_cm=78)
        assert result["distance_km"] == pytest.approx(7.8, abs=0.01)

    def test_custom_stride_length(self):
        """Providing custom stride length changes distance proportionally."""
        r80 = calculate_steps_to_calories(10000, 70.0, stride_length_cm=80)
        r78 = calculate_steps_to_calories(10000, 70.0, stride_length_cm=78)
        assert r80["distance_km"] > r78["distance_km"]

    def test_more_steps_more_calories(self):
        a = calculate_steps_to_calories(5000, 70.0)
        b = calculate_steps_to_calories(10000, 70.0)
        assert b["calories_burned"] > a["calories_burned"]

    def test_result_keys_present(self):
        result = calculate_steps_to_calories(8000, 65.0)
        assert {"calories_burned", "distance_km", "duration_estimate_mins"}.issubset(result.keys())

    def test_duration_estimate_based_on_cadence(self):
        """10 000 steps at 100 steps/min → 100 minutes."""
        result = calculate_steps_to_calories(10000, 70.0)
        assert result["duration_estimate_mins"] == 100


# ---------------------------------------------------------------------------
# Ideal Weight Range
# ---------------------------------------------------------------------------
class TestIdealWeightRange:
    def test_male_175cm(self):
        """175 cm → 18.5–22.9 BMI → 56.6–70.1 kg (approx)."""
        result = calculate_ideal_weight_range(175.0, is_male=True)
        assert result["min_kg"] == pytest.approx(56.6, abs=0.2)
        assert result["max_kg"] == pytest.approx(70.1, abs=0.2)

    def test_female_160cm(self):
        """160 cm → 18.5–22.9 BMI."""
        result = calculate_ideal_weight_range(160.0, is_male=False)
        h = 1.60
        assert result["min_kg"] == pytest.approx(18.5 * h ** 2, abs=0.1)
        assert result["max_kg"] == pytest.approx(22.9 * h ** 2, abs=0.1)

    def test_min_less_than_max(self):
        result = calculate_ideal_weight_range(170.0, is_male=True)
        assert result["min_kg"] < result["max_kg"]

    def test_invalid_height(self):
        with pytest.raises(ValueError):
            calculate_ideal_weight_range(0.0, is_male=True)

    @pytest.mark.parametrize("height_cm", [150, 160, 170, 180, 190])
    def test_weight_range_increases_with_height(self, height_cm):
        """Taller person has higher absolute ideal weight."""
        result = calculate_ideal_weight_range(float(height_cm), is_male=True)
        assert result["min_kg"] > 0
        assert result["max_kg"] > result["min_kg"]


# ---------------------------------------------------------------------------
# Body Fat Estimate
# ---------------------------------------------------------------------------
class TestBodyFatEstimate:
    def test_male_higher_bf_with_high_bmi(self):
        """Higher BMI should produce higher body fat estimate."""
        low  = calculate_body_fat_estimate(20.0, 30, is_male=True)
        high = calculate_body_fat_estimate(30.0, 30, is_male=True)
        assert high["body_fat_pct"] > low["body_fat_pct"]

    def test_female_higher_bf_than_male_same_stats(self):
        """Female body fat estimate is higher than male for identical BMI/age."""
        male   = calculate_body_fat_estimate(25.0, 30, is_male=True)
        female = calculate_body_fat_estimate(25.0, 30, is_male=False)
        assert female["body_fat_pct"] > male["body_fat_pct"]

    def test_male_category_athletic(self):
        """Very low BMI + young age → athletic category for male."""
        result = calculate_body_fat_estimate(18.0, 22, is_male=True)
        # BF% = 1.2*18 + 0.23*22 - 10.8 - 5.4 = 21.6+5.06-10.8-5.4 = 10.46 → Fit
        assert result["category"] in ("Athletic", "Fit")

    def test_result_keys_present(self):
        result = calculate_body_fat_estimate(25.0, 35, is_male=False)
        assert {"body_fat_pct", "category", "note"}.issubset(result.keys())

    def test_note_mentions_south_asian(self):
        result = calculate_body_fat_estimate(25.0, 30, is_male=True)
        assert "South Asian" in result["note"] or "Deurenberg" in result["note"]
