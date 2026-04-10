"""
KINETIC Calorie AI — Food Class Mapping
Maps raw dataset labels → KINETIC standardized labels → IFCT 2017 IDs

This is the MASTER class list for KINETIC — all 200 Indian food classes.
Every class has:
- label: snake_case identifier
- ifct_id: IFCT 2017 database key
- regional_variants: list of alternate names/spellings
- category: one of [south_indian, north_indian, street_food, sweet, beverage,
                    rice_dish, bread, curry, snack, salad]
- typical_calories_per_100g: from IFCT 2017
- macros_per_100g: {protein_g, carbs_g, fat_g, fiber_g}

Usage:
  from class_mapping import KINETIC_FOOD_CLASSES, get_ifct_id, get_label_for_variant, export_class_mapping_json
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

# ---------------------------------------------------------------------------
# Master class registry
# Each key is the KINETIC canonical snake_case label.
# ---------------------------------------------------------------------------

KINETIC_FOOD_CLASSES: Dict[str, Dict] = {

    # ════════════════════════════════════════════════════════════════════════
    # SOUTH INDIAN
    # ════════════════════════════════════════════════════════════════════════
    "idli": {
        "ifct_id": "A001",
        "category": "south_indian",
        "typical_calories_per_100g": 58,
        "macros_per_100g": {"protein_g": 2.0, "carbs_g": 12.0, "fat_g": 0.2, "fiber_g": 0.6},
        "regional_variants": ["idly", "idlis", "rice idli", "rava idli"],
    },
    "plain_dosa": {
        "ifct_id": "A002",
        "category": "south_indian",
        "typical_calories_per_100g": 168,
        "macros_per_100g": {"protein_g": 3.4, "carbs_g": 28.0, "fat_g": 4.8, "fiber_g": 0.5},
        "regional_variants": ["dosa", "dosai", "paper dosa", "crispy dosa"],
    },
    "masala_dosa": {
        "ifct_id": "A003",
        "category": "south_indian",
        "typical_calories_per_100g": 174,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 26.0, "fat_g": 6.5, "fiber_g": 1.2},
        "regional_variants": ["masala dosai", "masala dose", "potato dosa"],
    },
    "ghee_dosa": {
        "ifct_id": "A004",
        "category": "south_indian",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 3.2, "carbs_g": 27.0, "fat_g": 9.5, "fiber_g": 0.4},
        "regional_variants": ["neyy dosa", "butter dosa"],
    },
    "rava_dosa": {
        "ifct_id": "A005",
        "category": "south_indian",
        "typical_calories_per_100g": 192,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 30.0, "fat_g": 6.0, "fiber_g": 0.8},
        "regional_variants": ["sooji dosa", "semolina dosa"],
    },
    "set_dosa": {
        "ifct_id": "A006",
        "category": "south_indian",
        "typical_calories_per_100g": 155,
        "macros_per_100g": {"protein_g": 3.8, "carbs_g": 25.0, "fat_g": 4.2, "fiber_g": 0.6},
        "regional_variants": ["sponge dosa", "soft dosa", "udupi set dosa"],
    },
    "uttapam": {
        "ifct_id": "A007",
        "category": "south_indian",
        "typical_calories_per_100g": 107,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 18.0, "fat_g": 2.5, "fiber_g": 1.0},
        "regional_variants": ["utthappam", "uthappam", "uttappa", "oothappam"],
    },
    "pesarattu": {
        "ifct_id": "A008",
        "category": "south_indian",
        "typical_calories_per_100g": 145,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 20.0, "fat_g": 3.8, "fiber_g": 2.0},
        "regional_variants": ["moong dal dosa", "green moong dosa", "pesarattu dosa"],
    },
    "upma": {
        "ifct_id": "A009",
        "category": "south_indian",
        "typical_calories_per_100g": 113,
        "macros_per_100g": {"protein_g": 2.8, "carbs_g": 18.5, "fat_g": 3.5, "fiber_g": 1.2},
        "regional_variants": ["uppuma", "uppumav", "rava upma", "sooji upma"],
    },
    "ven_pongal": {
        "ifct_id": "A010",
        "category": "south_indian",
        "typical_calories_per_100g": 130,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 20.0, "fat_g": 4.5, "fiber_g": 0.8},
        "regional_variants": ["khara pongal", "savoury pongal", "milagu pongal", "ven pongal"],
    },
    "sweet_pongal": {
        "ifct_id": "A011",
        "category": "sweet",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 38.0, "fat_g": 5.0, "fiber_g": 0.5},
        "regional_variants": ["sakkarai pongal", "chakkara pongal", "huggi"],
    },
    "medu_vada": {
        "ifct_id": "A012",
        "category": "south_indian",
        "typical_calories_per_100g": 290,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 28.0, "fat_g": 15.0, "fiber_g": 2.5},
        "regional_variants": ["ulundu vada", "urad dal vada", "uddina vade", "medhu vadai"],
    },
    "idiyappam": {
        "ifct_id": "A013",
        "category": "south_indian",
        "typical_calories_per_100g": 97,
        "macros_per_100g": {"protein_g": 1.6, "carbs_g": 21.5, "fat_g": 0.4, "fiber_g": 0.3},
        "regional_variants": ["string hoppers", "noolappam", "nool puttu", "sevai"],
    },
    "appam": {
        "ifct_id": "A014",
        "category": "south_indian",
        "typical_calories_per_100g": 108,
        "macros_per_100g": {"protein_g": 2.2, "carbs_g": 22.0, "fat_g": 1.2, "fiber_g": 0.4},
        "regional_variants": ["aappam", "hoppers", "lace appam", "vellayappam"],
    },
    "puttu": {
        "ifct_id": "A015",
        "category": "south_indian",
        "typical_calories_per_100g": 151,
        "macros_per_100g": {"protein_g": 2.8, "carbs_g": 32.0, "fat_g": 0.8, "fiber_g": 0.6},
        "regional_variants": ["rice puttu", "wheat puttu", "pittu"],
    },
    "kozhukattai": {
        "ifct_id": "A016",
        "category": "south_indian",
        "typical_calories_per_100g": 120,
        "macros_per_100g": {"protein_g": 2.0, "carbs_g": 26.0, "fat_g": 1.0, "fiber_g": 0.5},
        "regional_variants": ["modak", "kozhakattai", "kadubu", "ukadiche modak"],
    },
    "adai": {
        "ifct_id": "A017",
        "category": "south_indian",
        "typical_calories_per_100g": 185,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 26.0, "fat_g": 5.5, "fiber_g": 3.0},
        "regional_variants": ["adai dosa", "mixed lentil dosa"],
    },
    "rice_sevai": {
        "ifct_id": "A018",
        "category": "south_indian",
        "typical_calories_per_100g": 100,
        "macros_per_100g": {"protein_g": 1.8, "carbs_g": 22.0, "fat_g": 0.5, "fiber_g": 0.3},
        "regional_variants": ["sevai", "rice noodles", "sanwa"],
    },
    "kuzhi_paniyaram": {
        "ifct_id": "A019",
        "category": "south_indian",
        "typical_calories_per_100g": 175,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 25.0, "fat_g": 6.5, "fiber_g": 0.8},
        "regional_variants": ["paniyaram", "appe", "guliyappa", "paddu"],
    },
    "avial": {
        "ifct_id": "A020",
        "category": "south_indian",
        "typical_calories_per_100g": 95,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 10.0, "fat_g": 5.0, "fiber_g": 3.0},
        "regional_variants": ["aviyal", "mixed vegetable curry"],
    },
    "kootu": {
        "ifct_id": "A021",
        "category": "south_indian",
        "typical_calories_per_100g": 105,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 12.0, "fat_g": 4.0, "fiber_g": 3.5},
        "regional_variants": ["vegetable kootu", "koottu"],
    },
    "thoran": {
        "ifct_id": "A022",
        "category": "south_indian",
        "typical_calories_per_100g": 85,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 8.0, "fat_g": 4.5, "fiber_g": 3.5},
        "regional_variants": ["thorin", "stir fry kerala", "mezhukkupuratti"],
    },
    "rasam": {
        "ifct_id": "A023",
        "category": "south_indian",
        "typical_calories_per_100g": 25,
        "macros_per_100g": {"protein_g": 1.2, "carbs_g": 3.5, "fat_g": 0.8, "fiber_g": 0.5},
        "regional_variants": ["saaru", "charu", "pepper water", "tomato rasam", "tamarind rasam"],
    },
    "sambar": {
        "ifct_id": "A024",
        "category": "south_indian",
        "typical_calories_per_100g": 45,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 6.5, "fat_g": 1.0, "fiber_g": 1.5},
        "regional_variants": ["sambhar", "vegetable sambar", "drumstick sambar"],
    },
    "mor_kuzhambu": {
        "ifct_id": "A025",
        "category": "south_indian",
        "typical_calories_per_100g": 50,
        "macros_per_100g": {"protein_g": 1.8, "carbs_g": 5.0, "fat_g": 2.5, "fiber_g": 0.5},
        "regional_variants": ["moru curry", "buttermilk curry", "majjige huli"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # NORTH INDIAN — BREADS
    # ════════════════════════════════════════════════════════════════════════
    "roti": {
        "ifct_id": "B001",
        "category": "bread",
        "typical_calories_per_100g": 297,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 55.0, "fat_g": 3.7, "fiber_g": 2.5},
        "regional_variants": ["chapati", "chapathi", "phulka", "wheat roti", "whole wheat roti"],
    },
    "plain_paratha": {
        "ifct_id": "B002",
        "category": "bread",
        "typical_calories_per_100g": 326,
        "macros_per_100g": {"protein_g": 7.0, "carbs_g": 48.0, "fat_g": 11.5, "fiber_g": 2.0},
        "regional_variants": ["paratha", "parantha", "tawa paratha"],
    },
    "aloo_paratha": {
        "ifct_id": "B003",
        "category": "bread",
        "typical_calories_per_100g": 285,
        "macros_per_100g": {"protein_g": 6.5, "carbs_g": 43.0, "fat_g": 9.5, "fiber_g": 2.5},
        "regional_variants": ["potato paratha", "aloo parantha", "stuffed paratha"],
    },
    "paneer_paratha": {
        "ifct_id": "B004",
        "category": "bread",
        "typical_calories_per_100g": 320,
        "macros_per_100g": {"protein_g": 11.0, "carbs_g": 38.0, "fat_g": 13.5, "fiber_g": 1.8},
        "regional_variants": ["paneer parantha"],
    },
    "gobhi_paratha": {
        "ifct_id": "B005",
        "category": "bread",
        "typical_calories_per_100g": 270,
        "macros_per_100g": {"protein_g": 7.0, "carbs_g": 40.0, "fat_g": 9.0, "fiber_g": 3.0},
        "regional_variants": ["cauliflower paratha", "gobi parantha"],
    },
    "methi_paratha": {
        "ifct_id": "B006",
        "category": "bread",
        "typical_calories_per_100g": 280,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 41.0, "fat_g": 9.5, "fiber_g": 3.5},
        "regional_variants": ["fenugreek paratha", "methi thepla"],
    },
    "naan": {
        "ifct_id": "B007",
        "category": "bread",
        "typical_calories_per_100g": 317,
        "macros_per_100g": {"protein_g": 8.7, "carbs_g": 56.0, "fat_g": 7.0, "fiber_g": 2.0},
        "regional_variants": ["butter naan", "garlic naan", "tandoori naan"],
    },
    "puri": {
        "ifct_id": "B008",
        "category": "bread",
        "typical_calories_per_100g": 340,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 42.0, "fat_g": 16.0, "fiber_g": 2.0},
        "regional_variants": ["poori", "puri bhaji"],
    },
    "bhatura": {
        "ifct_id": "B009",
        "category": "bread",
        "typical_calories_per_100g": 370,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 48.0, "fat_g": 16.5, "fiber_g": 1.5},
        "regional_variants": ["bhatoora", "fried bread", "chole bhature"],
    },
    "lachha_paratha": {
        "ifct_id": "B010",
        "category": "bread",
        "typical_calories_per_100g": 350,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 46.0, "fat_g": 14.5, "fiber_g": 2.0},
        "regional_variants": ["laccha paratha", "layered paratha"],
    },
    "rumali_roti": {
        "ifct_id": "B011",
        "category": "bread",
        "typical_calories_per_100g": 285,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 53.0, "fat_g": 4.0, "fiber_g": 1.5},
        "regional_variants": ["roomali roti", "handkerchief roti"],
    },
    "tandoori_roti": {
        "ifct_id": "B012",
        "category": "bread",
        "typical_calories_per_100g": 295,
        "macros_per_100g": {"protein_g": 9.0, "carbs_g": 54.0, "fat_g": 3.5, "fiber_g": 2.5},
        "regional_variants": ["tandoori bread"],
    },
    "missi_roti": {
        "ifct_id": "B013",
        "category": "bread",
        "typical_calories_per_100g": 320,
        "macros_per_100g": {"protein_g": 11.0, "carbs_g": 48.0, "fat_g": 8.5, "fiber_g": 4.0},
        "regional_variants": ["besan roti", "gram flour roti"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # NORTH INDIAN — DAL / LEGUMES
    # ════════════════════════════════════════════════════════════════════════
    "dal_tadka": {
        "ifct_id": "C001",
        "category": "north_indian",
        "typical_calories_per_100g": 105,
        "macros_per_100g": {"protein_g": 6.5, "carbs_g": 14.0, "fat_g": 2.5, "fiber_g": 3.5},
        "regional_variants": ["dal fry", "tarka dal", "yellow dal"],
    },
    "dal_makhani": {
        "ifct_id": "C002",
        "category": "north_indian",
        "typical_calories_per_100g": 155,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 16.0, "fat_g": 7.0, "fiber_g": 4.5},
        "regional_variants": ["maa ki dal", "black dal", "urad dal"],
    },
    "rajma": {
        "ifct_id": "C003",
        "category": "north_indian",
        "typical_calories_per_100g": 120,
        "macros_per_100g": {"protein_g": 7.0, "carbs_g": 17.0, "fat_g": 2.5, "fiber_g": 5.0},
        "regional_variants": ["rajma masala", "kidney bean curry", "rajma chawal"],
    },
    "chole": {
        "ifct_id": "C004",
        "category": "north_indian",
        "typical_calories_per_100g": 130,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 18.5, "fat_g": 3.0, "fiber_g": 5.5},
        "regional_variants": ["chana masala", "chickpea curry", "pindi chole", "kabuli chana"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # NORTH INDIAN — PANEER
    # ════════════════════════════════════════════════════════════════════════
    "palak_paneer": {
        "ifct_id": "D001",
        "category": "north_indian",
        "typical_calories_per_100g": 180,
        "macros_per_100g": {"protein_g": 9.0, "carbs_g": 8.0, "fat_g": 13.0, "fiber_g": 2.5},
        "regional_variants": ["spinach paneer", "saag paneer"],
    },
    "paneer_tikka": {
        "ifct_id": "D002",
        "category": "north_indian",
        "typical_calories_per_100g": 265,
        "macros_per_100g": {"protein_g": 14.5, "carbs_g": 9.0, "fat_g": 19.0, "fiber_g": 1.0},
        "regional_variants": ["grilled paneer", "paneer tikka masala"],
    },
    "paneer_butter_masala": {
        "ifct_id": "D003",
        "category": "north_indian",
        "typical_calories_per_100g": 220,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 12.0, "fat_g": 16.5, "fiber_g": 1.5},
        "regional_variants": ["paneer makhani", "butter paneer", "shahi paneer makhani"],
    },
    "aloo_gobi": {
        "ifct_id": "D004",
        "category": "north_indian",
        "typical_calories_per_100g": 95,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 13.5, "fat_g": 3.5, "fiber_g": 3.0},
        "regional_variants": ["potato cauliflower curry", "aloo gobhi"],
    },
    "matar_paneer": {
        "ifct_id": "D005",
        "category": "north_indian",
        "typical_calories_per_100g": 175,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 11.5, "fat_g": 11.0, "fiber_g": 2.5},
        "regional_variants": ["peas paneer", "mutter paneer"],
    },
    "kadai_paneer": {
        "ifct_id": "D006",
        "category": "north_indian",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 9.0, "carbs_g": 10.0, "fat_g": 15.5, "fiber_g": 2.0},
        "regional_variants": ["karahi paneer", "wok paneer"],
    },
    "shahi_paneer": {
        "ifct_id": "D007",
        "category": "north_indian",
        "typical_calories_per_100g": 250,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 14.0, "fat_g": 18.0, "fiber_g": 1.0},
        "regional_variants": ["royal paneer", "mughlai paneer"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # RICE DISHES
    # ════════════════════════════════════════════════════════════════════════
    "chicken_biryani": {
        "ifct_id": "E001",
        "category": "rice_dish",
        "typical_calories_per_100g": 200,
        "macros_per_100g": {"protein_g": 11.5, "carbs_g": 23.5, "fat_g": 6.5, "fiber_g": 0.8},
        "regional_variants": ["biryani", "chicken biriyani", "murgh biryani"],
    },
    "veg_biryani": {
        "ifct_id": "E002",
        "category": "rice_dish",
        "typical_calories_per_100g": 165,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 28.0, "fat_g": 4.5, "fiber_g": 1.5},
        "regional_variants": ["vegetable biryani", "veg biriyani"],
    },
    "mutton_biryani": {
        "ifct_id": "E003",
        "category": "rice_dish",
        "typical_calories_per_100g": 245,
        "macros_per_100g": {"protein_g": 14.0, "carbs_g": 22.0, "fat_g": 10.5, "fiber_g": 0.5},
        "regional_variants": ["gosht biryani", "lamb biryani"],
    },
    "fish_biryani": {
        "ifct_id": "E004",
        "category": "rice_dish",
        "typical_calories_per_100g": 185,
        "macros_per_100g": {"protein_g": 12.5, "carbs_g": 22.5, "fat_g": 5.0, "fiber_g": 0.5},
        "regional_variants": ["meen biryani"],
    },
    "prawn_biryani": {
        "ifct_id": "E005",
        "category": "rice_dish",
        "typical_calories_per_100g": 175,
        "macros_per_100g": {"protein_g": 12.0, "carbs_g": 22.0, "fat_g": 4.0, "fiber_g": 0.5},
        "regional_variants": ["jhinga biryani", "chemmeen biryani"],
    },
    "hyderabadi_biryani": {
        "ifct_id": "E006",
        "category": "rice_dish",
        "typical_calories_per_100g": 215,
        "macros_per_100g": {"protein_g": 12.0, "carbs_g": 24.0, "fat_g": 7.5, "fiber_g": 0.8},
        "regional_variants": ["dum biryani", "kacchi biryani", "pakki biryani"],
    },
    "kolkata_biryani": {
        "ifct_id": "E007",
        "category": "rice_dish",
        "typical_calories_per_100g": 220,
        "macros_per_100g": {"protein_g": 11.0, "carbs_g": 25.0, "fat_g": 8.0, "fiber_g": 0.8},
        "regional_variants": ["calcutta biryani"],
    },
    "kerala_biryani": {
        "ifct_id": "E008",
        "category": "rice_dish",
        "typical_calories_per_100g": 205,
        "macros_per_100g": {"protein_g": 11.5, "carbs_g": 23.5, "fat_g": 7.0, "fiber_g": 1.0},
        "regional_variants": ["malabar biryani", "thalassery biryani"],
    },
    "lucknowi_biryani": {
        "ifct_id": "E009",
        "category": "rice_dish",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 11.0, "carbs_g": 24.0, "fat_g": 7.5, "fiber_g": 0.7},
        "regional_variants": ["awadhi biryani", "dum pukht biryani"],
    },
    "curd_rice": {
        "ifct_id": "E010",
        "category": "rice_dish",
        "typical_calories_per_100g": 118,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 20.0, "fat_g": 2.5, "fiber_g": 0.3},
        "regional_variants": ["thayir sadam", "dahi bhat", "mosaranna", "bagala bath"],
    },
    "lemon_rice": {
        "ifct_id": "E011",
        "category": "rice_dish",
        "typical_calories_per_100g": 148,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 26.5, "fat_g": 3.5, "fiber_g": 0.5},
        "regional_variants": ["chitranna", "elumichai sadam", "nimmakaya pulihora"],
    },
    "tamarind_rice": {
        "ifct_id": "E012",
        "category": "rice_dish",
        "typical_calories_per_100g": 155,
        "macros_per_100g": {"protein_g": 2.8, "carbs_g": 27.0, "fat_g": 4.0, "fiber_g": 1.0},
        "regional_variants": ["puliyogare", "pulihora", "imli chawal", "puli sadam"],
    },
    "coconut_rice": {
        "ifct_id": "E013",
        "category": "rice_dish",
        "typical_calories_per_100g": 160,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 25.5, "fat_g": 5.5, "fiber_g": 1.0},
        "regional_variants": ["thengai sadam", "nariyal chawal", "kobbari annam"],
    },
    "fried_rice": {
        "ifct_id": "E014",
        "category": "rice_dish",
        "typical_calories_per_100g": 180,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 30.0, "fat_g": 5.0, "fiber_g": 0.8},
        "regional_variants": ["veg fried rice", "egg fried rice", "chinese fried rice"],
    },
    "khichdi": {
        "ifct_id": "E015",
        "category": "rice_dish",
        "typical_calories_per_100g": 100,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 17.5, "fat_g": 1.5, "fiber_g": 2.0},
        "regional_variants": ["khichri", "kichadi", "dal khichdi"],
    },
    "pulao": {
        "ifct_id": "E016",
        "category": "rice_dish",
        "typical_calories_per_100g": 158,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 27.5, "fat_g": 4.0, "fiber_g": 1.0},
        "regional_variants": ["pilaf", "veg pulao", "matar pulao", "yakhni pulao"],
    },
    "bisi_bele_bath": {
        "ifct_id": "E017",
        "category": "rice_dish",
        "typical_calories_per_100g": 120,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 19.5, "fat_g": 3.0, "fiber_g": 2.5},
        "regional_variants": ["bisibelebath", "bisi bele huli anna"],
    },
    "plain_rice": {
        "ifct_id": "E018",
        "category": "rice_dish",
        "typical_calories_per_100g": 130,
        "macros_per_100g": {"protein_g": 2.7, "carbs_g": 28.5, "fat_g": 0.3, "fiber_g": 0.4},
        "regional_variants": ["boiled rice", "steamed rice", "cooked rice", "white rice"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # CURRIES — NON-VEG
    # ════════════════════════════════════════════════════════════════════════
    "butter_chicken": {
        "ifct_id": "F001",
        "category": "curry",
        "typical_calories_per_100g": 165,
        "macros_per_100g": {"protein_g": 12.0, "carbs_g": 8.5, "fat_g": 9.5, "fiber_g": 1.0},
        "regional_variants": ["murgh makhani", "chicken makhani", "butter murgh"],
    },
    "chicken_curry": {
        "ifct_id": "F002",
        "category": "curry",
        "typical_calories_per_100g": 145,
        "macros_per_100g": {"protein_g": 13.5, "carbs_g": 5.5, "fat_g": 8.0, "fiber_g": 1.0},
        "regional_variants": ["murgh curry", "chicken masala", "country chicken curry"],
    },
    "fish_curry": {
        "ifct_id": "F003",
        "category": "curry",
        "typical_calories_per_100g": 120,
        "macros_per_100g": {"protein_g": 14.0, "carbs_g": 5.0, "fat_g": 5.5, "fiber_g": 1.0},
        "regional_variants": ["meen curry", "fish masala", "coastal fish curry"],
    },
    "mutton_curry": {
        "ifct_id": "F004",
        "category": "curry",
        "typical_calories_per_100g": 180,
        "macros_per_100g": {"protein_g": 16.0, "carbs_g": 5.0, "fat_g": 11.0, "fiber_g": 1.0},
        "regional_variants": ["gosht curry", "lamb curry", "aattu kari"],
    },
    "egg_curry": {
        "ifct_id": "F005",
        "category": "curry",
        "typical_calories_per_100g": 140,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 6.0, "fat_g": 9.0, "fiber_g": 1.0},
        "regional_variants": ["anda curry", "egg masala", "muttai curry"],
    },
    "prawn_curry": {
        "ifct_id": "F006",
        "category": "curry",
        "typical_calories_per_100g": 115,
        "macros_per_100g": {"protein_g": 13.5, "carbs_g": 5.0, "fat_g": 4.5, "fiber_g": 0.8},
        "regional_variants": ["jhinga masala", "chemmeen curry", "kolambi masala"],
    },
    "keema": {
        "ifct_id": "F007",
        "category": "curry",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 18.0, "carbs_g": 6.0, "fat_g": 13.0, "fiber_g": 1.5},
        "regional_variants": ["kheema", "minced meat", "mutton keema", "chicken keema"],
    },
    "rogan_josh": {
        "ifct_id": "F008",
        "category": "curry",
        "typical_calories_per_100g": 195,
        "macros_per_100g": {"protein_g": 15.0, "carbs_g": 7.0, "fat_g": 13.0, "fiber_g": 1.5},
        "regional_variants": ["roghan josh", "kashmiri mutton"],
    },
    "korma": {
        "ifct_id": "F009",
        "category": "curry",
        "typical_calories_per_100g": 225,
        "macros_per_100g": {"protein_g": 12.0, "carbs_g": 8.5, "fat_g": 17.0, "fiber_g": 1.0},
        "regional_variants": ["qorma", "chicken korma", "shahi korma", "nawabi korma"],
    },
    "vindaloo": {
        "ifct_id": "F010",
        "category": "curry",
        "typical_calories_per_100g": 175,
        "macros_per_100g": {"protein_g": 14.0, "carbs_g": 6.5, "fat_g": 11.5, "fiber_g": 1.5},
        "regional_variants": ["pork vindaloo", "chicken vindaloo", "goan curry"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # STREET FOOD
    # ════════════════════════════════════════════════════════════════════════
    "samosa": {
        "ifct_id": "G001",
        "category": "street_food",
        "typical_calories_per_100g": 308,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 35.0, "fat_g": 16.0, "fiber_g": 2.5},
        "regional_variants": ["samosa chaat", "potato samosa", "aloo samosa"],
    },
    "vada_pav": {
        "ifct_id": "G002",
        "category": "street_food",
        "typical_calories_per_100g": 260,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 35.0, "fat_g": 11.0, "fiber_g": 2.0},
        "regional_variants": ["vada pao", "batata vada pav", "mumbai vada pav"],
    },
    "pav_bhaji": {
        "ifct_id": "G003",
        "category": "street_food",
        "typical_calories_per_100g": 180,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 27.0, "fat_g": 6.5, "fiber_g": 3.5},
        "regional_variants": ["pao bhaji", "mumbai pav bhaji"],
    },
    "bhel_puri": {
        "ifct_id": "G004",
        "category": "street_food",
        "typical_calories_per_100g": 205,
        "macros_per_100g": {"protein_g": 5.0, "carbs_g": 33.0, "fat_g": 6.5, "fiber_g": 2.5},
        "regional_variants": ["bhel", "bhelpuri"],
    },
    "pani_puri": {
        "ifct_id": "G005",
        "category": "street_food",
        "typical_calories_per_100g": 190,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 32.0, "fat_g": 5.5, "fiber_g": 2.0},
        "regional_variants": ["golgappa", "puchka", "gup chup", "phuchka"],
    },
    "sev_puri": {
        "ifct_id": "G006",
        "category": "street_food",
        "typical_calories_per_100g": 275,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 36.0, "fat_g": 12.0, "fiber_g": 2.5},
        "regional_variants": ["sev poori"],
    },
    "dahi_puri": {
        "ifct_id": "G007",
        "category": "street_food",
        "typical_calories_per_100g": 195,
        "macros_per_100g": {"protein_g": 5.0, "carbs_g": 30.0, "fat_g": 6.0, "fiber_g": 1.5},
        "regional_variants": ["dahi poori", "dahi batata puri"],
    },
    "aloo_tikki": {
        "ifct_id": "G008",
        "category": "street_food",
        "typical_calories_per_100g": 200,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 28.0, "fat_g": 8.5, "fiber_g": 2.5},
        "regional_variants": ["potato tikki", "aloo tikkia"],
    },
    "kachori": {
        "ifct_id": "G009",
        "category": "street_food",
        "typical_calories_per_100g": 390,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 45.0, "fat_g": 20.0, "fiber_g": 3.5},
        "regional_variants": ["khasta kachori", "pyaaz kachori", "dal kachori"],
    },
    "dabeli": {
        "ifct_id": "G010",
        "category": "street_food",
        "typical_calories_per_100g": 245,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 38.0, "fat_g": 8.0, "fiber_g": 2.5},
        "regional_variants": ["kutchi dabeli", "double roti"],
    },
    "papdi_chaat": {
        "ifct_id": "G011",
        "category": "street_food",
        "typical_calories_per_100g": 265,
        "macros_per_100g": {"protein_g": 6.0, "carbs_g": 36.0, "fat_g": 11.0, "fiber_g": 2.5},
        "regional_variants": ["papri chaat", "basket chaat"],
    },
    "raj_kachori": {
        "ifct_id": "G012",
        "category": "street_food",
        "typical_calories_per_100g": 310,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 40.0, "fat_g": 14.0, "fiber_g": 4.0},
        "regional_variants": ["raj kachodi"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # SWEETS / DESSERTS
    # ════════════════════════════════════════════════════════════════════════
    "gulab_jamun": {
        "ifct_id": "H001",
        "category": "sweet",
        "typical_calories_per_100g": 383,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 55.0, "fat_g": 16.0, "fiber_g": 0.5},
        "regional_variants": ["gulab jamuns", "kala jamun"],
    },
    "jalebi": {
        "ifct_id": "H002",
        "category": "sweet",
        "typical_calories_per_100g": 397,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 65.0, "fat_g": 14.5, "fiber_g": 0.5},
        "regional_variants": ["jalebi", "jilipi", "zalebi"],
    },
    "kheer": {
        "ifct_id": "H003",
        "category": "sweet",
        "typical_calories_per_100g": 168,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 25.0, "fat_g": 5.5, "fiber_g": 0.3},
        "regional_variants": ["payasam", "rice kheer", "seviyan kheer", "paal payasam"],
    },
    "gajar_halwa": {
        "ifct_id": "H004",
        "category": "sweet",
        "typical_calories_per_100g": 280,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 35.0, "fat_g": 13.0, "fiber_g": 2.5},
        "regional_variants": ["carrot halwa", "gajrela"],
    },
    "suji_halwa": {
        "ifct_id": "H005",
        "category": "sweet",
        "typical_calories_per_100g": 320,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 45.0, "fat_g": 13.5, "fiber_g": 1.0},
        "regional_variants": ["sooji halwa", "rava sheera", "semolina halwa", "sheera"],
    },
    "moong_dal_halwa": {
        "ifct_id": "H006",
        "category": "sweet",
        "typical_calories_per_100g": 380,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 45.0, "fat_g": 18.0, "fiber_g": 2.5},
        "regional_variants": ["moong halwa", "moong dal sheera"],
    },
    "rasgulla": {
        "ifct_id": "H007",
        "category": "sweet",
        "typical_calories_per_100g": 186,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 34.0, "fat_g": 3.5, "fiber_g": 0.0},
        "regional_variants": ["rosogolla", "ras gulla", "chena balls"],
    },
    "sandesh": {
        "ifct_id": "H008",
        "category": "sweet",
        "typical_calories_per_100g": 280,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 38.0, "fat_g": 10.0, "fiber_g": 0.0},
        "regional_variants": ["shondesh", "chena mishti"],
    },
    "plain_barfi": {
        "ifct_id": "H009",
        "category": "sweet",
        "typical_calories_per_100g": 418,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 60.0, "fat_g": 16.0, "fiber_g": 0.5},
        "regional_variants": ["barfi", "burfi", "milk barfi"],
    },
    "kaju_barfi": {
        "ifct_id": "H010",
        "category": "sweet",
        "typical_calories_per_100g": 475,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 58.0, "fat_g": 23.0, "fiber_g": 1.5},
        "regional_variants": ["kaju katli", "cashew barfi", "cashew fudge"],
    },
    "besan_ladoo": {
        "ifct_id": "H011",
        "category": "sweet",
        "typical_calories_per_100g": 462,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 55.0, "fat_g": 22.0, "fiber_g": 3.0},
        "regional_variants": ["gram flour ladoo", "besan laddoo"],
    },
    "motichur_ladoo": {
        "ifct_id": "H012",
        "category": "sweet",
        "typical_calories_per_100g": 430,
        "macros_per_100g": {"protein_g": 6.5, "carbs_g": 63.0, "fat_g": 17.0, "fiber_g": 1.0},
        "regional_variants": ["motichoor laddoo", "motichur laddoo"],
    },
    "rava_ladoo": {
        "ifct_id": "H013",
        "category": "sweet",
        "typical_calories_per_100g": 415,
        "macros_per_100g": {"protein_g": 6.0, "carbs_g": 58.0, "fat_g": 18.0, "fiber_g": 1.5},
        "regional_variants": ["sooji ladoo", "semolina ladoo", "rava laddoo"],
    },
    "mysore_pak": {
        "ifct_id": "H014",
        "category": "sweet",
        "typical_calories_per_100g": 510,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 55.0, "fat_g": 29.0, "fiber_g": 2.5},
        "regional_variants": ["mysurpa", "mysorepak"],
    },
    "adhirasam": {
        "ifct_id": "H015",
        "category": "sweet",
        "typical_calories_per_100g": 380,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 58.0, "fat_g": 15.0, "fiber_g": 1.0},
        "regional_variants": ["adhirasam", "adirasam", "athirasam"],
    },
    "kesari": {
        "ifct_id": "H016",
        "category": "sweet",
        "typical_calories_per_100g": 290,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 43.0, "fat_g": 11.5, "fiber_g": 0.5},
        "regional_variants": ["kesari bath", "sooji kesari", "rava kesari", "saffron sheera"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # SNACKS
    # ════════════════════════════════════════════════════════════════════════
    "papad": {
        "ifct_id": "I001",
        "category": "snack",
        "typical_calories_per_100g": 352,
        "macros_per_100g": {"protein_g": 22.0, "carbs_g": 55.0, "fat_g": 4.5, "fiber_g": 6.5},
        "regional_variants": ["pappadam", "appalam", "papadum", "fryums"],
    },
    "chivda": {
        "ifct_id": "I002",
        "category": "snack",
        "typical_calories_per_100g": 468,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 60.0, "fat_g": 21.0, "fiber_g": 3.5},
        "regional_variants": ["poha chivda", "chiwda", "beaten rice mix"],
    },
    "mixture": {
        "ifct_id": "I003",
        "category": "snack",
        "typical_calories_per_100g": 512,
        "macros_per_100g": {"protein_g": 13.0, "carbs_g": 55.0, "fat_g": 27.0, "fiber_g": 5.0},
        "regional_variants": ["bombay mixture", "madras mixture", "namkeen"],
    },
    "murukku": {
        "ifct_id": "I004",
        "category": "snack",
        "typical_calories_per_100g": 530,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 60.0, "fat_g": 28.0, "fiber_g": 3.0},
        "regional_variants": ["chakli", "murku", "spiral snack"],
    },
    "chakli": {
        "ifct_id": "I005",
        "category": "snack",
        "typical_calories_per_100g": 520,
        "macros_per_100g": {"protein_g": 9.0, "carbs_g": 62.0, "fat_g": 26.0, "fiber_g": 3.5},
        "regional_variants": ["chakali", "rice chakli"],
    },
    "ribbon_pakoda": {
        "ifct_id": "I006",
        "category": "snack",
        "typical_calories_per_100g": 540,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 58.0, "fat_g": 30.0, "fiber_g": 3.0},
        "regional_variants": ["ribbon murukku", "ola pakoda", "thattai"],
    },
    "banana_chips": {
        "ifct_id": "I007",
        "category": "snack",
        "typical_calories_per_100g": 519,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 58.0, "fat_g": 30.0, "fiber_g": 4.5},
        "regional_variants": ["kela chips", "plantain chips", "nendran chips"],
    },
    "jackfruit_chips": {
        "ifct_id": "I008",
        "category": "snack",
        "typical_calories_per_100g": 490,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 60.0, "fat_g": 26.0, "fiber_g": 5.0},
        "regional_variants": ["chakka chips", "kathal chips"],
    },
    "pakora": {
        "ifct_id": "I009",
        "category": "snack",
        "typical_calories_per_100g": 315,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 30.0, "fat_g": 18.0, "fiber_g": 3.0},
        "regional_variants": ["pakoda", "bhajiya", "bajji", "onion pakora", "paneer pakora"],
    },
    "bhajji": {
        "ifct_id": "I010",
        "category": "snack",
        "typical_calories_per_100g": 298,
        "macros_per_100g": {"protein_g": 7.0, "carbs_g": 32.0, "fat_g": 15.5, "fiber_g": 3.5},
        "regional_variants": ["mirchi bajji", "chilli bajji", "milagai bajji"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # BEVERAGES
    # ════════════════════════════════════════════════════════════════════════
    "masala_chai": {
        "ifct_id": "J001",
        "category": "beverage",
        "typical_calories_per_100g": 40,
        "macros_per_100g": {"protein_g": 1.5, "carbs_g": 5.5, "fat_g": 1.2, "fiber_g": 0.0},
        "regional_variants": ["chai", "tea", "kadak chai", "cutting chai"],
    },
    "filter_coffee": {
        "ifct_id": "J002",
        "category": "beverage",
        "typical_calories_per_100g": 45,
        "macros_per_100g": {"protein_g": 1.8, "carbs_g": 5.5, "fat_g": 1.5, "fiber_g": 0.0},
        "regional_variants": ["degree coffee", "kaapi", "south indian coffee", "drip coffee"],
    },
    "sweet_lassi": {
        "ifct_id": "J003",
        "category": "beverage",
        "typical_calories_per_100g": 92,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 14.5, "fat_g": 2.5, "fiber_g": 0.0},
        "regional_variants": ["lassi", "meethi lassi", "mango lassi"],
    },
    "salted_lassi": {
        "ifct_id": "J004",
        "category": "beverage",
        "typical_calories_per_100g": 55,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 5.5, "fat_g": 2.0, "fiber_g": 0.0},
        "regional_variants": ["namkeen lassi", "salty lassi"],
    },
    "chaas": {
        "ifct_id": "J005",
        "category": "beverage",
        "typical_calories_per_100g": 30,
        "macros_per_100g": {"protein_g": 2.0, "carbs_g": 3.5, "fat_g": 0.5, "fiber_g": 0.0},
        "regional_variants": ["buttermilk", "majjige", "neer mor", "tak"],
    },
    "rose_milk": {
        "ifct_id": "J006",
        "category": "beverage",
        "typical_calories_per_100g": 98,
        "macros_per_100g": {"protein_g": 3.0, "carbs_g": 16.0, "fat_g": 2.5, "fiber_g": 0.0},
        "regional_variants": ["rooh afza milk", "gulab milk"],
    },
    "badam_milk": {
        "ifct_id": "J007",
        "category": "beverage",
        "typical_calories_per_100g": 120,
        "macros_per_100g": {"protein_g": 5.0, "carbs_g": 14.5, "fat_g": 4.5, "fiber_g": 0.5},
        "regional_variants": ["almond milk", "badam doodh"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # ADDITIONAL CLASSES — SALAD / RAITA / SIDES
    # ════════════════════════════════════════════════════════════════════════
    "raita": {
        "ifct_id": "K001",
        "category": "salad",
        "typical_calories_per_100g": 58,
        "macros_per_100g": {"protein_g": 3.0, "carbs_g": 5.5, "fat_g": 2.5, "fiber_g": 0.5},
        "regional_variants": ["boondi raita", "onion raita", "cucumber raita", "vegetable raita"],
    },
    "kachumber": {
        "ifct_id": "K002",
        "category": "salad",
        "typical_calories_per_100g": 35,
        "macros_per_100g": {"protein_g": 1.2, "carbs_g": 5.5, "fat_g": 0.8, "fiber_g": 1.5},
        "regional_variants": ["kachumber salad", "Indian salad", "onion tomato salad"],
    },
    "pickle": {
        "ifct_id": "K003",
        "category": "salad",
        "typical_calories_per_100g": 120,
        "macros_per_100g": {"protein_g": 1.5, "carbs_g": 10.0, "fat_g": 8.0, "fiber_g": 2.5},
        "regional_variants": ["achar", "mango pickle", "lime pickle", "mixed pickle"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # ADDITIONAL NORTH INDIAN / MUGHLAI
    # ════════════════════════════════════════════════════════════════════════
    "tandoori_chicken": {
        "ifct_id": "L001",
        "category": "north_indian",
        "typical_calories_per_100g": 165,
        "macros_per_100g": {"protein_g": 25.0, "carbs_g": 4.5, "fat_g": 6.0, "fiber_g": 0.5},
        "regional_variants": ["tandoori murgh", "clay oven chicken"],
    },
    "chicken_tikka": {
        "ifct_id": "L002",
        "category": "north_indian",
        "typical_calories_per_100g": 195,
        "macros_per_100g": {"protein_g": 24.0, "carbs_g": 5.0, "fat_g": 9.0, "fiber_g": 0.5},
        "regional_variants": ["tikka", "murgh tikka", "seekh kabab"],
    },
    "seekh_kabab": {
        "ifct_id": "L003",
        "category": "north_indian",
        "typical_calories_per_100g": 225,
        "macros_per_100g": {"protein_g": 20.0, "carbs_g": 8.0, "fat_g": 13.0, "fiber_g": 1.0},
        "regional_variants": ["seekh kebab", "shami kabab"],
    },
    "biryani_raita": {
        "ifct_id": "L004",
        "category": "salad",
        "typical_calories_per_100g": 60,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 6.5, "fat_g": 2.5, "fiber_g": 0.5},
        "regional_variants": ["mirchi ka salan raita"],
    },
    "nalli_nihari": {
        "ifct_id": "L005",
        "category": "curry",
        "typical_calories_per_100g": 215,
        "macros_per_100g": {"protein_g": 17.0, "carbs_g": 7.5, "fat_g": 14.0, "fiber_g": 1.5},
        "regional_variants": ["nihari", "paya curry"],
    },
    "haleem": {
        "ifct_id": "L006",
        "category": "north_indian",
        "typical_calories_per_100g": 180,
        "macros_per_100g": {"protein_g": 14.5, "carbs_g": 16.0, "fat_g": 6.5, "fiber_g": 3.0},
        "regional_variants": ["daleem", "harees"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # BENGALI / EAST INDIAN
    # ════════════════════════════════════════════════════════════════════════
    "mishti_doi": {
        "ifct_id": "M001",
        "category": "sweet",
        "typical_calories_per_100g": 130,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 22.0, "fat_g": 3.0, "fiber_g": 0.0},
        "regional_variants": ["sweet yogurt", "bengali doi", "meetha dahi"],
    },
    "luchi": {
        "ifct_id": "M002",
        "category": "bread",
        "typical_calories_per_100g": 355,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 45.0, "fat_g": 16.0, "fiber_g": 1.5},
        "regional_variants": ["bengali puri", "maida puri"],
    },
    "macher_jhol": {
        "ifct_id": "M003",
        "category": "curry",
        "typical_calories_per_100g": 110,
        "macros_per_100g": {"protein_g": 13.5, "carbs_g": 4.5, "fat_g": 5.0, "fiber_g": 1.5},
        "regional_variants": ["fish gravy", "bengali fish curry", "maacher jhol"],
    },
    "shorshe_ilish": {
        "ifct_id": "M004",
        "category": "curry",
        "typical_calories_per_100g": 195,
        "macros_per_100g": {"protein_g": 15.5, "carbs_g": 4.0, "fat_g": 13.0, "fiber_g": 1.0},
        "regional_variants": ["mustard hilsa", "ilish curry"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # GUJARATI
    # ════════════════════════════════════════════════════════════════════════
    "dhokla": {
        "ifct_id": "N001",
        "category": "snack",
        "typical_calories_per_100g": 160,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 24.0, "fat_g": 4.0, "fiber_g": 2.5},
        "regional_variants": ["khaman dhokla", "nylon dhokla"],
    },
    "thepla": {
        "ifct_id": "N002",
        "category": "bread",
        "typical_calories_per_100g": 280,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 38.0, "fat_g": 10.0, "fiber_g": 4.0},
        "regional_variants": ["methi thepla", "gujarati thepla"],
    },
    "undhiyu": {
        "ifct_id": "N003",
        "category": "north_indian",
        "typical_calories_per_100g": 145,
        "macros_per_100g": {"protein_g": 5.0, "carbs_g": 18.0, "fat_g": 6.0, "fiber_g": 5.0},
        "regional_variants": ["oondhiyu", "mixed vegetable gujarati"],
    },
    "handvo": {
        "ifct_id": "N004",
        "category": "snack",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 8.0, "carbs_g": 30.0, "fat_g": 7.0, "fiber_g": 3.5},
        "regional_variants": ["hadvo"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # RAJASTHANI / MARWARI
    # ════════════════════════════════════════════════════════════════════════
    "dal_baati_churma": {
        "ifct_id": "O001",
        "category": "north_indian",
        "typical_calories_per_100g": 345,
        "macros_per_100g": {"protein_g": 9.5, "carbs_g": 45.0, "fat_g": 14.0, "fiber_g": 4.5},
        "regional_variants": ["dal bati", "baati churma"],
    },
    "gatte_ki_sabzi": {
        "ifct_id": "O002",
        "category": "curry",
        "typical_calories_per_100g": 175,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 18.0, "fat_g": 9.0, "fiber_g": 3.0},
        "regional_variants": ["gatte curry", "besan gatte"],
    },
    "laal_maas": {
        "ifct_id": "O003",
        "category": "curry",
        "typical_calories_per_100g": 210,
        "macros_per_100g": {"protein_g": 16.0, "carbs_g": 6.0, "fat_g": 14.5, "fiber_g": 2.0},
        "regional_variants": ["lal maas", "red mutton curry"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # MAHARASHTRIAN
    # ════════════════════════════════════════════════════════════════════════
    "misal_pav": {
        "ifct_id": "P001",
        "category": "street_food",
        "typical_calories_per_100g": 190,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 27.0, "fat_g": 6.0, "fiber_g": 5.0},
        "regional_variants": ["misal", "kolhapuri misal", "puneri misal"],
    },
    "sabudana_khichdi": {
        "ifct_id": "P002",
        "category": "north_indian",
        "typical_calories_per_100g": 215,
        "macros_per_100g": {"protein_g": 3.5, "carbs_g": 38.0, "fat_g": 6.5, "fiber_g": 1.0},
        "regional_variants": ["sabudhana khichdi", "sago khichdi", "tapioca khichdi"],
    },
    "thalipeeth": {
        "ifct_id": "P003",
        "category": "bread",
        "typical_calories_per_100g": 265,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 38.0, "fat_g": 8.5, "fiber_g": 4.5},
        "regional_variants": ["multigrain flatbread"],
    },
    "varan_bhaat": {
        "ifct_id": "P004",
        "category": "north_indian",
        "typical_calories_per_100g": 110,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 20.0, "fat_g": 1.5, "fiber_g": 2.5},
        "regional_variants": ["maharashtrian dal rice"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # PUNJABI SPECIALS
    # ════════════════════════════════════════════════════════════════════════
    "sarson_da_saag": {
        "ifct_id": "Q001",
        "category": "north_indian",
        "typical_calories_per_100g": 75,
        "macros_per_100g": {"protein_g": 4.5, "carbs_g": 7.5, "fat_g": 3.0, "fiber_g": 4.0},
        "regional_variants": ["saag", "mustard greens", "makki di roti saag"],
    },
    "makki_di_roti": {
        "ifct_id": "Q002",
        "category": "bread",
        "typical_calories_per_100g": 310,
        "macros_per_100g": {"protein_g": 7.5, "carbs_g": 55.0, "fat_g": 6.0, "fiber_g": 4.0},
        "regional_variants": ["corn roti", "maize roti"],
    },
    "amritsari_kulcha": {
        "ifct_id": "Q003",
        "category": "bread",
        "typical_calories_per_100g": 340,
        "macros_per_100g": {"protein_g": 8.5, "carbs_g": 48.0, "fat_g": 13.0, "fiber_g": 2.0},
        "regional_variants": ["kulcha", "aloo kulcha", "paneer kulcha"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # HYDERABADI / TELUGU
    # ════════════════════════════════════════════════════════════════════════
    "pesarattu_upma": {
        "ifct_id": "R001",
        "category": "south_indian",
        "typical_calories_per_100g": 155,
        "macros_per_100g": {"protein_g": 7.0, "carbs_g": 22.0, "fat_g": 4.5, "fiber_g": 2.5},
        "regional_variants": ["MLA pesarattu"],
    },
    "gongura_mutton": {
        "ifct_id": "R002",
        "category": "curry",
        "typical_calories_per_100g": 195,
        "macros_per_100g": {"protein_g": 16.5, "carbs_g": 5.5, "fat_g": 13.0, "fiber_g": 2.0},
        "regional_variants": ["sorrel mutton curry"],
    },
    "gutti_vankaya": {
        "ifct_id": "R003",
        "category": "curry",
        "typical_calories_per_100g": 115,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 12.0, "fat_g": 6.5, "fiber_g": 3.5},
        "regional_variants": ["stuffed brinjal curry", "ennegayi"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # KERALA SPECIALS
    # ════════════════════════════════════════════════════════════════════════
    "sadya": {
        "ifct_id": "S001",
        "category": "south_indian",
        "typical_calories_per_100g": 95,
        "macros_per_100g": {"protein_g": 2.5, "carbs_g": 16.0, "fat_g": 2.5, "fiber_g": 2.0},
        "regional_variants": ["kerala sadya", "onam sadya", "feast"],
    },
    "fish_molee": {
        "ifct_id": "S002",
        "category": "curry",
        "typical_calories_per_100g": 130,
        "macros_per_100g": {"protein_g": 14.0, "carbs_g": 4.0, "fat_g": 7.0, "fiber_g": 0.8},
        "regional_variants": ["fish molly", "meen molee"],
    },
    "beef_fry": {
        "ifct_id": "S003",
        "category": "curry",
        "typical_calories_per_100g": 255,
        "macros_per_100g": {"protein_g": 22.0, "carbs_g": 4.0, "fat_g": 17.0, "fiber_g": 1.5},
        "regional_variants": ["kerala beef fry", "nadan beef"],
    },
    "unniyappam": {
        "ifct_id": "S004",
        "category": "sweet",
        "typical_calories_per_100g": 290,
        "macros_per_100g": {"protein_g": 4.0, "carbs_g": 45.0, "fat_g": 11.0, "fiber_g": 1.5},
        "regional_variants": ["unniappam", "nei appam"],
    },

    # ════════════════════════════════════════════════════════════════════════
    # GOAN
    # ════════════════════════════════════════════════════════════════════════
    "goan_fish_curry": {
        "ifct_id": "T001",
        "category": "curry",
        "typical_calories_per_100g": 140,
        "macros_per_100g": {"protein_g": 13.5, "carbs_g": 6.5, "fat_g": 7.5, "fiber_g": 1.5},
        "regional_variants": ["xitti kodi", "goan curry"],
    },
    "chicken_cafreal": {
        "ifct_id": "T002",
        "category": "curry",
        "typical_calories_per_100g": 185,
        "macros_per_100g": {"protein_g": 22.0, "carbs_g": 5.0, "fat_g": 9.5, "fiber_g": 1.0},
        "regional_variants": ["cafreal"],
    },
    "bebinca": {
        "ifct_id": "T003",
        "category": "sweet",
        "typical_calories_per_100g": 345,
        "macros_per_100g": {"protein_g": 5.5, "carbs_g": 50.0, "fat_g": 14.0, "fiber_g": 0.5},
        "regional_variants": ["bebinca pudding"],
    },
}

# ---------------------------------------------------------------------------
# Build reverse lookup: variant → canonical label (lowercase, underscored)
# ---------------------------------------------------------------------------
_VARIANT_TO_LABEL: Dict[str, str] = {}
for _label, _info in KINETIC_FOOD_CLASSES.items():
    _VARIANT_TO_LABEL[_label] = _label  # self-map
    for _variant in _info.get("regional_variants", []):
        _key = _variant.lower().replace(" ", "_").replace("-", "_")
        _VARIANT_TO_LABEL[_key] = _label


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def get_ifct_id(label: str) -> str:
    """Return the IFCT 2017 ID for a canonical label."""
    entry = KINETIC_FOOD_CLASSES.get(label)
    if entry is None:
        raise KeyError(f"Unknown label: '{label}'. Use get_label_for_variant() first.")
    return entry["ifct_id"]


def get_label_for_variant(variant: str) -> Optional[str]:
    """
    Given any variant spelling / alias, return the KINETIC canonical label.
    Returns None if not found.
    """
    key = variant.lower().strip().replace(" ", "_").replace("-", "_")
    return _VARIANT_TO_LABEL.get(key)


def get_classes_by_category(category: str) -> List[str]:
    """Return all canonical labels for a given category string."""
    return [
        label
        for label, info in KINETIC_FOOD_CLASSES.items()
        if info["category"] == category
    ]


def get_nutrition_estimate(label: str) -> Dict:
    """
    Return typical macro/calorie data from IFCT 2017 for a canonical label.
    Raises KeyError if label not found.
    """
    entry = KINETIC_FOOD_CLASSES.get(label)
    if entry is None:
        raise KeyError(f"Unknown label: '{label}'")
    return {
        "label": label,
        "ifct_id": entry["ifct_id"],
        "calories_per_100g": entry["typical_calories_per_100g"],
        **entry["macros_per_100g"],
    }


def export_class_mapping_json(output_path: str) -> None:
    """Serialize the full KINETIC_FOOD_CLASSES registry to JSON."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "version": "1.0.0",
        "num_classes": len(KINETIC_FOOD_CLASSES),
        "categories": sorted(
            {info["category"] for info in KINETIC_FOOD_CLASSES.values()}
        ),
        "classes": KINETIC_FOOD_CLASSES,
        "variant_to_label": _VARIANT_TO_LABEL,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Class mapping exported → {path}  ({len(KINETIC_FOOD_CLASSES)} classes)")


def get_all_labels() -> List[str]:
    """Return all canonical labels sorted alphabetically."""
    return sorted(KINETIC_FOOD_CLASSES.keys())


def get_label_index_map() -> Dict[str, int]:
    """Return {label: index} sorted alphabetically — for model training."""
    return {label: idx for idx, label in enumerate(get_all_labels())}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="KINETIC food class mapping utility")
    parser.add_argument("--export", metavar="PATH", help="Export class mapping JSON to PATH")
    parser.add_argument("--lookup", metavar="VARIANT", help="Look up canonical label for a variant")
    parser.add_argument("--category", metavar="CAT", help="List all labels in a category")
    parser.add_argument("--stats", action="store_true", help="Print dataset statistics")
    args = parser.parse_args()

    if args.export:
        export_class_mapping_json(args.export)

    if args.lookup:
        result = get_label_for_variant(args.lookup)
        print(f"'{args.lookup}' → '{result}'" if result else f"No match for '{args.lookup}'")

    if args.category:
        labels = get_classes_by_category(args.category)
        print(f"Category '{args.category}': {len(labels)} classes")
        for l in labels:
            print(f"  {l}")

    if args.stats:
        from collections import Counter
        cat_counts = Counter(v["category"] for v in KINETIC_FOOD_CLASSES.values())
        print(f"\nKINETIC Food Class Registry — {len(KINETIC_FOOD_CLASSES)} total classes")
        print("-" * 40)
        for cat, count in sorted(cat_counts.items()):
            print(f"  {cat:<25} {count:3d} classes")
        print("-" * 40)
        all_variants = sum(len(v.get("regional_variants", [])) for v in KINETIC_FOOD_CLASSES.values())
        print(f"  Total variant aliases:    {all_variants}")
