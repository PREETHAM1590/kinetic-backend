"""
KINETIC — South Asian Health Algorithms
BMI/BMR calculations using South Asian-specific clinical cutoffs.

References:
- WHO/IASO/IOTF (2000): Redefining obesity for Asian populations
- Misra et al. (2009): South Asian cutoffs for BMI and waist circumference
- Mifflin-St Jeor equation for BMR (1990)
- ICMR-NIN (2020) RDA guidelines for Indian adults
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Activity level multipliers (standard Harris-Benedict factors)
# ---------------------------------------------------------------------------
_ACTIVITY_MULTIPLIERS: dict[str, float] = {
    "sedentary":   1.2,
    "light":       1.375,
    "moderate":    1.55,
    "active":      1.725,
    "very_active": 1.9,
}

# ---------------------------------------------------------------------------
# Macro ratios per goal  (protein_pct, carbs_pct, fat_pct)
# ---------------------------------------------------------------------------
_MACRO_RATIOS: dict[str, tuple[float, float, float]] = {
    "MUSCLE_GAIN":      (0.30, 0.45, 0.25),
    "WEIGHT_LOSS":      (0.35, 0.35, 0.30),
    "ENDURANCE":        (0.20, 0.55, 0.25),
    "REHABILITATION":   (0.25, 0.45, 0.30),
    "GENERAL_FITNESS":  (0.25, 0.45, 0.30),
}

# ---------------------------------------------------------------------------
# Calorie target multipliers per goal applied on top of TDEE
# ---------------------------------------------------------------------------
_GOAL_TDEE_MULTIPLIERS: dict[str, float] = {
    "WEIGHT_LOSS":      0.82,
    "MUSCLE_GAIN":      1.10,
    "ENDURANCE":        1.00,
    "REHABILITATION":   1.00,
    "GENERAL_FITNESS":  1.00,
}


# ---------------------------------------------------------------------------
# 1. BMI
# ---------------------------------------------------------------------------
def calculate_bmi(weight_kg: float, height_m: float) -> dict:
    """
    Calculate BMI with South Asian-specific classification.

    South Asian cutoffs differ from Western norms because South Asian
    populations carry significantly more visceral fat at the same BMI,
    raising cardiometabolic risk at lower thresholds.

    South Asian cutoffs (WHO/IASO 2000, Misra et al. 2009):
        < 18.5   → Underweight
        18.5–22.9 → Normal weight
        23.0–27.4 → Overweight
        ≥ 27.5   → Obese

    Western (standard WHO) cutoffs for comparison:
        < 18.5   → Underweight
        18.5–24.9 → Normal weight
        25.0–29.9 → Overweight
        ≥ 30.0   → Obese

    Diabetes risk is elevated at BMI ≥ 21.0 for South Asians due to
    increased visceral adiposity (Misra et al., 2009).

    Args:
        weight_kg: Body weight in kilograms (must be > 0).
        height_m:  Height in metres (must be > 0).

    Returns:
        dict with keys:
            bmi (float)            – rounded to 1 decimal place
            category (str)         – South Asian category
            category_western (str) – Western category for comparison
            diabetes_risk (str)    – "elevated" | "normal"
            waist_risk_note (str)  – advisory on waist circumference
            recommendation (str)   – brief clinical recommendation

    Raises:
        ValueError: if weight_kg or height_m are non-positive.
    """
    if weight_kg <= 0:
        raise ValueError(f"weight_kg must be positive, got {weight_kg}")
    if height_m <= 0:
        raise ValueError(f"height_m must be positive, got {height_m}")

    bmi = round(weight_kg / (height_m ** 2), 1)

    # --- South Asian classification ---
    if bmi < 18.5:
        category = "Underweight"
        recommendation = (
            "Consider increasing caloric intake with nutrient-dense foods. "
            "Consult a registered dietitian."
        )
    elif bmi < 23.0:
        category = "Normal weight"
        recommendation = (
            "Maintain current weight through balanced diet and regular exercise."
        )
    elif bmi < 27.5:
        category = "Overweight"
        recommendation = (
            "Lifestyle modification recommended: reduce refined carbohydrates, "
            "increase physical activity to at least 150 min/week."
        )
    else:
        category = "Obese"
        recommendation = (
            "Medical evaluation recommended. Structured weight management programme "
            "advised. Consider cardio-metabolic risk screening."
        )

    # --- Western classification (for context) ---
    if bmi < 18.5:
        category_western = "Underweight"
    elif bmi < 25.0:
        category_western = "Normal weight"
    elif bmi < 30.0:
        category_western = "Overweight"
    else:
        category_western = "Obese"

    # Diabetes risk elevated at BMI ≥ 21.0 for South Asians
    diabetes_risk = "elevated" if bmi >= 21.0 else "normal"

    waist_risk_note = (
        "South Asian waist circumference risk thresholds: "
        "Men ≥ 90 cm, Women ≥ 80 cm (Misra et al., 2009)."
    )

    return {
        "bmi": bmi,
        "category": category,
        "category_western": category_western,
        "diabetes_risk": diabetes_risk,
        "waist_risk_note": waist_risk_note,
        "recommendation": recommendation,
    }


# ---------------------------------------------------------------------------
# 2. BMR
# ---------------------------------------------------------------------------
def calculate_bmr(weight_kg: float, height_cm: float, age: int, is_male: bool) -> int:
    """
    Calculate Basal Metabolic Rate using the Mifflin-St Jeor equation (1990).

    Validated as the most accurate predictive equation for both lean and
    overweight individuals; applicable across ethnicities including South Asians.

    Equations:
        Male:   BMR = 10W + 6.25H − 5A + 5
        Female: BMR = 10W + 6.25H − 5A − 161

    where W = weight (kg), H = height (cm), A = age (years).

    Args:
        weight_kg:  Body weight in kilograms.
        height_cm:  Height in centimetres.
        age:        Age in whole years.
        is_male:    True for male, False for female.

    Returns:
        BMR in kcal/day as an integer (floor).
    """
    bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age)
    bmr += 5 if is_male else -161
    return int(bmr)


# ---------------------------------------------------------------------------
# 3. TDEE
# ---------------------------------------------------------------------------
def calculate_tdee(bmr: int, activity_level: str) -> int:
    """
    Calculate Total Daily Energy Expenditure.

    Multiplies BMR by an activity factor derived from the Harris-Benedict
    physical activity categories:
        sedentary   → 1.200 (desk job, little/no exercise)
        light       → 1.375 (light exercise 1–3 days/week)
        moderate    → 1.550 (moderate exercise 3–5 days/week)
        active      → 1.725 (hard exercise 6–7 days/week)
        very_active → 1.900 (very hard exercise, physical job)

    Args:
        bmr:            Basal Metabolic Rate in kcal/day.
        activity_level: One of the keys listed above (case-insensitive).

    Returns:
        TDEE in kcal/day as an integer.

    Raises:
        ValueError: if activity_level is not recognised.
    """
    key = activity_level.lower()
    if key not in _ACTIVITY_MULTIPLIERS:
        raise ValueError(
            f"Unknown activity_level '{activity_level}'. "
            f"Valid options: {list(_ACTIVITY_MULTIPLIERS.keys())}"
        )
    return int(bmr * _ACTIVITY_MULTIPLIERS[key])


# ---------------------------------------------------------------------------
# 4. Target calories
# ---------------------------------------------------------------------------
def calculate_target_calories(bmr: int, goal: str, activity_level: str = "moderate") -> int:
    """
    Calculate target daily calories based on fitness goal.

    Goals and their TDEE multipliers:
        WEIGHT_LOSS     → TDEE × 0.82  (~18% deficit, ≈500 kcal/day below TDEE)
        MUSCLE_GAIN     → TDEE × 1.10  (~10% surplus, ≈250 kcal/day above TDEE)
        ENDURANCE       → TDEE × 1.00  (maintenance)
        REHABILITATION  → TDEE × 1.00  (maintenance)
        GENERAL_FITNESS → TDEE × 1.00  (maintenance)

    Unknown goals default to GENERAL_FITNESS (maintenance).

    Args:
        bmr:            Basal Metabolic Rate in kcal/day.
        goal:           Fitness goal string (case-sensitive, see above).
        activity_level: Activity level key (default "moderate").

    Returns:
        Target kcal/day as an integer.
    """
    tdee = calculate_tdee(bmr, activity_level)
    multiplier = _GOAL_TDEE_MULTIPLIERS.get(goal, 1.00)
    return int(tdee * multiplier)


# ---------------------------------------------------------------------------
# 5. Macro targets
# ---------------------------------------------------------------------------
def calculate_macro_targets(target_calories: int, goal: str) -> dict:
    """
    Calculate macro-nutrient targets in grams based on caloric goal.

    Macro splits per goal:
        MUSCLE_GAIN:     Protein 30 %, Carbs 45 %, Fat 25 %
        WEIGHT_LOSS:     Protein 35 %, Carbs 35 %, Fat 30 %
        ENDURANCE:       Protein 20 %, Carbs 55 %, Fat 25 %
        REHABILITATION:  Protein 25 %, Carbs 45 %, Fat 30 %
        GENERAL_FITNESS: Protein 25 %, Carbs 45 %, Fat 30 %

    Caloric density:
        Protein & Carbohydrate → 4 kcal/g
        Fat                    → 9 kcal/g

    Unknown goals default to GENERAL_FITNESS ratios.

    Args:
        target_calories: Total daily calorie target.
        goal:            Fitness goal string.

    Returns:
        dict with keys:
            protein_g  (int)   – grams of protein
            carbs_g    (int)   – grams of carbohydrate
            fat_g      (int)   – grams of fat
            protein_pct (float) – percentage of calories from protein
            carbs_pct   (float) – percentage of calories from carbs
            fat_pct     (float) – percentage of calories from fat
    """
    protein_pct, carbs_pct, fat_pct = _MACRO_RATIOS.get(goal, _MACRO_RATIOS["GENERAL_FITNESS"])

    protein_g = int((target_calories * protein_pct) / 4)
    carbs_g   = int((target_calories * carbs_pct)   / 4)
    fat_g     = int((target_calories * fat_pct)     / 9)

    return {
        "protein_g":   protein_g,
        "carbs_g":     carbs_g,
        "fat_g":       fat_g,
        "protein_pct": round(protein_pct * 100, 1),
        "carbs_pct":   round(carbs_pct   * 100, 1),
        "fat_pct":     round(fat_pct     * 100, 1),
    }


# ---------------------------------------------------------------------------
# 6. Ideal weight range
# ---------------------------------------------------------------------------
def calculate_ideal_weight_range(height_cm: float, is_male: bool) -> dict:
    """
    Calculate ideal weight range using South Asian BMI reference range.

    Uses BMI bounds of 18.5–22.9 (South Asian normal weight) to derive:
        min_kg = 18.5 × height_m²
        max_kg = 22.9 × height_m²

    The same formula is applied regardless of sex because BMI is sex-neutral
    by definition; sex is accepted as a parameter for future extensibility
    (e.g., navy body-fat method).

    Args:
        height_cm: Height in centimetres (must be > 0).
        is_male:   True for male, False for female (reserved for future use).

    Returns:
        dict with keys:
            min_kg (float) – lower bound of healthy weight range (1 dp)
            max_kg (float) – upper bound of healthy weight range (1 dp)

    Raises:
        ValueError: if height_cm is non-positive.
    """
    if height_cm <= 0:
        raise ValueError(f"height_cm must be positive, got {height_cm}")

    height_m = height_cm / 100.0
    height_m_sq = height_m ** 2

    min_kg = round(18.5 * height_m_sq, 1)
    max_kg = round(22.9 * height_m_sq, 1)

    return {"min_kg": min_kg, "max_kg": max_kg}


# ---------------------------------------------------------------------------
# 7. Body fat estimate
# ---------------------------------------------------------------------------
def calculate_body_fat_estimate(bmi: float, age: int, is_male: bool) -> dict:
    """
    Estimate body fat percentage using the Deurenberg formula (1991).

    Formula:
        BF% = (1.20 × BMI) + (0.23 × Age) − (10.8 × sex) − 5.4
        where sex = 1 for male, 0 for female.

    Note: Deurenberg et al. (1998) demonstrated this equation tends to
    *under-estimate* body fat in South Asian adults by ~1–3 percentage points;
    results should be interpreted with this systematic bias in mind.

    Body fat classification (South Asian adjusted categories):
        Men:   < 10 % Athletic | 10–19.9 % Fit | 20–25 % Average | > 25 % Obese
        Women: < 20 % Athletic | 20–29.9 % Fit | 30–35 % Average | > 35 % Obese

    Args:
        bmi:     Body Mass Index.
        age:     Age in whole years.
        is_male: True for male, False for female.

    Returns:
        dict with keys:
            body_fat_pct (float) – estimated body fat percentage (1 dp)
            category     (str)   – classification label
            note         (str)   – methodological caveat
    """
    sex_factor = 1 if is_male else 0
    bf_pct = (1.20 * bmi) + (0.23 * age) - (10.8 * sex_factor) - 5.4
    bf_pct = round(bf_pct, 1)

    if is_male:
        if bf_pct < 10:
            category = "Athletic"
        elif bf_pct < 20:
            category = "Fit"
        elif bf_pct <= 25:
            category = "Average"
        else:
            category = "Obese"
    else:
        if bf_pct < 20:
            category = "Athletic"
        elif bf_pct < 30:
            category = "Fit"
        elif bf_pct <= 35:
            category = "Average"
        else:
            category = "Obese"

    note = (
        "Deurenberg formula may underestimate body fat in South Asian adults "
        "by 1–3 percentage points. DEXA or BIA measurement preferred for precision."
    )

    return {
        "body_fat_pct": bf_pct,
        "category": category,
        "note": note,
    }


# ---------------------------------------------------------------------------
# 8. Water intake
# ---------------------------------------------------------------------------
def calculate_water_intake(weight_kg: float, activity_level: str) -> dict:
    """
    Calculate recommended daily water intake.

    Base formula: 35 ml × body weight (kg) per day.
    This aligns with ICMR-NIN (2020) and European Food Safety Authority guidance.

    Activity adjustments (to offset sweat losses):
        sedentary / light → +0 ml
        moderate          → +500 ml
        active / very_active → +1 000 ml

    Args:
        weight_kg:      Body weight in kilograms.
        activity_level: Activity level key (case-insensitive).

    Returns:
        dict with keys:
            min_ml         (int) – minimum intake (base − 10 %)
            recommended_ml (int) – recommended intake
            max_ml         (int) – upper comfortable limit (base + 30 %)

    Raises:
        ValueError: if weight_kg is non-positive or activity_level unknown.
    """
    if weight_kg <= 0:
        raise ValueError(f"weight_kg must be positive, got {weight_kg}")

    key = activity_level.lower()
    if key not in _ACTIVITY_MULTIPLIERS:
        raise ValueError(
            f"Unknown activity_level '{activity_level}'. "
            f"Valid options: {list(_ACTIVITY_MULTIPLIERS.keys())}"
        )

    base_ml = 35 * weight_kg

    activity_bonus = {
        "sedentary":   0,
        "light":       0,
        "moderate":    500,
        "active":      1000,
        "very_active": 1000,
    }[key]

    recommended_ml = int(base_ml + activity_bonus)
    min_ml = int(recommended_ml * 0.90)
    max_ml = int(recommended_ml * 1.30)

    return {
        "min_ml":          min_ml,
        "recommended_ml":  recommended_ml,
        "max_ml":          max_ml,
    }


# ---------------------------------------------------------------------------
# 9. Steps to calories
# ---------------------------------------------------------------------------
def calculate_steps_to_calories(
    steps: int,
    weight_kg: float,
    stride_length_cm: float | None = None,
) -> dict:
    """
    Convert step count to approximate calories burned and distance covered.

    Distance:
        distance_km = steps × stride_length_m / 1 000
        Default stride length for Indian adults: 78 cm (0.78 m)
        (derived from average Indian male height ~170 cm × 0.46 stride ratio)

    Duration estimate:
        Assumed cadence of 100 steps/min (brisk walking pace).
        duration_mins = steps / 100

    Calorie burn (MET method):
        MET for brisk walking ≈ 3.5 (ACSM, Ainsworth et al. 2011)
        Calories/min = MET × weight_kg × 3.5 / 200
                     = MET × weight_kg × 0.0175
        Total calories = calories_per_min × duration_mins

    Args:
        steps:            Number of steps.
        weight_kg:        Body weight in kilograms.
        stride_length_cm: Optional stride length in cm; defaults to 78 cm.

    Returns:
        dict with keys:
            calories_burned       (int)   – approximate kcal burned
            distance_km           (float) – distance covered in km (2 dp)
            duration_estimate_mins (int)  – estimated walking time in minutes
    """
    stride_cm = stride_length_cm if stride_length_cm is not None else 78.0
    stride_m = stride_cm / 100.0

    distance_km = round((steps * stride_m) / 1000.0, 2)

    # Duration based on 100 steps/min cadence
    duration_mins = steps / 100.0

    # MET-based calorie estimate: kcal/min = MET × kg × 3.5 / 200
    met = 3.5
    calories_per_min = met * weight_kg * 3.5 / 200.0
    calories_burned = int(calories_per_min * duration_mins)

    return {
        "calories_burned":        calories_burned,
        "distance_km":            distance_km,
        "duration_estimate_mins": int(duration_mins),
    }
