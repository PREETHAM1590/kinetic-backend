import google.generativeai as genai
from PIL import Image
import io
import os
import json
import re
import logging

logger = logging.getLogger(__name__)

_FOOD_PROMPT_TEMPLATE = """\
You are an expert Indian food nutritionist and dietitian.
Analyze this food image and identify the top 3 most likely Indian dishes.
Region context: {state}{district_part}.

For EACH dish return:
- label: canonical snake_case name (e.g. "dosa_masala", "butter_chicken", "biryani_chicken")
- confidence: 0.0-1.0 (must sum to ~1.0 across all results)
- region_adjusted_name: human-friendly local name for the dish in {state}
- portion_g: estimated weight in grams of the visible serving (e.g. 200 for a plate of rice, 100 for one dosa, 50 for one roti)
- calories_per_100g: estimated kcal per 100 g based on standard recipe

Handle combo/thali plates: list EACH component separately as its own result entry.
WebP, JPEG and PNG images are all valid - process the image regardless of format.

Return ONLY valid JSON - absolutely no markdown fences, no explanatory text, nothing outside the JSON.
Schema (do not deviate):
{{
  "results": [
    {{
      "label": "string",
      "confidence": 0.95,
      "region_adjusted_name": "string",
      "portion_g": 150,
      "calories_per_100g": 133
    }}
  ]
}}
"""


def _get_model() -> genai.GenerativeModel:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-2.0-flash")


def _parse_json_response(text: str) -> dict:
    """
    Robustly extract JSON from Gemini response.
    Handles: markdown fences, leading/trailing prose, JSON embedded in text.
    """
    text = text.strip()
    text = re.sub(r"```json\s*", "", text)
    text = re.sub(r"```\s*", "", text)
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    logger.warning("Gemini returned non-JSON response; using empty result. Raw: %s", text[:300])
    return {"results": []}


async def analyze_food_image(image_bytes: bytes, region_hint: dict | None = None) -> dict:
    """
    Send image to Gemini Vision. Returns top-3 food candidates with
    portion_g and calories_per_100g estimates.
    """
    model = _get_model()
    state = region_hint.get("state", "India") if region_hint else "India"
    district = region_hint.get("district", "") if region_hint else ""
    district_part = f", {district}" if district else ""

    prompt = _FOOD_PROMPT_TEMPLATE.format(
        state=state,
        district_part=district_part,
    )

    image = Image.open(io.BytesIO(image_bytes))
    response = model.generate_content([prompt, image])
    return _parse_json_response(response.text)


async def analyze_treadmill_image(image_bytes: bytes) -> dict:
    """Extract treadmill metrics from display image."""
    model = _get_model()

    prompt = """\
You are analyzing a treadmill display screen.
Extract the following metrics visible on the display.
Return ONLY valid JSON (no markdown, no extra text):
{"speed_kmh": 0.0, "incline_pct": 0.0, "duration_mins": 0.0, "confidence": "high|medium|low"}
Use null for any value not visible. confidence: "high" if all 3 metrics clear, "medium" if 2, "low" if 1."""

    image = Image.open(io.BytesIO(image_bytes))
    response = model.generate_content([prompt, image])
    return _parse_json_response(response.text)
