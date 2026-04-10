"""
KINETIC Calorie AI — Custom Dataset Classes
PyTorch Dataset implementations for:
1. KineticFoodDataset  — standard ImageFolder-compatible (single-label)
2. KineticThaliDataset — for mixed plate detection (multi-label)
3. AugmentedDataset    — wraps any dataset with on-the-fly augmentation
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Callable, Optional, Union

import torch
import torch.nn.functional as F
from PIL import Image, UnidentifiedImageError
from torch import Tensor
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms
from torchvision.datasets import ImageFolder

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Normalisation constants (ImageNet stats — used for all pretrained models)
# ---------------------------------------------------------------------------

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]

# ---------------------------------------------------------------------------
# Transform pipelines
# ---------------------------------------------------------------------------

KINETIC_TRAIN_TRANSFORM = transforms.Compose([
    # Geometry
    transforms.RandomResizedCrop(224, scale=(0.7, 1.0), ratio=(0.75, 1.333)),
    transforms.RandomHorizontalFlip(p=0.5),
    transforms.RandomRotation(degrees=15),
    # Colour — simulate varied lighting in Indian kitchens / restaurants
    transforms.ColorJitter(
        brightness=0.3,
        contrast=0.3,
        saturation=0.3,
        hue=0.08,
    ),
    # Occasional blur (camera shake / shallow DOF)
    transforms.RandomApply([transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.5))], p=0.2),
    # Perspective distortion (top-down vs angled plate shots)
    transforms.RandomPerspective(distortion_scale=0.3, p=0.3),
    # Standard conversion + normalise
    transforms.ToTensor(),
    transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    # Random erasing simulates partial occlusion (e.g. hands, utensils)
    transforms.RandomErasing(p=0.15, scale=(0.02, 0.1), ratio=(0.3, 3.3), value=0),
])

KINETIC_VAL_TRANSFORM = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_valid_image(path: Path) -> bool:
    """Quick check that a file is a readable image (no full decode)."""
    try:
        with Image.open(path) as img:
            img.verify()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 1. KineticFoodDataset
# ---------------------------------------------------------------------------

class KineticFoodDataset(Dataset):
    """
    ImageFolder-compatible single-label food recognition dataset.

    Directory structure:
        root/
          idli/
            001.jpg
          dosa_plain/
            001.jpg
          ...

    Returns (image_tensor, label_idx, image_path) on __getitem__.

    Filters out corrupt images at construction time (controlled by validate_images).
    Soft-labels via mixup are handled in the training loop, not here.
    """

    def __init__(
        self,
        root: Union[str, Path],
        transform: Optional[Callable] = None,
        validate_images: bool = False,
    ):
        """
        Args:
            root: Path to the class-subdirectory image folder
            transform: torchvision transform applied to each image
            validate_images: If True, scan all files and skip corrupt images
                             (slow on first run but prevents DataLoader crashes)
        """
        self.root = Path(root)
        self.transform = transform or KINETIC_VAL_TRANSFORM

        if not self.root.exists():
            raise FileNotFoundError(f"Dataset root not found: {self.root}")

        # Discover classes and build label mapping
        self.classes: list[str] = sorted([
            d.name for d in self.root.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ])
        if not self.classes:
            raise ValueError(f"No class subdirectories found under {self.root}")

        self.class_to_idx: dict[str, int] = {cls: i for i, cls in enumerate(self.classes)}

        # Collect (image_path, label_idx) pairs
        EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        self.samples: list[tuple[Path, int]] = []
        skipped = 0

        for cls_name in self.classes:
            cls_dir = self.root / cls_name
            label_idx = self.class_to_idx[cls_name]
            for img_path in cls_dir.iterdir():
                if img_path.suffix.lower() not in EXTENSIONS:
                    continue
                if validate_images and not _is_valid_image(img_path):
                    log.warning(f"Skipping corrupt image: {img_path}")
                    skipped += 1
                    continue
                self.samples.append((img_path, label_idx))

        if skipped:
            log.info(f"Skipped {skipped} corrupt images during dataset scan")

        log.info(
            f"KineticFoodDataset: {len(self.samples):,} images, "
            f"{len(self.classes)} classes — {self.root}"
        )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> tuple[Tensor, int, str]:
        """Returns (image_tensor, label_idx, image_path_str)."""
        img_path, label_idx = self.samples[index]
        try:
            img = Image.open(img_path).convert("RGB")
        except (UnidentifiedImageError, OSError) as e:
            log.warning(f"Failed to open {img_path}: {e} — returning blank tensor")
            img = Image.new("RGB", (224, 224), color=(128, 128, 128))

        if self.transform:
            img = self.transform(img)

        return img, label_idx, str(img_path)

    def get_label_counts(self) -> dict[str, int]:
        """Return {class_name: sample_count} for all classes."""
        counts: dict[str, int] = {cls: 0 for cls in self.classes}
        for _, label_idx in self.samples:
            counts[self.classes[label_idx]] += 1
        return counts


# ---------------------------------------------------------------------------
# 2. KineticThaliDataset
# ---------------------------------------------------------------------------

class KineticThaliDataset(Dataset):
    """
    Multi-label dataset for Thali plate recognition.

    A thali typically contains multiple food components (rice, dal, sabzi, papad …).
    This dataset handles images annotated with multiple labels simultaneously.

    Annotation format (JSON file per image OR single annotations.json):
        {
          "images/thali_001.jpg": ["rice", "dal_makhani", "roti", "pickle"],
          "images/thali_002.jpg": ["biryani_chicken", "raita", "mirchi_salan"],
          ...
        }

    Returns (image_tensor, multi_hot_label, image_path) on __getitem__.
    multi_hot_label is a float32 Tensor of shape [num_classes].
    """

    def __init__(
        self,
        root: Union[str, Path],
        annotations_file: Union[str, Path],
        class_list: list[str],
        transform: Optional[Callable] = None,
    ):
        """
        Args:
            root: Base directory for image files
            annotations_file: Path to annotations.json
            class_list: Ordered list of all class names (defines label vector order)
            transform: torchvision transform for each image
        """
        self.root = Path(root)
        self.transform = transform or KINETIC_VAL_TRANSFORM
        self.class_to_idx: dict[str, int] = {cls: i for i, cls in enumerate(class_list)}
        self.classes = class_list
        self.num_classes = len(class_list)

        annotations_path = Path(annotations_file)
        if not annotations_path.exists():
            raise FileNotFoundError(f"Annotations file not found: {annotations_path}")

        with open(annotations_path, "r", encoding="utf-8") as f:
            raw_annotations: dict[str, list[str]] = json.load(f)

        EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        self.samples: list[tuple[Path, list[int]]] = []
        unknown_classes: set[str] = set()

        for rel_path, labels in raw_annotations.items():
            img_path = self.root / rel_path
            if not img_path.exists():
                log.warning(f"Image not found — skipping: {img_path}")
                continue

            label_indices: list[int] = []
            for lbl in labels:
                if lbl in self.class_to_idx:
                    label_indices.append(self.class_to_idx[lbl])
                else:
                    unknown_classes.add(lbl)

            if label_indices:
                self.samples.append((img_path, label_indices))

        if unknown_classes:
            log.warning(
                f"Encountered {len(unknown_classes)} unknown labels in annotations: "
                f"{sorted(unknown_classes)[:10]}..."
            )

        log.info(
            f"KineticThaliDataset: {len(self.samples):,} images, "
            f"{self.num_classes} classes — {self.root}"
        )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> tuple[Tensor, Tensor, str]:
        """Returns (image_tensor, multi_hot_label [float32], image_path_str)."""
        img_path, label_indices = self.samples[index]

        try:
            img = Image.open(img_path).convert("RGB")
        except (UnidentifiedImageError, OSError) as e:
            log.warning(f"Failed to open {img_path}: {e}")
            img = Image.new("RGB", (224, 224), color=(128, 128, 128))

        if self.transform:
            img = self.transform(img)

        # Build multi-hot label vector
        label_tensor = torch.zeros(self.num_classes, dtype=torch.float32)
        for idx in label_indices:
            label_tensor[idx] = 1.0

        return img, label_tensor, str(img_path)

    @staticmethod
    def collate_fn(batch: list) -> tuple[Tensor, Tensor, list[str]]:
        """Custom collate to handle variable-length label lists."""
        images, labels, paths = zip(*batch)
        return torch.stack(images), torch.stack(labels), list(paths)


# ---------------------------------------------------------------------------
# 3. AugmentedDataset
# ---------------------------------------------------------------------------

class AugmentedDataset(Dataset):
    """
    Wrapper that applies an augmentation transform on top of any base dataset.

    Useful for:
      - Adding test-time augmentation (TTA) on a val set
      - Applying MixUp / CutMix at dataset level (though usually done in the
        training loop)
      - Overriding transforms for ablation studies

    Passes through (tensor, label, path) triples unchanged except for the
    image transform replacement.
    """

    def __init__(
        self,
        base_dataset: Dataset,
        transform: Callable,
        apply_to_labels: bool = False,
    ):
        """
        Args:
            base_dataset: Any dataset returning (image, label, path)
            transform: New transform to apply to the PIL image OR tensor
            apply_to_labels: Unused (reserved for future label augmentation)
        """
        self.dataset = base_dataset
        self.transform = transform

    def __len__(self) -> int:
        return len(self.dataset)  # type: ignore[arg-type]

    def __getitem__(self, index: int):
        sample = self.dataset[index]
        # Unpack flexibly — base dataset may return 2 or 3 elements
        if len(sample) == 3:
            img, label, path = sample
        elif len(sample) == 2:
            img, label = sample
            path = ""
        else:
            raise ValueError(f"Unexpected dataset item length: {len(sample)}")

        # Re-open from path if the base dataset already returned a tensor
        # and we need to re-apply a PIL-based transform
        if isinstance(img, Tensor):
            # Convert tensor back to PIL for standard torchvision transforms
            import torchvision.transforms.functional as TF
            pil_img = TF.to_pil_image(img)
            img = self.transform(pil_img)
        else:
            img = self.transform(img)

        if path:
            return img, label, path
        return img, label


# ---------------------------------------------------------------------------
# DataLoader factories
# ---------------------------------------------------------------------------

def get_train_loader(
    dataset_path: Union[str, Path],
    batch_size: int,
    num_workers: int = 4,
    use_weighted_sampler: bool = False,
    pin_memory: bool = True,
    validate_images: bool = False,
) -> DataLoader:
    """
    Build a DataLoader for the training split.

    Args:
        dataset_path: Path to train/ directory
        batch_size: Mini-batch size
        num_workers: Parallel data-loading workers (set 0 on Windows if issues)
        use_weighted_sampler: If True, uses WeightedRandomSampler to handle
                              class imbalance (replaces class_weights in loss)
        pin_memory: Use pinned memory (faster CPU→GPU transfer on CUDA)
        validate_images: Scan and skip corrupt images at init

    Returns:
        DataLoader yielding (image_tensor, label_idx, path) batches
    """
    dataset_path = Path(dataset_path)
    dataset = KineticFoodDataset(
        root=dataset_path,
        transform=KINETIC_TRAIN_TRANSFORM,
        validate_images=validate_images,
    )

    sampler = None
    shuffle = True
    if use_weighted_sampler:
        weights = _build_sample_weights(dataset)
        sampler = WeightedRandomSampler(
            weights=weights,
            num_samples=len(weights),
            replacement=True,
        )
        shuffle = False  # mutually exclusive with sampler

    # On Windows, num_workers > 0 requires the __main__ guard in training scripts.
    # The training scripts already use `if __name__ == "__main__"` so this is safe.
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        sampler=sampler,
        num_workers=num_workers,
        pin_memory=pin_memory and torch.cuda.is_available(),
        drop_last=True,
        persistent_workers=num_workers > 0,
    )


def get_val_loader(
    dataset_path: Union[str, Path],
    batch_size: int,
    num_workers: int = 4,
    pin_memory: bool = True,
) -> DataLoader:
    """
    Build a DataLoader for validation / test splits.

    Uses deterministic KINETIC_VAL_TRANSFORM (no augmentation).
    """
    dataset_path = Path(dataset_path)
    dataset = KineticFoodDataset(
        root=dataset_path,
        transform=KINETIC_VAL_TRANSFORM,
        validate_images=False,
    )
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=pin_memory and torch.cuda.is_available(),
        drop_last=False,
        persistent_workers=num_workers > 0,
    )


# ---------------------------------------------------------------------------
# Class weight utilities
# ---------------------------------------------------------------------------

def _build_sample_weights(dataset: KineticFoodDataset) -> Tensor:
    """Build per-sample weights inverse-proportional to class frequency."""
    counts = dataset.get_label_counts()
    class_weights_map = {
        cls: 1.0 / max(count, 1)
        for cls, count in counts.items()
    }
    weights = torch.tensor(
        [class_weights_map[dataset.classes[label_idx]] for _, label_idx in dataset.samples],
        dtype=torch.float32,
    )
    return weights


def get_class_weights(dataset: KineticFoodDataset) -> Tensor:
    """
    Compute per-class weights for use in CrossEntropyLoss(weight=...).

    Weights are inverse-frequency normalised so that the mean weight = 1.

        weight_c = N_total / (N_classes * N_c)

    This follows scikit-learn's 'balanced' convention.

    Args:
        dataset: A KineticFoodDataset instance (must have samples populated)

    Returns:
        Float32 Tensor of shape [num_classes]
    """
    counts = dataset.get_label_counts()
    n_classes = len(dataset.classes)
    n_total = len(dataset.samples)

    weights: list[float] = []
    for cls in dataset.classes:
        n_c = counts.get(cls, 1)
        w = n_total / (n_classes * max(n_c, 1))
        weights.append(w)

    weight_tensor = torch.tensor(weights, dtype=torch.float32)
    log.info(
        f"Class weights: min={weight_tensor.min():.3f}, "
        f"max={weight_tensor.max():.3f}, "
        f"mean={weight_tensor.mean():.3f}"
    )
    return weight_tensor
