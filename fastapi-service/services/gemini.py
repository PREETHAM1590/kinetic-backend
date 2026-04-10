import google.generativeai as genai
from PIL import Image
import io
import os
import json
import re


def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-1.5-flash")


async def analyze_food_image(image_bytes: bytes, region_hint: dict | None = None) -> dict:
    """Send image to Gemini, parse top 3 food labels."""
    model = get_gemini_client()
    state = region_hint.get("state", "India") if region_hint else "India"
    district = region_hint.get("district", "") if region_hint else ""

    prompt = f"""You are a food recognition expert specializing in Indian cuisine.
Analyze this image and identify the top 3 most likely foods.
Region context: {state}, {district}.
Return ONLY valid JSON (no markdown, no extra text): 
{{"results": [{{"label": "str", "confidence": 0.0, "region_adjusted_name": "str"}}]}}
Confidence values must sum to 1.0. Be specific (e.g. "Ghee Dosa" not just "Dosa")."""

    image = Image.open(io.BytesIO(image_bytes))
    response = model.generate_content([prompt, image])

    text = response.text.strip()
    text = re.sub(r'```json\s*', '', text)
    text = re.sub(r'```\s*', '', text)
    return json.loads(text)


async def analyze_treadmill_image(image_bytes: bytes) -> dict:
    """Extract treadmill metrics from display image."""
    model = get_gemini_client()

    prompt = """You are analyzing a treadmill display screen.
Extract the following metrics visible on the display.
Return ONLY valid JSON (no markdown, no extra text):
{"speed_kmh": 0.0, "incline_pct": 0.0, "duration_mins": 0.0, "confidence": "high|medium|low"}
Use null for any value not visible. confidence: "high" if all 3 metrics clear, "medium" if 2, "low" if 1."""

    image = Image.open(io.BytesIO(image_bytes))
    response = model.generate_content([prompt, image])

    text = response.text.strip()
    text = re.sub(r'```json\s*', '', text)
    text = re.sub(r'```\s*', '', text)
    return json.loads(text)
