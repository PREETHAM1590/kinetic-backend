"""
KINETIC Calorie AI — Gemini Vision Adapter
Wraps existing Gemini Vision API calls in the same interface as KineticFoodModel.
This allows HybridFoodRecognizer to treat both models identically.
Also handles fallback when custom model confidence is low (<0.4).
"""

import asyncio
import json
import logging
import re
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import io
from PIL import Image

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Label normalisation table  (Gemini free-text → KINETIC class labels)
# ─────────────────────────────────────────────────────────────────────────────

_GEMINI_TO_KINETIC: dict[str, str] = {
    # Dosa family
    "masala dosa":           "dosa_masala",
    "masala dose":           "dosa_masala",
    "dosa masala":           "dosa_masala",
    "plain dosa":            "dosa_plain",
    "dosa":                  "dosa_plain",
    "rava dosa":             "rava_dosa",
    "set dosa":              "set_dosa",
    "neer dosa":             "neer_dosa",
    "pesarattu":             "pesarattu",
    "uttapam":               "uttapam",
    "uttappa":               "uttapam",
    # Idli / vada
    "idli":                  "idli",
    "idly":                  "idli",
    "medu vada":             "medu_vada",
    "medhu vada":            "medu_vada",
    "vada":                  "medu_vada",
    "sambar vada":           "sambar_vada",
    # Rice dishes
    "sambar rice":           "sambar_rice",
    "curd rice":             "curd_rice",
    "tamarind rice":         "tamarind_rice",
    "lemon rice":            "lemon_rice",
    "biryani":               "biryani_chicken",
    "chicken biryani":       "biryani_chicken",
    "mutton biryani":        "biryani_mutton",
    "veg biryani":           "biryani_veg",
    "vegetable biryani":     "biryani_veg",
    "pulao":                 "pulao_veg",
    "fried rice":            "fried_rice",
    "jeera rice":            "jeera_rice",
    # Breads
    "roti":                  "roti",
    "chapati":               "roti",
    "chapathi":              "roti",
    "naan":                  "naan",
    "paratha":               "paratha_plain",
    "aloo paratha":          "paratha_aloo",
    "gobi paratha":          "paratha_gobi",
    "puri":                  "puri",
    "bhatura":               "bhatura",
    # Dal / curries
    "dal makhani":           "dal_makhani",
    "dal tadka":             "dal_tadka",
    "dal fry":               "dal_tadka",
    "chana masala":          "chana_masala",
    "rajma":                 "rajma",
    "palak paneer":          "palak_paneer",
    "paneer butter masala":  "paneer_butter_masala",
    "butter chicken":        "butter_chicken",
    "chicken tikka masala":  "chicken_tikka_masala",
    "sambar":                "sambar",
    # Snacks / street food
    "vada pav":              "vada_pav",
    "pav bhaji":             "pav_bhaji",
    "pani puri":             "pani_puri",
    "gol gappa":             "pani_puri",
    "bhel puri":             "bhel_puri",
    "sev puri":              "sev_puri",
    "samosa":                "samosa",
    "kachori":               "kachori",
    "poha":                  "poha",
    "upma":                  "upma",
    "rava upma":             "upma",
    "aloo tikki":            "aloo_tikki",
    # South Indian extras
    "rasam":                 "rasam",
    "kootu":                 "kootu",
    "aviyal":                "aviyal",
    "thoran":                "thoran",
    "appam":                 "appam",
    "puttu":                 "puttu",
    "kadala curry":          "kadala_curry",
    # Desserts
    "gulab jamun":           "gulab_jamun",
    "rasgulla":              "rasgulla",
    "kheer":                 "kheer",
    "payasam":               "payasam",
    "halwa":                 "halwa",
    "jalebi":                "jalebi",
    "ladoo":                 "ladoo",
    # Beverages
    "chai":                  "chai",
    "lassi":                 "lassi",
    "buttermilk":            "buttermilk",
    "masala chai":           "chai",
}


def normalize_gemini_label(raw_label: str) -> str:
    """
    Map Gemini's free-text food name to a KINETIC canonical class label.
    Strategy: exact match → stripped/lowercased match → fuzzy word-overlap.
    Returns the canonical label or a slugified fallback.
    """
    cleaned = raw_label.strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)

    # 1. Exact match
    if cleaned in _GEMINI_TO_KINETIC:
        return _GEMINI_TO_KINETIC[cleaned]

    # 2. Remove filler words and retry
    filler = re.compile(r"\b(indian|fresh|homemade|traditional|spicy|with|and|the|a|an)\b")
    simplified = filler.sub("", cleaned).strip()
    simplified = re.sub(r"\s+", " ", simplified)
    if simplified in _GEMINI_TO_KINETIC:
        return _GEMINI_TO_KINETIC[simplified]

    # 3. Word-overlap scoring
    cleaned_words = set(cleaned.split())
    best_label, best_score = None, 0
    for key, label in _GEMINI_TO_KINETIC.items():
        key_words = set(key.split())
        overlap   = len(cleaned_words & key_words) / max(len(key_words), 1)
        if overlap > best_score:
            best_score, best_label = overlap, label
    if best_score >= 0.5 and best_label:
        logger.debug("Fuzzy label match: '%s' → '%s' (score=%.2f)", raw_label, best_label, best_score)
        return best_label

    # 4. Slugify as unknown label
    slug = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    logger.warning("Unknown Gemini label '%s' → '%s'", raw_label, slug)
    return slug


# ─────────────────────────────────────────────────────────────────────────────
# Prediction parser
# ─────────────────────────────────────────────────────────────────────────────

# Inline import to avoid circular dependency
from fastapi_integration.model_inference import FoodPrediction  # noqa: E402


def safe_parse_gemini_json(text: str) -> dict:
    """Robustly parse a single JSON object from Gemini output, handling markdown fences."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    raise ValueError(f"Could not parse Gemini response as JSON: {text[:200]}")


def parse_gemini_response(response_text: str) -> list[FoodPrediction]:
    """
    Parse Gemini Vision API text output into FoodPrediction list.

    Gemini returns either:
      (a) JSON array: [{"food": "Masala Dosa", "confidence": 0.87, "calories_per_100g": 133}, ...]
      (b) Markdown / prose with food names and optional confidence values

    This parser handles both formats and falls back gracefully.
    """
    response_text = response_text.strip()
    predictions: list[FoodPrediction] = []

    # ── Try JSON parse first ─────────────────────────────────────────────────
    # Handle markdown-fenced arrays before raw array search
    md_array_match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', response_text, re.DOTALL)
    json_match = md_array_match or re.search(r"\[.*?\]", response_text, re.DOTALL)
    raw_array_text = md_array_match.group(1) if md_array_match else (json_match.group() if json_match else None)
    if raw_array_text:
        try:
            items: list[dict] = json.loads(raw_array_text)
            for rank, item in enumerate(items[:5]):
                raw_name = (
                    item.get("food")
                    or item.get("name")
                    or item.get("label")
                    or item.get("food_item")
                    or ""
                )
                if not raw_name:
                    continue
                label       = normalize_gemini_label(raw_name)
                confidence  = float(item.get("confidence", 0.85 - rank * 0.10))
                confidence  = max(0.0, min(1.0, confidence))
                cal         = float(item.get("calories_per_100g", item.get("calories", 0.0)))
                predictions.append(
                    FoodPrediction(
                        label=label,
                        confidence=confidence,
                        region_adjusted_name=raw_name.title(),
                        ifct_id="",
                        typical_calories_per_100g=cal,
                    )
                )
            if predictions:
                return _normalise_confidences(predictions)
        except json.JSONDecodeError:
            pass

    # ── Prose / markdown fallback ────────────────────────────────────────────
    lines = [l.strip() for l in response_text.splitlines() if l.strip()]
    conf_pattern  = re.compile(r"(\d+(?:\.\d+)?)\s*%")
    food_pattern  = re.compile(r"[-*•]?\s*(.+?)(?:\s*[-–:]\s*.*)?$")

    base_conf = 0.85
    for line in lines[:5]:
        if not any(c.isalpha() for c in line):
            continue
        m_conf = conf_pattern.search(line)
        if m_conf:
            confidence = float(m_conf.group(1)) / 100.0
        else:
            confidence = base_conf
            base_conf -= 0.12
        m_food = food_pattern.match(line)
        raw    = m_food.group(1) if m_food else line
        raw    = re.sub(r"\(.*?\)", "", raw).strip()
        if not raw:
            continue
        label = normalize_gemini_label(raw)
        predictions.append(
            FoodPrediction(
                label=label,
                confidence=max(0.0, min(1.0, confidence)),
                region_adjusted_name=raw.title(),
                ifct_id="",
                typical_calories_per_100g=0.0,
            )
        )

    return _normalise_confidences(predictions[:5]) if predictions else []


def _normalise_confidences(preds: list[FoodPrediction]) -> list[FoodPrediction]:
    """Ensure confidence values sum to ≤ 1.0 (scale if over)."""
    total = sum(p.confidence for p in preds)
    if total > 1.0:
        preds = [
            FoodPrediction(
                label=p.label,
                confidence=p.confidence / total,
                region_adjusted_name=p.region_adjusted_name,
                ifct_id=p.ifct_id,
                typical_calories_per_100g=p.typical_calories_per_100g,
            )
            for p in preds
        ]
    return sorted(preds, key=lambda p: p.confidence, reverse=True)


# ─────────────────────────────────────────────────────────────────────────────
# Rate limiter
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class _WindowBucket:
    """One minute-level token bucket."""
    ts_minute: int       # Unix timestamp floored to minute
    count: int = 0


class GeminiRateLimiter:
    """
    Sliding-window rate limiter for Gemini Vision API.

    Limits:
      - per_minute:  max calls per 60-second rolling window
      - per_day:     max calls per calendar day (UTC)
      - cost_budget: max estimated USD spend per day

    Cost estimate: $0.001 per image (Gemini 1.5 Flash pricing approx.)
    """

    COST_PER_CALL_USD = 0.001

    def __init__(
        self,
        per_minute: int = 60,
        per_day: int = 5_000,
        daily_budget_usd: float = 10.0,
    ) -> None:
        self._per_minute      = per_minute
        self._per_day         = per_day
        self._daily_budget    = daily_budget_usd
        self._minute_window: deque[float] = deque()   # timestamps
        self._day_count       = 0
        self._day_ts          = self._today_epoch()
        self._total_calls     = 0
        self._rejected_calls  = 0

    @staticmethod
    def _today_epoch() -> int:
        import datetime
        today = datetime.datetime.utcnow().date()
        return int(time.mktime(today.timetuple()))

    def _reset_day_if_needed(self) -> None:
        now_day = self._today_epoch()
        if now_day > self._day_ts:
            self._day_count = 0
            self._day_ts    = now_day

    def check_and_consume(self) -> tuple[bool, str]:
        """
        Returns (allowed: bool, reason: str).
        Call before each Gemini API request.
        """
        now = time.time()
        self._reset_day_if_needed()

        # Purge minute window entries older than 60s
        while self._minute_window and now - self._minute_window[0] > 60:
            self._minute_window.popleft()

        minute_count = len(self._minute_window)
        if minute_count >= self._per_minute:
            self._rejected_calls += 1
            return False, f"rate_limit_per_minute ({minute_count}/{self._per_minute})"

        if self._day_count >= self._per_day:
            self._rejected_calls += 1
            return False, f"rate_limit_per_day ({self._day_count}/{self._per_day})"

        estimated_spend = self._day_count * self.COST_PER_CALL_USD
        if estimated_spend >= self._daily_budget:
            self._rejected_calls += 1
            return False, f"budget_exceeded (${estimated_spend:.2f} >= ${self._daily_budget:.2f})"

        self._minute_window.append(now)
        self._day_count  += 1
        self._total_calls += 1
        return True, "ok"

    def get_stats(self) -> dict:
        return {
            "total_calls":      self._total_calls,
            "rejected_calls":   self._rejected_calls,
            "day_count":        self._day_count,
            "minute_count":     len(self._minute_window),
            "estimated_cost_usd": round(self._day_count * self.COST_PER_CALL_USD, 4),
            "per_minute_limit": self._per_minute,
            "per_day_limit":    self._per_day,
            "daily_budget_usd": self._daily_budget,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Gemini Vision Adapter
# ─────────────────────────────────────────────────────────────────────────────

class GeminiVisionAdapter:
    """
    Wraps the Gemini Vision API with the same async predict() interface
    as KineticFoodModel, so HybridFoodRecognizer can use both interchangeably.

    Accepts either a google.generativeai client or any object with a
    generate_content_async(contents) method.

    Usage:
        import google.generativeai as genai
        genai.configure(api_key="YOUR_KEY")
        model = genai.GenerativeModel("gemini-1.5-flash")
        adapter = GeminiVisionAdapter(gemini_model=model)
    """

    # Prompt instructing Gemini to return structured JSON
    _PROMPT = (
        "Identify all food items visible in this image. "
        "Return ONLY a JSON array (no markdown, no prose) with up to 5 items. "
        'Each item: {"food": "<name>", "confidence": <0-1>, "calories_per_100g": <number>}. '
        "Use Indian regional names where applicable. "
        "Order by confidence descending."
    )

    def __init__(
        self,
        gemini_model,
        rate_limiter: Optional[GeminiRateLimiter] = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._model         = gemini_model
        self._rate_limiter  = rate_limiter or GeminiRateLimiter()
        self._timeout       = timeout_seconds
        self._call_count    = 0
        self._error_count   = 0
        self._latencies: deque[float] = deque(maxlen=200)

    async def predict(
        self,
        image: Image.Image,
        top_k: int = 3,
    ) -> list[FoodPrediction]:
        """
        Run Gemini Vision inference.  Returns list[FoodPrediction].
        Raises RuntimeError if rate-limited or Gemini fails.
        """
        allowed, reason = self._rate_limiter.check_and_consume()
        if not allowed:
            raise RuntimeError(f"Gemini rate limit: {reason}")

        # Convert PIL image to bytes for Gemini SDK
        buf = io.BytesIO()
        fmt = image.format or "JPEG"
        image.save(buf, format=fmt)
        image_bytes = buf.getvalue()

        t0 = time.perf_counter()
        try:
            response = await asyncio.wait_for(
                self._call_gemini(image_bytes, fmt),
                timeout=self._timeout,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000
            self._latencies.append(elapsed_ms)
            self._call_count += 1

            predictions = parse_gemini_response(response)
            logger.debug(
                "Gemini predict: top=%s conf=%.3f latency=%.1fms",
                predictions[0].label if predictions else "—",
                predictions[0].confidence if predictions else 0,
                elapsed_ms,
            )
            return predictions[:top_k]

        except asyncio.TimeoutError:
            self._error_count += 1
            raise RuntimeError(f"Gemini timed out after {self._timeout}s")
        except Exception as exc:
            self._error_count += 1
            logger.error("Gemini API error: %s", exc)
            raise RuntimeError(f"Gemini API error: {exc}") from exc

    async def _call_gemini(self, image_bytes: bytes, fmt: str) -> str:
        """Low-level async call to Gemini Vision API."""
        import google.generativeai as genai  # imported lazily to keep optional dep
        mime = f"image/{fmt.lower()}"
        contents = [
            {"mime_type": mime, "data": image_bytes},
            self._PROMPT,
        ]
        response = await self._model.generate_content_async(contents)
        return response.text

    def get_stats(self) -> dict:
        latencies = list(self._latencies)
        import numpy as np
        arr = np.array(latencies, dtype=np.float32) if latencies else None
        return {
            "total_calls":    self._call_count,
            "error_count":    self._error_count,
            "error_rate":     self._error_count / max(self._call_count, 1),
            "avg_latency_ms": float(np.mean(arr)) if arr is not None else None,
            "p95_latency_ms": float(np.percentile(arr, 95)) if arr is not None else None,
            "rate_limiter":   self._rate_limiter.get_stats(),
        }
