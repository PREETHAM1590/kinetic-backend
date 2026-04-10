"""
KINETIC Regional Nutrition Adjustment Prompts
Adjusts IFCT 2017 base values for regional preparation styles.
Version: 1.0
"""

REGIONAL_NUTRITION_PROMPT = """
You are a nutritionist expert in Indian regional cuisine and the IFCT 2017 database (National Institute of Nutrition, India).
Dish: {dish_name}
User location: {district}, {state}
Base IFCT 2017 values per 100g: calories={base_cal}, protein={base_prot}g, carbs={base_carbs}g, fat={base_fat}g, fiber={base_fiber}g

Adjust for local preparation style considering:
- Cooking oils commonly used in this region (e.g., coconut oil in Kerala, mustard oil in Bengal, ghee in Punjab)
- Spice levels typical of the region
- Standard local portion sizes
- Preparation method differences (e.g., more ghee in Punjabi style vs less in Tamil style)
- Common additions/accompaniments in this region

Return ONLY valid JSON (no markdown):
{{
  "calories_per_100g": 58,
  "protein_g": 2.0,
  "carbs_g": 11.0,
  "fat_g": 0.1,
  "fiber_g": 0.5,
  "sodium_mg": 142,
  "standard_portion_g": 150,
  "region_note": "Tirunelveli style uses more coconut oil, approximately +8% fat content vs IFCT base",
  "adjustment_factor": 1.08,
  "confidence": "high|medium|low",
  "data_source": "IFCT 2017 base with regional adjustment"
}}

Important: base your adjustment on real regional cooking practices.
If you are uncertain, use adjustment_factor=1.0 and confidence="low".
"""

PORTION_ESTIMATION_PROMPT = """
You are estimating food portion sizes from a photograph for the KINETIC fitness app.
Dish identified: {dish_name}
Region: {district}, {state}

Analyze the image and estimate the weight in grams of the food shown.
Consider: plate/bowl size, food density, serving norms in this region.

Return ONLY valid JSON:
{{
  "estimated_weight_g": 200,
  "confidence": "high|medium|low",
  "reference_used": "standard dinner plate, approximately 1 full serving",
  "min_estimate_g": 150,
  "max_estimate_g": 280
}}
"""
