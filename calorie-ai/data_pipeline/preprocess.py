"""
KINETIC Calorie AI — Image Preprocessing Pipeline
1. Resize all images to 224×224 (ImageNet standard)
2. Filter out corrupted/invalid images
3. Apply data augmentation (KINETIC_AUGMENTATION for training)
4. Split: 80% train / 10% val / 10% test (stratified)
5. Balance classes via oversampling (target 300+ images/class)
6. Export processed dataset in ImageFolder format

Usage:
  python preprocess.py --input ./datasets/raw/merged --output ./datasets/processed
  python preprocess.py --input ./datasets/raw/merged --output ./datasets/processed --target-per-class 500
"""

import argparse
import json
import logging
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageFilter, UnidentifiedImageError
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("preprocess.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("kinetic.preprocess")

# ---------------------------------------------------------------------------
# Torchvision transforms
# ---------------------------------------------------------------------------
try:
    import torch
    import torchvision.transforms as T
    import torchvision.transforms.functional as TF

    KINETIC_AUGMENTATION = T.Compose(
        [
            T.RandomResizedCrop(224, scale=(0.65, 1.0), ratio=(0.75, 1.33)),
            T.RandomHorizontalFlip(p=0.5),
            T.RandomVerticalFlip(p=0.1),
            T.RandomRotation(degrees=20),
            T.ColorJitter(brightness=0.4, contrast=0.4, saturation=0.4, hue=0.08),
            T.RandomGrayscale(p=0.05),
            T.RandomApply([T.GaussianBlur(kernel_size=3, sigma=(0.1, 2.0))], p=0.3),
            T.RandomPerspective(distortion_scale=0.25, p=0.3),
            T.ToTensor(),
            T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )

    KINETIC_EVAL_TRANSFORM = T.Compose(
        [
            T.Resize(256),
            T.CenterCrop(224),
            T.ToTensor(),
            T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )

    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    log.warning("torch/torchvision not available — augmentation will use PIL-only pipeline.")
    KINETIC_AUGMENTATION = None  # type: ignore[assignment]
    KINETIC_EVAL_TRANSFORM = None  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
TARGET_SIZE = (224, 224)
JPEG_QUALITY = 92


# ---------------------------------------------------------------------------
# Image validation
# ---------------------------------------------------------------------------

def validate_image(path: Path) -> bool:
    """
    Return True if the image at *path* can be opened and decoded without error.
    Checks for truncation, mode issues, and minimum size (32×32).
    """
    try:
        with Image.open(path) as img:
            img.verify()  # structural check — detects truncated files
        with Image.open(path) as img:
            img.load()    # force full decode
            if img.width < 32 or img.height < 32:
                return False
            # Must be convertible to RGB
            img.convert("RGB")
        return True
    except (UnidentifiedImageError, OSError, SyntaxError, Exception):
        return False


# ---------------------------------------------------------------------------
# Resize & save
# ---------------------------------------------------------------------------

def resize_and_save(
    src: Path,
    dst: Path,
    size: Tuple[int, int] = TARGET_SIZE,
    quality: int = JPEG_QUALITY,
) -> bool:
    """
    Open *src*, resize to *size* using high-quality Lanczos resampling,
    save as JPEG to *dst*. Returns False if the image is invalid.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(src) as img:
            img = img.convert("RGB")
            img = img.resize(size, Image.LANCZOS)
            img.save(dst, "JPEG", quality=quality, optimize=True)
        return True
    except Exception as exc:
        log.debug("resize_and_save failed [%s]: %s", src, exc)
        return False


# ---------------------------------------------------------------------------
# Dataset statistics
# ---------------------------------------------------------------------------

def generate_dataset_stats(dataset_path: Path) -> Dict[str, int]:
    """
    Walk an ImageFolder-style directory and return {class_name: image_count}.
    Also logs a human-readable summary.
    """
    stats: Dict[str, int] = {}
    total = 0
    for class_dir in sorted(dataset_path.iterdir()):
        if not class_dir.is_dir():
            continue
        count = sum(
            1
            for f in class_dir.rglob("*")
            if f.suffix.lower() in IMAGE_EXTENSIONS
        )
        stats[class_dir.name] = count
        total += count

    log.info("=" * 60)
    log.info("Dataset stats: %s", dataset_path)
    log.info("Classes: %d  |  Total images: %d", len(stats), total)
    log.info("-" * 60)
    if stats:
        min_cls = min(stats, key=stats.get)  # type: ignore[arg-type]
        max_cls = max(stats, key=stats.get)  # type: ignore[arg-type]
        avg = total // max(len(stats), 1)
        log.info(
            "  Min: %s (%d)  |  Max: %s (%d)  |  Avg: %d",
            min_cls, stats[min_cls], max_cls, stats[max_cls], avg,
        )
        log.info("-" * 60)
        for cls, cnt in sorted(stats.items(), key=lambda x: -x[1]):
            bar = "█" * min(cnt // 10, 50)
            log.info("  %-40s %4d  %s", cls, cnt, bar)
    log.info("=" * 60)

    # Save JSON alongside the dataset
    stats_file = dataset_path / "_kinetic_stats.json"
    stats_file.write_text(
        json.dumps({"classes": stats, "total": total}, indent=2), encoding="utf-8"
    )
    return stats


# ---------------------------------------------------------------------------
# Corrupt image filter
# ---------------------------------------------------------------------------

def filter_corrupt_images(dataset_path: Path) -> Tuple[int, int]:
    """
    Walk dataset_path (ImageFolder layout) and remove corrupted images.
    Returns (kept, removed).
    """
    all_images = [
        f
        for f in dataset_path.rglob("*")
        if f.suffix.lower() in IMAGE_EXTENSIONS
    ]
    removed = 0
    log.info("Validating %d images in %s…", len(all_images), dataset_path)
    for img_path in tqdm(all_images, desc="Validating"):
        if not validate_image(img_path):
            log.debug("Removing corrupt image: %s", img_path)
            img_path.unlink(missing_ok=True)
            removed += 1
    kept = len(all_images) - removed
    log.info("Validation complete: %d kept, %d removed (corrupt)", kept, removed)
    return kept, removed


# ---------------------------------------------------------------------------
# PIL-based augmentation (fallback and oversampling)
# ---------------------------------------------------------------------------

def _pil_augment(img: Image.Image) -> Image.Image:
    """Apply a random set of PIL-based augmentations to *img* (RGB)."""
    ops = []

    # Random horizontal flip
    if random.random() < 0.5:
        ops.append(lambda i: i.transpose(Image.FLIP_LEFT_RIGHT))

    # Random rotation ±20°
    if random.random() < 0.6:
        angle = random.uniform(-20, 20)
        ops.append(lambda i, a=angle: i.rotate(a, expand=False, fillcolor=(128, 128, 128)))

    # Color jitter via PIL ImageEnhance
    if random.random() < 0.7:
        from PIL import ImageEnhance
        factor = random.uniform(0.6, 1.4)
        ops.append(lambda i, f=factor: ImageEnhance.Brightness(i).enhance(f))

    if random.random() < 0.7:
        from PIL import ImageEnhance
        factor = random.uniform(0.6, 1.4)
        ops.append(lambda i, f=factor: ImageEnhance.Contrast(i).enhance(f))

    if random.random() < 0.5:
        from PIL import ImageEnhance
        factor = random.uniform(0.7, 1.3)
        ops.append(lambda i, f=factor: ImageEnhance.Saturation(i).enhance(f))

    # Slight blur
    if random.random() < 0.25:
        ops.append(lambda i: i.filter(ImageFilter.GaussianBlur(radius=random.uniform(0.5, 1.5))))

    # Random crop + resize back
    if random.random() < 0.5:
        w, h = img.size
        crop_ratio = random.uniform(0.75, 0.95)
        cw = int(w * crop_ratio)
        ch = int(h * crop_ratio)
        left = random.randint(0, w - cw)
        top = random.randint(0, h - ch)
        ops.append(
            lambda i, l=left, t=top, cw_=cw, ch_=ch: i.crop((l, t, l + cw_, t + ch_)).resize(
                i.size, Image.LANCZOS
            )
        )

    result = img.copy()
    for op in ops:
        result = op(result)
    return result


# ---------------------------------------------------------------------------
# Class balancing (oversampling with augmentation)
# ---------------------------------------------------------------------------

def balance_classes(
    dataset_path: Path,
    target_per_class: int = 300,
    augment: bool = True,
) -> Dict[str, int]:
    """
    For every class with fewer than *target_per_class* images, generate
    augmented copies until the target is reached.

    Returns {class_name: final_count}.
    """
    log.info("Balancing classes (target=%d/class) in %s", target_per_class, dataset_path)
    result: Dict[str, int] = {}

    for class_dir in tqdm(sorted(dataset_path.iterdir()), desc="Balancing classes"):
        if not class_dir.is_dir():
            continue
        images = [
            f
            for f in class_dir.iterdir()
            if f.suffix.lower() in IMAGE_EXTENSIONS
        ]
        current = len(images)

        if current >= target_per_class:
            result[class_dir.name] = current
            continue

        if current == 0:
            log.warning("Class %s has 0 images — skipping balance.", class_dir.name)
            result[class_dir.name] = 0
            continue

        needed = target_per_class - current
        aug_idx = 0

        while aug_idx < needed:
            src = random.choice(images)
            try:
                with Image.open(src) as img:
                    img = img.convert("RGB")
                    if augment:
                        aug_img = _pil_augment(img)
                    else:
                        aug_img = img.copy()
                out_name = f"aug_{aug_idx:05d}{src.suffix}"
                aug_img.save(class_dir / out_name, "JPEG", quality=JPEG_QUALITY)
                aug_idx += 1
            except Exception as exc:
                log.debug("Augment failed for %s: %s", src, exc)

        result[class_dir.name] = target_per_class
        log.debug("Balanced %s: %d → %d", class_dir.name, current, target_per_class)

    log.info("Balancing complete.")
    return result


# ---------------------------------------------------------------------------
# Stratified train/val/test split
# ---------------------------------------------------------------------------

def split_dataset(
    dataset_path: Path,
    output_path: Path,
    train: float = 0.8,
    val: float = 0.1,
    test: float = 0.1,
    seed: int = 42,
) -> Dict[str, Dict[str, int]]:
    """
    Stratified split of an ImageFolder-style dataset into train/val/test.
    Creates output_path/{train,val,test}/<class>/<images>.
    Returns per-split per-class counts.
    """
    assert abs(train + val + test - 1.0) < 1e-6, "Split ratios must sum to 1.0"
    random.seed(seed)

    splits = ("train", "val", "test")
    for split in splits:
        (output_path / split).mkdir(parents=True, exist_ok=True)

    split_stats: Dict[str, Dict[str, int]] = {s: {} for s in splits}

    for class_dir in tqdm(sorted(dataset_path.iterdir()), desc="Splitting"):
        if not class_dir.is_dir():
            continue
        images = sorted(
            [f for f in class_dir.iterdir() if f.suffix.lower() in IMAGE_EXTENSIONS]
        )
        random.shuffle(images)

        n = len(images)
        n_train = int(n * train)
        n_val = int(n * val)
        # remainder goes to test
        buckets = {
            "train": images[:n_train],
            "val":   images[n_train : n_train + n_val],
            "test":  images[n_train + n_val :],
        }

        for split_name, split_images in buckets.items():
            dst_class = output_path / split_name / class_dir.name
            dst_class.mkdir(parents=True, exist_ok=True)
            for img_path in split_images:
                dst = dst_class / img_path.name
                if not dst.exists():
                    shutil.copy2(img_path, dst)
            split_stats[split_name][class_dir.name] = len(split_images)

    # Log summary
    for split_name in splits:
        total = sum(split_stats[split_name].values())
        log.info("Split [%s]: %d classes, %d images", split_name, len(split_stats[split_name]), total)

    # Persist stats
    stats_path = output_path / "_kinetic_split_stats.json"
    stats_path.write_text(json.dumps(split_stats, indent=2), encoding="utf-8")
    log.info("Split stats saved → %s", stats_path)
    return split_stats


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------

def run_pipeline(
    input_dir: Path,
    output_dir: Path,
    target_per_class: int = 300,
    target_size: Tuple[int, int] = TARGET_SIZE,
    train_ratio: float = 0.8,
    val_ratio: float = 0.1,
    test_ratio: float = 0.1,
    skip_balance: bool = False,
    seed: int = 42,
) -> None:
    """End-to-end preprocessing: validate → resize → balance → split."""
    output_dir.mkdir(parents=True, exist_ok=True)

    # Step 1 — Copy and resize into output/resized/
    resized_dir = output_dir / "resized"
    resized_dir.mkdir(parents=True, exist_ok=True)
    log.info("Step 1/4 — Resizing images to %dx%d…", *target_size)

    all_classes = [d for d in sorted(input_dir.iterdir()) if d.is_dir()]
    for class_dir in tqdm(all_classes, desc="Resizing classes"):
        dst_class = resized_dir / class_dir.name
        dst_class.mkdir(parents=True, exist_ok=True)
        for img_path in class_dir.rglob("*"):
            if img_path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            dst = dst_class / (img_path.stem + ".jpg")
            if dst.exists():
                continue
            resize_and_save(img_path, dst, size=target_size)

    # Step 2 — Filter corrupt images
    log.info("Step 2/4 — Filtering corrupt images…")
    filter_corrupt_images(resized_dir)

    # Step 3 — Balance classes
    if not skip_balance:
        log.info("Step 3/4 — Balancing classes (target=%d/class)…", target_per_class)
        balance_classes(resized_dir, target_per_class=target_per_class)
    else:
        log.info("Step 3/4 — Skipping class balancing (--skip-balance).")

    # Step 4 — Stratified split
    log.info("Step 4/4 — Splitting dataset (train=%.0f%% / val=%.0f%% / test=%.0f%%)…",
             train_ratio * 100, val_ratio * 100, test_ratio * 100)
    split_dir = output_dir / "split"
    split_dataset(resized_dir, split_dir, train_ratio, val_ratio, test_ratio, seed=seed)

    # Final stats
    log.info("Pipeline complete. Split dataset at: %s", split_dir)
    for part in ("train", "val", "test"):
        generate_dataset_stats(split_dir / part)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="KINETIC Calorie AI — Image Preprocessing Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input", type=Path, required=True,
        help="Path to raw/merged ImageFolder-style dataset",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("./datasets/processed"),
        help="Root output directory (default: ./datasets/processed)",
    )
    parser.add_argument(
        "--target-per-class", type=int, default=300,
        help="Target image count per class after balancing (default: 300)",
    )
    parser.add_argument(
        "--size", type=int, default=224,
        help="Output image size in pixels, square (default: 224)",
    )
    parser.add_argument(
        "--train", type=float, default=0.8,
        help="Training split ratio (default: 0.8)",
    )
    parser.add_argument(
        "--val", type=float, default=0.1,
        help="Validation split ratio (default: 0.1)",
    )
    parser.add_argument(
        "--test", type=float, default=0.1,
        help="Test split ratio (default: 0.1)",
    )
    parser.add_argument(
        "--skip-balance", action="store_true",
        help="Skip class balancing step",
    )
    parser.add_argument(
        "--seed", type=int, default=42,
        help="Random seed for reproducibility (default: 42)",
    )
    parser.add_argument(
        "--stats-only", action="store_true",
        help="Only print stats for existing processed dataset",
    )
    args = parser.parse_args()

    if args.stats_only:
        generate_dataset_stats(args.input.resolve())
        return

    run_pipeline(
        input_dir=args.input.resolve(),
        output_dir=args.output.resolve(),
        target_per_class=args.target_per_class,
        target_size=(args.size, args.size),
        train_ratio=args.train,
        val_ratio=args.val,
        test_ratio=args.test,
        skip_balance=args.skip_balance,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
