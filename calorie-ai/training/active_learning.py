"""
KINETIC Calorie AI — Active Learning Loop
Crowd-sourced model improvement via user corrections.

When a KINETIC user taps "None of these?" in the app and corrects a prediction:
1. Android saves the image + correct label to Firebase Storage
2. FastAPI logs the correction to Firestore:
     {image_url, predicted_label, correct_label, user_id, timestamp}
3. This script (run weekly as cron job) fetches corrections and improves the model.

Usage:
  python active_learning.py --since 2024-01-01 --min-corrections 50
  python active_learning.py --simulate --num-corrections 200  # dry run

Firestore setup:
  pip install firebase-admin
  Set GOOGLE_APPLICATION_CREDENTIALS env var to your service account JSON path:
    export GOOGLE_APPLICATION_CREDENTIALS=path/to/serviceAccount.json
  Then pass --firestore-project your-firebase-project-id
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import shutil
import sys
import tempfile
import time
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import torch
import torch.nn as nn

from dataset import get_train_loader, get_val_loader
from train import (
    load_pretrained_model,
    freeze_backbone,
    unfreeze_last_blocks,
    train_epoch,
    validate,
    save_checkpoint,
    EarlyStopping,
    NUM_CLASSES,
)
from evaluate import load_model, evaluate_model

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

DATASET_ROOT = Path("datasets/processed")
CORRECTIONS_DIR = Path("datasets/corrections")
MODELS_DIR = Path("models")
AL_OUTPUT_DIR = Path("models/active_learning")

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class CorrectionRecord:
    """A single user correction from the KINETIC app."""
    image_url: str
    predicted_label: str
    correct_label: str
    confidence: float             # model confidence for the predicted label (0..1)
    timestamp: str                # ISO-8601
    region: str = "unknown"       # e.g. "mumbai", "bangalore", "delhi"
    user_id: str = "anonymous"
    correction_id: str = ""       # Firestore document ID


# ---------------------------------------------------------------------------
# Firestore integration
# ---------------------------------------------------------------------------

def _init_firestore(project_id: str):
    """
    Initialize and return a Firestore client.

    Prerequisites:
        pip install firebase-admin
        Set GOOGLE_APPLICATION_CREDENTIALS to your service account JSON path.

    Args:
        project_id: Firebase project ID (e.g. "kinetic-app-prod")

    Returns:
        google.cloud.firestore.Client
    """
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
    except ImportError:
        raise ImportError(
            "Install Firebase Admin SDK: pip install firebase-admin\n"
            "Then set GOOGLE_APPLICATION_CREDENTIALS environment variable."
        )

    cred_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not cred_path:
        raise EnvironmentError(
            "GOOGLE_APPLICATION_CREDENTIALS environment variable not set.\n"
            "Point it to your Firebase service account JSON:\n"
            "  set GOOGLE_APPLICATION_CREDENTIALS=path/to/serviceAccount.json"
        )

    if not firebase_admin._apps:
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred, {"projectId": project_id})

    return firestore.client()


def fetch_user_corrections(
    firestore_client,
    since_timestamp: datetime,
    min_confidence_threshold: float = 0.3,
    max_records: int = 5000,
) -> list[CorrectionRecord]:
    """
    Fetch correction records from Firestore.

    Firestore collection: "food_corrections"
    Document schema:
      {
        "image_url": str,        # Firebase Storage URL (gs:// or https://)
        "predicted_label": str,  # Model's top-1 prediction
        "correct_label": str,    # User-provided label
        "confidence": float,     # Model softmax confidence for predicted_label
        "timestamp": Timestamp,  # Firestore server timestamp
        "region": str,           # User's city/region (from app settings)
        "user_id": str,          # Anonymised user ID
      }

    Args:
        firestore_client: Initialised Firestore client (from _init_firestore)
        since_timestamp: Only fetch corrections created after this datetime
        min_confidence_threshold: Skip corrections where the model was already
            very unsure (< threshold) — these are likely noise
        max_records: Safety cap on how many records to pull

    Returns:
        List of CorrectionRecord instances
    """
    from google.cloud.firestore_v1 import SERVER_TIMESTAMP  # type: ignore

    log.info(f"Fetching corrections since {since_timestamp.isoformat()} ...")

    collection = firestore_client.collection("food_corrections")
    query = (
        collection
        .where("timestamp", ">=", since_timestamp)
        .order_by("timestamp")
        .limit(max_records)
    )

    records: list[CorrectionRecord] = []
    for doc in query.stream():
        data = doc.to_dict()
        confidence = float(data.get("confidence", 0.0))

        # Filter by confidence: if model was already unsure, correction may be
        # for an out-of-distribution image — skip to reduce noise
        if confidence < min_confidence_threshold:
            continue

        # Skip self-corrections (user agreed with prediction)
        if data.get("correct_label") == data.get("predicted_label"):
            continue

        ts = data.get("timestamp")
        ts_str = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)

        records.append(CorrectionRecord(
            image_url=data.get("image_url", ""),
            predicted_label=data.get("predicted_label", ""),
            correct_label=data.get("correct_label", ""),
            confidence=confidence,
            timestamp=ts_str,
            region=data.get("region", "unknown"),
            user_id=data.get("user_id", "anonymous"),
            correction_id=doc.id,
        ))

    log.info(f"Fetched {len(records)} valid correction records")
    return records


# ---------------------------------------------------------------------------
# Image download
# ---------------------------------------------------------------------------

def download_correction_images(
    corrections: list[CorrectionRecord],
    output_dir: Path,
    timeout_s: float = 15.0,
) -> list[Path]:
    """
    Download correction images from Firebase Storage URLs to local disk.

    Supports both:
      - https:// signed URLs (download directly)
      - gs:// URLs (requires firebase-admin blob download)

    Returns list of local file paths (same order as input corrections).
    Corrections whose downloads fail are skipped (path = None in list).
    """
    from PIL import Image
    import io

    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[Path] = []
    success = 0
    failure = 0

    for i, record in enumerate(corrections):
        safe_id = record.correction_id or f"correction_{i:05d}"
        dest_dir = output_dir / record.correct_label
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / f"{safe_id}.jpg"

        if dest_path.exists():
            downloaded.append(dest_path)
            success += 1
            continue

        try:
            url = record.image_url
            if url.startswith("gs://"):
                # Parse gs://bucket/path and download via firebase_admin
                try:
                    import firebase_admin
                    from firebase_admin import storage
                    parts = url[5:].split("/", 1)
                    bucket_name, blob_path = parts[0], parts[1]
                    bucket = storage.bucket(bucket_name)
                    blob = bucket.blob(blob_path)
                    raw_bytes = blob.download_as_bytes(timeout=timeout_s)
                except Exception as e:
                    log.warning(f"gs:// download failed for {safe_id}: {e}")
                    failure += 1
                    continue
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "KINETIC-AL/1.0"})
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    raw_bytes = resp.read()

            # Validate image and convert to JPEG
            img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            img.save(dest_path, "JPEG", quality=95)
            downloaded.append(dest_path)
            success += 1

        except Exception as e:
            log.warning(f"Failed to download image for correction {safe_id}: {e}")
            failure += 1

        if (i + 1) % 50 == 0:
            log.info(f"  Downloaded {success}/{i+1} images ({failure} failures)...")

    log.info(f"Image download complete: {success} succeeded, {failure} failed")
    return downloaded


# ---------------------------------------------------------------------------
# Dataset integration
# ---------------------------------------------------------------------------

def add_corrections_to_dataset(
    corrections: list[CorrectionRecord],
    downloaded_paths: list[Path],
    dataset_path: Path,
    class_mapping: dict[str, int],
) -> dict:
    """
    Copy validated correction images into the training dataset.

    Only images whose correct_label is in class_mapping are added.
    Duplicates are skipped.

    Returns stats dict:
      {
        "added": int,
        "skipped_unknown_class": int,
        "skipped_duplicate": int,
        "classes_augmented": list[str],
      }
    """
    train_dir = dataset_path / "train"
    added = 0
    skipped_unknown = 0
    skipped_dup = 0
    classes_augmented: set[str] = set()

    valid_pairs = [
        (rec, path)
        for rec, path in zip(corrections, downloaded_paths)
        if path is not None
    ]

    for record, src_path in valid_pairs:
        label = record.correct_label
        if label not in class_mapping:
            log.debug(f"Unknown class '{label}' — skipping correction {record.correction_id}")
            skipped_unknown += 1
            continue

        dest_dir = train_dir / label
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / src_path.name

        if dest_path.exists():
            skipped_dup += 1
            continue

        shutil.copy2(src_path, dest_path)
        added += 1
        classes_augmented.add(label)

    stats = {
        "added": added,
        "skipped_unknown_class": skipped_unknown,
        "skipped_duplicate": skipped_dup,
        "classes_augmented": sorted(classes_augmented),
    }
    log.info(
        f"Dataset updated: +{added} images across {len(classes_augmented)} classes "
        f"({skipped_unknown} unknown, {skipped_dup} duplicates skipped)"
    )
    return stats


# ---------------------------------------------------------------------------
# Pattern analysis
# ---------------------------------------------------------------------------

def analyze_correction_patterns(corrections: list[CorrectionRecord]) -> dict:
    """
    Analyse the correction data to surface actionable insights.

    Returns:
        most_confused_pairs: list of ((predicted, correct), count)
        regional_gaps: dict[region, list[most_corrected_label]]
        low_confidence_classes: classes where avg confidence < 0.5
        correction_rate_by_class: dict[correct_label, count]
    """
    confused_pairs: Counter = Counter()
    regional_corrections: dict[str, list[str]] = defaultdict(list)
    confidence_by_prediction: dict[str, list[float]] = defaultdict(list)
    correction_rate: Counter = Counter()

    for rec in corrections:
        if rec.predicted_label != rec.correct_label:
            confused_pairs[(rec.predicted_label, rec.correct_label)] += 1

        regional_corrections[rec.region].append(rec.correct_label)
        confidence_by_prediction[rec.predicted_label].append(rec.confidence)
        correction_rate[rec.correct_label] += 1

    # Most confused pairs
    most_confused = [
        {"predicted": p, "correct": c, "count": n}
        for (p, c), n in confused_pairs.most_common(20)
    ]

    # Regional gaps: for each region, top-3 most frequently corrected classes
    regional_gaps: dict[str, list[str]] = {}
    for region, labels in regional_corrections.items():
        regional_gaps[region] = [lbl for lbl, _ in Counter(labels).most_common(3)]

    # Low confidence classes (model is systematically unsure)
    low_confidence: list[dict] = []
    for cls, confs in confidence_by_prediction.items():
        avg_conf = sum(confs) / len(confs)
        if avg_conf < 0.5:
            low_confidence.append({"class": cls, "avg_confidence": round(avg_conf, 4), "n": len(confs)})
    low_confidence.sort(key=lambda x: x["avg_confidence"])

    analysis = {
        "total_corrections": len(corrections),
        "most_confused_pairs": most_confused,
        "regional_gaps": regional_gaps,
        "low_confidence_classes": low_confidence[:15],
        "correction_rate_by_class": dict(correction_rate.most_common(30)),
    }
    log.info(f"Pattern analysis complete — {len(most_confused)} confused pairs identified")
    return analysis


# ---------------------------------------------------------------------------
# Incremental retraining
# ---------------------------------------------------------------------------

def incremental_retrain(
    base_model_path: str | Path,
    new_data_path: Path,
    model_name: str,
    output_dir: Path,
    epochs: int = 10,
    batch_size: int = 32,
    lr: float = 1e-4,
    num_workers: int = 4,
    patience: int = 3,
) -> str:
    """
    Fine-tune the base model on the augmented dataset (existing + corrections).

    Strategy:
      - Unfreeze only the last 2 blocks (avoid catastrophic forgetting)
      - Low learning rate (1e-4)
      - Early stopping with patience=3 (stop fast if overfit)
      - Save a new versioned checkpoint

    Args:
        base_model_path: Path to the current production .pth checkpoint
        new_data_path: Root of ImageFolder dataset (train/, val/ subdirs)
        model_name: Architecture name
        output_dir: Where to save the new model
        epochs: Max fine-tuning epochs
        batch_size, lr, num_workers, patience: Standard hyperparams

    Returns:
        Path to the newly saved best checkpoint
    """
    import torch.optim as optim
    from torch.optim.lr_scheduler import CosineAnnealingLR

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info(f"Incremental retrain on {device} for up to {epochs} epochs")

    # Load model from checkpoint
    model = load_model(base_model_path, model_name)
    unfreeze_last_blocks(model, model_name, n_blocks=2)
    model = model.to(device)

    # Data
    train_loader = get_train_loader(new_data_path / "train", batch_size, num_workers)
    val_loader = get_val_loader(new_data_path / "val", batch_size, num_workers)

    optimizer = optim.AdamW(
        filter(lambda p: p.requires_grad, model.parameters()),
        lr=lr,
        weight_decay=1e-4,
    )
    scheduler = CosineAnnealingLR(optimizer, T_max=epochs, eta_min=lr * 0.01)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    early_stopping = EarlyStopping(patience=patience, mode="max")

    output_dir.mkdir(parents=True, exist_ok=True)
    best_val_top1 = 0.0
    best_path = ""

    for epoch in range(1, epochs + 1):
        train_loss, train_top1, train_top3 = train_epoch(
            model, train_loader, optimizer, criterion, device
        )
        val_loss, val_top1, val_top3 = validate(model, val_loader, criterion, device)
        scheduler.step()

        log.info(
            f"  [AL] Epoch {epoch:2d}/{epochs} | "
            f"Train top1={train_top1:.4f} | Val top1={val_top1:.4f}"
        )

        if val_top1 > best_val_top1:
            best_val_top1 = val_top1
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            best_path = str(output_dir / f"kinetic_food_{model_name}_al_{timestamp}.pth")
            torch.save(
                {
                    "epoch": epoch,
                    "model_name": model_name,
                    "num_classes": NUM_CLASSES,
                    "model_state_dict": model.state_dict(),
                    "val_top1": val_top1,
                    "al_retrain": True,
                },
                best_path,
            )
            log.info(f"  New best saved → {best_path}")

        if early_stopping(val_top1):
            log.info(f"  Early stopping at epoch {epoch}")
            break

    log.info(f"Incremental retrain complete. Best val top-1: {best_val_top1:.4f}")
    return best_path


# ---------------------------------------------------------------------------
# Improvement evaluation
# ---------------------------------------------------------------------------

def evaluate_improvement(
    old_model_path: str | Path,
    new_model_path: str | Path,
    model_name: str,
    test_data: Path,
    batch_size: int = 32,
) -> dict:
    """
    Compare old vs new model accuracy on the held-out test set.

    Returns:
        {
          "old_top1": float,
          "new_top1": float,
          "delta_top1": float,
          "improved": bool,
          "old_top3": float,
          "new_top3": float,
          "delta_top3": float,
        }
    """
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    test_loader = get_val_loader(test_data, batch_size, num_workers=4)
    class_names: list[str] = test_loader.dataset.classes  # type: ignore[attr-defined]
    criterion = nn.CrossEntropyLoss()

    log.info("Evaluating OLD model...")
    old_model = load_model(old_model_path, model_name).to(device)
    old_loss, old_top1, old_top3 = validate(old_model, test_loader, criterion, device)

    log.info("Evaluating NEW model...")
    new_model = load_model(new_model_path, model_name).to(device)
    new_loss, new_top1, new_top3 = validate(new_model, test_loader, criterion, device)

    result = {
        "old_top1": round(old_top1, 6),
        "new_top1": round(new_top1, 6),
        "delta_top1": round(new_top1 - old_top1, 6),
        "improved": new_top1 > old_top1,
        "old_top3": round(old_top3, 6),
        "new_top3": round(new_top3, 6),
        "delta_top3": round(new_top3 - old_top3, 6),
        "old_model": str(old_model_path),
        "new_model": str(new_model_path),
    }

    delta_pct = (new_top1 - old_top1) * 100
    sign = "+" if delta_pct >= 0 else ""
    log.info(
        f"Improvement: top-1 {old_top1:.4f} → {new_top1:.4f} "
        f"({sign}{delta_pct:.2f}%)  |  "
        f"top-3 {old_top3:.4f} → {new_top3:.4f}"
    )
    return result


# ---------------------------------------------------------------------------
# Simulation helper (for testing without real Firestore data)
# ---------------------------------------------------------------------------

def simulate_corrections(
    num_corrections: int,
    class_mapping: dict[str, int],
    confusion_bias: float = 0.3,
) -> list[CorrectionRecord]:
    """
    Generate synthetic CorrectionRecords for dry-run testing.

    Simulates realistic confusion patterns:
      - Some classes are confused more often (bias towards visually similar foods)
      - Regional distribution is non-uniform (mirrors real Indian city usage)

    Args:
        num_corrections: How many synthetic records to generate
        class_mapping: {class_name: index}
        confusion_bias: Probability that a correction is for the same class family

    Returns:
        List of CorrectionRecord instances
    """
    class_names = list(class_mapping.keys())
    regions = [
        "mumbai", "delhi", "bangalore", "chennai", "hyderabad",
        "kolkata", "pune", "ahmedabad", "jaipur", "unknown"
    ]
    region_weights = [0.20, 0.18, 0.15, 0.12, 0.10, 0.08, 0.07, 0.05, 0.03, 0.02]

    # Simulate confused class pairs (e.g. idli ↔ rava_idli)
    visually_similar = [
        ("idli", "rava_idli"), ("dosa_plain", "dosa_masala"), ("naan", "kulcha"),
        ("biryani_chicken", "biryani_veg"), ("gulab_jamun", "rasgulla"),
        ("vada", "medu_vada"), ("paratha", "roti"), ("samosa", "kachori"),
    ]
    similar_lookup: dict[str, list[str]] = defaultdict(list)
    for a, b in visually_similar:
        if a in class_mapping:
            similar_lookup[a].append(b)
        if b in class_mapping:
            similar_lookup[b].append(a)

    corrections: list[CorrectionRecord] = []
    for i in range(num_corrections):
        correct_label = random.choice(class_names)
        region = random.choices(regions, weights=region_weights, k=1)[0]

        # Decide predicted (wrong) label
        if random.random() < confusion_bias and similar_lookup[correct_label]:
            predicted_label = random.choice(similar_lookup[correct_label])
        else:
            candidates = [c for c in class_names if c != correct_label]
            predicted_label = random.choice(candidates)

        corrections.append(CorrectionRecord(
            image_url=f"https://storage.googleapis.com/kinetic-app.appspot.com/corrections/{i:05d}.jpg",
            predicted_label=predicted_label,
            correct_label=correct_label,
            confidence=round(random.uniform(0.35, 0.95), 4),
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            user_id=f"user_{random.randint(1, 5000):05d}",
            correction_id=f"sim_{i:05d}",
        ))

    log.info(f"Simulated {len(corrections)} correction records")
    return corrections


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="KINETIC Calorie AI Active Learning")
    parser.add_argument("--since", type=str, default="2024-01-01",
                        help="Fetch corrections since this date (YYYY-MM-DD)")
    parser.add_argument("--min-corrections", type=int, default=50,
                        help="Minimum number of corrections required before retraining")
    parser.add_argument("--simulate", action="store_true",
                        help="Simulate corrections without Firestore (dry run)")
    parser.add_argument("--num-corrections", type=int, default=200,
                        help="Number of corrections to simulate (--simulate only)")
    parser.add_argument("--model-path", type=Path, default=MODELS_DIR / "kinetic_food_best.pth")
    parser.add_argument("--model-name", type=str, default="mobilenet_v3_small",
                        choices=["mobilenet_v3_small", "mobilenet_v3_large",
                                 "efficientnet_b0", "efficientnet_b3", "resnet50"])
    parser.add_argument("--dataset-root", type=Path, default=DATASET_ROOT)
    parser.add_argument("--firestore-project", type=str, default=None,
                        help="Firebase project ID (required unless --simulate)")
    parser.add_argument("--corrections-dir", type=Path, default=CORRECTIONS_DIR)
    parser.add_argument("--output-dir", type=Path, default=AL_OUTPUT_DIR)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--skip-retrain", action="store_true",
                        help="Only analyse corrections, skip retraining")
    parser.add_argument("--min-confidence", type=float, default=0.3)
    args = parser.parse_args()

    # Build class mapping from dataset
    train_dir = args.dataset_root / "train"
    if train_dir.exists():
        class_names = sorted([d.name for d in train_dir.iterdir() if d.is_dir()])
        class_mapping = {name: idx for idx, name in enumerate(class_names)}
    else:
        log.warning(
            f"Training dir not found at {train_dir} — using empty class_mapping. "
            "Run dataset preparation first."
        )
        class_mapping = {}

    # --- Fetch or simulate corrections ---
    if args.simulate:
        corrections = simulate_corrections(args.num_corrections, class_mapping)
    else:
        if not args.firestore_project:
            parser.error("--firestore-project is required unless --simulate is set")
        since_dt = datetime.fromisoformat(args.since).replace(tzinfo=timezone.utc)
        firestore_client = _init_firestore(args.firestore_project)
        corrections = fetch_user_corrections(
            firestore_client,
            since_dt,
            min_confidence_threshold=args.min_confidence,
        )

    if len(corrections) < args.min_corrections:
        log.info(
            f"Only {len(corrections)} corrections available "
            f"(need {args.min_corrections}) — skipping retrain."
        )
        analysis = analyze_correction_patterns(corrections)
        log.info(json.dumps(analysis, indent=2))
        return

    # --- Analyse patterns ---
    analysis = analyze_correction_patterns(corrections)
    analysis_path = args.output_dir / "correction_analysis.json"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with open(analysis_path, "w", encoding="utf-8") as f:
        json.dump(analysis, f, indent=2)
    log.info(f"Correction analysis saved → {analysis_path}")

    if args.skip_retrain:
        log.info("--skip-retrain set. Analysis complete.")
        return

    # --- Download images (skip in simulation mode) ---
    if not args.simulate:
        downloaded = download_correction_images(corrections, args.corrections_dir)
        add_corrections_to_dataset(corrections, downloaded, args.dataset_root, class_mapping)
    else:
        log.info("Simulation mode — skipping image download and dataset update")

    # --- Retrain ---
    if not args.model_path.exists():
        log.error(f"Model not found at {args.model_path}. Use --model-path to specify.")
        sys.exit(1)

    new_model_path = incremental_retrain(
        base_model_path=args.model_path,
        new_data_path=args.dataset_root,
        model_name=args.model_name,
        output_dir=args.output_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
    )

    if not new_model_path:
        log.error("Retraining produced no output — check training logs")
        sys.exit(1)

    # --- Evaluate improvement ---
    test_path = args.dataset_root / "test"
    if test_path.exists():
        improvement = evaluate_improvement(
            args.model_path,
            new_model_path,
            args.model_name,
            test_path,
        )
        improvement_path = args.output_dir / "improvement_report.json"
        with open(improvement_path, "w", encoding="utf-8") as f:
            json.dump(improvement, f, indent=2)
        log.info(f"Improvement report saved → {improvement_path}")

        if not improvement["improved"]:
            log.warning(
                "New model did NOT improve on test set. "
                "Keep the old model in production."
            )
        else:
            log.info(
                f"Model improved by {improvement['delta_top1']*100:+.2f}% top-1. "
                f"Promote {new_model_path} to production."
            )
    else:
        log.warning(f"No test set at {test_path} — skipping improvement evaluation")


if __name__ == "__main__":
    main()
