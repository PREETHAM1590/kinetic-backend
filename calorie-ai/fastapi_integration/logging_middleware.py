"""
KINETIC Calorie AI — Inference Logging & Privacy
Logs model predictions (NOT images) for monitoring and improvement.
Ensures user images are NOT stored — only metadata.

Privacy rules:
- Images deleted immediately after inference
- Only label + confidence + timestamp + region stored
- User ID hashed before logging
- GDPR / Indian IT Act 2000 (Amended 2008) compliant
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Privacy helpers
# ─────────────────────────────────────────────────────────────────────────────

def anonymize_user_id(user_id: str) -> str:
    """
    One-way SHA-256 hash of the user ID.
    The same user_id always produces the same hash, enabling per-user
    correction tracking without storing PII.
    """
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# Dataclasses
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class TopPrediction:
    label: str
    confidence: float
    region_adjusted_name: str


@dataclass
class PredictionLog:
    """
    Immutable record of a single inference event.
    Does NOT contain: image bytes, raw image path, or user PII.
    """
    timestamp_utc: str              # ISO-8601
    model_version: str
    top_predictions: list[TopPrediction]
    inference_ms: float
    user_region: str
    request_id: str                 # UUID for correlation
    model_source: str               # "custom" | "gemini" | "hybrid_fallback"
    image_hash: str = ""            # SHA-256 of image bytes — not the image itself
    error: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["top_predictions"] = [asdict(p) for p in self.top_predictions]
        return d


@dataclass
class CorrectionLog:
    """Records a user correction for active-learning feedback."""
    timestamp_utc: str
    hashed_user_id: str             # anonymized — never raw user_id
    predicted_label: str
    correct_label: str
    confidence: float
    model_version: str
    request_id: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ─────────────────────────────────────────────────────────────────────────────
# Inference logger
# ─────────────────────────────────────────────────────────────────────────────

class InferenceLogger:
    """
    Structured inference event logger.

    Writes newline-delimited JSON to a rotating log file.
    Optionally also pushes to Firestore (async, fire-and-forget).

    Log rotation: new file per UTC day, keeping last `retain_days` files.
    """

    def __init__(
        self,
        log_dir: str | Path = "logs",
        retain_days: int = 30,
        firestore_client=None,
        firestore_collection: str = "inference_logs",
        in_memory_buffer: int = 1000,
    ) -> None:
        self.log_dir             = Path(log_dir)
        self.retain_days         = retain_days
        self._firestore          = firestore_client
        self._firestore_coll     = firestore_collection
        self._buffer: deque[dict] = deque(maxlen=in_memory_buffer)

        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._current_file: Optional[Path] = None
        self._current_day: Optional[str]   = None
        self._open_log_file()

    # ── file management ───────────────────────────────────────────────────────

    def _today_str(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _open_log_file(self) -> None:
        day = self._today_str()
        if day == self._current_day and self._current_file is not None:
            return
        self._current_day  = day
        self._current_file = self.log_dir / f"inference_{day}.jsonl"
        logger.info("InferenceLogger → %s", self._current_file)
        self._cleanup_old_files()

    def _cleanup_old_files(self) -> None:
        """Remove log files older than retain_days."""
        cutoff = time.time() - self.retain_days * 86400
        for fp in sorted(self.log_dir.glob("inference_*.jsonl")):
            try:
                if fp.stat().st_mtime < cutoff:
                    fp.unlink()
                    logger.debug("Deleted old log: %s", fp)
            except OSError:
                pass

    def _write_line(self, record: dict) -> None:
        self._open_log_file()
        assert self._current_file is not None
        try:
            with open(self._current_file, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("Failed to write log: %s", exc)

    # ── public API ────────────────────────────────────────────────────────────

    def log_inference(self, event: PredictionLog) -> None:
        """
        Persist a prediction event.
        Non-blocking: writes to file and optionally queues Firestore write.
        """
        record = {"_type": "inference", **event.to_dict()}
        self._buffer.append(record)
        self._write_line(record)
        if self._firestore:
            self._firestore_write(record)

    def log_correction(
        self,
        hashed_user_id: str,
        predicted_label: str,
        correct_label: str,
        confidence: float,
        model_version: str = "unknown",
        request_id: str = "",
    ) -> None:
        """
        Record a user correction for active learning.
        hashed_user_id MUST already be anonymized via anonymize_user_id().
        """
        event = CorrectionLog(
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            hashed_user_id=hashed_user_id,
            predicted_label=predicted_label,
            correct_label=correct_label,
            confidence=confidence,
            model_version=model_version,
            request_id=request_id,
        )
        record = {"_type": "correction", **event.to_dict()}
        self._buffer.append(record)
        self._write_line(record)
        if self._firestore:
            self._firestore_write(record)
        logger.info(
            "Correction logged: '%s' → '%s' (conf=%.2f)", predicted_label, correct_label, confidence
        )

    def _firestore_write(self, record: dict) -> None:
        """Fire-and-forget Firestore write. Errors are caught and logged."""
        try:
            doc_id = record.get("request_id") or record.get("timestamp_utc", "")
            self._firestore.collection(self._firestore_coll).document(doc_id).set(record)
        except Exception as exc:
            logger.warning("Firestore write failed (non-fatal): %s", exc)

    # ── analytics ─────────────────────────────────────────────────────────────

    def get_recent_logs(self, limit: int = 100) -> list[dict]:
        """Return the most recent `limit` in-memory log entries."""
        records = list(self._buffer)
        return records[-limit:]


# ─────────────────────────────────────────────────────────────────────────────
# Accuracy statistics
# ─────────────────────────────────────────────────────────────────────────────

def get_model_accuracy_stats(
    log_dir: str | Path = "logs",
    since_days: int = 7,
) -> dict:
    """
    Compute rolling accuracy estimate from correction logs.

    Accuracy is estimated as:
        1 - (corrections / total_inferences)

    Because corrections imply the model was wrong, and we assume
    the user only corrects when the top prediction was wrong.

    Returns a dict with:
      - total_inferences
      - total_corrections
      - correction_rate
      - estimated_accuracy
      - top_misclassified: [(predicted, correct, count), ...]
      - correction_by_label: {label: count}
    """
    log_dir  = Path(log_dir)
    cutoff   = time.time() - since_days * 86400

    total_inferences  = 0
    total_corrections = 0
    misclassified: dict[tuple[str, str], int] = defaultdict(int)
    correction_by_label: dict[str, int]       = defaultdict(int)

    for fp in sorted(log_dir.glob("inference_*.jsonl")):
        try:
            if fp.stat().st_mtime < cutoff:
                continue
            with open(fp, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if record.get("_type") == "inference":
                        total_inferences += 1
                    elif record.get("_type") == "correction":
                        total_corrections += 1
                        predicted = record.get("predicted_label", "unknown")
                        correct   = record.get("correct_label", "unknown")
                        misclassified[(predicted, correct)] += 1
                        correction_by_label[predicted] += 1
        except OSError:
            continue

    correction_rate = total_corrections / max(total_inferences, 1)
    estimated_accuracy = max(0.0, 1.0 - correction_rate)

    top_misclassified = sorted(
        [
            {"predicted": k[0], "correct": k[1], "count": v}
            for k, v in misclassified.items()
        ],
        key=lambda x: x["count"],
        reverse=True,
    )[:10]

    return {
        "since_days":          since_days,
        "total_inferences":    total_inferences,
        "total_corrections":   total_corrections,
        "correction_rate":     round(correction_rate, 4),
        "estimated_accuracy":  round(estimated_accuracy, 4),
        "top_misclassified":   top_misclassified,
        "correction_by_label": dict(sorted(
            correction_by_label.items(), key=lambda x: x[1], reverse=True
        )[:20]),
    }
