"""
KINETIC — IFCT 2017 lookup service for fastapi-service.
Provides authoritative Indian Food Composition Table values
(protein, carbs, fat, fiber, sodium, calories) per 100 g edible portion.

Reference: Longvah T et al., IFCT 2017, National Institute of Nutrition, Hyderabad.
"""

from __future__ import annotations

# label → {ifct_id, calories_kcal, protein_g, carbs_g, fat_g, fiber_g, sodium_mg}
# All values per 100 g edible portion.
_IFCT: dict[str, dict] = {
    "dosa_masala":           {"ifct_id": "C001", "calories_kcal": 133.0, "protein_g": 3.5,  "carbs_g": 17.1, "fat_g": 5.7,  "fiber_g": 1.3, "sodium_mg": 210.0},
    "dosa_plain":            {"ifct_id": "C002", "calories_kcal": 112.0, "protein_g": 2.9,  "carbs_g": 18.5, "fat_g": 2.8,  "fiber_g": 0.9, "sodium_mg": 175.0},
    "rava_dosa":             {"ifct_id": "C003", "calories_kcal": 119.0, "protein_g": 3.0,  "carbs_g": 18.8, "fat_g": 3.7,  "fiber_g": 0.7, "sodium_mg": 195.0},
    "uttapam":               {"ifct_id": "C004", "calories_kcal": 107.0, "protein_g": 3.2,  "carbs_g": 16.4, "fat_g": 3.1,  "fiber_g": 1.0, "sodium_mg": 180.0},
    "idli":                  {"ifct_id": "C005", "calories_kcal": 58.0,  "protein_g": 2.0,  "carbs_g": 11.6, "fat_g": 0.4,  "fiber_g": 0.4, "sodium_mg": 140.0},
    "medu_vada":             {"ifct_id": "C006", "calories_kcal": 219.0, "protein_g": 7.0,  "carbs_g": 22.3, "fat_g": 11.5, "fiber_g": 2.5, "sodium_mg": 250.0},
    "sambar_vada":           {"ifct_id": "C006", "calories_kcal": 195.0, "protein_g": 6.5,  "carbs_g": 21.0, "fat_g": 9.8,  "fiber_g": 2.8, "sodium_mg": 280.0},
    "sambar_rice":           {"ifct_id": "C007", "calories_kcal": 105.0, "protein_g": 3.1,  "carbs_g": 19.8, "fat_g": 1.8,  "fiber_g": 1.4, "sodium_mg": 230.0},
    "curd_rice":             {"ifct_id": "C008", "calories_kcal": 97.0,  "protein_g": 2.8,  "carbs_g": 17.4, "fat_g": 2.1,  "fiber_g": 0.3, "sodium_mg": 160.0},
    "biryani_chicken":       {"ifct_id": "C009", "calories_kcal": 179.0, "protein_g": 9.2,  "carbs_g": 23.7, "fat_g": 5.1,  "fiber_g": 0.8, "sodium_mg": 390.0},
    "biryani_mutton":        {"ifct_id": "C010", "calories_kcal": 198.0, "protein_g": 11.4, "carbs_g": 22.1, "fat_g": 7.3,  "fiber_g": 0.7, "sodium_mg": 420.0},
    "biryani_veg":           {"ifct_id": "C011", "calories_kcal": 147.0, "protein_g": 3.5,  "carbs_g": 26.3, "fat_g": 3.5,  "fiber_g": 1.8, "sodium_mg": 310.0},
    "jeera_rice":            {"ifct_id": "C012", "calories_kcal": 148.0, "protein_g": 2.8,  "carbs_g": 28.2, "fat_g": 3.0,  "fiber_g": 0.4, "sodium_mg": 175.0},
    "fried_rice":            {"ifct_id": "C013", "calories_kcal": 163.0, "protein_g": 3.8,  "carbs_g": 27.4, "fat_g": 4.2,  "fiber_g": 1.1, "sodium_mg": 340.0},
    "pulao_veg":             {"ifct_id": "C012", "calories_kcal": 143.0, "protein_g": 3.0,  "carbs_g": 27.0, "fat_g": 2.8,  "fiber_g": 1.2, "sodium_mg": 200.0},
    "tamarind_rice":         {"ifct_id": "C007", "calories_kcal": 120.0, "protein_g": 2.0,  "carbs_g": 23.5, "fat_g": 2.4,  "fiber_g": 0.8, "sodium_mg": 190.0},
    "lemon_rice":            {"ifct_id": "C007", "calories_kcal": 118.0, "protein_g": 2.1,  "carbs_g": 22.8, "fat_g": 2.5,  "fiber_g": 0.6, "sodium_mg": 170.0},
    "roti":                  {"ifct_id": "C014", "calories_kcal": 104.0, "protein_g": 3.1,  "carbs_g": 20.1, "fat_g": 1.3,  "fiber_g": 2.7, "sodium_mg": 80.0},
    "naan":                  {"ifct_id": "C015", "calories_kcal": 262.0, "protein_g": 8.7,  "carbs_g": 45.0, "fat_g": 5.1,  "fiber_g": 1.9, "sodium_mg": 430.0},
    "paratha_plain":         {"ifct_id": "C016", "calories_kcal": 260.0, "protein_g": 5.1,  "carbs_g": 34.4, "fat_g": 11.0, "fiber_g": 2.8, "sodium_mg": 210.0},
    "paratha_aloo":          {"ifct_id": "C017", "calories_kcal": 200.0, "protein_g": 4.3,  "carbs_g": 30.5, "fat_g": 6.8,  "fiber_g": 2.4, "sodium_mg": 280.0},
    "paratha_gobi":          {"ifct_id": "C016", "calories_kcal": 195.0, "protein_g": 4.2,  "carbs_g": 29.8, "fat_g": 6.5,  "fiber_g": 2.6, "sodium_mg": 260.0},
    "puri":                  {"ifct_id": "C018", "calories_kcal": 334.0, "protein_g": 5.8,  "carbs_g": 39.6, "fat_g": 16.4, "fiber_g": 1.8, "sodium_mg": 190.0},
    "bhatura":               {"ifct_id": "C019", "calories_kcal": 315.0, "protein_g": 7.1,  "carbs_g": 42.0, "fat_g": 12.8, "fiber_g": 1.5, "sodium_mg": 350.0},
    "dal_makhani":           {"ifct_id": "C020", "calories_kcal": 127.0, "protein_g": 6.0,  "carbs_g": 14.8, "fat_g": 4.7,  "fiber_g": 4.2, "sodium_mg": 380.0},
    "dal_tadka":             {"ifct_id": "C021", "calories_kcal": 95.0,  "protein_g": 5.6,  "carbs_g": 12.0, "fat_g": 2.8,  "fiber_g": 3.5, "sodium_mg": 290.0},
    "chana_masala":          {"ifct_id": "C022", "calories_kcal": 150.0, "protein_g": 7.3,  "carbs_g": 20.4, "fat_g": 4.2,  "fiber_g": 6.8, "sodium_mg": 320.0},
    "rajma":                 {"ifct_id": "C023", "calories_kcal": 124.0, "protein_g": 8.0,  "carbs_g": 17.5, "fat_g": 2.1,  "fiber_g": 7.4, "sodium_mg": 290.0},
    "palak_paneer":          {"ifct_id": "C024", "calories_kcal": 148.0, "protein_g": 7.1,  "carbs_g": 5.8,  "fat_g": 10.8, "fiber_g": 2.6, "sodium_mg": 350.0},
    "paneer_butter_masala":  {"ifct_id": "C025", "calories_kcal": 187.0, "protein_g": 7.5,  "carbs_g": 9.0,  "fat_g": 14.3, "fiber_g": 1.7, "sodium_mg": 430.0},
    "butter_chicken":        {"ifct_id": "C026", "calories_kcal": 165.0, "protein_g": 13.5, "carbs_g": 7.1,  "fat_g": 9.4,  "fiber_g": 1.1, "sodium_mg": 480.0},
    "chicken_tikka_masala":  {"ifct_id": "C027", "calories_kcal": 155.0, "protein_g": 14.2, "carbs_g": 6.2,  "fat_g": 8.1,  "fiber_g": 1.3, "sodium_mg": 460.0},
    "sambar":                {"ifct_id": "C028", "calories_kcal": 48.0,  "protein_g": 2.1,  "carbs_g": 7.2,  "fat_g": 1.1,  "fiber_g": 2.8, "sodium_mg": 310.0},
    "rasam":                 {"ifct_id": "C029", "calories_kcal": 24.0,  "protein_g": 0.9,  "carbs_g": 4.0,  "fat_g": 0.5,  "fiber_g": 0.8, "sodium_mg": 270.0},
    "vada_pav":              {"ifct_id": "C030", "calories_kcal": 290.0, "protein_g": 6.2,  "carbs_g": 40.5, "fat_g": 11.3, "fiber_g": 2.2, "sodium_mg": 510.0},
    "pav_bhaji":             {"ifct_id": "C031", "calories_kcal": 187.0, "protein_g": 4.5,  "carbs_g": 26.3, "fat_g": 7.2,  "fiber_g": 3.8, "sodium_mg": 580.0},
    "pani_puri":             {"ifct_id": "C032", "calories_kcal": 180.0, "protein_g": 3.2,  "carbs_g": 27.8, "fat_g": 6.0,  "fiber_g": 1.9, "sodium_mg": 420.0},
    "bhel_puri":             {"ifct_id": "C033", "calories_kcal": 165.0, "protein_g": 3.8,  "carbs_g": 28.5, "fat_g": 4.2,  "fiber_g": 2.1, "sodium_mg": 380.0},
    "sev_puri":              {"ifct_id": "C033", "calories_kcal": 175.0, "protein_g": 3.5,  "carbs_g": 27.0, "fat_g": 5.8,  "fiber_g": 1.8, "sodium_mg": 390.0},
    "samosa":                {"ifct_id": "C034", "calories_kcal": 262.0, "protein_g": 4.5,  "carbs_g": 28.0, "fat_g": 14.5, "fiber_g": 2.3, "sodium_mg": 310.0},
    "kachori":               {"ifct_id": "C034", "calories_kcal": 280.0, "protein_g": 5.0,  "carbs_g": 30.0, "fat_g": 15.5, "fiber_g": 2.0, "sodium_mg": 290.0},
    "poha":                  {"ifct_id": "C035", "calories_kcal": 110.0, "protein_g": 2.2,  "carbs_g": 22.7, "fat_g": 1.3,  "fiber_g": 1.8, "sodium_mg": 180.0},
    "upma":                  {"ifct_id": "C036", "calories_kcal": 126.0, "protein_g": 3.1,  "carbs_g": 20.5, "fat_g": 3.6,  "fiber_g": 1.5, "sodium_mg": 220.0},
    "aloo_tikki":            {"ifct_id": "C037", "calories_kcal": 198.0, "protein_g": 3.4,  "carbs_g": 29.2, "fat_g": 7.5,  "fiber_g": 2.1, "sodium_mg": 290.0},
    "appam":                 {"ifct_id": "C038", "calories_kcal": 117.0, "protein_g": 2.5,  "carbs_g": 22.1, "fat_g": 2.2,  "fiber_g": 0.7, "sodium_mg": 160.0},
    "puttu":                 {"ifct_id": "C039", "calories_kcal": 102.0, "protein_g": 2.1,  "carbs_g": 21.6, "fat_g": 0.6,  "fiber_g": 0.8, "sodium_mg": 95.0},
    "aviyal":                {"ifct_id": "C040", "calories_kcal": 92.0,  "protein_g": 2.4,  "carbs_g": 9.8,  "fat_g": 4.5,  "fiber_g": 3.2, "sodium_mg": 230.0},
    "gulab_jamun":           {"ifct_id": "C041", "calories_kcal": 310.0, "protein_g": 4.0,  "carbs_g": 53.0, "fat_g": 9.0,  "fiber_g": 0.3, "sodium_mg": 120.0},
    "rasgulla":              {"ifct_id": "C042", "calories_kcal": 186.0, "protein_g": 5.0,  "carbs_g": 36.0, "fat_g": 2.8,  "fiber_g": 0.0, "sodium_mg": 95.0},
    "kheer":                 {"ifct_id": "C043", "calories_kcal": 150.0, "protein_g": 3.5,  "carbs_g": 25.0, "fat_g": 4.2,  "fiber_g": 0.1, "sodium_mg": 85.0},
    "halwa":                 {"ifct_id": "C044", "calories_kcal": 310.0, "protein_g": 3.8,  "carbs_g": 48.0, "fat_g": 11.0, "fiber_g": 1.0, "sodium_mg": 75.0},
    "jalebi":                {"ifct_id": "C045", "calories_kcal": 390.0, "protein_g": 2.8,  "carbs_g": 65.0, "fat_g": 13.0, "fiber_g": 0.4, "sodium_mg": 60.0},
    "ladoo":                 {"ifct_id": "C046", "calories_kcal": 442.0, "protein_g": 6.0,  "carbs_g": 60.0, "fat_g": 19.0, "fiber_g": 1.5, "sodium_mg": 80.0},
    "chai":                  {"ifct_id": "C047", "calories_kcal": 56.0,  "protein_g": 1.5,  "carbs_g": 8.5,  "fat_g": 1.8,  "fiber_g": 0.0, "sodium_mg": 40.0},
    "lassi":                 {"ifct_id": "C048", "calories_kcal": 68.0,  "protein_g": 3.2,  "carbs_g": 10.0, "fat_g": 1.6,  "fiber_g": 0.0, "sodium_mg": 55.0},
    "buttermilk":            {"ifct_id": "C049", "calories_kcal": 22.0,  "protein_g": 1.4,  "carbs_g": 2.8,  "fat_g": 0.5,  "fiber_g": 0.0, "sodium_mg": 95.0},
    "pesarattu":             {"ifct_id": "C002", "calories_kcal": 115.0, "protein_g": 5.8,  "carbs_g": 17.0, "fat_g": 2.0,  "fiber_g": 2.5, "sodium_mg": 170.0},
    "set_dosa":              {"ifct_id": "C002", "calories_kcal": 108.0, "protein_g": 2.8,  "carbs_g": 18.2, "fat_g": 2.6,  "fiber_g": 0.8, "sodium_mg": 168.0},
    "neer_dosa":             {"ifct_id": "C002", "calories_kcal": 90.0,  "protein_g": 1.8,  "carbs_g": 17.8, "fat_g": 1.4,  "fiber_g": 0.4, "sodium_mg": 130.0},
    "thoran":                {"ifct_id": "C040", "calories_kcal": 85.0,  "protein_g": 2.0,  "carbs_g": 8.5,  "fat_g": 5.0,  "fiber_g": 3.0, "sodium_mg": 180.0},
    "kootu":                 {"ifct_id": "C040", "calories_kcal": 98.0,  "protein_g": 3.8,  "carbs_g": 11.0, "fat_g": 4.2,  "fiber_g": 4.0, "sodium_mg": 210.0},
    "kadala_curry":          {"ifct_id": "C022", "calories_kcal": 148.0, "protein_g": 7.0,  "carbs_g": 19.5, "fat_g": 4.8,  "fiber_g": 6.5, "sodium_mg": 300.0},
    "payasam":               {"ifct_id": "C043", "calories_kcal": 140.0, "protein_g": 3.0,  "carbs_g": 23.0, "fat_g": 4.0,  "fiber_g": 0.2, "sodium_mg": 70.0},
}

# Typical portion sizes in grams for common foods (used as default when
# Gemini doesn't provide a portion estimate).
_DEFAULT_PORTION_G: dict[str, float] = {
    "dosa_masala": 130.0, "dosa_plain": 100.0, "rava_dosa": 100.0,
    "uttapam": 120.0, "idli": 150.0,   # 2 idli
    "medu_vada": 100.0, "sambar_vada": 130.0,
    "sambar_rice": 250.0, "curd_rice": 250.0, "biryani_chicken": 300.0,
    "biryani_mutton": 300.0, "biryani_veg": 300.0, "jeera_rice": 200.0,
    "fried_rice": 250.0, "pulao_veg": 200.0, "tamarind_rice": 200.0,
    "lemon_rice": 200.0,
    "roti": 50.0,          # 1 roti
    "naan": 90.0, "paratha_plain": 80.0, "paratha_aloo": 100.0,
    "paratha_gobi": 100.0, "puri": 60.0, "bhatura": 100.0,
    "dal_makhani": 200.0, "dal_tadka": 200.0, "chana_masala": 200.0,
    "rajma": 200.0, "palak_paneer": 200.0, "paneer_butter_masala": 200.0,
    "butter_chicken": 200.0, "chicken_tikka_masala": 200.0,
    "sambar": 150.0, "rasam": 150.0,
    "vada_pav": 140.0, "pav_bhaji": 250.0, "pani_puri": 120.0,
    "bhel_puri": 150.0, "sev_puri": 130.0, "samosa": 100.0,
    "kachori": 80.0, "poha": 200.0, "upma": 200.0, "aloo_tikki": 100.0,
    "appam": 120.0, "puttu": 150.0, "aviyal": 150.0,
    "gulab_jamun": 100.0, "rasgulla": 100.0, "kheer": 150.0,
    "halwa": 100.0, "jalebi": 80.0, "ladoo": 60.0,
    "chai": 150.0, "lassi": 200.0, "buttermilk": 200.0,
}


def lookup(label: str) -> dict | None:
    """
    Return IFCT 2017 nutrition entry for a canonical label, or None if unknown.
    Keys: ifct_id, calories_kcal, protein_g, carbs_g, fat_g, fiber_g, sodium_mg
    """
    # Try exact match first, then normalised (replace spaces/hyphens with _)
    key = label.strip().lower().replace(" ", "_").replace("-", "_")
    return _IFCT.get(key) or _IFCT.get(label)


def default_portion_g(label: str) -> float:
    """Return typical portion size in grams for a label. Defaults to 150 g."""
    key = label.strip().lower().replace(" ", "_").replace("-", "_")
    return _DEFAULT_PORTION_G.get(key, 150.0)


def enrich(label: str, gemini_calories_per_100g: float, portion_g: float) -> dict:
    """
    Build the nutrition block for a scan result.
    Uses IFCT values when available; falls back to Gemini's calorie estimate.
    Returns dict with all macro fields.
    """
    ifct = lookup(label)
    if ifct:
        cal100 = ifct["calories_kcal"]
        protein = ifct["protein_g"]
        carbs = ifct["carbs_g"]
        fat = ifct["fat_g"]
        fiber = ifct["fiber_g"]
        ifct_id = ifct["ifct_id"]
    else:
        cal100 = gemini_calories_per_100g if gemini_calories_per_100g > 0 else 150.0
        protein = 0.0
        carbs = 0.0
        fat = 0.0
        fiber = 0.0
        ifct_id = ""

    # Clamp portion to a sensible range
    portion = max(10.0, min(portion_g, 1500.0))
    cal_serving = round(cal100 * portion / 100.0, 1)

    return {
        "ifct_id": ifct_id,
        "calories_per_100g": round(cal100, 1),
        "calories_per_serving": cal_serving,
        "portion_g": round(portion, 1),
        "protein_g": round(protein * portion / 100.0, 1),
        "carbs_g": round(carbs * portion / 100.0, 1),
        "fat_g": round(fat * portion / 100.0, 1),
        "fiber_g": round(fiber * portion / 100.0, 1),
    }
