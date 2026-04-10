# KINETIC — AI Layer

**Owner:** AI/ML Engineering  
**Version:** 1.0  
**Status:** ✅ Production-ready (Gemini integration) | 🔭 Custom model — planning phase

---

## Overview

The AI Layer powers KINETIC's food intelligence and personal training features:

| Feature | Technology | Status |
|---------|-----------|--------|
| Food photo recognition | Gemini Vision API | ✅ Ready |
| Regional nutrition adjustment | Gemini + IFCT 2017 | ✅ Ready |
| Treadmill display reading | Gemini Vision OCR | ✅ Ready |
| AI Personal Trainer (workout plans) | Gemini + BMR/BMI logic | ✅ Ready |
| AI Dietitian (meal plans) | Gemini + IFCT 2017 | ✅ Ready |
| Progressive overload engine | Rule-based + Gemini | ✅ Ready |
| Custom on-device food model | MobileNetV3-Small | 🔭 Q3 2025 |

---

## Directory Structure

```
ai-layer/
├── data/
│   └── ifct2017_seed.json          # 100 Indian dishes, IFCT 2017 nutrition data
├── prompts/
│   ├── food_recognition.py         # Gemini Vision prompts (v1 + v2)
│   ├── regional_nutrition.py       # Regional adjustment + portion estimation
│   ├── ai_trainer.py               # Workout plan + diet plan + progressive overload
│   └── treadmill_reader.py         # Treadmill OCR + calorie calculation
├── trainer_service/
│   ├── models.py                   # Pydantic v2 data models
│   └── trainer_service.py          # AITrainerService class
├── health/
│   └── south_asian_health.py       # BMI/BMR/macros with South Asian cutoffs
├── monitoring/
│   └── feedback.py                 # ML feedback loop + performance monitoring
├── docs/
│   └── custom-model-spec.md        # MobileNetV3 training specification
└── tests/
    ├── test_south_asian_health.py   # 113 tests for health algorithms
    └── test_prompt_validation.py    # 70 tests for prompt safety/validity
```

---

## Running Tests

```bash
cd D:\Android PROJECTS\kinetic-backend\ai-layer
python -m pytest tests/ -v
```

**Current result:** ✅ 151 passed, 0 failed (0.17s)

Test coverage:
- `test_south_asian_health.py` — BMI/BMR/TDEE/macros/water/steps/body fat
- `test_prompt_validation.py` — All 5 prompt templates: format, JSON validity, injection safety

---

## IFCT 2017 Seed Data

**File:** `data/ifct2017_seed.json`  
**Source:** IFCT 2017 — National Institute of Nutrition (NIN), India  
**Dishes:** 100 items across 8 categories

### Schema

```json
{
  "id": "masala_dosa",
  "name": "Masala Dosa",
  "regional_names": { "tamil": "மசால் தோசை", "hindi": "मसाला डोसा" },
  "category": "breakfast",
  "source": "IFCT 2017 - National Institute of Nutrition, India",
  "per_100g": {
    "calories": 155,
    "protein_g": 3.8,
    "carbs_g": 25.0,
    "fat_g": 4.3,
    "fiber_g": 1.2,
    "sodium_mg": 280,
    "potassium_mg": 95,
    "calcium_mg": 22,
    "iron_mg": 0.8
  },
  "standard_portion_g": 220,
  "states_present": ["Tamil Nadu", "Karnataka", "Andhra Pradesh"],
  "regional_variants": [
    {
      "district_pattern": "Udupi",
      "state": "Karnataka",
      "note": "Udupi style uses pure ghee",
      "calorie_adjustment": 1.12
    }
  ]
}
```

### Category Breakdown

| Category | Count | Examples |
|----------|-------|---------|
| breakfast | 24 | Idli, Dosa, Poha, Upma, Paratha |
| staple | 17 | Cooked Rice, Roti, Dal, Curd, Paneer |
| non_veg_main | 13 | Chicken Curry, Fish Curry, Mutton Biryani |
| snack | 10 | Samosa, Vada Pav, Dhokla, Bhel Puri |
| sweet | 10 | Gulab Jamun, Jalebi, Kheer, Ladoo |
| veg_main | 9 | Palak Paneer, Dal Makhani, Chole |
| lunch | 9 | Biryani, Khichdi, Rajma, Bisibelebath |
| beverage | 8 | Chai, Lassi, Buttermilk, Coconut Water |

---

## Gemini Prompt Library

### Prompt Versions

| Prompt | Version | Key Feature |
|--------|---------|------------|
| `FOOD_RECOGNITION_PROMPT` | v1 | Basic recognition, regional context |
| `FOOD_RECOGNITION_PROMPT_V2` | v2 | Includes inline nutrition estimates, meal type |
| `REGIONAL_NUTRITION_PROMPT` | v1 | Adjusts IFCT base for local cooking style |
| `WORKOUT_PLAN_PROMPT` | v1 | Safety-first, injury flags, contraindication list |
| `DIET_PLAN_PROMPT` | v1 | IFCT-aligned, regional ingredients, 7-day |
| `PROGRESSIVE_OVERLOAD_PROMPT` | v1 | Triggered after 3+ exceeded sessions |
| `TREADMILL_READER_PROMPT` | v1 | OCR extraction, null for unreadable values |

### A/B Testing Prompts

To switch prompt versions, modify the import in `trainer_service.py`:
```python
# Use v2 for 10% of traffic
from prompts.food_recognition import FOOD_RECOGNITION_PROMPT_V2 as FOOD_RECOGNITION_PROMPT
```

---

## South Asian Health Algorithms

**File:** `health/south_asian_health.py`

### Key Difference from Western Standards

| Metric | Western Cutoff | South Asian Cutoff | Reference |
|--------|---------------|-------------------|-----------|
| BMI Overweight | 25.0 | **23.0** | WHO/IASO/IOTF (2000) |
| BMI Obese | 30.0 | **27.5** | Misra et al. (2009) |
| Diabetes Risk (BMI) | 25.0 | **21.0** | Visceral adiposity studies |

### Functions

```python
calculate_bmi(weight_kg, height_m)          → {bmi, category, diabetes_risk, ...}
calculate_bmr(weight_kg, height_cm, age, is_male)  → int (kcal/day)
calculate_tdee(bmr, activity_level)          → int (kcal/day)
calculate_target_calories(bmr, goal, activity_level) → int
calculate_macro_targets(target_calories, goal)  → {protein_g, carbs_g, fat_g}
calculate_ideal_weight_range(height_cm, is_male)    → {min_kg, max_kg}
calculate_body_fat_estimate(bmi, age, is_male)      → {body_fat_pct, category}
calculate_water_intake(weight_kg, activity_level)   → {min_ml, recommended_ml}
calculate_steps_to_calories(steps, weight_kg)       → {calories, distance_km}
```

---

## AI Trainer Service

**Used by:** FastAPI endpoints at `/ai-trainer/*`

```python
from trainer_service.trainer_service import AITrainerService

service = AITrainerService(gemini_client)

# Generate 7-day workout plan
plan = await service.generate_workout_plan(user_profile)

# Generate 7-day meal plan  
diet = await service.generate_diet_plan(user_profile)

# Progressive overload adjustment
updated = await service.adjust_workout_for_progress(prev_workout, user_profile)
```

### Required Environment Variable
```bash
GEMINI_API_KEY=your_key_here
```

---

## FastAPI Endpoints

**Router:** `../fastapi-service/routers/ai_trainer.py`

```
POST /ai-trainer/workout-plan   — Generate weekly workout plan
POST /ai-trainer/diet-plan      — Generate 7-day meal plan
POST /ai-trainer/adjust-plan    — Progressive overload adjustment
```

---

## ML Monitoring & Feedback Loop

**File:** `monitoring/feedback.py`

```python
logger = FoodCorrectionLogger(firestore_client)

# On scan
await logger.log_scan(FoodScanEvent(...))

# When user corrects a prediction
await logger.log_correction(
    original_prediction="Dosa",
    user_correction="Masala Dosa",
    image_hash="abc123...",
    district="Chennai",
    state="Tamil Nadu"
)

# Check if retraining is needed
if await logger.should_trigger_retraining():
    # Kick off training pipeline
```

**Firestore Collections:**
- `ml_training_data/food_scans/{image_hash}` — all scan events
- `ml_training_data/corrections/{image_hash}` — user corrections
- `ml_training_data/model_metrics/{date}` — daily accuracy stats

---

## Custom Model Training Roadmap

See [`docs/custom-model-spec.md`](docs/custom-model-spec.md) for the full spec.

**Summary:**
- **Architecture:** MobileNetV3-Small (on-device Android inference)
- **Dataset:** 10,000+ images, 200 classes, 5+ Indian states per class
- **Target:** >85% top-1 accuracy, <200ms on Snapdragon 665+
- **Deployment:** TFLite → Firebase ML Model Distribution
- **Break-even:** ~8.6 months vs Gemini API costs at scale
- **Timeline:** Q3 2025 (training) → Q4 2025 (A/B rollout)

---

## Development Notes

- All prompts must include `"Return ONLY valid JSON"` — enforced by tests
- Never hardcode nutrition values — always reference IFCT 2017 base
- South Asian BMI cutoffs (23/27.5) are **non-negotiable** — enforced by tests
- Injury flags in `UserProfile.injury_flags` **must** propagate to `contraindicated_exercises` in prompts
- Use `_parse_json_response()` for all Gemini responses — handles stray markdown

---

*KINETIC AI Layer v1.0 — Built with Gemini 1.5 Flash + IFCT 2017 (NIN India)*
