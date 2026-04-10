"""
KINETIC Calorie AI — Dataset Downloader
Downloads and organizes Indian food image datasets from:
1. Kaggle: maestros231/foodsight-100-dataset (FoodSight-100, 100 Indian dishes, 55k images)
2. Kaggle: ashishpadala/indian-food-images (20 classes, 2000 images)
3. HuggingFace: SohlHealth/enhanced-indian-food-classification (43 classes, 15404 images)
4. HuggingFace: rajistics/indian_food_images (20 classes, 6000+ images)
5. Food-101 via torchvision (101 classes including some Indian food)

Usage:
  python download_datasets.py --output ./datasets/raw
  python download_datasets.py --source kaggle --output ./datasets/raw
  python download_datasets.py --source huggingface --output ./datasets/raw
  python download_datasets.py --source food101 --output ./datasets/raw
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("download_datasets.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("kinetic.downloader")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

KAGGLE_DATASETS: List[Dict] = [
    {
        "slug": "maestros231/foodsight-100-dataset",
        "name": "foodsight_100",
        "description": "FoodSight-100: 100 Indian dishes, ~55k images",
    },
    {
        "slug": "ashishpadala/indian-food-images",
        "name": "indian_food_20",
        "description": "20 Indian food classes, ~2000 images",
    },
]

HUGGINGFACE_DATASETS: List[Dict] = [
    {
        "name": "SohlHealth/enhanced-indian-food-classification",
        "local_name": "enhanced_indian_food",
        "description": "43 classes, 15404 images",
        "split": "train",
        "image_col": "image",
        "label_col": "label",
    },
    {
        "name": "rajistics/indian_food_images",
        "local_name": "rajistics_indian_food",
        "description": "20 classes, 6000+ images",
        "split": "train",
        "image_col": "image",
        "label_col": "label",
    },
]

# Indian-relevant classes in Food-101
FOOD101_INDIAN_CLASSES = {
    "samosa",
    "biryani",
    "dosa",
    "gulab_jamun",
    "naan",
    "palak_paneer",
    "pav_bhaji",
    "chicken_curry",
    "butter_chicken",
    "rasgulla",
    "kheer",
    "jalebi",
    "lassi",
    "chai",
    "idli",
    "pakora",
    "tandoori_chicken",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_kaggle_credentials() -> bool:
    """Verify ~/.kaggle/kaggle.json or KAGGLE_* env vars are set."""
    kaggle_json = Path.home() / ".kaggle" / "kaggle.json"
    if kaggle_json.exists():
        return True
    if os.environ.get("KAGGLE_USERNAME") and os.environ.get("KAGGLE_KEY"):
        return True
    return False


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _count_images_in_dir(directory: Path) -> Tuple[int, Dict[str, int]]:
    """Return (total_count, {class_name: count}) for an ImageFolder-style dir."""
    total = 0
    per_class: Dict[str, int] = {}
    extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    for class_dir in sorted(directory.iterdir()):
        if class_dir.is_dir():
            count = sum(
                1 for f in class_dir.rglob("*") if f.suffix.lower() in extensions
            )
            per_class[class_dir.name] = count
            total += count
    return total, per_class


def _print_dataset_stats(name: str, dataset_path: Path) -> None:
    """Print per-class image counts for a dataset directory."""
    if not dataset_path.exists():
        log.warning("Stats requested for non-existent path: %s", dataset_path)
        return
    total, per_class = _count_images_in_dir(dataset_path)
    log.info("=" * 60)
    log.info("Dataset: %s  |  Path: %s", name, dataset_path)
    log.info("Total images: %d  |  Classes: %d", total, len(per_class))
    log.info("-" * 60)
    for cls, cnt in sorted(per_class.items(), key=lambda x: -x[1]):
        log.info("  %-40s  %4d images", cls, cnt)
    log.info("=" * 60)


# ---------------------------------------------------------------------------
# Food-101
# ---------------------------------------------------------------------------

def download_food101(output_dir: Path) -> Path:
    """
    Download Food-101 via torchvision and copy Indian-relevant classes to output_dir.
    Returns the destination directory with ImageFolder layout.
    """
    try:
        import torchvision
    except ImportError:
        log.error("torchvision not installed. Run: pip install torchvision")
        raise

    dest = _ensure_dir(output_dir / "food101_indian")
    download_root = output_dir / "_food101_raw"
    _ensure_dir(download_root)

    log.info("Downloading Food-101 via torchvision (this may take a while)…")
    for split in ("train", "test"):
        dataset = torchvision.datasets.Food101(
            root=str(download_root),
            split=split,
            download=True,
        )
        log.info("Food-101 %s split: %d samples", split, len(dataset))

        # torchvision stores images at <root>/food-101/images/<class>/<img>.jpg
        raw_images_root = download_root / "food-101" / "images"
        if not raw_images_root.exists():
            log.warning("Expected Food-101 images at %s — not found.", raw_images_root)
            break

        for class_dir in tqdm(list(raw_images_root.iterdir()), desc=f"Copying Food-101/{split}"):
            if class_dir.is_dir() and class_dir.name in FOOD101_INDIAN_CLASSES:
                dst_class = _ensure_dir(dest / class_dir.name)
                for img_file in class_dir.iterdir():
                    dst_file = dst_class / img_file.name
                    if not dst_file.exists():
                        shutil.copy2(img_file, dst_file)
        break  # images directory is shared between splits — copy once

    _print_dataset_stats("Food-101 (Indian classes)", dest)
    return dest


# ---------------------------------------------------------------------------
# Kaggle
# ---------------------------------------------------------------------------

def download_kaggle_indian_food(dataset_slug: str, output_dir: Path, local_name: str) -> Path:
    """
    Download a Kaggle dataset and return its extracted directory.

    Requires either:
      - ~/.kaggle/kaggle.json  (recommended)
      - KAGGLE_USERNAME + KAGGLE_KEY environment variables
    """
    if not _check_kaggle_credentials():
        raise EnvironmentError(
            "Kaggle credentials not found.\n"
            "Place your kaggle.json at ~/.kaggle/kaggle.json  OR\n"
            "set KAGGLE_USERNAME and KAGGLE_KEY environment variables."
        )

    try:
        import kaggle  # noqa: F401 — triggers auth
    except ImportError:
        log.error("kaggle package not installed. Run: pip install kaggle")
        raise

    dest = _ensure_dir(output_dir / local_name)
    zip_path = output_dir / f"{local_name}.zip"

    log.info("Downloading Kaggle dataset: %s → %s", dataset_slug, dest)

    cmd = [
        sys.executable, "-m", "kaggle", "datasets", "download",
        "-d", dataset_slug,
        "-p", str(output_dir),
        "--unzip",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        log.error("Kaggle download failed:\n%s", result.stderr)
        raise RuntimeError(f"Kaggle download failed for {dataset_slug}")

    log.info("Kaggle download complete: %s", dest)

    # If kaggle CLI unpacked into output_dir directly, move into dest
    if not any(dest.iterdir()) if dest.exists() else True:
        # Find the freshly extracted folder
        for item in output_dir.iterdir():
            if item.is_dir() and item != dest and item.name != "_food101_raw":
                log.info("Moving %s → %s", item, dest)
                shutil.move(str(item), str(dest))
                break

    if zip_path.exists():
        zip_path.unlink()

    _print_dataset_stats(local_name, dest)
    return dest


# ---------------------------------------------------------------------------
# HuggingFace
# ---------------------------------------------------------------------------

def download_huggingface_dataset(dataset_cfg: Dict, output_dir: Path) -> Path:
    """
    Download a HuggingFace dataset and save images in ImageFolder format.
    Each label gets its own subdirectory.
    """
    try:
        from datasets import load_dataset
    except ImportError:
        log.error("datasets package not installed. Run: pip install datasets")
        raise

    name = dataset_cfg["name"]
    local_name = dataset_cfg["local_name"]
    split = dataset_cfg.get("split", "train")
    image_col = dataset_cfg.get("image_col", "image")
    label_col = dataset_cfg.get("label_col", "label")

    dest = _ensure_dir(output_dir / local_name)

    log.info("Loading HuggingFace dataset: %s (split=%s)…", name, split)
    ds = load_dataset(name, split=split, trust_remote_code=True)

    # Resolve label names
    label_names: Optional[List[str]] = None
    if hasattr(ds.features.get(label_col, None), "names"):
        label_names = ds.features[label_col].names

    log.info("Saving %d images to %s…", len(ds), dest)
    for idx, sample in enumerate(tqdm(ds, desc=f"Saving {local_name}")):
        raw_label = sample[label_col]
        if label_names and isinstance(raw_label, int):
            label_str = label_names[raw_label]
        else:
            label_str = str(raw_label)
        label_str = label_str.lower().replace(" ", "_").replace("/", "_")

        class_dir = _ensure_dir(dest / label_str)
        img = sample[image_col]
        if not hasattr(img, "save"):
            # Convert raw bytes if necessary
            from PIL import Image
            import io
            img = Image.open(io.BytesIO(img))
        out_path = class_dir / f"{idx:06d}.jpg"
        if not out_path.exists():
            img.convert("RGB").save(out_path, "JPEG", quality=95)

    _print_dataset_stats(local_name, dest)
    return dest


# ---------------------------------------------------------------------------
# Organize into class folders
# ---------------------------------------------------------------------------

def organize_into_class_folders(
    source_dir: Path,
    dest_dir: Path,
    dataset_name: str,
    label_map: Optional[Dict[str, str]] = None,
) -> Path:
    """
    Walk source_dir expecting ImageFolder layout (<source>/<class>/<img>).
    Optionally remap class names via label_map {old_name: new_name}.
    Copies (hard-links where possible) into dest_dir.
    """
    _ensure_dir(dest_dir)
    extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    moved = 0
    skipped = 0

    for class_dir in tqdm(list(source_dir.iterdir()), desc=f"Organizing {dataset_name}"):
        if not class_dir.is_dir():
            continue
        class_name = class_dir.name.lower().replace(" ", "_").replace("-", "_")
        if label_map:
            class_name = label_map.get(class_name, class_name)

        out_class = _ensure_dir(dest_dir / class_name)
        for img_file in class_dir.rglob("*"):
            if img_file.suffix.lower() not in extensions:
                continue
            # Prefix with dataset to avoid collisions
            new_name = f"{dataset_name}_{img_file.stem}{img_file.suffix}"
            dst = out_class / new_name
            if dst.exists():
                skipped += 1
                continue
            try:
                shutil.copy2(img_file, dst)
                moved += 1
            except Exception as exc:
                log.warning("Could not copy %s: %s", img_file, exc)

    log.info("Organized %s: %d files copied, %d skipped (already exist)", dataset_name, moved, skipped)
    return dest_dir


# ---------------------------------------------------------------------------
# Merge datasets
# ---------------------------------------------------------------------------

def merge_datasets(
    dataset_dirs: List[Path],
    output_dir: Path,
    class_mapping: Optional[Dict[str, str]] = None,
) -> Path:
    """
    Merge multiple ImageFolder-style source directories into one unified directory.
    class_mapping can canonicalize variant spellings: {"dosa_plain": "plain_dosa", …}

    Deduplication is filename-based (dataset-prefixed names prevent false positives).
    """
    _ensure_dir(output_dir)
    extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    total_copied = 0
    total_skipped = 0

    log.info("Merging %d datasets → %s", len(dataset_dirs), output_dir)

    for src_dir in dataset_dirs:
        if not src_dir.exists():
            log.warning("Source dir does not exist, skipping: %s", src_dir)
            continue
        dataset_tag = src_dir.name

        for class_dir in tqdm(list(src_dir.iterdir()), desc=f"Merging {dataset_tag}"):
            if not class_dir.is_dir():
                continue
            raw_class = class_dir.name.lower().replace("-", "_").replace(" ", "_")
            canonical = class_mapping.get(raw_class, raw_class) if class_mapping else raw_class

            out_class = _ensure_dir(output_dir / canonical)
            for img_file in class_dir.rglob("*"):
                if img_file.suffix.lower() not in extensions:
                    continue
                dst = out_class / f"{dataset_tag}__{img_file.name}"
                if dst.exists():
                    total_skipped += 1
                    continue
                try:
                    shutil.copy2(img_file, dst)
                    total_copied += 1
                except Exception as exc:
                    log.warning("Merge copy failed %s: %s", img_file, exc)

    log.info("Merge complete: %d images copied, %d skipped", total_copied, total_skipped)
    _print_dataset_stats("merged", output_dir)
    return output_dir


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="KINETIC Calorie AI — Dataset Downloader",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("./datasets/raw"),
        help="Root directory for raw datasets (default: ./datasets/raw)",
    )
    parser.add_argument(
        "--source",
        choices=["all", "kaggle", "huggingface", "food101"],
        default="all",
        help="Which data source(s) to download (default: all)",
    )
    parser.add_argument(
        "--merge",
        action="store_true",
        default=True,
        help="Merge all downloaded datasets into merged/ after downloading",
    )
    parser.add_argument(
        "--no-merge",
        dest="merge",
        action="store_false",
        help="Skip merging step",
    )
    parser.add_argument(
        "--stats-only",
        action="store_true",
        help="Only print dataset statistics for existing downloads",
    )
    args = parser.parse_args()

    output_dir: Path = args.output.resolve()
    _ensure_dir(output_dir)

    log.info("KINETIC Calorie AI — Dataset Downloader")
    log.info("Output directory: %s", output_dir)

    if args.stats_only:
        for subdir in sorted(output_dir.iterdir()):
            if subdir.is_dir():
                _print_dataset_stats(subdir.name, subdir)
        return

    downloaded_dirs: List[Path] = []

    # ── Food-101 ────────────────────────────────────────────────────────────
    if args.source in ("all", "food101"):
        try:
            dest = download_food101(output_dir)
            downloaded_dirs.append(dest)
        except Exception as exc:
            log.error("Food-101 download failed: %s", exc)

    # ── Kaggle ───────────────────────────────────────────────────────────────
    if args.source in ("all", "kaggle"):
        for cfg in KAGGLE_DATASETS:
            try:
                dest = download_kaggle_indian_food(cfg["slug"], output_dir, cfg["name"])
                downloaded_dirs.append(dest)
            except Exception as exc:
                log.error("Kaggle [%s] download failed: %s", cfg["slug"], exc)

    # ── HuggingFace ──────────────────────────────────────────────────────────
    if args.source in ("all", "huggingface"):
        for cfg in HUGGINGFACE_DATASETS:
            try:
                dest = download_huggingface_dataset(cfg, output_dir)
                downloaded_dirs.append(dest)
            except Exception as exc:
                log.error("HuggingFace [%s] download failed: %s", cfg["name"], exc)

    # ── Merge ────────────────────────────────────────────────────────────────
    if args.merge and downloaded_dirs:
        # Import canonical class mapping for normalization
        try:
            from class_mapping import KINETIC_FOOD_CLASSES

            variant_to_canonical: Dict[str, str] = {}
            for label, info in KINETIC_FOOD_CLASSES.items():
                for variant in info.get("regional_variants", []):
                    v = variant.lower().replace(" ", "_").replace("-", "_")
                    variant_to_canonical[v] = label
        except ImportError:
            log.warning("class_mapping.py not found — merging without label normalization.")
            variant_to_canonical = {}

        merged_dir = output_dir / "merged"
        merge_datasets(downloaded_dirs, merged_dir, variant_to_canonical)

        # Save metadata
        meta = {
            "sources": [str(d) for d in downloaded_dirs],
            "merged_path": str(merged_dir),
        }
        meta_path = merged_dir / "_kinetic_meta.json"
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        log.info("Metadata saved → %s", meta_path)

    log.info("All downloads complete.")


if __name__ == "__main__":
    main()
