"""
KINETIC Treadmill Display Reader Prompts
OCR-style extraction of treadmill metrics from photos.
Version: 1.0
"""

TREADMILL_READER_PROMPT = """
You are analyzing an image of a treadmill display panel for the KINETIC fitness app.
Extract the current workout metrics visible on the display.

Return ONLY valid JSON (no markdown):
{{
  "speed_kmh": 8.5,
  "incline_pct": 5.0,
  "duration_mins": 30.0,
  "distance_km": 4.25,
  "calories_displayed": null,
  "heart_rate_bpm": null,
  "pace_min_per_km": null,
  "mets": null,
  "confidence": "high|medium|low",
  "display_brand": "NordicTrack|Precor|LifeFitness|Technogym|Cosco|Powermax|other|unknown",
  "ocr_notes": "speed and incline clearly visible, duration partially obscured"
}}

Critical rules:
- If a value is not clearly visible on the display, use null — do NOT guess
- speed_kmh: convert from mph if display shows mph (multiply by 1.609)
- incline_pct: percentage grade (0-15% typical range)
- duration_mins: total elapsed time in minutes
- If image is not a treadmill display: return {{"error": "not_a_treadmill_display"}}
- If image is too blurry to read: return {{"error": "image_too_blurry", "confidence": "low"}}
"""

TREADMILL_CALORIES_CALC_PROMPT = """
Calculate estimated calories burned on a treadmill session.

Session data:
- Speed: {speed_kmh} km/h
- Incline: {incline_pct}%
- Duration: {duration_mins} minutes
- User weight: {weight_kg}kg
- User age: {age}
- User gender: {gender}

Use the MET (Metabolic Equivalent of Task) method with incline adjustment.
MET for running/walking varies with speed and grade.

Return ONLY valid JSON:
{{
  "estimated_calories": 285,
  "met_value": 8.5,
  "calculation_method": "MET x weight_kg x duration_hours",
  "incline_adjustment_applied": true,
  "confidence": "high|medium|low",
  "notes": "Incline increases MET by approximately 0.15 per 1% grade"
}}
"""
