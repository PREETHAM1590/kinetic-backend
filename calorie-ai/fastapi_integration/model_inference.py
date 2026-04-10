"""
KINETIC Calorie AI — ONNX Runtime Inference
Drop-in replacement for Gemini Vision in FastAPI /scan endpoint.
Same response contract — Android client never changes.

Response format (matches existing /scan endpoint):
[
  {"label": "dosa_masala", "confidence": 0.87, "region_adjusted_name": "Masala Dosa"},
  {"label": "dosa_plain", "confidence": 0.08, "region_adjusted_name": "Plain Dosa"},
  {"label": "uttapam", "confidence": 0.03, "region_adjusted_name": "Uttapam"}
]
"""

import json
import logging
import random
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import io
import numpy as np
import onnxruntime as ort
from PIL import Image

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# ImageNet normalization constants
# ─────────────────────────────────────────────────────────────────────────────
_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_IMAGENET_STD  = np.array([0.229, 0.224, 0.225], dtype=np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# Utility functions
# ─────────────────────────────────────────────────────────────────────────────

def softmax(x: np.ndarray) -> np.ndarray:
    """Numerically stable softmax."""
    shifted = x - np.max(x, axis=-1, keepdims=True)
    exp_x = np.exp(shifted)
    return exp_x / np.sum(exp_x, axis=-1, keepdims=True)


def preprocess_for_kinetic(image: Image.Image, size: int = 224) -> np.ndarray:
    """
    Resize, center-crop, normalize with ImageNet stats.
    Returns float32 array of shape (1, 3, H, W) — NCHW for ONNX.
    """
    # Ensure RGB
    if image.mode != "RGB":
        image = image.convert("RGB")

    # Resize keeping aspect ratio so shorter side == size
    w, h = image.size
    scale = size / min(w, h)
    new_w, new_h = int(round(w * scale)), int(round(h * scale))
    image = image.resize((new_w, new_h), Image.BILINEAR)

    # Center crop
    left  = (new_w - size) // 2
    top   = (new_h - size) // 2
    image = image.crop((left, top, left + size, top + size))

    # HWC → float32 in [0,1]
    arr = np.array(image, dtype=np.float32) / 255.0

    # Normalize
    arr = (arr - _IMAGENET_MEAN) / _IMAGENET_STD

    # HWC → CHW → NCHW
    arr = arr.transpose(2, 0, 1)
    arr = np.expand_dims(arr, axis=0)
    return arr


def load_class_mapping(path: str | Path) -> dict[int, dict]:
    """
    Load class mapping JSON.
    Expected format:
    {
      "0": {"label": "dosa_masala", "region_adjusted_name": "Masala Dosa",
            "ifct_id": "C001", "typical_calories_per_100g": 133.0},
      ...
    }
    Returns dict keyed by int class index.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Class mapping not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        raw: dict[str, dict] = json.load(f)
    return {int(k): v for k, v in raw.items()}


def format_response(predictions: list["FoodPrediction"]) -> list[dict]:
    """
    Convert FoodPrediction list to the /scan API contract dict list.
    Android client consumes this shape exactly.
    """
    return [
        {
            "label":                  p.label,
            "confidence":             round(float(p.confidence), 4),
            "region_adjusted_name":   p.region_adjusted_name,
            "ifct_id":                p.ifct_id,
            "typical_calories_per_100g": p.typical_calories_per_100g,
        }
        for p in predictions
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Region adjuster
# ─────────────────────────────────────────────────────────────────────────────

_REGION_OVERRIDES: dict[str, dict[str, str]] = {
    # label → {region: display_name}
    "dosa_masala": {
        "south":  "Masala Dosa",
        "north":  "Masala Dosa (South Indian)",
        "west":   "Masala Dosa",
    },
    "idli": {
        "south":  "Idli",
        "north":  "Idli (South Indian)",
        "west":   "Idli",
    },
    "poha": {
        "south":  "Flattened Rice (Aval)",
        "north":  "Poha",
        "west":   "Kanda Poha",
    },
    "vada_pav": {
        "south":  "Vada Pav",
        "north":  "Vada Pav",
        "west":   "Vada Pav",
    },
    "dal_makhani": {
        "south":  "Dal Makhani",
        "north":  "Dal Makhani",
        "west":   "Dal Makhani",
    },
    "pav_bhaji": {
        "south":  "Pav Bhaji",
        "north":  "Pav Bhaji",
        "west":   "Mumbai Pav Bhaji",
    },
    "sambar": {
        "south":  "Sambar",
        "north":  "Sambar",
        "west":   "Sambar",
    },
    "biryani_chicken": {
        "south":  "Hyderabadi Chicken Biryani",
        "north":  "Chicken Biryani",
        "west":   "Chicken Biryani",
    },
    "roti": {
        "south":  "Chapati",
        "north":  "Roti",
        "west":   "Chapati",
    },
    "upma": {
        "south":  "Upma",
        "north":  "Upma",
        "west":   "Upma",
    },
}


class RegionAdjuster:
    """
    Adjusts display names of food items based on user region.
    Falls back to the default label name if no override exists.
    """

    VALID_REGIONS = {"south", "north", "west", "east", "default"}

    def __init__(self, region: str = "south"):
        self.region = region if region in self.VALID_REGIONS else "south"

    def adjust(self, label: str, default_name: str) -> str:
        overrides = _REGION_OVERRIDES.get(label, {})
        return overrides.get(self.region, default_name)

    def adjust_predictions(self, predictions: list["FoodPrediction"]) -> list["FoodPrediction"]:
        adjusted = []
        for p in predictions:
            adjusted_name = self.adjust(p.label, p.region_adjusted_name)
            adjusted.append(
                FoodPrediction(
                    label=p.label,
                    confidence=p.confidence,
                    region_adjusted_name=adjusted_name,
                    ifct_id=p.ifct_id,
                    typical_calories_per_100g=p.typical_calories_per_100g,
                )
            )
        return adjusted


# ─────────────────────────────────────────────────────────────────────────────
# Core dataclass
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class FoodPrediction:
    label: str
    confidence: float
    region_adjusted_name: str
    ifct_id: str
    typical_calories_per_100g: float


# ─────────────────────────────────────────────────────────────────────────────
# Main inference class
# ─────────────────────────────────────────────────────────────────────────────

class KineticFoodModel:
    """
    ONNX Runtime inference for KINETIC food recognition.
    Wraps an EfficientNet / MobileNetV3 ONNX export trained on Indian food dataset.
    """

    def __init__(
        self,
        model_path: str | Path,
        class_mapping_path: str | Path,
        input_size: int = 224,
        providers: Optional[list[str]] = None,
        inter_op_threads: int = 2,
        intra_op_threads: int = 4,
    ) -> None:
        self.model_path        = Path(model_path)
        self.class_mapping_path = Path(class_mapping_path)
        self.input_size        = input_size

        if not self.model_path.exists():
            raise FileNotFoundError(f"ONNX model not found: {self.model_path}")

        # Session options
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = inter_op_threads
        opts.intra_op_num_threads = intra_op_threads
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        _providers = providers or ["CUDAExecutionProvider", "CPUExecutionProvider"]
        self.session = ort.InferenceSession(
            str(self.model_path), sess_options=opts, providers=_providers
        )

        self.input_name  = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

        self.class_map: dict[int, dict] = load_class_mapping(self.class_mapping_path)
        self.num_classes = len(self.class_map)
        self._version = self._read_model_version()

        logger.info(
            "KineticFoodModel loaded | classes=%d | providers=%s | version=%s",
            self.num_classes, self.session.get_providers(), self._version,
        )

    # ── helpers ───────────────────────────────────────────────────────────────

    def _read_model_version(self) -> str:
        """Read model metadata tag if present, else derive from file mtime."""
        try:
            meta = self.session.get_modelmeta()
            return meta.custom_metadata_map.get("version", "1.0.0")
        except Exception:
            mtime = int(self.model_path.stat().st_mtime)
            return f"1.0.0-mtime{mtime}"

    # ── public API ────────────────────────────────────────────────────────────

    def preprocess(self, image: Image.Image) -> np.ndarray:
        """Return NCHW float32 tensor ready for the ONNX session."""
        return preprocess_for_kinetic(image, size=self.input_size)

    def predict(self, image: Image.Image, top_k: int = 3) -> list[FoodPrediction]:
        """
        Run inference on a PIL Image.
        Returns top_k FoodPrediction objects sorted by confidence descending.
        """
        tensor = self.preprocess(image)
        t0     = time.perf_counter()
        logits = self.session.run([self.output_name], {self.input_name: tensor})[0]  # (1, C)
        elapsed_ms = (time.perf_counter() - t0) * 1000

        probs    = softmax(logits[0])                         # (C,)
        top_idxs = np.argsort(probs)[::-1][:top_k]

        results: list[FoodPrediction] = []
        for idx in top_idxs:
            cls_info = self.class_map.get(int(idx), {})
            results.append(
                FoodPrediction(
                    label=cls_info.get("label", f"class_{idx}"),
                    confidence=float(probs[idx]),
                    region_adjusted_name=cls_info.get("region_adjusted_name", f"Food {idx}"),
                    ifct_id=cls_info.get("ifct_id", ""),
                    typical_calories_per_100g=float(cls_info.get("typical_calories_per_100g", 0.0)),
                )
            )

        logger.debug("predict: top=%s conf=%.3f latency=%.1fms",
                     results[0].label if results else "—", results[0].confidence if results else 0, elapsed_ms)
        return results

    def predict_from_bytes(self, image_bytes: bytes, top_k: int = 3) -> list[FoodPrediction]:
        """Convenience wrapper — accepts raw image bytes (JPEG / PNG / WebP)."""
        image = Image.open(io.BytesIO(image_bytes))
        return self.predict(image, top_k=top_k)

    @property
    def version(self) -> str:
        return self._version


# ─────────────────────────────────────────────────────────────────────────────
# Health checker
# ─────────────────────────────────────────────────────────────────────────────

class ModelHealthChecker:
    """
    Monitors ONNX model availability and inference performance.
    Keeps a rolling window of latencies for p50/p95/p99 stats.
    """

    def __init__(self, model: KineticFoodModel, window: int = 200) -> None:
        self.model   = model
        self._window = window
        self._latencies: deque[float] = deque(maxlen=window)  # ms
        self._error_count = 0
        self._total_count = 0

    def record(self, latency_ms: float, error: bool = False) -> None:
        self._total_count += 1
        if error:
            self._error_count += 1
        else:
            self._latencies.append(latency_ms)

    def check_model_loaded(self) -> bool:
        try:
            return self.model.session is not None
        except Exception:
            return False

    def get_inference_stats(self) -> dict:
        if not self._latencies:
            return {"avg_ms": None, "p95_ms": None, "p99_ms": None, "samples": 0}
        arr = np.array(self._latencies, dtype=np.float32)
        return {
            "avg_ms":     float(np.mean(arr)),
            "p50_ms":     float(np.percentile(arr, 50)),
            "p95_ms":     float(np.percentile(arr, 95)),
            "p99_ms":     float(np.percentile(arr, 99)),
            "samples":    len(arr),
            "error_rate": self._error_count / max(self._total_count, 1),
        }

    def health_check(self) -> dict:
        loaded = self.check_model_loaded()
        stats  = self.get_inference_stats()
        status = "healthy"
        if not loaded:
            status = "model_not_loaded"
        elif stats["p95_ms"] is not None and stats["p95_ms"] > 2000:
            status = "degraded"  # p95 > 2s is a warning
        return {
            "status":         status,
            "model_loaded":   loaded,
            "model_version":  self.model.version if loaded else None,
            "inference_stats": stats,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Hybrid A/B recognizer
# ─────────────────────────────────────────────────────────────────────────────

class HybridFoodRecognizer:
    """
    A/B testing wrapper that routes between Gemini Vision and custom ONNX model.

    Gradual rollout: start at custom_model_pct=0.0 (all Gemini) and ramp to 1.0
    as the model quality is validated.  When A/B testing is active (0 < pct < 1)
    both predictions are captured and compared for offline analysis.

    Thread-safe for async FastAPI usage (no shared mutable state per request).
    """

    def __init__(
        self,
        kinetic_model: KineticFoodModel,
        gemini_client=None,
        custom_model_pct: float = 0.0,
    ) -> None:
        if not 0.0 <= custom_model_pct <= 1.0:
            raise ValueError("custom_model_pct must be in [0.0, 1.0]")

        self.kinetic_model   = kinetic_model
        self.gemini_client   = gemini_client
        self._pct            = custom_model_pct

        # Metrics counters
        self._custom_count   = 0
        self._gemini_count   = 0
        self._ab_comparisons: list[dict] = []   # kept in-memory (bounded)
        self._MAX_AB_RECORDS = 500

    # ── routing ───────────────────────────────────────────────────────────────

    def _use_custom(self) -> bool:
        return random.random() < self._pct

    async def recognize(
        self,
        image: Image.Image,
        region_hint: str = "india",
    ) -> list[dict]:
        """
        Main entry point. Returns list[dict] matching /scan API contract.
        Falls back to Gemini if:
          - custom model top-1 confidence < 0.40
          - custom model raises an exception
        """
        adjuster = RegionAdjuster(_map_region_hint(region_hint))
        ab_mode  = 0.0 < self._pct < 1.0

        if self._use_custom():
            self._custom_count += 1
            try:
                preds = self._run_custom(image, adjuster)
            except Exception as e:
                logger.warning("Custom model failed, falling back to Gemini: %s", e)
                if self.gemini_client is not None:
                    preds_gemini = await self._run_gemini(image, adjuster)
                    return format_response(preds_gemini)
                raise

            # Confidence gate — low-confidence results route to Gemini fallback
            if preds and preds[0].confidence < 0.40 and self.gemini_client is not None:
                logger.info("Low confidence (%.2f) — falling back to Gemini", preds[0].confidence)
                try:
                    gemini_preds = await self._run_gemini(image, adjuster)
                    if ab_mode:
                        self._record_ab(preds, gemini_preds, "custom_low_conf_fallback")
                    return format_response(gemini_preds)
                except Exception as e:
                    logger.warning("Gemini fallback failed: %s — using custom result", e)

            if ab_mode and self.gemini_client is not None:
                try:
                    gemini_preds = await self._run_gemini(image, adjuster)
                    self._record_ab(preds, gemini_preds, "ab_test")
                except Exception as e:
                    logger.debug("A/B Gemini call failed: %s", e)

            return format_response(preds)

        else:
            self._gemini_count += 1
            if self.gemini_client is None:
                # Gemini not configured — fall through to custom
                logger.warning("Gemini client not configured; using custom model")
                preds = self._run_custom(image, adjuster)
                return format_response(preds)

            try:
                preds = await self._run_gemini(image, adjuster)
                return format_response(preds)
            except Exception as e:
                logger.error("Gemini failed (%s) — emergency fallback to custom model", e)
                preds = self._run_custom(image, adjuster)
                return format_response(preds)

    def _run_custom(
        self, image: Image.Image, adjuster: RegionAdjuster
    ) -> list[FoodPrediction]:
        preds = self.kinetic_model.predict(image, top_k=3)
        return adjuster.adjust_predictions(preds)

    async def _run_gemini(
        self, image: Image.Image, adjuster: RegionAdjuster
    ) -> list[FoodPrediction]:
        """Delegate to gemini_client which exposes same predict() interface."""
        preds = await self.gemini_client.predict(image, top_k=3)
        return adjuster.adjust_predictions(preds)

    def _record_ab(
        self,
        custom: list[FoodPrediction],
        gemini: list[FoodPrediction],
        reason: str,
    ) -> None:
        if len(self._ab_comparisons) >= self._MAX_AB_RECORDS:
            self._ab_comparisons.pop(0)
        entry = {
            "ts":            time.time(),
            "reason":        reason,
            "custom_top1":   custom[0].label  if custom else None,
            "gemini_top1":   gemini[0].label  if gemini else None,
            "custom_conf":   custom[0].confidence if custom else None,
            "gemini_conf":   gemini[0].confidence if gemini else None,
            "agreement":     (custom[0].label == gemini[0].label) if (custom and gemini) else None,
        }
        self._ab_comparisons.append(entry)

    # ── controls ──────────────────────────────────────────────────────────────

    def set_rollout_percentage(self, pct: float) -> None:
        if not 0.0 <= pct <= 1.0:
            raise ValueError("pct must be in [0.0, 1.0]")
        self._pct = pct
        logger.info("Custom model rollout set to %.0f%%", pct * 100)

    def get_metrics(self) -> dict:
        total = self._custom_count + self._gemini_count
        agreement_rate = None
        if self._ab_comparisons:
            agreements = [r["agreement"] for r in self._ab_comparisons if r["agreement"] is not None]
            agreement_rate = sum(agreements) / len(agreements) if agreements else None

        return {
            "custom_requests":   self._custom_count,
            "gemini_requests":   self._gemini_count,
            "total_requests":    total,
            "custom_pct_actual": self._custom_count / max(total, 1),
            "target_pct":        self._pct,
            "ab_agreement_rate": agreement_rate,
            "ab_samples":        len(self._ab_comparisons),
        }


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _map_region_hint(hint: str) -> str:
    """Normalize varied region hints to internal region keys."""
    hint = hint.lower().strip()
    mapping = {
        "south india":    "south",
        "south":          "south",
        "kerala":         "south",
        "tamil":          "south",
        "karnataka":      "south",
        "andhra":         "south",
        "telangana":      "south",
        "north india":    "north",
        "north":          "north",
        "delhi":          "north",
        "punjab":         "north",
        "uttar pradesh":  "north",
        "west india":     "west",
        "west":           "west",
        "maharashtra":    "west",
        "mumbai":         "west",
        "gujarat":        "west",
        "india":          "south",   # default for generic "india"
    }
    return mapping.get(hint, "south")
