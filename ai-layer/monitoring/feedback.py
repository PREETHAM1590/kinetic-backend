"""
KINETIC — ML Feedback Loop & Monitoring
Logs user corrections for future model training.
Stores data in Firestore for crowd-sourced dataset building.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)


@dataclass
class FoodScanEvent:
    """Represents a single food scan event emitted by the AI calorie scanner."""
    image_hash: str
    original_prediction: str
    original_confidence: float
    district: str
    state: str
    scene_type: str          # e.g. "single_dish" | "thali" | "snack"
    timestamp: str           # ISO-8601 UTC


@dataclass
class CorrectionEvent:
    """Represents a user correction on a food prediction."""
    image_hash: str
    original_prediction: str
    user_correction: str
    district: str
    state: str
    timestamp: str           # ISO-8601 UTC
    correction_type: str     # "wrong_dish" | "wrong_quantity" | "missing_item" | "none_of_these"


# ---------------------------------------------------------------------------
# Mock helpers (used when Firestore is not available)
# ---------------------------------------------------------------------------
def _mock_scans_summary() -> dict:
    return {
        "total_scans": 0,
        "unique_dishes": 0,
        "top_scanned": [],
    }


def _mock_corrections_summary() -> dict:
    return {
        "total_corrections": 0,
        "top_misidentified_dishes": [],
        "regional_breakdown": {},
    }


def _mock_accuracy_by_region() -> dict:
    return {
        "note": "Firestore not connected — returning mock data",
        "regions": {},
    }


def _mock_confidence_distribution() -> dict:
    return {
        "note": "Firestore not connected — returning mock data",
        "buckets": {
            "0.0-0.5":  0,
            "0.5-0.7":  0,
            "0.7-0.9":  0,
            "0.9-1.0":  0,
        },
    }


# ---------------------------------------------------------------------------
# FoodCorrectionLogger
# ---------------------------------------------------------------------------
class FoodCorrectionLogger:
    """
    Logs food scan events and user corrections to Firestore for
    crowd-sourced ML training data collection.

    When ``firestore_client`` is None (e.g. in unit tests), all Firestore
    operations return mock data so the class is fully testable without
    a live database connection.
    """

    SCANS_COLLECTION      = "food_scans"
    CORRECTIONS_COLLECTION = "food_corrections"

    def __init__(self, firestore_client=None):
        self.db = firestore_client
        self._correction_count = 0   # in-memory counter (complement to Firestore)

    # ------------------------------------------------------------------
    @staticmethod
    def hash_image(image_bytes: bytes) -> str:
        """
        Create a deterministic 16-character SHA-256 hex digest for
        deduplication and as a Firestore document key.
        """
        return hashlib.sha256(image_bytes).hexdigest()[:16]

    # ------------------------------------------------------------------
    async def log_scan(self, event: FoodScanEvent) -> bool:
        """
        Persist a food scan event to Firestore.

        Firestore path: ``ml_training_data/food_scans/{image_hash}``

        Returns:
            True on success, False on error.
        """
        if self.db is None:
            logger.debug("log_scan: Firestore not connected, skipping write.")
            return True   # no-op in test / offline mode

        try:
            doc_ref = self.db.collection(self.SCANS_COLLECTION).document(event.image_hash)
            doc_ref.set(asdict(event), merge=True)
            logger.info("Scan logged: %s → %s", event.image_hash, event.original_prediction)
            return True
        except Exception as exc:
            logger.error("Failed to log scan %s: %s", event.image_hash, exc)
            return False

    # ------------------------------------------------------------------
    async def log_correction(
        self,
        original_prediction: str,
        user_correction: str,
        image_hash: str,
        district: str,
        state: str,
        correction_type: str = "wrong_dish",
    ) -> bool:
        """
        Log a user correction for ML training.

        Use case: User taps "None of these?" or edits the detected dish name.
        These corrections incrementally build the crowd-sourced training dataset.

        Firestore path: ``ml_training_data/corrections/{image_hash}``

        Args:
            original_prediction: What the model predicted.
            user_correction:     The correct dish name as supplied by the user.
            image_hash:          16-char hash identifying the scan image.
            district:            User's district (geo-diversity for the dataset).
            state:               User's state.
            correction_type:     One of ``wrong_dish``, ``wrong_quantity``,
                                 ``missing_item``, ``none_of_these``.

        Returns:
            True on success, False on error.
        """
        event = CorrectionEvent(
            image_hash=image_hash,
            original_prediction=original_prediction,
            user_correction=user_correction,
            district=district,
            state=state,
            timestamp=datetime.now(timezone.utc).isoformat(),
            correction_type=correction_type,
        )

        self._correction_count += 1

        if self.db is None:
            logger.debug(
                "log_correction: Firestore not connected. "
                "Correction %s → %s stored in memory only.",
                original_prediction, user_correction,
            )
            return True

        try:
            doc_ref = (
                self.db.collection(self.CORRECTIONS_COLLECTION)
                .document(image_hash)
            )
            doc_ref.set(asdict(event), merge=True)
            logger.info(
                "Correction logged: '%s' → '%s' [%s/%s]",
                original_prediction, user_correction, district, state,
            )
            return True
        except Exception as exc:
            logger.error("Failed to log correction %s: %s", image_hash, exc)
            return False

    # ------------------------------------------------------------------
    async def get_corrections_summary(self, limit: int = 100) -> dict:
        """
        Retrieve a summary of recent corrections to guide model retraining.

        Returns:
            dict with:
                ``total_corrections`` (int)
                ``top_misidentified_dishes`` (list[dict]) – dish + count
                ``regional_breakdown`` (dict) – state → correction count
        """
        if self.db is None:
            return _mock_corrections_summary()

        try:
            docs = (
                self.db.collection(self.CORRECTIONS_COLLECTION)
                .order_by("timestamp", direction="DESCENDING")
                .limit(limit)
                .stream()
            )

            total = 0
            dish_counts: dict[str, int] = {}
            regional: dict[str, int] = {}

            for doc in docs:
                data = doc.to_dict()
                total += 1
                dish = data.get("original_prediction", "unknown")
                state = data.get("state", "unknown")
                dish_counts[dish] = dish_counts.get(dish, 0) + 1
                regional[state]   = regional.get(state, 0) + 1

            top_dishes = sorted(
                [{"dish": k, "count": v} for k, v in dish_counts.items()],
                key=lambda x: x["count"],
                reverse=True,
            )[:10]

            return {
                "total_corrections": total,
                "top_misidentified_dishes": top_dishes,
                "regional_breakdown": regional,
            }
        except Exception as exc:
            logger.error("get_corrections_summary failed: %s", exc)
            return _mock_corrections_summary()

    # ------------------------------------------------------------------
    async def should_trigger_retraining(self) -> bool:
        """
        Determine whether accumulated corrections warrant model retraining.

        Trigger conditions:
        - More than 1 000 new corrections since the last training run, OR
        - Correction (error) rate exceeds 10 % over the last 7 days.

        When Firestore is unavailable the method returns False to avoid
        spurious retraining triggers.

        Returns:
            True if retraining should be triggered, False otherwise.
        """
        if self.db is None:
            logger.debug("should_trigger_retraining: Firestore not connected, returning False.")
            return False

        try:
            # Check volume since last training checkpoint
            checkpoint_doc = (
                self.db.collection("ml_training_data/meta")
                .document("retraining_checkpoint")
                .get()
            )
            last_count = checkpoint_doc.to_dict().get("correction_count", 0) if checkpoint_doc.exists else 0
            corrections_since = self._correction_count - last_count

            if corrections_since >= 1000:
                logger.warning(
                    "Retraining triggered: %d new corrections since last run.",
                    corrections_since,
                )
                return True

            # Check 7-day error rate
            cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()

            scans = list(
                self.db.collection(self.SCANS_COLLECTION)
                .where("timestamp", ">=", cutoff)
                .stream()
            )
            corrections = list(
                self.db.collection(self.CORRECTIONS_COLLECTION)
                .where("timestamp", ">=", cutoff)
                .stream()
            )

            total_scans = len(scans)
            total_corrections = len(corrections)

            if total_scans > 0 and (total_corrections / total_scans) > 0.10:
                logger.warning(
                    "Retraining triggered: %.1f%% error rate over last 7 days.",
                    (total_corrections / total_scans) * 100,
                )
                return True

            return False

        except Exception as exc:
            logger.error("should_trigger_retraining failed: %s", exc)
            return False


# ---------------------------------------------------------------------------
# ModelPerformanceMonitor
# ---------------------------------------------------------------------------
class ModelPerformanceMonitor:
    """
    Monitors model accuracy in production.

    Tracks prediction confidence distribution, per-region correction rates,
    and fires alerts when accuracy drops below acceptable thresholds.
    """

    PREDICTIONS_COLLECTION = "ml_predictions"

    def __init__(self, firestore_client=None):
        self.db = firestore_client

    # ------------------------------------------------------------------
    async def record_prediction(
        self,
        model_version: str,
        prediction: str,
        confidence: float,
        district: str,
        state: str,
        was_correct: Optional[bool] = None,
    ):
        """
        Persist a prediction event to Firestore for accuracy tracking.

        Args:
            model_version: Semver string identifying the model, e.g. ``"1.0.3"``.
            prediction:    Dish name the model predicted.
            confidence:    Model confidence in [0, 1].
            district:      User's district for geographic bias analysis.
            state:         User's state.
            was_correct:   Optional ground-truth label set after user confirms /
                           corrects the prediction.
        """
        record = {
            "model_version": model_version,
            "prediction":    prediction,
            "confidence":    confidence,
            "district":      district,
            "state":         state,
            "was_correct":   was_correct,
            "timestamp":     datetime.now(timezone.utc).isoformat(),
        }

        if self.db is None:
            logger.debug("record_prediction: Firestore not connected, skipping write.")
            return

        try:
            self.db.collection(self.PREDICTIONS_COLLECTION).add(record)
        except Exception as exc:
            logger.error("record_prediction failed: %s", exc)

    # ------------------------------------------------------------------
    async def get_accuracy_by_region(self, days: int = 7) -> dict:
        """
        Return accuracy broken down by Indian state over the last ``days`` days.

        Detects regional model bias — e.g. the model may perform well on
        dishes from Maharashtra but poorly on Odia or Assamese cuisine.

        Returns:
            dict mapping state name → ``{"total": int, "correct": int, "accuracy": float}``
        """
        if self.db is None:
            return _mock_accuracy_by_region()

        try:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
            docs = (
                self.db.collection(self.PREDICTIONS_COLLECTION)
                .where("timestamp", ">=", cutoff)
                .where("was_correct", "in", [True, False])
                .stream()
            )

            region_stats: dict[str, dict] = {}
            for doc in docs:
                data = doc.to_dict()
                state = data.get("state", "unknown")
                if state not in region_stats:
                    region_stats[state] = {"total": 0, "correct": 0}
                region_stats[state]["total"] += 1
                if data.get("was_correct"):
                    region_stats[state]["correct"] += 1

            for state, stats in region_stats.items():
                stats["accuracy"] = round(
                    stats["correct"] / stats["total"], 3
                ) if stats["total"] > 0 else 0.0

            return {"regions": region_stats}

        except Exception as exc:
            logger.error("get_accuracy_by_region failed: %s", exc)
            return _mock_accuracy_by_region()

    # ------------------------------------------------------------------
    async def get_confidence_distribution(self) -> dict:
        """
        Return a histogram of model confidence scores.

        Low-confidence clustering (many predictions in the 0.5–0.7 bucket)
        signals that the model needs more training data for those classes.

        Returns:
            dict with ``buckets``: a mapping of range string → count.
        """
        if self.db is None:
            return _mock_confidence_distribution()

        try:
            docs = self.db.collection(self.PREDICTIONS_COLLECTION).stream()

            buckets = {
                "0.0-0.5": 0,
                "0.5-0.7": 0,
                "0.7-0.9": 0,
                "0.9-1.0": 0,
            }

            for doc in docs:
                conf = doc.to_dict().get("confidence", 0.0)
                if conf < 0.5:
                    buckets["0.0-0.5"] += 1
                elif conf < 0.7:
                    buckets["0.5-0.7"] += 1
                elif conf < 0.9:
                    buckets["0.7-0.9"] += 1
                else:
                    buckets["0.9-1.0"] += 1

            return {"buckets": buckets}

        except Exception as exc:
            logger.error("get_confidence_distribution failed: %s", exc)
            return _mock_confidence_distribution()

    # ------------------------------------------------------------------
    async def alert_on_accuracy_drop(self, threshold: float = 0.75) -> Optional[str]:
        """
        Return an alert message if overall accuracy drops below ``threshold``.

        Used by the monitoring dashboard / PagerDuty integration.

        Args:
            threshold: Accuracy threshold in [0, 1] (default 0.75 = 75 %).

        Returns:
            Alert message string if accuracy is below threshold, None otherwise.
        """
        if self.db is None:
            return None   # no data → no alert

        try:
            # Look at the last 7 days of labelled predictions
            cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
            docs = list(
                self.db.collection(self.PREDICTIONS_COLLECTION)
                .where("timestamp", ">=", cutoff)
                .where("was_correct", "in", [True, False])
                .stream()
            )

            if not docs:
                return None

            total   = len(docs)
            correct = sum(1 for d in docs if d.to_dict().get("was_correct"))
            accuracy = correct / total

            if accuracy < threshold:
                return (
                    f"⚠️  Model accuracy alert: {accuracy:.1%} accuracy over last 7 days "
                    f"(threshold: {threshold:.1%}, n={total}). "
                    "Consider triggering model retraining."
                )

            return None

        except Exception as exc:
            logger.error("alert_on_accuracy_drop failed: %s", exc)
            return None
