"""
KINETIC Calorie AI — Model Export
Exports trained PyTorch model to deployment formats:
1. ONNX (for FastAPI server-side inference via onnxruntime)
2. TFLite (for Android on-device inference)
3. TorchScript (alternative PyTorch Mobile serving)
4. Quantized variants (INT8) for size/speed

Usage:
  python export.py --model-path ./models/kinetic_food_v1.pth --model-name mobilenet_v3_small
  python export.py --model-path ./models/best.pth --model-name efficientnet_b0 --formats onnx tflite quantized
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

import torch
import torch.nn as nn

from train import load_pretrained_model, NUM_CLASSES

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

MODELS_DIR = Path("models")
EXPORT_DIR = Path("models/exported")
DEFAULT_INPUT_SHAPE = (1, 3, 224, 224)


# ---------------------------------------------------------------------------
# Model loading
# ---------------------------------------------------------------------------

def load_model(
    model_path: str | Path,
    model_name: str,
    num_classes: int = NUM_CLASSES,
) -> nn.Module:
    """Load a KINETIC checkpoint and return eval-mode nn.Module."""
    model = load_pretrained_model(model_name, num_classes)
    checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

    if "model_state_dict" in checkpoint:
        model.load_state_dict(checkpoint["model_state_dict"])
        log.info(f"Loaded checkpoint (epoch {checkpoint.get('epoch', '?')}) from {model_path}")
    else:
        model.load_state_dict(checkpoint)
        log.info(f"Loaded raw state_dict from {model_path}")

    model.eval()
    return model


# ---------------------------------------------------------------------------
# ONNX export
# ---------------------------------------------------------------------------

def export_to_onnx(
    model: nn.Module,
    output_path: Path,
    input_shape: tuple[int, ...] = DEFAULT_INPUT_SHAPE,
    opset_version: int = 17,
) -> Path:
    """
    Export model to ONNX format and validate with onnx.checker.

    Args:
        model: eval-mode PyTorch model
        output_path: destination .onnx file
        input_shape: (batch, channels, height, width)
        opset_version: ONNX opset (17 = widely supported by onnxruntime 1.16+)

    Returns:
        Path to the exported file
    """
    try:
        import onnx
    except ImportError:
        raise ImportError("Install onnx: pip install onnx")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    dummy_input = torch.randn(*input_shape)

    log.info(f"Exporting to ONNX → {output_path} (opset={opset_version})")
    torch.onnx.export(
        model,
        dummy_input,
        str(output_path),
        opset_version=opset_version,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={
            "input": {0: "batch_size"},
            "logits": {0: "batch_size"},
        },
        export_params=True,
        do_constant_folding=True,
        verbose=False,
    )

    # Validate
    onnx_model = onnx.load(str(output_path))
    onnx.checker.check_model(onnx_model)
    log.info(f"ONNX model validated successfully")

    size_mb = output_path.stat().st_size / (1024 ** 2)
    log.info(f"ONNX export complete → {output_path}  ({size_mb:.2f} MB)")
    return output_path


# ---------------------------------------------------------------------------
# TorchScript export
# ---------------------------------------------------------------------------

def export_to_torchscript(
    model: nn.Module,
    output_path: Path,
    input_shape: tuple[int, ...] = DEFAULT_INPUT_SHAPE,
) -> Path:
    """
    Export model to TorchScript (.pt) format via tracing.

    Suitable for deployment with PyTorch Mobile or as a serving alternative.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    dummy_input = torch.randn(*input_shape)

    log.info(f"Tracing model for TorchScript → {output_path}")
    with torch.no_grad():
        traced = torch.jit.trace(model, dummy_input)

    traced.save(str(output_path))
    size_mb = output_path.stat().st_size / (1024 ** 2)
    log.info(f"TorchScript export complete → {output_path}  ({size_mb:.2f} MB)")
    return output_path


# ---------------------------------------------------------------------------
# TFLite export
# ---------------------------------------------------------------------------

def export_to_tflite(
    onnx_path: Path,
    output_path: Path,
) -> Optional[Path]:
    """
    Convert ONNX model to TFLite using onnx2tf (preferred) or ai_edge_torch.

    Requires: pip install onnx2tf tensorflow

    Manual fallback steps if onnx2tf is unavailable:
      1. pip install onnx-tf tf2onnx tensorflow
      2. python -m onnx_tf.convert -i model.onnx -o model_saved_model/
      3. tflite_convert --saved_model_dir=model_saved_model/ --output_file=model.tflite

    Android integration:
      - Copy model.tflite to app/src/main/assets/
      - Use TensorFlow Lite Task Library (ImageClassifier API)
      - Input: 224x224 RGB tensor, normalized [0..1]
      - Output: float32[1, NUM_CLASSES] logits (apply softmax in-app)
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Try onnx2tf
    try:
        import onnx2tf  # type: ignore
        log.info(f"Converting ONNX → TFLite via onnx2tf → {output_path}")
        onnx2tf.convert(
            input_onnx_file_path=str(onnx_path),
            output_folder_path=str(output_path.parent / "tflite_tmp"),
            output_tfv2_model=True,
            non_verbose=True,
        )
        # onnx2tf saves a TFLite file automatically; find and rename it
        tmp_dir = output_path.parent / "tflite_tmp"
        tflite_files = list(tmp_dir.glob("*.tflite"))
        if tflite_files:
            import shutil
            shutil.copy(tflite_files[0], output_path)
            size_mb = output_path.stat().st_size / (1024 ** 2)
            log.info(f"TFLite export complete → {output_path}  ({size_mb:.2f} MB)")
            return output_path
        else:
            log.warning("onnx2tf ran but no .tflite file was produced — check tmp output")
            return None

    except ImportError:
        log.warning(
            "onnx2tf not installed. To export TFLite:\n"
            "  pip install onnx2tf tensorflow\n"
            "  python export.py --formats tflite ...\n"
            "Alternatively, use the manual steps:\n"
            "  1. pip install onnx-tf tensorflow\n"
            "  2. python -m onnx_tf.convert -i model.onnx -o saved_model/\n"
            "  3. tflite_convert --saved_model_dir=saved_model/ "
            "--output_file=model.tflite"
        )
        return None


# ---------------------------------------------------------------------------
# Dynamic quantization (PyTorch)
# ---------------------------------------------------------------------------

def quantize_dynamic(
    model: nn.Module,
    output_path: Path,
) -> Path:
    """
    Apply PyTorch dynamic INT8 quantization to Linear layers.

    Dynamic quantization converts weights to int8 at export time and
    activations at runtime. No calibration data needed.
    Typically gives 2–4× model size reduction with minimal accuracy loss.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    log.info("Applying dynamic INT8 quantization (PyTorch)...")

    quantized_model = torch.quantization.quantize_dynamic(
        model.cpu(),
        {nn.Linear},
        dtype=torch.qint8,
    )
    torch.save(quantized_model.state_dict(), str(output_path))
    size_mb = output_path.stat().st_size / (1024 ** 2)
    log.info(f"Dynamic quantized model saved → {output_path}  ({size_mb:.2f} MB)")
    return output_path


# ---------------------------------------------------------------------------
# Static ONNX quantization (INT8)
# ---------------------------------------------------------------------------

def quantize_static_onnx(
    onnx_path: Path,
    output_path: Path,
    calibration_data_dir: Optional[Path] = None,
) -> Path:
    """
    Apply static INT8 quantization to an ONNX model using onnxruntime.

    If calibration_data_dir is None, falls back to dynamic ONNX quantization.
    Static quantization: activations are quantized using calibration statistics,
    giving better accuracy than dynamic quant for CNN inference.

    Requires: pip install onnxruntime onnxruntime-tools
    """
    try:
        from onnxruntime.quantization import (  # type: ignore
            quantize_dynamic as ort_quantize_dynamic,
            quantize_static,
            CalibrationDataReader,
            QuantType,
            QuantFormat,
        )
    except ImportError:
        raise ImportError(
            "Install onnxruntime: pip install onnxruntime onnxruntime-tools"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    if calibration_data_dir is None:
        log.info("No calibration data — using dynamic ONNX quantization...")
        ort_quantize_dynamic(
            str(onnx_path),
            str(output_path),
            weight_type=QuantType.QInt8,
        )
    else:
        log.info(f"Applying static ONNX quantization with calibration from {calibration_data_dir}...")
        from torchvision import transforms
        from PIL import Image
        import numpy as np

        class _CalibReader(CalibrationDataReader):
            def __init__(self, data_dir: Path, max_samples: int = 200):
                self.data_dir = data_dir
                self.transform = transforms.Compose([
                    transforms.Resize(256),
                    transforms.CenterCrop(224),
                    transforms.ToTensor(),
                    transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                         std=[0.229, 0.224, 0.225]),
                ])
                self._samples = []
                for img_path in list(data_dir.rglob("*.jpg"))[:max_samples]:
                    img = Image.open(img_path).convert("RGB")
                    tensor = self.transform(img).unsqueeze(0).numpy()
                    self._samples.append({"input": tensor})
                self._idx = 0

            def get_next(self):
                if self._idx >= len(self._samples):
                    return None
                data = self._samples[self._idx]
                self._idx += 1
                return data

        quantize_static(
            str(onnx_path),
            str(output_path),
            calibration_data_reader=_CalibReader(calibration_data_dir),
            quant_format=QuantFormat.QOperator,
            per_channel=True,
            weight_type=QuantType.QInt8,
        )

    size_mb = output_path.stat().st_size / (1024 ** 2)
    log.info(f"Quantized ONNX saved → {output_path}  ({size_mb:.2f} MB)")
    return output_path


# ---------------------------------------------------------------------------
# Size comparison
# ---------------------------------------------------------------------------

def compare_model_sizes(*paths: Path) -> None:
    """Print a size comparison table for the given model files."""
    print("\n" + "=" * 55)
    print(f"{'Model File':<35} {'Size (MB)':>10}  {'Ratio':>8}")
    print("-" * 55)
    sizes = []
    for p in paths:
        if p.exists():
            sizes.append((p, p.stat().st_size))
        else:
            log.warning(f"File not found: {p}")

    if not sizes:
        return

    baseline_mb = sizes[0][1] / (1024 ** 2)
    for path, size_bytes in sizes:
        size_mb = size_bytes / (1024 ** 2)
        ratio = size_mb / baseline_mb
        print(f"{path.name:<35} {size_mb:>10.2f}  {ratio:>7.2f}x")
    print("=" * 55 + "\n")


# ---------------------------------------------------------------------------
# Output verification (ONNX vs PyTorch)
# ---------------------------------------------------------------------------

def verify_onnx_output(
    onnx_path: Path,
    pt_model: nn.Module,
    sample_input: Optional[torch.Tensor] = None,
    atol: float = 1e-4,
) -> bool:
    """
    Verify that ONNX and PyTorch produce matching outputs for the same input.

    Returns True if outputs match within atol.
    """
    try:
        import onnxruntime as ort
        import numpy as np
    except ImportError:
        raise ImportError("Install onnxruntime: pip install onnxruntime")

    if sample_input is None:
        sample_input = torch.randn(*DEFAULT_INPUT_SHAPE)

    # PyTorch inference
    pt_model.eval()
    with torch.no_grad():
        pt_out = pt_model(sample_input).numpy()

    # ONNX Runtime inference
    sess_options = ort.SessionOptions()
    sess_options.log_severity_level = 3  # suppress verbose
    sess = ort.InferenceSession(str(onnx_path), sess_options=sess_options)
    ort_inputs = {sess.get_inputs()[0].name: sample_input.numpy()}
    ort_out = sess.run(None, ort_inputs)[0]

    max_diff = float(np.abs(pt_out - ort_out).max())
    match = max_diff < atol

    if match:
        log.info(f"ONNX verification passed — max output diff: {max_diff:.2e}")
    else:
        log.error(
            f"ONNX verification FAILED — max output diff: {max_diff:.2e} "
            f"(tolerance: {atol})"
        )
    return match


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="KINETIC Calorie AI Model Export")
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--model-name", type=str, required=True,
                        choices=["mobilenet_v3_small", "mobilenet_v3_large",
                                 "efficientnet_b0", "efficientnet_b3", "resnet50"])
    parser.add_argument(
        "--formats",
        nargs="+",
        default=["onnx"],
        choices=["onnx", "torchscript", "tflite", "quantized", "quantized_onnx", "all"],
        help="Export formats to generate",
    )
    parser.add_argument("--output-dir", type=Path, default=EXPORT_DIR)
    parser.add_argument("--input-size", type=int, default=224,
                        help="Input image size (square)")
    parser.add_argument("--calibration-data", type=Path, default=None,
                        help="For static ONNX quant: path to calibration images")
    parser.add_argument("--verify", action="store_true",
                        help="Verify ONNX output matches PyTorch")
    args = parser.parse_args()

    formats = set(args.formats)
    if "all" in formats:
        formats = {"onnx", "torchscript", "tflite", "quantized", "quantized_onnx"}

    input_shape = (1, 3, args.input_size, args.input_size)

    # Load model
    model = load_model(args.model_path, args.model_name)

    exported_files: list[Path] = [args.model_path]  # baseline for size comparison

    # --- ONNX ---
    onnx_path = args.output_dir / f"{args.model_name}.onnx"
    if "onnx" in formats or "tflite" in formats or "quantized_onnx" in formats:
        onnx_path = export_to_onnx(model, onnx_path, input_shape)
        exported_files.append(onnx_path)

        if args.verify:
            verify_onnx_output(onnx_path, model)

    # --- TorchScript ---
    if "torchscript" in formats:
        ts_path = args.output_dir / f"{args.model_name}_torchscript.pt"
        export_to_torchscript(model, ts_path, input_shape)
        exported_files.append(ts_path)

    # --- TFLite ---
    if "tflite" in formats:
        tflite_path = args.output_dir / f"{args.model_name}.tflite"
        result = export_to_tflite(onnx_path, tflite_path)
        if result:
            exported_files.append(result)

    # --- Dynamic quantization ---
    if "quantized" in formats:
        q_path = args.output_dir / f"{args.model_name}_dynamic_int8.pth"
        quantize_dynamic(model, q_path)
        exported_files.append(q_path)

    # --- Quantized ONNX ---
    if "quantized_onnx" in formats:
        qonnx_path = args.output_dir / f"{args.model_name}_quantized_int8.onnx"
        quantize_static_onnx(onnx_path, qonnx_path, args.calibration_data)
        exported_files.append(qonnx_path)

    # --- Size comparison ---
    compare_model_sizes(*exported_files)

    # --- Export manifest ---
    manifest = {
        "model_name": args.model_name,
        "source_checkpoint": str(args.model_path),
        "input_shape": list(input_shape),
        "num_classes": NUM_CLASSES,
        "exports": {p.suffix.lstrip("."): str(p) for p in exported_files if p != args.model_path},
    }
    manifest_path = args.output_dir / f"{args.model_name}_manifest.json"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    log.info(f"Export manifest saved → {manifest_path}")


if __name__ == "__main__":
    main()
