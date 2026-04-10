"""
KINETIC Calorie AI — Synthetic Data Augmentation
For classes with <100 images, augment via:
1. Heavy augmentation of existing images (flip, rotate, crop, color jitter, blur, noise)
2. Document Gemini Vision captioning capability for semi-supervised learning
3. Provide Open Images V7 filter script to extract Indian food classes

This does NOT call any paid API — it documents the approach and implements
local augmentation only.
"""

import argparse
import json
import logging
import random
import sys
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("scrape_augment.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("kinetic.augment")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
JPEG_QUALITY = 92
TARGET_SIZE = (224, 224)

# ---------------------------------------------------------------------------
# Low-level PIL augmentation primitives
# ---------------------------------------------------------------------------

def _random_brightness(img: Image.Image, lo: float = 0.5, hi: float = 1.5) -> Image.Image:
    factor = random.uniform(lo, hi)
    return ImageEnhance.Brightness(img).enhance(factor)


def _random_contrast(img: Image.Image, lo: float = 0.5, hi: float = 1.8) -> Image.Image:
    factor = random.uniform(lo, hi)
    return ImageEnhance.Contrast(img).enhance(factor)


def _random_saturation(img: Image.Image, lo: float = 0.4, hi: float = 1.8) -> Image.Image:
    factor = random.uniform(lo, hi)
    return ImageEnhance.Color(img).enhance(factor)


def _random_sharpness(img: Image.Image, lo: float = 0.0, hi: float = 3.0) -> Image.Image:
    factor = random.uniform(lo, hi)
    return ImageEnhance.Sharpness(img).enhance(factor)


def _random_rotation(img: Image.Image, max_angle: float = 25.0) -> Image.Image:
    angle = random.uniform(-max_angle, max_angle)
    return img.rotate(angle, expand=False, fillcolor=(128, 128, 128))


def _random_flip(img: Image.Image) -> Image.Image:
    if random.random() < 0.5:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    if random.random() < 0.1:
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    return img


def _random_crop_resize(img: Image.Image, min_ratio: float = 0.65) -> Image.Image:
    w, h = img.size
    ratio = random.uniform(min_ratio, 1.0)
    cw, ch = int(w * ratio), int(h * ratio)
    left = random.randint(0, w - cw)
    top = random.randint(0, h - ch)
    return img.crop((left, top, left + cw, top + ch)).resize((w, h), Image.LANCZOS)


def _random_gaussian_blur(img: Image.Image, max_radius: float = 2.5) -> Image.Image:
    radius = random.uniform(0.3, max_radius)
    return img.filter(ImageFilter.GaussianBlur(radius=radius))


def _random_perspective(img: Image.Image, distortion: float = 0.2) -> Image.Image:
    """Apply a random perspective warp using 4-point transform."""
    w, h = img.size
    d = int(min(w, h) * distortion)
    coeffs = [
        random.randint(0, d), random.randint(0, d),
        random.randint(w - d, w), random.randint(0, d),
        random.randint(w - d, w), random.randint(h - d, h),
        random.randint(0, d), random.randint(h - d, h),
    ]
    return img.transform((w, h), Image.PERSPECTIVE, coeffs, Image.BICUBIC)


def _add_gaussian_noise(img: Image.Image, sigma: float = 12.0) -> Image.Image:
    """Add Gaussian noise via numpy."""
    arr = np.array(img, dtype=np.float32)
    noise = np.random.normal(0, sigma, arr.shape)
    noisy = np.clip(arr + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(noisy)


def _random_posterize(img: Image.Image) -> Image.Image:
    bits = random.randint(4, 7)
    return ImageOps.posterize(img, bits)


def _random_solarize(img: Image.Image) -> Image.Image:
    threshold = random.randint(100, 200)
    return ImageOps.solarize(img, threshold)


def _random_equalize(img: Image.Image) -> Image.Image:
    return ImageOps.equalize(img)


def _simulate_jpeg_compression(img: Image.Image, quality_range: Tuple[int, int] = (40, 85)) -> Image.Image:
    """Simulate varying JPEG compression artifacts."""
    buf = BytesIO()
    quality = random.randint(*quality_range)
    img.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).copy()


# ---------------------------------------------------------------------------
# Domain-specific augmentations for Indian food / gym cafeteria conditions
# ---------------------------------------------------------------------------

def apply_low_light_simulation(image: Image.Image) -> Image.Image:
    """
    Simulate low-light cafeteria / canteen conditions common in gym environments.
    Pipeline:
      1. Reduce brightness significantly (0.25–0.55)
      2. Slight desaturation (colour temperature shift in poor lighting)
      3. Add grain/noise typical of phone cameras in dark conditions
      4. Apply mild warm colour cast (sodium vapour / fluorescent tinge)
    """
    img = image.convert("RGB")

    # 1. Brightness drop
    img = ImageEnhance.Brightness(img).enhance(random.uniform(0.25, 0.55))

    # 2. Desaturate slightly
    img = ImageEnhance.Color(img).enhance(random.uniform(0.55, 0.80))

    # 3. Add sensor noise
    arr = np.array(img, dtype=np.float32)
    noise = np.random.normal(0, random.uniform(8.0, 20.0), arr.shape)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)

    # 4. Warm tint: boost R channel slightly, suppress B
    r, g, b = img.split()
    r = ImageEnhance.Brightness(r).enhance(random.uniform(1.05, 1.15))
    b = ImageEnhance.Brightness(b).enhance(random.uniform(0.85, 0.95))
    img = Image.merge("RGB", (r, g, b))

    # 5. Slight blur (motion / hand tremor)
    if random.random() < 0.4:
        img = img.filter(ImageFilter.GaussianBlur(radius=random.uniform(0.4, 1.2)))

    return img


def apply_mixed_plate_detection_prep(image: Image.Image) -> Image.Image:
    """
    Prepare images for thali / combo plate detection scenarios.
    Simulates overhead/angled phone shots of multi-item plates.
    Pipeline:
      1. Random perspective warp (simulate off-angle shot)
      2. Vignette effect (phone camera edges darkened)
      3. Mild over-exposure boost (bright cafeteria overhead lights)
      4. Simulate glare hotspot in one corner
    """
    img = image.convert("RGB").resize(TARGET_SIZE, Image.LANCZOS)
    w, h = img.size

    # 1. Perspective warp
    if random.random() < 0.65:
        img = _random_perspective(img, distortion=random.uniform(0.05, 0.18))

    # 2. Vignette
    arr = np.array(img, dtype=np.float32)
    cx, cy = w / 2, h / 2
    Y, X = np.ogrid[:h, :w]
    dist = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
    max_dist = np.sqrt(cx ** 2 + cy ** 2)
    vignette = 1.0 - (dist / max_dist) * random.uniform(0.25, 0.55)
    vignette = np.clip(vignette, 0, 1)[..., np.newaxis]
    arr = np.clip(arr * vignette, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)

    # 3. Mild over-exposure
    if random.random() < 0.4:
        img = ImageEnhance.Brightness(img).enhance(random.uniform(1.1, 1.35))

    # 4. Glare hotspot
    if random.random() < 0.35:
        arr = np.array(img, dtype=np.float32)
        gx = random.randint(0, w - 1)
        gy = random.randint(0, h - 1)
        Y2, X2 = np.ogrid[:h, :w]
        glare_r = random.randint(20, 60)
        glare_mask = np.exp(-((X2 - gx) ** 2 + (Y2 - gy) ** 2) / (2 * glare_r ** 2))
        glare_intensity = random.uniform(60, 150)
        arr = np.clip(arr + glare_mask[..., np.newaxis] * glare_intensity, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)

    return img


# ---------------------------------------------------------------------------
# Heavy augmentation pipeline
# ---------------------------------------------------------------------------

def _heavy_augment(img: Image.Image) -> Image.Image:
    """
    Apply a randomised heavy augmentation pipeline for rare-class oversampling.
    Each operation fires independently with its own probability so each
    generated image has a unique combination.
    """
    img = img.convert("RGB")

    # Geometric
    img = _random_flip(img)
    if random.random() < 0.7:
        img = _random_rotation(img, max_angle=25)
    if random.random() < 0.6:
        img = _random_crop_resize(img, min_ratio=0.65)
    if random.random() < 0.35:
        img = _random_perspective(img, distortion=random.uniform(0.05, 0.20))

    # Colour
    if random.random() < 0.75:
        img = _random_brightness(img)
    if random.random() < 0.75:
        img = _random_contrast(img)
    if random.random() < 0.65:
        img = _random_saturation(img)
    if random.random() < 0.40:
        img = _random_sharpness(img)

    # Special effects
    if random.random() < 0.30:
        img = _random_gaussian_blur(img)
    if random.random() < 0.20:
        img = _add_gaussian_noise(img, sigma=random.uniform(5, 18))
    if random.random() < 0.12:
        img = _random_posterize(img)
    if random.random() < 0.08:
        img = _random_solarize(img)
    if random.random() < 0.10:
        img = _random_equalize(img)
    if random.random() < 0.25:
        img = _simulate_jpeg_compression(img)

    # Domain-specific
    if random.random() < 0.18:
        img = apply_low_light_simulation(img)
    if random.random() < 0.12:
        img = apply_mixed_plate_detection_prep(img)

    return img


# ---------------------------------------------------------------------------
# augment_rare_class
# ---------------------------------------------------------------------------

def augment_rare_class(
    class_dir: Path,
    target_count: int = 300,
    seed: int = 42,
) -> int:
    """
    Generate augmented copies of images in *class_dir* until *target_count*
    is reached.  Augmented files are prefixed with 'aug_' and saved as JPEG.

    Returns the final image count for the class.
    """
    random.seed(seed)
    np.random.seed(seed)

    existing = sorted(
        [f for f in class_dir.iterdir() if f.suffix.lower() in IMAGE_EXTENSIONS]
    )
    current_count = len(existing)

    if current_count == 0:
        log.warning("Class dir '%s' has no images — skipping.", class_dir)
        return 0

    if current_count >= target_count:
        log.debug("Class '%s' already has %d images (target=%d) — skipping.",
                  class_dir.name, current_count, target_count)
        return current_count

    needed = target_count - current_count
    log.info("Augmenting '%s': %d → %d (+%d)", class_dir.name, current_count, target_count, needed)

    generated = 0
    with tqdm(total=needed, desc=f"  {class_dir.name}", leave=False) as pbar:
        while generated < needed:
            src = random.choice(existing)
            try:
                with Image.open(src) as img:
                    aug = _heavy_augment(img.convert("RGB"))
                aug_name = f"aug_{generated:05d}_{src.stem}.jpg"
                aug.save(class_dir / aug_name, "JPEG", quality=JPEG_QUALITY)
                generated += 1
                pbar.update(1)
            except Exception as exc:
                log.debug("Augment error [%s]: %s", src, exc)

    return target_count


# ---------------------------------------------------------------------------
# check_class_coverage
# ---------------------------------------------------------------------------

def check_class_coverage(
    dataset_path: Path,
    class_mapping: Optional[Dict] = None,
    min_images: int = 100,
) -> Dict[str, Dict]:
    """
    Compare actual image counts against the KINETIC class registry.
    Returns a report dict:
      {
        "missing_classes": [list of labels with 0 images],
        "sparse_classes": {label: count},   # 0 < count < min_images
        "adequate_classes": {label: count}, # count >= min_images
        "extra_classes": [dirs not in registry],
      }
    """
    if class_mapping is None:
        try:
            from class_mapping import KINETIC_FOOD_CLASSES
            class_mapping = KINETIC_FOOD_CLASSES
        except ImportError:
            log.warning("class_mapping.py not found — checking only against disk.")
            class_mapping = {}

    # Count images on disk
    disk_counts: Dict[str, int] = {}
    if dataset_path.exists():
        for class_dir in dataset_path.iterdir():
            if class_dir.is_dir():
                count = sum(
                    1 for f in class_dir.rglob("*")
                    if f.suffix.lower() in IMAGE_EXTENSIONS
                )
                disk_counts[class_dir.name] = count

    registered_labels = set(class_mapping.keys()) if class_mapping else set()
    disk_labels = set(disk_counts.keys())

    missing = sorted(registered_labels - disk_labels)
    extra = sorted(disk_labels - registered_labels)
    sparse = {
        lbl: disk_counts[lbl]
        for lbl in registered_labels & disk_labels
        if disk_counts[lbl] < min_images
    }
    adequate = {
        lbl: disk_counts[lbl]
        for lbl in registered_labels & disk_labels
        if disk_counts[lbl] >= min_images
    }

    report = {
        "dataset_path": str(dataset_path),
        "min_images_threshold": min_images,
        "total_registered_classes": len(registered_labels),
        "total_disk_classes": len(disk_labels),
        "missing_classes": missing,
        "sparse_classes": dict(sorted(sparse.items(), key=lambda x: x[1])),
        "adequate_classes": dict(sorted(adequate.items(), key=lambda x: -x[1])),
        "extra_classes": extra,
    }
    return report


# ---------------------------------------------------------------------------
# generate_augmentation_report
# ---------------------------------------------------------------------------

def generate_augmentation_report(
    dataset_path: Path,
    output_path: Optional[Path] = None,
    min_images: int = 100,
    target_images: int = 300,
) -> Dict:
    """
    Generate a comprehensive augmentation needs report for *dataset_path*.
    Lists which classes need more data, how many images to generate, and
    estimated augmentation multipliers.

    Saves JSON report to *output_path* (defaults to dataset_path/_aug_report.json).
    Returns the report dict.
    """
    coverage = check_class_coverage(dataset_path, min_images=min_images)

    aug_tasks = []
    for label, count in coverage["sparse_classes"].items():
        needed = target_images - count
        multiplier = round(target_images / max(count, 1), 1)
        aug_tasks.append({
            "label": label,
            "current_count": count,
            "target_count": target_images,
            "images_to_generate": needed,
            "augmentation_multiplier": multiplier,
            "priority": "critical" if count < 30 else ("high" if count < min_images else "medium"),
        })
    for label in coverage["missing_classes"]:
        aug_tasks.append({
            "label": label,
            "current_count": 0,
            "target_count": target_images,
            "images_to_generate": target_images,
            "augmentation_multiplier": float("inf"),
            "priority": "critical",
        })

    aug_tasks.sort(key=lambda x: x["current_count"])

    report = {
        **coverage,
        "augmentation_tasks": aug_tasks,
        "summary": {
            "classes_needing_augmentation": len(aug_tasks),
            "total_images_to_generate": sum(t["images_to_generate"] for t in aug_tasks if t["images_to_generate"] != float("inf")),
            "critical_priority": sum(1 for t in aug_tasks if t["priority"] == "critical"),
            "high_priority": sum(1 for t in aug_tasks if t["priority"] == "high"),
            "medium_priority": sum(1 for t in aug_tasks if t["priority"] == "medium"),
        },
    }

    if output_path is None:
        output_path = dataset_path / "_aug_report.json"
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    log.info("Augmentation report saved → %s", output_path)

    # Pretty-print summary
    log.info("=" * 60)
    log.info("AUGMENTATION REPORT: %s", dataset_path)
    log.info("  Classes needing augmentation : %d", report["summary"]["classes_needing_augmentation"])
    log.info("  Total new images to generate : %d", report["summary"]["total_images_to_generate"])
    log.info("  Critical priority (< 30 imgs): %d", report["summary"]["critical_priority"])
    log.info("  High priority (< %d imgs)   : %d", min_images, report["summary"]["high_priority"])
    log.info("  Missing from disk entirely   : %d", len(coverage["missing_classes"]))
    log.info("=" * 60)
    if coverage["missing_classes"]:
        log.info("Missing classes:")
        for lbl in coverage["missing_classes"][:20]:
            log.info("  - %s", lbl)
        if len(coverage["missing_classes"]) > 20:
            log.info("  ... and %d more", len(coverage["missing_classes"]) - 20)

    return report


# ---------------------------------------------------------------------------
# Batch augmentation runner
# ---------------------------------------------------------------------------

def run_augmentation(
    dataset_path: Path,
    target_count: int = 300,
    min_threshold: int = 100,
    dry_run: bool = False,
) -> None:
    """
    For every class under *dataset_path* with fewer than *min_threshold* images,
    call augment_rare_class() to reach *target_count*.
    """
    if not dataset_path.exists():
        log.error("Dataset path does not exist: %s", dataset_path)
        return

    class_dirs = [d for d in sorted(dataset_path.iterdir()) if d.is_dir()]
    log.info("Scanning %d class directories in %s…", len(class_dirs), dataset_path)

    tasks = []
    for class_dir in class_dirs:
        count = sum(1 for f in class_dir.iterdir() if f.suffix.lower() in IMAGE_EXTENSIONS)
        if count < min_threshold:
            tasks.append((class_dir, count))

    log.info("Found %d classes below threshold (%d images).", len(tasks), min_threshold)

    if dry_run:
        log.info("[DRY RUN] Would augment:")
        for class_dir, count in tasks:
            needed = target_count - count
            log.info("  %-40s %4d → %4d (+%d)", class_dir.name, count, target_count, needed)
        return

    for class_dir, count in tqdm(tasks, desc="Augmenting rare classes"):
        augment_rare_class(class_dir, target_count=target_count)

    log.info("Augmentation complete.")


# ---------------------------------------------------------------------------
# Gemini Vision semi-supervised approach documentation
# ---------------------------------------------------------------------------

GEMINI_APPROACH_NOTES = """
KINETIC Calorie AI — Gemini Vision Semi-Supervised Learning Approach
====================================================================

For classes with no or very few labeled images, we can use Google's
Gemini Vision API (gemini-1.5-pro-vision) for zero-shot classification
and caption generation to bootstrap labels.

WORKFLOW (not implemented here — requires paid API):
  1. Scrape raw images from Open Images V7 using class taxonomy filter
     (see open_images_filter_classes below for Indian food label mapping)
  2. Submit each image to Gemini with prompt:
       "Is this image showing [CLASS_NAME]? 
        If yes, describe the dish in detail including visible ingredients."
  3. Accept images where Gemini confidence > 0.85 as weakly labeled
  4. Use weakly labeled set for semi-supervised training with:
       - FixMatch / FlexMatch (pseudo-labeling)
       - MixMatch with consistency regularization
  5. Human-verify top-confidence predictions (spot-check 10%)

PROMPT TEMPLATE for Gemini Vision:
  "You are an Indian food recognition expert. 
   Look at this image and answer: 
   1. Does this image show [FOOD_NAME]? (yes/no/uncertain)
   2. If yes, rate your confidence 0-100.
   3. List 3 visible ingredients or characteristics."

API CALL (example, not run here):
  import google.generativeai as genai
  model = genai.GenerativeModel('gemini-1.5-pro')
  response = model.generate_content([prompt, image_part])

COST ESTIMATE:
  - Gemini 1.5 Flash: ~$0.0001/image → 100k images ≈ $10
  - Recommended for classes with < 50 images
"""

# ---------------------------------------------------------------------------
# Open Images V7 filter script
# ---------------------------------------------------------------------------

OPEN_IMAGES_INDIAN_FOOD_LABELS = {
    # Open Images V7 label → KINETIC canonical label
    "/m/0fb_6": "biryani",           # Biryani
    "/m/01f8m5": "samosa",           # Samosa
    "/m/01g6vj": "dosa",             # Dosa (plain)
    "/m/042tcq": "naan",             # Naan
    "/m/0fqfqc": "gulab_jamun",      # Gulab Jamun
    "/m/03zt6b": "kheer",            # Rice pudding / Kheer
    "/m/0306hj": "chicken_curry",    # Chicken curry
    "/m/04szw": "fish_curry",        # Fish (general) — needs manual filter
    "/m/0ky_r": "pakora",            # Fritter / Pakora
    "/m/09wknt": "rasgulla",         # Rasgulla
    "/m/01cqy5": "jalebi",           # Jalebi
    "/m/07v_x4z": "pav_bhaji",       # Pav bhaji
}


def generate_open_images_download_script(output_path: Path) -> None:
    """
    Generate a shell/Python script to download Indian food images from
    Open Images V7 using the official downloader.
    Writes a ready-to-run script to output_path.
    """
    script = '''#!/usr/bin/env python3
"""
Auto-generated by KINETIC scrape_augment.py
Downloads Indian food images from Open Images V7.

Requirements:
  pip install openimages fiftyone
  
Usage:
  python download_openimages.py --output ./datasets/raw/open_images_indian
"""
import argparse
from pathlib import Path

# Mapping: OpenImages class name → KINETIC label
CLASSES_TO_DOWNLOAD = {
    "Biryani": "biryani",
    "Samosa": "samosa",
    "Dosa": "plain_dosa",
    "Naan": "naan",
    "Gulab jamun": "gulab_jamun",
    "Jalebi": "jalebi",
    "Pakora": "pakora",
    "Kheer": "kheer",
    "Pav bhaji": "pav_bhaji",
    "Rasgulla": "rasgulla",
}

def download_via_fiftyone(output_dir: Path, max_samples: int = 500) -> None:
    import fiftyone as fo
    import fiftyone.zoo as foz
    
    output_dir.mkdir(parents=True, exist_ok=True)
    for class_name, kinetic_label in CLASSES_TO_DOWNLOAD.items():
        print(f"Downloading: {class_name} → {kinetic_label}")
        try:
            dataset = foz.load_zoo_dataset(
                "open-images-v7",
                split="train",
                label_types=["classifications"],
                classes=[class_name],
                max_samples=max_samples,
                dataset_dir=str(output_dir / "_fiftyone_cache"),
            )
            class_out = output_dir / kinetic_label
            class_out.mkdir(exist_ok=True)
            for sample in dataset:
                import shutil
                dst = class_out / Path(sample.filepath).name
                if not dst.exists():
                    shutil.copy2(sample.filepath, dst)
            print(f"  Saved {len(dataset)} images to {class_out}")
        except Exception as e:
            print(f"  Failed: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("./datasets/raw/open_images_indian"))
    parser.add_argument("--max-samples", type=int, default=500)
    args = parser.parse_args()
    download_via_fiftyone(args.output, args.max_samples)
'''
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(script, encoding="utf-8")
    log.info("Open Images download script written → %s", output_path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="KINETIC Calorie AI — Synthetic Data Augmentation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # augment sub-command
    aug_parser = subparsers.add_parser("augment", help="Augment rare classes in a dataset")
    aug_parser.add_argument("--dataset", type=Path, required=True, help="Path to ImageFolder dataset")
    aug_parser.add_argument("--target", type=int, default=300, help="Target images per class (default: 300)")
    aug_parser.add_argument("--min-threshold", type=int, default=100, help="Only augment classes below this count")
    aug_parser.add_argument("--dry-run", action="store_true", help="Show what would be done without writing files")

    # report sub-command
    rep_parser = subparsers.add_parser("report", help="Generate augmentation needs report")
    rep_parser.add_argument("--dataset", type=Path, required=True, help="Path to ImageFolder dataset")
    rep_parser.add_argument("--output", type=Path, default=None, help="Output JSON path")
    rep_parser.add_argument("--min-images", type=int, default=100)
    rep_parser.add_argument("--target-images", type=int, default=300)

    # coverage sub-command
    cov_parser = subparsers.add_parser("coverage", help="Check class coverage vs KINETIC registry")
    cov_parser.add_argument("--dataset", type=Path, required=True)
    cov_parser.add_argument("--min-images", type=int, default=100)

    # single-class augment
    cls_parser = subparsers.add_parser("augment-class", help="Augment a single class directory")
    cls_parser.add_argument("--class-dir", type=Path, required=True, help="Path to class image directory")
    cls_parser.add_argument("--target", type=int, default=300)
    cls_parser.add_argument("--seed", type=int, default=42)

    # gen-openimages-script
    oi_parser = subparsers.add_parser("gen-openimages-script", help="Generate Open Images download script")
    oi_parser.add_argument("--output", type=Path, default=Path("./download_openimages.py"))

    # gemini-notes
    subparsers.add_parser("gemini-notes", help="Print Gemini Vision semi-supervised approach notes")

    args = parser.parse_args()

    if args.command == "augment":
        run_augmentation(
            args.dataset,
            target_count=args.target,
            min_threshold=args.min_threshold,
            dry_run=args.dry_run,
        )

    elif args.command == "report":
        generate_augmentation_report(
            args.dataset,
            output_path=args.output,
            min_images=args.min_images,
            target_images=args.target_images,
        )

    elif args.command == "coverage":
        report = check_class_coverage(args.dataset, min_images=args.min_images)
        log.info("Coverage check for %s", args.dataset)
        log.info("  Registered classes : %d", report["total_registered_classes"])
        log.info("  Classes on disk    : %d", report["total_disk_classes"])
        log.info("  Missing from disk  : %d", len(report["missing_classes"]))
        log.info("  Sparse (< %d imgs): %d", args.min_images, len(report["sparse_classes"]))
        log.info("  Adequate           : %d", len(report["adequate_classes"]))
        log.info("  Extra (not in reg) : %d", len(report["extra_classes"]))
        if report["missing_classes"]:
            log.info("Missing: %s", ", ".join(report["missing_classes"][:10]))

    elif args.command == "augment-class":
        final = augment_rare_class(args.class_dir, target_count=args.target, seed=args.seed)
        log.info("Class '%s' now has %d images.", args.class_dir.name, final)

    elif args.command == "gen-openimages-script":
        generate_open_images_download_script(args.output)

    elif args.command == "gemini-notes":
        print(GEMINI_APPROACH_NOTES)


if __name__ == "__main__":
    main()
