"""
KINETIC Calorie AI — Model Evaluation
Comprehensive evaluation including:
- Top-1 and Top-3 accuracy (overall + per class)
- Per-category breakdown (south_indian, north_indian, street_food, etc.)
- Confusion matrix (saved as PNG)
- Inference time benchmark (CPU + GPU)
- Model size and parameter count

Usage:
  python evaluate.py --model-path ./models/kinetic_food_v1.pth --model-name mobilenet_v3_small
  python evaluate.py --model-path ./models/best.pth --model-name efficientnet_b0 --benchmark
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Optional

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as ticker
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

from dataset import get_val_loader, KineticFoodDataset
from train import load_pretrained_model, NUM_CLASSES

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

DATASET_ROOT = Path("datasets/processed")
REPORTS_DIR = Path("reports")

# ---------------------------------------------------------------------------
# Indian food category taxonomy
# ---------------------------------------------------------------------------

FOOD_CATEGORIES: dict[str, list[str]] = {
    "south_indian": [
        "idli", "dosa_plain", "dosa_masala", "uttapam", "vada",
        "sambhar", "rasam", "curd_rice", "appam", "puttu",
        "pongal", "upma", "medu_vada", "rava_idli", "set_dosa",
    ],
    "north_indian": [
        "butter_chicken", "dal_makhani", "paneer_tikka", "biryani_chicken",
        "biryani_veg", "naan", "roti", "paratha", "chole_bhature",
        "rajma", "kadhi", "aloo_gobi", "palak_paneer", "malai_kofta",
        "shahi_paneer", "dal_tadka", "jeera_rice",
    ],
    "street_food": [
        "pani_puri", "bhel_puri", "sev_puri", "dahi_puri", "vada_pav",
        "pav_bhaji", "samosa", "kachori", "aloo_tikki", "dabeli",
        "misal_pav", "frankie", "egg_roll",
    ],
    "rice_dishes": [
        "biryani_chicken", "biryani_veg", "jeera_rice", "curd_rice",
        "lemon_rice", "tomato_rice", "coconut_rice", "pulao",
        "khichdi", "egg_fried_rice",
    ],
    "breads": [
        "naan", "roti", "paratha", "poori", "bhatura", "appam",
        "puttu", "kulcha", "tandoori_roti",
    ],
    "sweets_desserts": [
        "gulab_jamun", "rasgulla", "kheer", "halwa", "jalebi",
        "ladoo", "barfi", "payasam", "gajar_ka_halwa", "modak",
        "mysore_pak", "ras_malai", "rabri",
    ],
    "beverages": [
        "chai", "lassi", "buttermilk", "masala_chai", "filter_coffee",
        "thandai", "badam_milk",
    ],
    "snacks": [
        "poha", "upma", "dhokla", "khandvi", "thepla", "chakli",
        "murukku", "mathri", "chakki",
    ],
}


def _get_category_for_class(class_name: str) -> str:
    """Return the food category for a given class name."""
    for category, items in FOOD_CATEGORIES.items():
        if class_name in items:
            return category
    return "other"


# ---------------------------------------------------------------------------
# Model loading
# ---------------------------------------------------------------------------

def load_model(
    model_path: str | Path,
    model_name: str,
    num_classes: int = NUM_CLASSES,
) -> nn.Module:
    """Load a saved KINETIC checkpoint into a fresh model."""
    model = load_pretrained_model(model_name, num_classes)
    checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

    if "model_state_dict" in checkpoint:
        model.load_state_dict(checkpoint["model_state_dict"])
        epoch = checkpoint.get("epoch", "?")
        log.info(f"Loaded checkpoint (epoch {epoch}) from {model_path}")
    else:
        model.load_state_dict(checkpoint)
        log.info(f"Loaded raw state_dict from {model_path}")

    return model


# ---------------------------------------------------------------------------
# Core evaluation
# ---------------------------------------------------------------------------

def evaluate_model(
    model: nn.Module,
    test_loader: DataLoader,
    device: torch.device,
    class_names: list[str],
) -> dict:
    """
    Run full evaluation pass.

    Returns a dict with:
      - overall_top1, overall_top3
      - per_class_top1: {class_name: accuracy}
      - per_category: {category: top1}
      - all_predictions, all_labels (numpy arrays)
    """
    model.eval()
    all_preds: list[int] = []
    all_labels: list[int] = []
    all_top3_correct: list[bool] = []
    total_samples = 0

    with torch.no_grad():
        for images, labels, _ in test_loader:
            images = images.to(device, non_blocking=True)
            labels_cpu = labels.numpy()
            outputs = model(images.to(device))

            # Top-1
            _, top1_pred = outputs.max(dim=1)
            all_preds.extend(top1_pred.cpu().numpy().tolist())
            all_labels.extend(labels_cpu.tolist())

            # Top-3
            _, top3_pred = outputs.topk(min(3, len(class_names)), dim=1)
            for i, lbl in enumerate(labels_cpu):
                all_top3_correct.append(lbl in top3_pred[i].cpu().numpy())

            total_samples += images.size(0)

    all_preds_np = np.array(all_preds)
    all_labels_np = np.array(all_labels)
    all_top3_np = np.array(all_top3_correct)

    overall_top1 = float((all_preds_np == all_labels_np).mean())
    overall_top3 = float(all_top3_np.mean())

    # Per-class accuracy
    per_class = compute_per_class_accuracy(all_preds_np, all_labels_np, class_names)

    # Per-category accuracy
    per_category: dict[str, float] = {}
    for category in FOOD_CATEGORIES:
        cat_indices = [
            i for i, lbl in enumerate(all_labels_np)
            if _get_category_for_class(class_names[lbl]) == category
        ]
        if cat_indices:
            cat_preds = all_preds_np[cat_indices]
            cat_labels = all_labels_np[cat_indices]
            per_category[category] = float((cat_preds == cat_labels).mean())
        else:
            per_category[category] = 0.0

    log.info(
        f"Evaluation complete — Top-1: {overall_top1:.4f}, Top-3: {overall_top3:.4f}, "
        f"Samples: {total_samples:,}"
    )

    return {
        "overall_top1": overall_top1,
        "overall_top3": overall_top3,
        "per_class_top1": per_class,
        "per_category": per_category,
        "all_predictions": all_preds_np,
        "all_labels": all_labels_np,
        "total_samples": total_samples,
    }


# ---------------------------------------------------------------------------
# Per-class accuracy
# ---------------------------------------------------------------------------

def compute_per_class_accuracy(
    predictions: np.ndarray,
    labels: np.ndarray,
    class_names: list[str],
) -> dict[str, float]:
    """Return {class_name: top1_accuracy} for every class."""
    per_class: dict[str, float] = {}
    for idx, name in enumerate(class_names):
        mask = labels == idx
        if mask.sum() == 0:
            per_class[name] = 0.0
        else:
            per_class[name] = float((predictions[mask] == idx).mean())
    return per_class


# ---------------------------------------------------------------------------
# Confusion matrix
# ---------------------------------------------------------------------------

def compute_confusion_matrix(
    predictions: np.ndarray,
    labels: np.ndarray,
    class_names: list[str],
    output_path: Path,
    max_classes: int = 50,
) -> np.ndarray:
    """
    Build confusion matrix and save as PNG.

    For large class counts (>max_classes), only the top-N most confused classes
    are shown to keep the figure readable.
    """
    n = len(class_names)
    cm = np.zeros((n, n), dtype=np.int32)
    for pred, lbl in zip(predictions, labels):
        cm[lbl, pred] += 1

    if not MATPLOTLIB_AVAILABLE:
        log.warning("matplotlib not available — skipping confusion matrix PNG")
        return cm

    # Select top-max_classes by row error count for readability
    if n > max_classes:
        error_counts = cm.sum(axis=1) - np.diag(cm)
        top_indices = np.argsort(error_counts)[-max_classes:]
        top_indices = np.sort(top_indices)
        cm_plot = cm[np.ix_(top_indices, top_indices)]
        plot_names = [class_names[i] for i in top_indices]
        title = f"Confusion Matrix (top {max_classes} most confused classes)"
    else:
        cm_plot = cm
        plot_names = class_names
        title = "Confusion Matrix"

    # Normalize rows
    row_sums = cm_plot.sum(axis=1, keepdims=True).clip(min=1)
    cm_norm = cm_plot.astype(float) / row_sums

    fig_size = max(12, len(plot_names) * 0.35)
    fig, ax = plt.subplots(figsize=(fig_size, fig_size))
    im = ax.imshow(cm_norm, interpolation="nearest", cmap="Blues", vmin=0, vmax=1)
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    ax.set(
        xticks=np.arange(len(plot_names)),
        yticks=np.arange(len(plot_names)),
        xticklabels=plot_names,
        yticklabels=plot_names,
        title=title,
        ylabel="True Label",
        xlabel="Predicted Label",
    )
    plt.setp(ax.get_xticklabels(), rotation=90, ha="right", fontsize=7)
    plt.setp(ax.get_yticklabels(), fontsize=7)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info(f"Confusion matrix saved → {output_path}")
    return cm


# ---------------------------------------------------------------------------
# Confused class pairs
# ---------------------------------------------------------------------------

def find_confused_classes(
    cm: np.ndarray,
    class_names: list[str],
    top_k: int = 10,
) -> list[tuple[str, str, int]]:
    """
    Return the top_k most confused class pairs (off-diagonal).

    Returns list of (true_class, predicted_as, count).
    """
    cm_off_diag = cm.copy()
    np.fill_diagonal(cm_off_diag, 0)
    flat_indices = np.argsort(cm_off_diag, axis=None)[::-1][:top_k]
    results = []
    for flat_idx in flat_indices:
        true_idx, pred_idx = divmod(int(flat_idx), cm.shape[1])
        count = int(cm_off_diag[true_idx, pred_idx])
        if count > 0:
            results.append((class_names[true_idx], class_names[pred_idx], count))
    return results


# ---------------------------------------------------------------------------
# Inference benchmark
# ---------------------------------------------------------------------------

def benchmark_inference(
    model: nn.Module,
    device: torch.device,
    num_runs: int = 100,
    batch_size: int = 1,
    input_size: tuple[int, int, int] = (3, 224, 224),
) -> dict[str, float]:
    """
    Benchmark inference latency on a given device.

    Returns dict with avg_ms, p50_ms, p95_ms, p99_ms.
    """
    model.eval()
    model.to(device)
    dummy = torch.randn(batch_size, *input_size, device=device)

    # Warm-up runs
    with torch.no_grad():
        for _ in range(min(10, num_runs)):
            _ = model(dummy)

    if device.type == "cuda":
        torch.cuda.synchronize()

    latencies_ms: list[float] = []
    with torch.no_grad():
        for _ in range(num_runs):
            t0 = time.perf_counter()
            _ = model(dummy)
            if device.type == "cuda":
                torch.cuda.synchronize()
            latencies_ms.append((time.perf_counter() - t0) * 1000)

    latencies_np = np.array(latencies_ms)
    result = {
        "device": str(device),
        "batch_size": batch_size,
        "num_runs": num_runs,
        "avg_ms": float(latencies_np.mean()),
        "p50_ms": float(np.percentile(latencies_np, 50)),
        "p95_ms": float(np.percentile(latencies_np, 95)),
        "p99_ms": float(np.percentile(latencies_np, 99)),
    }
    log.info(
        f"Inference benchmark [{device}, bs={batch_size}]: "
        f"avg={result['avg_ms']:.2f}ms  "
        f"p50={result['p50_ms']:.2f}ms  "
        f"p95={result['p95_ms']:.2f}ms  "
        f"p99={result['p99_ms']:.2f}ms"
    )
    return result


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_evaluation_report(
    metrics: dict,
    model_name: str,
    model_path: str | Path,
    benchmark_results: Optional[dict],
    output_path: Path,
) -> None:
    """Save evaluation results as JSON + Markdown summary."""
    output_path.mkdir(parents=True, exist_ok=True)

    # Count model parameters
    model = load_model(model_path, model_name)
    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    model_size_mb = Path(model_path).stat().st_size / (1024 ** 2)

    # Build serialisable metrics (strip numpy arrays)
    report: dict = {
        "model_name": model_name,
        "model_path": str(model_path),
        "model_size_mb": round(model_size_mb, 2),
        "total_params": total_params,
        "trainable_params": trainable_params,
        "overall_top1": metrics["overall_top1"],
        "overall_top3": metrics["overall_top3"],
        "per_category": metrics["per_category"],
        "per_class_top1": metrics["per_class_top1"],
        "total_samples": metrics["total_samples"],
    }
    if benchmark_results:
        report["benchmark"] = benchmark_results

    json_path = output_path / f"eval_{model_name}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    log.info(f"JSON report saved → {json_path}")

    # Markdown summary
    md_lines = [
        f"# KINETIC Calorie AI — Evaluation Report",
        f"",
        f"**Model:** `{model_name}`  ",
        f"**Checkpoint:** `{model_path}`  ",
        f"**Size:** {model_size_mb:.2f} MB  ",
        f"**Parameters:** {total_params:,} total / {trainable_params:,} trainable  ",
        f"",
        f"## Overall Accuracy",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Top-1 Accuracy | **{metrics['overall_top1']:.2%}** |",
        f"| Top-3 Accuracy | **{metrics['overall_top3']:.2%}** |",
        f"| Test Samples | {metrics['total_samples']:,} |",
        f"",
        f"## Per-Category Accuracy",
        f"| Category | Top-1 |",
        f"|----------|-------|",
    ]
    for cat, acc in sorted(metrics["per_category"].items(), key=lambda x: -x[1]):
        md_lines.append(f"| {cat.replace('_', ' ').title()} | {acc:.2%} |")

    if benchmark_results:
        md_lines += [
            f"",
            f"## Inference Benchmark",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Device | {benchmark_results['device']} |",
            f"| Batch Size | {benchmark_results['batch_size']} |",
            f"| Avg Latency | {benchmark_results['avg_ms']:.2f} ms |",
            f"| p50 Latency | {benchmark_results['p50_ms']:.2f} ms |",
            f"| p95 Latency | {benchmark_results['p95_ms']:.2f} ms |",
            f"| p99 Latency | {benchmark_results['p99_ms']:.2f} ms |",
        ]

    # Top-10 worst classes
    per_class = metrics["per_class_top1"]
    worst = sorted(per_class.items(), key=lambda x: x[1])[:10]
    md_lines += [
        f"",
        f"## Top-10 Hardest Classes",
        f"| Class | Top-1 Acc |",
        f"|-------|-----------|",
    ]
    for cls, acc in worst:
        md_lines.append(f"| {cls} | {acc:.2%} |")

    md_path = output_path / f"eval_{model_name}.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    log.info(f"Markdown report saved → {md_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="KINETIC Calorie AI Evaluation")
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--model-name", type=str, required=True,
                        choices=["mobilenet_v3_small", "mobilenet_v3_large",
                                 "efficientnet_b0", "efficientnet_b3", "resnet50"])
    parser.add_argument("--dataset-root", type=Path, default=DATASET_ROOT)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--benchmark", action="store_true",
                        help="Run inference latency benchmark")
    parser.add_argument("--benchmark-runs", type=int, default=100)
    parser.add_argument("--output-dir", type=Path, default=REPORTS_DIR)
    parser.add_argument("--confusion-matrix", action="store_true",
                        help="Generate and save confusion matrix PNG")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info(f"Device: {device}")

    # Load model
    model = load_model(args.model_path, args.model_name)
    model.to(device)

    # Test loader
    test_path = args.dataset_root / "test"
    test_loader = get_val_loader(test_path, args.batch_size, args.num_workers)
    class_names: list[str] = test_loader.dataset.classes  # type: ignore[attr-defined]

    # Evaluate
    metrics = evaluate_model(model, test_loader, device, class_names)

    # Confusion matrix
    if args.confusion_matrix:
        cm = compute_confusion_matrix(
            metrics["all_predictions"],
            metrics["all_labels"],
            class_names,
            output_path=args.output_dir / f"confusion_matrix_{args.model_name}.png",
        )
        confused = find_confused_classes(cm, class_names, top_k=10)
        log.info("Top-10 most confused pairs:")
        for true_cls, pred_cls, count in confused:
            log.info(f"  {true_cls:30s} → {pred_cls:30s}  ({count}x)")

    # Benchmark
    benchmark_results = None
    if args.benchmark:
        benchmark_results = benchmark_inference(
            model, device, num_runs=args.benchmark_runs, batch_size=1
        )
        if torch.cuda.is_available():
            cpu_device = torch.device("cpu")
            cpu_model = load_model(args.model_path, args.model_name)
            benchmark_results["cpu"] = benchmark_inference(
                cpu_model, cpu_device, num_runs=50, batch_size=1
            )

    # Report
    generate_evaluation_report(
        metrics,
        args.model_name,
        args.model_path,
        benchmark_results,
        args.output_dir,
    )


if __name__ == "__main__":
    main()
