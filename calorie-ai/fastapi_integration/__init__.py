"""
KINETIC Calorie AI — FastAPI Integration Package
"""

from .model_inference import (
    FoodPrediction,
    HybridFoodRecognizer,
    KineticFoodModel,
    ModelHealthChecker,
    RegionAdjuster,
    format_response,
    load_class_mapping,
    preprocess_for_kinetic,
    softmax,
)
from .gemini_adapter import (
    GeminiRateLimiter,
    GeminiVisionAdapter,
    normalize_gemini_label,
    parse_gemini_response,
)
from . import nutrition_calculator
from .nutrition_calculator import (
    IFCT_2017_DATA,
    STANDARD_PORTIONS,
    NutritionResult,
    calculate_meal_nutrition,
    estimate_portion_grams,
    get_nutrition,
    get_nutrition_by_label,
)
from .logging_middleware import (
    CorrectionLog,
    InferenceLogger,
    PredictionLog,
    TopPrediction,
    anonymize_user_id,
    get_model_accuracy_stats,
)

__all__ = [
    # model_inference
    "FoodPrediction",
    "HybridFoodRecognizer",
    "KineticFoodModel",
    "ModelHealthChecker",
    "RegionAdjuster",
    "format_response",
    "load_class_mapping",
    "preprocess_for_kinetic",
    "softmax",
    # gemini_adapter
    "GeminiRateLimiter",
    "GeminiVisionAdapter",
    "normalize_gemini_label",
    "parse_gemini_response",
    # nutrition_calculator (module + symbols)
    "nutrition_calculator",
    "IFCT_2017_DATA",
    "STANDARD_PORTIONS",
    "NutritionResult",
    "calculate_meal_nutrition",
    "estimate_portion_grams",
    "get_nutrition",
    "get_nutrition_by_label",
    # logging_middleware
    "CorrectionLog",
    "InferenceLogger",
    "PredictionLog",
    "TopPrediction",
    "anonymize_user_id",
    "get_model_accuracy_stats",
]
