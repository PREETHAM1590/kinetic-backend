"""
KINETIC Calorie AI — Fine-Tuning Pipeline
Fine-tune pretrained CNN on KINETIC Indian food dataset (200 classes).

Usage:
  python train.py --model mobilenet_v3_small --epochs 30 --batch-size 32
  python train.py --model efficientnet_b0 --epochs 40 --batch-size 32 --lr 1e-3
  python train.py --model resnet50 --epochs 50 --batch-size 64 --unfreeze-all

Expects dataset at ./datasets/processed/ in ImageFolder format:
  datasets/processed/
    train/
      idli/
        001.jpg ...
      dosa_plain/
        001.jpg ...
    val/
    test/
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import torch
import torch.nn as nn
import torch.optim as optim
from torch.cuda.amp import GradScaler, autocast
from torch.optim.lr_scheduler import OneCycleLR
from torch.utils.data import DataLoader
from torchvision import models

try:
    import wandb
    WANDB_AVAILABLE = True
except ImportError:
    WANDB_AVAILABLE = False

from dataset import get_train_loader, get_val_loader, get_class_weights

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("training.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

NUM_CLASSES = 200
DATASET_ROOT = Path("datasets/processed")
MODELS_DIR = Path("models")


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class EpochMetrics:
    epoch: int
    phase: int
    train_loss: float
    train_top1: float
    train_top3: float
    val_loss: float
    val_top1: float
    val_top3: float
    lr: float
    epoch_time_s: float


# ---------------------------------------------------------------------------
# Early Stopping
# ---------------------------------------------------------------------------

class EarlyStopping:
    """Stops training if validation metric doesn't improve for `patience` epochs."""

    def __init__(self, patience: int = 5, min_delta: float = 1e-4, mode: str = "max"):
        assert mode in ("min", "max"), "mode must be 'min' or 'max'"
        self.patience = patience
        self.min_delta = min_delta
        self.mode = mode
        self.best_value: Optional[float] = None
        self.counter = 0
        self.triggered = False

    def __call__(self, value: float) -> bool:
        """Returns True if training should stop."""
        if self.best_value is None:
            self.best_value = value
            return False

        if self.mode == "max":
            improved = value > self.best_value + self.min_delta
        else:
            improved = value < self.best_value - self.min_delta

        if improved:
            self.best_value = value
            self.counter = 0
        else:
            self.counter += 1
            log.info(f"EarlyStopping: no improvement for {self.counter}/{self.patience} epochs")
            if self.counter >= self.patience:
                self.triggered = True
                return True
        return False


# ---------------------------------------------------------------------------
# Model factory
# ---------------------------------------------------------------------------

def load_pretrained_model(model_name: str, num_classes: int) -> nn.Module:
    """Load a pretrained model and replace the classifier head for num_classes."""
    model_name = model_name.lower()

    if model_name == "mobilenet_v3_small":
        model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.IMAGENET1K_V1)
        in_features = model.classifier[3].in_features
        model.classifier[3] = nn.Linear(in_features, num_classes)

    elif model_name == "mobilenet_v3_large":
        model = models.mobilenet_v3_large(weights=models.MobileNet_V3_Large_Weights.IMAGENET1K_V2)
        in_features = model.classifier[3].in_features
        model.classifier[3] = nn.Linear(in_features, num_classes)

    elif model_name == "efficientnet_b0":
        model = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.IMAGENET1K_V1)
        in_features = model.classifier[1].in_features
        model.classifier[1] = nn.Linear(in_features, num_classes)

    elif model_name == "efficientnet_b3":
        model = models.efficientnet_b3(weights=models.EfficientNet_B3_Weights.IMAGENET1K_V1)
        in_features = model.classifier[1].in_features
        model.classifier[1] = nn.Linear(in_features, num_classes)

    elif model_name == "resnet50":
        model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
        in_features = model.fc.in_features
        model.fc = nn.Sequential(
            nn.Dropout(p=0.3),
            nn.Linear(in_features, num_classes),
        )

    else:
        raise ValueError(
            f"Unsupported model: {model_name}. "
            "Choose from: mobilenet_v3_small, mobilenet_v3_large, "
            "efficientnet_b0, efficientnet_b3, resnet50"
        )

    log.info(f"Loaded {model_name} with {num_classes}-class head")
    return model


# ---------------------------------------------------------------------------
# Freeze / Unfreeze helpers
# ---------------------------------------------------------------------------

def _get_backbone_and_head(model: nn.Module, model_name: str):
    """Return (backbone_params, head_params) by name groups."""
    if model_name.startswith("mobilenet"):
        return list(model.features.parameters()), list(model.classifier.parameters())
    elif model_name.startswith("efficientnet"):
        return list(model.features.parameters()), list(model.classifier.parameters())
    elif model_name == "resnet50":
        head_modules = [model.fc]
        head_params = []
        for m in head_modules:
            head_params.extend(m.parameters())
        backbone_params = [
            p for name, p in model.named_parameters()
            if not name.startswith("fc")
        ]
        return backbone_params, head_params
    else:
        raise ValueError(f"Unknown model for freeze: {model_name}")


def freeze_backbone(model: nn.Module, model_name: str) -> None:
    """Freeze all layers except the classifier head (Phase 1)."""
    for param in model.parameters():
        param.requires_grad = False

    if model_name.startswith("mobilenet"):
        for param in model.classifier.parameters():
            param.requires_grad = True
    elif model_name.startswith("efficientnet"):
        for param in model.classifier.parameters():
            param.requires_grad = True
    elif model_name == "resnet50":
        for param in model.fc.parameters():
            param.requires_grad = True
    else:
        raise ValueError(f"Unknown model for freeze: {model_name}")

    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    log.info(f"Backbone frozen — trainable params: {trainable:,} / {total:,}")


def unfreeze_last_blocks(model: nn.Module, model_name: str, n_blocks: int = 2) -> None:
    """Unfreeze the last n_blocks of the backbone (Phase 2)."""
    if model_name.startswith("mobilenet") or model_name.startswith("efficientnet"):
        blocks = list(model.features.children())
        for block in blocks[-n_blocks:]:
            for param in block.parameters():
                param.requires_grad = True

    elif model_name == "resnet50":
        # ResNet layers: layer1, layer2, layer3, layer4
        layers = [model.layer1, model.layer2, model.layer3, model.layer4]
        for layer in layers[-n_blocks:]:
            for param in layer.parameters():
                param.requires_grad = True
    else:
        raise ValueError(f"Unknown model for unfreeze: {model_name}")

    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    log.info(f"Unfroze last {n_blocks} blocks — trainable params: {trainable:,} / {total:,}")


def unfreeze_all(model: nn.Module) -> None:
    """Unfreeze all model parameters."""
    for param in model.parameters():
        param.requires_grad = True
    total = sum(p.numel() for p in model.parameters())
    log.info(f"All layers unfrozen — trainable params: {total:,}")


# ---------------------------------------------------------------------------
# Training / Validation loops
# ---------------------------------------------------------------------------

def _top_k_correct(output: torch.Tensor, target: torch.Tensor, k: int) -> int:
    """Count samples where the correct label is in the top-k predictions."""
    with torch.no_grad():
        _, pred = output.topk(k, dim=1, largest=True, sorted=True)
        correct = pred.eq(target.view(-1, 1).expand_as(pred))
        return correct.any(dim=1).sum().item()


def train_epoch(
    model: nn.Module,
    loader: DataLoader,
    optimizer: optim.Optimizer,
    criterion: nn.Module,
    device: torch.device,
    scaler: Optional[GradScaler] = None,
    scheduler=None,
) -> tuple[float, float, float]:
    """
    Run one training epoch.

    Returns:
        (avg_loss, top1_accuracy, top3_accuracy)
    """
    model.train()
    total_loss = 0.0
    top1_correct = 0
    top3_correct = 0
    total_samples = 0

    for batch_idx, (images, labels, _) in enumerate(loader):
        images = images.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)

        optimizer.zero_grad(set_to_none=True)

        if scaler is not None:
            with autocast():
                outputs = model(images)
                loss = criterion(outputs, labels)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            scaler.step(optimizer)
            scaler.update()
        else:
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

        if scheduler is not None:
            scheduler.step()

        batch_size = images.size(0)
        total_loss += loss.item() * batch_size
        top1_correct += _top_k_correct(outputs, labels, 1)
        top3_correct += _top_k_correct(outputs, labels, min(3, outputs.size(1)))
        total_samples += batch_size

        if batch_idx % 50 == 0:
            log.debug(
                f"  Batch [{batch_idx}/{len(loader)}] "
                f"loss={loss.item():.4f}"
            )

    avg_loss = total_loss / total_samples
    top1_acc = top1_correct / total_samples
    top3_acc = top3_correct / total_samples
    return avg_loss, top1_acc, top3_acc


def validate(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    device: torch.device,
) -> tuple[float, float, float]:
    """
    Run validation pass.

    Returns:
        (avg_loss, top1_accuracy, top3_accuracy)
    """
    model.eval()
    total_loss = 0.0
    top1_correct = 0
    top3_correct = 0
    total_samples = 0

    with torch.no_grad():
        for images, labels, _ in loader:
            images = images.to(device, non_blocking=True)
            labels = labels.to(device, non_blocking=True)

            outputs = model(images)
            loss = criterion(outputs, labels)

            batch_size = images.size(0)
            total_loss += loss.item() * batch_size
            top1_correct += _top_k_correct(outputs, labels, 1)
            top3_correct += _top_k_correct(outputs, labels, min(3, outputs.size(1)))
            total_samples += batch_size

    avg_loss = total_loss / total_samples
    top1_acc = top1_correct / total_samples
    top3_acc = top3_correct / total_samples
    return avg_loss, top1_acc, top3_acc


# ---------------------------------------------------------------------------
# Checkpoint helpers
# ---------------------------------------------------------------------------

def save_checkpoint(
    model: nn.Module,
    optimizer: optim.Optimizer,
    epoch: int,
    metrics: EpochMetrics,
    output_dir: Path,
    model_name: str,
    is_best: bool = False,
) -> Path:
    """Save model checkpoint with full metadata."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tag = "best" if is_best else f"epoch{epoch:03d}"
    filename = output_dir / f"kinetic_food_{model_name}_{tag}.pth"

    checkpoint = {
        "epoch": epoch,
        "model_name": model_name,
        "num_classes": NUM_CLASSES,
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "metrics": asdict(metrics),
        "pytorch_version": torch.__version__,
    }
    torch.save(checkpoint, filename)
    log.info(f"Checkpoint saved → {filename}")
    return filename


def load_checkpoint(checkpoint_path: str | Path, model: nn.Module) -> dict:
    """Load checkpoint into model, returns the full checkpoint dict."""
    ckpt = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    model.load_state_dict(ckpt["model_state_dict"])
    log.info(
        f"Loaded checkpoint from {checkpoint_path} "
        f"(epoch {ckpt['epoch']}, val_top1={ckpt['metrics']['val_top1']:.4f})"
    )
    return ckpt


# ---------------------------------------------------------------------------
# Main training loop
# ---------------------------------------------------------------------------

def train() -> None:
    parser = argparse.ArgumentParser(description="KINETIC Calorie AI Training")
    parser.add_argument("--model", default="mobilenet_v3_small",
                        choices=["mobilenet_v3_small", "mobilenet_v3_large",
                                 "efficientnet_b0", "efficientnet_b3", "resnet50"])
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--phase1-epochs", type=int, default=10,
                        help="Epochs with frozen backbone (Phase 1)")
    parser.add_argument("--unfreeze-blocks", type=int, default=2,
                        help="Number of backbone blocks to unfreeze in Phase 2")
    parser.add_argument("--unfreeze-all", action="store_true",
                        help="Unfreeze entire backbone in Phase 2")
    parser.add_argument("--dataset-root", type=Path, default=DATASET_ROOT)
    parser.add_argument("--output-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--num-workers", type=int, default=4)
    parser.add_argument("--patience", type=int, default=5,
                        help="Early stopping patience (epochs)")
    parser.add_argument("--resume", type=Path, default=None,
                        help="Resume from checkpoint path")
    parser.add_argument("--use-class-weights", action="store_true",
                        help="Weight loss by inverse class frequency")
    parser.add_argument("--wandb-project", type=str, default=None,
                        help="W&B project name (enables W&B logging)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    # Reproducibility
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info(f"Device: {device}")

    # W&B setup
    use_wandb = WANDB_AVAILABLE and args.wandb_project is not None
    if use_wandb:
        wandb.init(
            project=args.wandb_project,
            name=f"{args.model}_bs{args.batch_size}",
            config=vars(args),
        )
        log.info(f"W&B logging enabled → project: {args.wandb_project}")
    elif args.wandb_project and not WANDB_AVAILABLE:
        log.warning("wandb not installed — run `pip install wandb` to enable logging")

    # Data loaders
    train_dataset_path = args.dataset_root / "train"
    val_dataset_path = args.dataset_root / "val"

    train_loader = get_train_loader(train_dataset_path, args.batch_size, args.num_workers)
    val_loader = get_val_loader(val_dataset_path, args.batch_size, args.num_workers)
    log.info(
        f"Dataset — train: {len(train_loader.dataset):,} samples, "
        f"val: {len(val_loader.dataset):,} samples"
    )

    # Model
    model = load_pretrained_model(args.model, NUM_CLASSES)

    start_epoch = 1
    if args.resume:
        ckpt = load_checkpoint(args.resume, model)
        start_epoch = ckpt["epoch"] + 1

    # Loss
    if args.use_class_weights:
        class_weights = get_class_weights(train_loader.dataset).to(device)
        criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=0.1)
    else:
        criterion = nn.CrossEntropyLoss(label_smoothing=0.1)

    # Mixed precision scaler
    use_amp = device.type == "cuda"
    scaler = GradScaler() if use_amp else None

    # Early stopping
    early_stopping = EarlyStopping(patience=args.patience, mode="max")

    best_val_top1 = 0.0
    history: list[dict] = []

    # -----------------------------------------------------------------------
    # Training loop
    # -----------------------------------------------------------------------
    for epoch in range(start_epoch, args.epochs + 1):
        epoch_start = time.time()

        # --- Phase transitions ---
        if epoch == 1:
            log.info("=== Phase 1: Training classifier head only ===")
            freeze_backbone(model, args.model)
            model = model.to(device)
            optimizer = optim.AdamW(
                filter(lambda p: p.requires_grad, model.parameters()),
                lr=args.lr,
                weight_decay=1e-4,
            )
            scheduler = OneCycleLR(
                optimizer,
                max_lr=args.lr,
                steps_per_epoch=len(train_loader),
                epochs=args.phase1_epochs,
                pct_start=0.3,
                anneal_strategy="cos",
            )
            current_phase = 1

        elif epoch == args.phase1_epochs + 1:
            log.info("=== Phase 2: Fine-tuning with partial backbone ===")
            if args.unfreeze_all:
                unfreeze_all(model)
            else:
                unfreeze_last_blocks(model, args.model, args.unfreeze_blocks)

            phase2_lr = args.lr * 0.1
            optimizer = optim.AdamW(
                filter(lambda p: p.requires_grad, model.parameters()),
                lr=phase2_lr,
                weight_decay=1e-4,
            )
            remaining_epochs = args.epochs - args.phase1_epochs
            scheduler = OneCycleLR(
                optimizer,
                max_lr=phase2_lr,
                steps_per_epoch=len(train_loader),
                epochs=remaining_epochs,
                pct_start=0.3,
                anneal_strategy="cos",
            )
            current_phase = 2

        # --- Train ---
        train_loss, train_top1, train_top3 = train_epoch(
            model, train_loader, optimizer, criterion, device, scaler, scheduler
        )

        # --- Validate ---
        val_loss, val_top1, val_top3 = validate(model, val_loader, criterion, device)

        epoch_time = time.time() - epoch_start
        current_lr = optimizer.param_groups[0]["lr"]

        metrics = EpochMetrics(
            epoch=epoch,
            phase=current_phase,
            train_loss=train_loss,
            train_top1=train_top1,
            train_top3=train_top3,
            val_loss=val_loss,
            val_top1=val_top1,
            val_top3=val_top3,
            lr=current_lr,
            epoch_time_s=epoch_time,
        )
        history.append(asdict(metrics))

        log.info(
            f"Epoch [{epoch:3d}/{args.epochs}] Phase={current_phase} | "
            f"Train loss={train_loss:.4f} top1={train_top1:.4f} top3={train_top3:.4f} | "
            f"Val   loss={val_loss:.4f} top1={val_top1:.4f} top3={val_top3:.4f} | "
            f"LR={current_lr:.2e} | {epoch_time:.1f}s"
        )

        # W&B logging
        if use_wandb:
            wandb.log(asdict(metrics), step=epoch)

        # Save best checkpoint
        is_best = val_top1 > best_val_top1
        if is_best:
            best_val_top1 = val_top1
            save_checkpoint(model, optimizer, epoch, metrics, args.output_dir, args.model, is_best=True)

        # Periodic checkpoint every 5 epochs
        if epoch % 5 == 0:
            save_checkpoint(model, optimizer, epoch, metrics, args.output_dir, args.model, is_best=False)

        # Early stopping (only check after Phase 1 ends)
        if epoch > args.phase1_epochs and early_stopping(val_top1):
            log.info(f"Early stopping triggered at epoch {epoch}")
            break

    # Save training history
    history_path = args.output_dir / f"history_{args.model}.json"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)
    log.info(f"Training history saved → {history_path}")

    log.info(
        f"Training complete. Best val top-1: {best_val_top1:.4f} | "
        f"Model: kinetic_food_{args.model}_best.pth"
    )

    if use_wandb:
        wandb.finish()


if __name__ == "__main__":
    train()
