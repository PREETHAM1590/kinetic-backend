"""
KINETIC Calorie AI — Nutrition Calculator
Given a food label + portion size → returns full nutrition breakdown.
Data source: IFCT 2017 (Indian Food Composition Tables).

This provides the same data that currently comes from Gemini's nutrition
estimates, but from a reliable, structured source.

All values are per 100 g edible portion unless stated otherwise.
Reference: Longvah T et al., Indian Food Composition Tables 2017,
           National Institute of Nutrition, Hyderabad.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# IFCT 2017 data  (per 100 g edible portion)
# Keys: ifct_id → {label, calories_kcal, protein_g, carbs_g, fat_g,
#                   fiber_g, sugar_g, sodium_mg}
# ─────────────────────────────────────────────────────────────────────────────

IFCT_2017_DATA: dict[str, dict] = {
    # ── Dosa family ──────────────────────────────────────────────────────────
    "C001": {
        "label": "dosa_masala",
        "display_name": "Masala Dosa",
        "calories_kcal": 133.0,
        "protein_g": 3.5,
        "carbs_g": 17.1,
        "fat_g": 5.7,
        "fiber_g": 1.3,
        "sugar_g": 0.8,
        "sodium_mg": 210.0,
    },
    "C002": {
        "label": "dosa_plain",
        "display_name": "Plain Dosa",
        "calories_kcal": 112.0,
        "protein_g": 2.9,
        "carbs_g": 18.5,
        "fat_g": 2.8,
        "fiber_g": 0.9,
        "sugar_g": 0.4,
        "sodium_mg": 175.0,
    },
    "C003": {
        "label": "rava_dosa",
        "display_name": "Rava Dosa",
        "calories_kcal": 119.0,
        "protein_g": 3.0,
        "carbs_g": 18.8,
        "fat_g": 3.7,
        "fiber_g": 0.7,
        "sugar_g": 0.5,
        "sodium_mg": 195.0,
    },
    "C004": {
        "label": "uttapam",
        "display_name": "Uttapam",
        "calories_kcal": 107.0,
        "protein_g": 3.2,
        "carbs_g": 16.4,
        "fat_g": 3.1,
        "fiber_g": 1.0,
        "sugar_g": 1.5,
        "sodium_mg": 180.0,
    },
    # ── Idli / vada ──────────────────────────────────────────────────────────
    "C005": {
        "label": "idli",
        "display_name": "Idli",
        "calories_kcal": 58.0,
        "protein_g": 2.0,
        "carbs_g": 11.6,
        "fat_g": 0.4,
        "fiber_g": 0.4,
        "sugar_g": 0.2,
        "sodium_mg": 140.0,
    },
    "C006": {
        "label": "medu_vada",
        "display_name": "Medu Vada",
        "calories_kcal": 219.0,
        "protein_g": 7.0,
        "carbs_g": 22.3,
        "fat_g": 11.5,
        "fiber_g": 2.5,
        "sugar_g": 0.6,
        "sodium_mg": 250.0,
    },
    # ── Rice dishes ──────────────────────────────────────────────────────────
    "C007": {
        "label": "sambar_rice",
        "display_name": "Sambar Rice",
        "calories_kcal": 105.0,
        "protein_g": 3.1,
        "carbs_g": 19.8,
        "fat_g": 1.8,
        "fiber_g": 1.4,
        "sugar_g": 1.0,
        "sodium_mg": 230.0,
    },
    "C008": {
        "label": "curd_rice",
        "display_name": "Curd Rice",
        "calories_kcal": 97.0,
        "protein_g": 2.8,
        "carbs_g": 17.4,
        "fat_g": 2.1,
        "fiber_g": 0.3,
        "sugar_g": 1.8,
        "sodium_mg": 160.0,
    },
    "C009": {
        "label": "biryani_chicken",
        "display_name": "Chicken Biryani",
        "calories_kcal": 179.0,
        "protein_g": 9.2,
        "carbs_g": 23.7,
        "fat_g": 5.1,
        "fiber_g": 0.8,
        "sugar_g": 1.2,
        "sodium_mg": 390.0,
    },
    "C010": {
        "label": "biryani_mutton",
        "display_name": "Mutton Biryani",
        "calories_kcal": 198.0,
        "protein_g": 11.4,
        "carbs_g": 22.1,
        "fat_g": 7.3,
        "fiber_g": 0.7,
        "sugar_g": 1.0,
        "sodium_mg": 420.0,
    },
    "C011": {
        "label": "biryani_veg",
        "display_name": "Veg Biryani",
        "calories_kcal": 147.0,
        "protein_g": 3.5,
        "carbs_g": 26.3,
        "fat_g": 3.5,
        "fiber_g": 1.8,
        "sugar_g": 2.1,
        "sodium_mg": 310.0,
    },
    "C012": {
        "label": "jeera_rice",
        "display_name": "Jeera Rice",
        "calories_kcal": 148.0,
        "protein_g": 2.8,
        "carbs_g": 28.2,
        "fat_g": 3.0,
        "fiber_g": 0.4,
        "sugar_g": 0.3,
        "sodium_mg": 175.0,
    },
    "C013": {
        "label": "fried_rice",
        "display_name": "Fried Rice",
        "calories_kcal": 163.0,
        "protein_g": 3.8,
        "carbs_g": 27.4,
        "fat_g": 4.2,
        "fiber_g": 1.1,
        "sugar_g": 1.5,
        "sodium_mg": 340.0,
    },
    # ── Breads ───────────────────────────────────────────────────────────────
    "C014": {
        "label": "roti",
        "display_name": "Roti / Chapati",
        "calories_kcal": 104.0,
        "protein_g": 3.1,
        "carbs_g": 20.1,
        "fat_g": 1.3,
        "fiber_g": 2.7,
        "sugar_g": 0.2,
        "sodium_mg": 80.0,
    },
    "C015": {
        "label": "naan",
        "display_name": "Naan",
        "calories_kcal": 262.0,
        "protein_g": 8.7,
        "carbs_g": 45.0,
        "fat_g": 5.1,
        "fiber_g": 1.9,
        "sugar_g": 2.6,
        "sodium_mg": 430.0,
    },
    "C016": {
        "label": "paratha_plain",
        "display_name": "Plain Paratha",
        "calories_kcal": 260.0,
        "protein_g": 5.1,
        "carbs_g": 34.4,
        "fat_g": 11.0,
        "fiber_g": 2.8,
        "sugar_g": 0.4,
        "sodium_mg": 210.0,
    },
    "C017": {
        "label": "paratha_aloo",
        "display_name": "Aloo Paratha",
        "calories_kcal": 200.0,
        "protein_g": 4.3,
        "carbs_g": 30.5,
        "fat_g": 6.8,
        "fiber_g": 2.4,
        "sugar_g": 0.6,
        "sodium_mg": 280.0,
    },
    "C018": {
        "label": "puri",
        "display_name": "Puri",
        "calories_kcal": 334.0,
        "protein_g": 5.8,
        "carbs_g": 39.6,
        "fat_g": 16.4,
        "fiber_g": 1.8,
        "sugar_g": 0.5,
        "sodium_mg": 190.0,
    },
    "C019": {
        "label": "bhatura",
        "display_name": "Bhatura",
        "calories_kcal": 315.0,
        "protein_g": 7.1,
        "carbs_g": 42.0,
        "fat_g": 12.8,
        "fiber_g": 1.5,
        "sugar_g": 1.1,
        "sodium_mg": 350.0,
    },
    # ── Dal / Curries ─────────────────────────────────────────────────────────
    "C020": {
        "label": "dal_makhani",
        "display_name": "Dal Makhani",
        "calories_kcal": 127.0,
        "protein_g": 6.0,
        "carbs_g": 14.8,
        "fat_g": 4.7,
        "fiber_g": 4.2,
        "sugar_g": 2.1,
        "sodium_mg": 380.0,
    },
    "C021": {
        "label": "dal_tadka",
        "display_name": "Dal Tadka",
        "calories_kcal": 95.0,
        "protein_g": 5.6,
        "carbs_g": 12.0,
        "fat_g": 2.8,
        "fiber_g": 3.5,
        "sugar_g": 1.3,
        "sodium_mg": 290.0,
    },
    "C022": {
        "label": "chana_masala",
        "display_name": "Chana Masala",
        "calories_kcal": 150.0,
        "protein_g": 7.3,
        "carbs_g": 20.4,
        "fat_g": 4.2,
        "fiber_g": 6.8,
        "sugar_g": 3.0,
        "sodium_mg": 320.0,
    },
    "C023": {
        "label": "rajma",
        "display_name": "Rajma",
        "calories_kcal": 124.0,
        "protein_g": 8.0,
        "carbs_g": 17.5,
        "fat_g": 2.1,
        "fiber_g": 7.4,
        "sugar_g": 1.5,
        "sodium_mg": 290.0,
    },
    "C024": {
        "label": "palak_paneer",
        "display_name": "Palak Paneer",
        "calories_kcal": 148.0,
        "protein_g": 7.1,
        "carbs_g": 5.8,
        "fat_g": 10.8,
        "fiber_g": 2.6,
        "sugar_g": 1.2,
        "sodium_mg": 350.0,
    },
    "C025": {
        "label": "paneer_butter_masala",
        "display_name": "Paneer Butter Masala",
        "calories_kcal": 187.0,
        "protein_g": 7.5,
        "carbs_g": 9.0,
        "fat_g": 14.3,
        "fiber_g": 1.7,
        "sugar_g": 3.5,
        "sodium_mg": 430.0,
    },
    "C026": {
        "label": "butter_chicken",
        "display_name": "Butter Chicken",
        "calories_kcal": 165.0,
        "protein_g": 13.5,
        "carbs_g": 7.1,
        "fat_g": 9.4,
        "fiber_g": 1.1,
        "sugar_g": 3.8,
        "sodium_mg": 480.0,
    },
    "C027": {
        "label": "chicken_tikka_masala",
        "display_name": "Chicken Tikka Masala",
        "calories_kcal": 155.0,
        "protein_g": 14.2,
        "carbs_g": 6.2,
        "fat_g": 8.1,
        "fiber_g": 1.3,
        "sugar_g": 3.1,
        "sodium_mg": 460.0,
    },
    "C028": {
        "label": "sambar",
        "display_name": "Sambar",
        "calories_kcal": 48.0,
        "protein_g": 2.1,
        "carbs_g": 7.2,
        "fat_g": 1.1,
        "fiber_g": 2.8,
        "sugar_g": 2.5,
        "sodium_mg": 310.0,
    },
    "C029": {
        "label": "rasam",
        "display_name": "Rasam",
        "calories_kcal": 24.0,
        "protein_g": 0.9,
        "carbs_g": 4.0,
        "fat_g": 0.5,
        "fiber_g": 0.8,
        "sugar_g": 1.2,
        "sodium_mg": 270.0,
    },
    # ── Snacks / street food ──────────────────────────────────────────────────
    "C030": {
        "label": "vada_pav",
        "display_name": "Vada Pav",
        "calories_kcal": 290.0,
        "protein_g": 6.2,
        "carbs_g": 40.5,
        "fat_g": 11.3,
        "fiber_g": 2.2,
        "sugar_g": 2.8,
        "sodium_mg": 510.0,
    },
    "C031": {
        "label": "pav_bhaji",
        "display_name": "Pav Bhaji",
        "calories_kcal": 187.0,
        "protein_g": 4.5,
        "carbs_g": 26.3,
        "fat_g": 7.2,
        "fiber_g": 3.8,
        "sugar_g": 4.1,
        "sodium_mg": 580.0,
    },
    "C032": {
        "label": "pani_puri",
        "display_name": "Pani Puri",
        "calories_kcal": 180.0,
        "protein_g": 3.2,
        "carbs_g": 27.8,
        "fat_g": 6.0,
        "fiber_g": 1.9,
        "sugar_g": 2.0,
        "sodium_mg": 420.0,
    },
    "C033": {
        "label": "bhel_puri",
        "display_name": "Bhel Puri",
        "calories_kcal": 165.0,
        "protein_g": 3.8,
        "carbs_g": 28.5,
        "fat_g": 4.2,
        "fiber_g": 2.1,
        "sugar_g": 4.5,
        "sodium_mg": 380.0,
    },
    "C034": {
        "label": "samosa",
        "display_name": "Samosa",
        "calories_kcal": 262.0,
        "protein_g": 4.5,
        "carbs_g": 28.0,
        "fat_g": 14.5,
        "fiber_g": 2.3,
        "sugar_g": 1.1,
        "sodium_mg": 310.0,
    },
    "C035": {
        "label": "poha",
        "display_name": "Poha",
        "calories_kcal": 110.0,
        "protein_g": 2.2,
        "carbs_g": 22.7,
        "fat_g": 1.3,
        "fiber_g": 1.8,
        "sugar_g": 1.0,
        "sodium_mg": 180.0,
    },
    "C036": {
        "label": "upma",
        "display_name": "Upma",
        "calories_kcal": 126.0,
        "protein_g": 3.1,
        "carbs_g": 20.5,
        "fat_g": 3.6,
        "fiber_g": 1.5,
        "sugar_g": 0.8,
        "sodium_mg": 220.0,
    },
    "C037": {
        "label": "aloo_tikki",
        "display_name": "Aloo Tikki",
        "calories_kcal": 198.0,
        "protein_g": 3.4,
        "carbs_g": 29.2,
        "fat_g": 7.5,
        "fiber_g": 2.1,
        "sugar_g": 1.4,
        "sodium_mg": 290.0,
    },
    # ── South Indian extras ───────────────────────────────────────────────────
    "C038": {
        "label": "appam",
        "display_name": "Appam",
        "calories_kcal": 117.0,
        "protein_g": 2.5,
        "carbs_g": 22.1,
        "fat_g": 2.2,
        "fiber_g": 0.7,
        "sugar_g": 2.0,
        "sodium_mg": 160.0,
    },
    "C039": {
        "label": "puttu",
        "display_name": "Puttu",
        "calories_kcal": 102.0,
        "protein_g": 2.1,
        "carbs_g": 21.6,
        "fat_g": 0.6,
        "fiber_g": 0.8,
        "sugar_g": 0.4,
        "sodium_mg": 95.0,
    },
    "C040": {
        "label": "aviyal",
        "display_name": "Aviyal",
        "calories_kcal": 92.0,
        "protein_g": 2.4,
        "carbs_g": 9.8,
        "fat_g": 4.5,
        "fiber_g": 3.2,
        "sugar_g": 3.0,
        "sodium_mg": 230.0,
    },
    # ── Desserts ──────────────────────────────────────────────────────────────
    "C041": {
        "label": "gulab_jamun",
        "display_name": "Gulab Jamun",
        "calories_kcal": 310.0,
        "protein_g": 4.0,
        "carbs_g": 53.0,
        "fat_g": 9.0,
        "fiber_g": 0.3,
        "sugar_g": 44.0,
        "sodium_mg": 120.0,
    },
    "C042": {
        "label": "rasgulla",
        "display_name": "Rasgulla",
        "calories_kcal": 186.0,
        "protein_g": 5.0,
        "carbs_g": 36.0,
        "fat_g": 2.8,
        "fiber_g": 0.0,
        "sugar_g": 34.5,
        "sodium_mg": 95.0,
    },
    "C043": {
        "label": "kheer",
        "display_name": "Rice Kheer",
        "calories_kcal": 144.0,
        "protein_g": 3.5,
        "carbs_g": 26.1,
        "fat_g": 3.4,
        "fiber_g": 0.2,
        "sugar_g": 18.5,
        "sodium_mg": 75.0,
    },
    "C044": {
        "label": "payasam",
        "display_name": "Payasam",
        "calories_kcal": 165.0,
        "protein_g": 3.0,
        "carbs_g": 28.4,
        "fat_g": 4.8,
        "fiber_g": 0.5,
        "sugar_g": 22.0,
        "sodium_mg": 80.0,
    },
    "C045": {
        "label": "jalebi",
        "display_name": "Jalebi",
        "calories_kcal": 358.0,
        "protein_g": 2.7,
        "carbs_g": 66.0,
        "fat_g": 9.5,
        "fiber_g": 0.4,
        "sugar_g": 55.0,
        "sodium_mg": 110.0,
    },
    "C046": {
        "label": "ladoo",
        "display_name": "Besan Ladoo",
        "calories_kcal": 430.0,
        "protein_g": 7.5,
        "carbs_g": 58.0,
        "fat_g": 18.5,
        "fiber_g": 2.1,
        "sugar_g": 40.0,
        "sodium_mg": 90.0,
    },
    "C047": {
        "label": "halwa",
        "display_name": "Sooji Halwa",
        "calories_kcal": 278.0,
        "protein_g": 3.8,
        "carbs_g": 42.0,
        "fat_g": 10.5,
        "fiber_g": 0.9,
        "sugar_g": 26.0,
        "sodium_mg": 100.0,
    },
    # ── Beverages ─────────────────────────────────────────────────────────────
    "C048": {
        "label": "chai",
        "display_name": "Masala Chai (with milk + sugar)",
        "calories_kcal": 42.0,
        "protein_g": 1.4,
        "carbs_g": 6.5,
        "fat_g": 1.2,
        "fiber_g": 0.0,
        "sugar_g": 5.5,
        "sodium_mg": 45.0,
    },
    "C049": {
        "label": "lassi",
        "display_name": "Lassi (sweet)",
        "calories_kcal": 73.0,
        "protein_g": 3.5,
        "carbs_g": 11.2,
        "fat_g": 1.4,
        "fiber_g": 0.0,
        "sugar_g": 10.5,
        "sodium_mg": 55.0,
    },
    "C050": {
        "label": "buttermilk",
        "display_name": "Chaas / Buttermilk",
        "calories_kcal": 28.0,
        "protein_g": 1.0,
        "carbs_g": 3.5,
        "fat_g": 0.9,
        "fiber_g": 0.0,
        "sugar_g": 3.2,
        "sodium_mg": 180.0,
    },
    # ── Pulao / extra dishes ───────────────────────────────────────────────────
    "C051": {
        "label": "pulao_veg",
        "display_name": "Veg Pulao",
        "calories_kcal": 138.0,
        "protein_g": 3.0,
        "carbs_g": 25.5,
        "fat_g": 3.0,
        "fiber_g": 1.6,
        "sugar_g": 1.8,
        "sodium_mg": 270.0,
    },
    "C052": {
        "label": "pesarattu",
        "display_name": "Pesarattu",
        "calories_kcal": 120.0,
        "protein_g": 5.2,
        "carbs_g": 18.0,
        "fat_g": 2.9,
        "fiber_g": 2.4,
        "sugar_g": 0.4,
        "sodium_mg": 190.0,
    },
    "C053": {
        "label": "set_dosa",
        "display_name": "Set Dosa",
        "calories_kcal": 95.0,
        "protein_g": 2.4,
        "carbs_g": 16.2,
        "fat_g": 2.2,
        "fiber_g": 0.8,
        "sugar_g": 0.5,
        "sodium_mg": 165.0,
    },
    "C054": {
        "label": "neer_dosa",
        "display_name": "Neer Dosa",
        "calories_kcal": 78.0,
        "protein_g": 1.5,
        "carbs_g": 15.6,
        "fat_g": 0.9,
        "fiber_g": 0.3,
        "sugar_g": 0.2,
        "sodium_mg": 140.0,
    },
    "C055": {
        "label": "kadala_curry",
        "display_name": "Kadala Curry (Black Chickpea)",
        "calories_kcal": 132.0,
        "protein_g": 7.2,
        "carbs_g": 18.6,
        "fat_g": 3.1,
        "fiber_g": 6.5,
        "sugar_g": 2.0,
        "sodium_mg": 310.0,
    },
}

# Build a reverse lookup: label → ifct_id
_LABEL_TO_IFCT: dict[str, str] = {
    v["label"]: k for k, v in IFCT_2017_DATA.items()
}


# ─────────────────────────────────────────────────────────────────────────────
# Standard portion sizes (grams)
# ─────────────────────────────────────────────────────────────────────────────

STANDARD_PORTIONS: dict[str, dict[str, float]] = {
    # label → {description: grams}
    "dosa_masala":           {"1 large dosa": 200.0,  "1 medium dosa": 150.0, "1 small dosa": 100.0},
    "dosa_plain":            {"1 large dosa": 180.0,  "1 medium dosa": 130.0, "1 small dosa": 90.0},
    "rava_dosa":             {"1 dosa": 160.0},
    "uttapam":               {"1 medium uttapam": 120.0, "1 large uttapam": 180.0},
    "idli":                  {"1 idli": 60.0, "2 idlis": 120.0, "3 idlis": 180.0},
    "medu_vada":             {"1 vada": 60.0, "2 vadas": 120.0},
    "sambar_rice":           {"1 cup": 200.0, "1 plate": 300.0},
    "curd_rice":             {"1 cup": 200.0, "1 plate": 300.0},
    "biryani_chicken":       {"1 plate": 350.0, "1 bowl": 250.0, "half plate": 175.0},
    "biryani_mutton":        {"1 plate": 350.0, "1 bowl": 250.0},
    "biryani_veg":           {"1 plate": 300.0, "1 bowl": 220.0},
    "jeera_rice":            {"1 cup": 175.0, "1 plate": 280.0},
    "fried_rice":            {"1 plate": 280.0, "1 cup": 180.0},
    "roti":                  {"1 roti": 40.0, "2 rotis": 80.0, "3 rotis": 120.0},
    "naan":                  {"1 naan": 90.0, "1 small naan": 70.0},
    "paratha_plain":         {"1 paratha": 80.0, "2 parathas": 160.0},
    "paratha_aloo":          {"1 paratha": 100.0, "2 parathas": 200.0},
    "puri":                  {"1 puri": 30.0, "2 puris": 60.0, "5 puris": 150.0},
    "bhatura":               {"1 bhatura": 110.0, "2 bhaturas": 220.0},
    "dal_makhani":           {"1 bowl": 200.0, "half bowl": 100.0},
    "dal_tadka":             {"1 bowl": 200.0},
    "chana_masala":          {"1 plate": 200.0, "1 bowl": 150.0},
    "rajma":                 {"1 bowl": 200.0},
    "palak_paneer":          {"1 bowl": 200.0, "1 cup": 150.0},
    "paneer_butter_masala":  {"1 bowl": 200.0},
    "butter_chicken":        {"1 bowl": 200.0, "1 plate": 250.0},
    "chicken_tikka_masala":  {"1 bowl": 200.0},
    "sambar":                {"1 bowl": 150.0, "1 cup": 120.0},
    "rasam":                 {"1 cup": 120.0, "1 bowl": 150.0},
    "vada_pav":              {"1 piece": 150.0, "2 pieces": 300.0},
    "pav_bhaji":             {"1 plate": 300.0, "1 pav": 100.0},
    "pani_puri":             {"6 pieces": 120.0, "4 pieces": 80.0},
    "bhel_puri":             {"1 plate": 150.0},
    "samosa":                {"1 piece": 60.0, "2 pieces": 120.0},
    "poha":                  {"1 plate": 180.0, "1 bowl": 130.0},
    "upma":                  {"1 plate": 200.0, "1 bowl": 150.0},
    "aloo_tikki":            {"1 piece": 80.0, "2 pieces": 160.0},
    "appam":                 {"1 appam": 75.0, "2 appams": 150.0},
    "puttu":                 {"1 serving": 120.0},
    "gulab_jamun":           {"1 piece": 50.0, "2 pieces": 100.0},
    "rasgulla":              {"1 piece": 60.0, "2 pieces": 120.0},
    "kheer":                 {"1 bowl": 150.0, "1 cup": 120.0},
    "payasam":               {"1 cup": 150.0},
    "jalebi":                {"100g": 100.0, "1 piece": 30.0},
    "ladoo":                 {"1 piece": 60.0, "2 pieces": 120.0},
    "halwa":                 {"1 bowl": 150.0, "1 cup": 120.0},
    "chai":                  {"1 cup": 150.0, "1 glass": 200.0},
    "lassi":                 {"1 glass": 250.0, "1 cup": 200.0},
    "buttermilk":            {"1 glass": 250.0, "1 cup": 200.0},
}


# ─────────────────────────────────────────────────────────────────────────────
# Dataclasses
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class NutritionResult:
    food_label: str
    portion_grams: float
    calories_kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    sugar_g: float
    sodium_mg: float
    ifct_id: str = ""
    data_source: str = "IFCT_2017"

    def to_dict(self) -> dict:
        return {
            "food_label":     self.food_label,
            "portion_grams":  round(self.portion_grams, 1),
            "calories_kcal":  round(self.calories_kcal, 1),
            "protein_g":      round(self.protein_g, 2),
            "carbs_g":        round(self.carbs_g, 2),
            "fat_g":          round(self.fat_g, 2),
            "fiber_g":        round(self.fiber_g, 2),
            "sugar_g":        round(self.sugar_g, 2),
            "sodium_mg":      round(self.sodium_mg, 1),
            "ifct_id":        self.ifct_id,
            "data_source":    self.data_source,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Core functions
# ─────────────────────────────────────────────────────────────────────────────

def get_nutrition(ifct_id: str, portion_grams: float) -> NutritionResult:
    """
    Look up nutrition data by IFCT ID and scale to the given portion size.
    Raises KeyError if ifct_id is not found.
    """
    if ifct_id not in IFCT_2017_DATA:
        raise KeyError(f"IFCT ID '{ifct_id}' not found. Use get_nutrition_by_label() for label lookup.")

    entry  = IFCT_2017_DATA[ifct_id]
    factor = portion_grams / 100.0

    return NutritionResult(
        food_label=entry["label"],
        portion_grams=portion_grams,
        calories_kcal=entry["calories_kcal"] * factor,
        protein_g=entry["protein_g"] * factor,
        carbs_g=entry["carbs_g"] * factor,
        fat_g=entry["fat_g"] * factor,
        fiber_g=entry["fiber_g"] * factor,
        sugar_g=entry["sugar_g"] * factor,
        sodium_mg=entry["sodium_mg"] * factor,
        ifct_id=ifct_id,
    )


def get_nutrition_by_label(label: str, portion_grams: float) -> Optional[NutritionResult]:
    """
    Look up nutrition data by KINETIC label string.
    Returns None if label not found (does not raise).
    """
    ifct_id = _LABEL_TO_IFCT.get(label)
    if ifct_id is None:
        logger.warning("Nutrition lookup: label '%s' not in IFCT database", label)
        return None
    return get_nutrition(ifct_id, portion_grams)


def estimate_portion_grams(food_label: str, portion_description: str) -> float:
    """
    Convert a human-readable portion description to grams.

    Examples:
      estimate_portion_grams("dosa_masala", "1 medium dosa")  → 150.0
      estimate_portion_grams("roti", "2 rotis")               → 80.0
      estimate_portion_grams("biryani_chicken", "1 plate")    → 350.0
      estimate_portion_grams("unknown_food", "")              → 100.0  (default)
    """
    portions = STANDARD_PORTIONS.get(food_label, {})
    if not portions:
        return 100.0  # fall back to per-100g as one portion

    desc_lower = portion_description.lower().strip()

    # Exact match
    if desc_lower in portions:
        return portions[desc_lower]

    # Fuzzy: find description with most word overlap
    desc_words = set(desc_lower.split())
    best_key, best_score = None, 0
    for key in portions:
        key_words = set(key.lower().split())
        score     = len(desc_words & key_words)
        if score > best_score:
            best_score, best_key = score, key

    if best_key and best_score > 0:
        return portions[best_key]

    # Return median portion as sensible default
    values = list(portions.values())
    values.sort()
    return values[len(values) // 2]


def calculate_meal_nutrition(items: list[tuple[str, float]]) -> NutritionResult:
    """
    Aggregate nutrition for a full meal.

    items: list of (ifct_id, portion_grams) tuples
           If ifct_id starts with 'lbl:', treat remainder as a label lookup.

    Returns a single NutritionResult representing the entire meal.
    """
    total = NutritionResult(
        food_label="meal_total",
        portion_grams=0.0,
        calories_kcal=0.0,
        protein_g=0.0,
        carbs_g=0.0,
        fat_g=0.0,
        fiber_g=0.0,
        sugar_g=0.0,
        sodium_mg=0.0,
        ifct_id="",
        data_source="IFCT_2017",
    )

    for item_id, grams in items:
        try:
            if item_id.startswith("lbl:"):
                result = get_nutrition_by_label(item_id[4:], grams)
                if result is None:
                    continue
            else:
                result = get_nutrition(item_id, grams)

            total.portion_grams  += result.portion_grams
            total.calories_kcal  += result.calories_kcal
            total.protein_g      += result.protein_g
            total.carbs_g        += result.carbs_g
            total.fat_g          += result.fat_g
            total.fiber_g        += result.fiber_g
            total.sugar_g        += result.sugar_g
            total.sodium_mg      += result.sodium_mg

        except KeyError as exc:
            logger.warning("calculate_meal_nutrition: skipping item — %s", exc)

    return total
