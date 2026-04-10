# KINETIC Calorie AI

> Custom Indian food recognition model — replacing Gemini Vision with a fast, accurate, on-device and server-side ML pipeline.

---

## Overview

KINETIC Calorie AI is a complete ML pipeline for recognizing 200+ Indian food classes from photos. It powers the `/scan` endpoint in the KINETIC FastAPI backend and runs on Android (on-device fallback via TFLite).

**Architecture:**
- **Android on-device:** MobileNetV3-Small INT8 (2.5 MB, <200ms)
- **Server-side:** EfficientNet-B0 ONNX (5 MB, <60ms CPU / <15ms GPU)
- **Fallback:** Gemini Vision API (via HybridFoodRecognizer A/B wrapper)

---

## Quick Start — Training

### 1. Install dependencies
```bash
pip install -e ".[training]"
# or
pip install -r requirements.txt
```

### 2. Configure Kaggle API
```bash
# Place kaggle.json at ~/.kaggle/kaggle.json
# Get it from: https://www.kaggle.com/settings → API → Create New Token
mkdir ~/.kaggle
cp kaggle.json ~/.kaggle/kaggle.json
chmod 600 ~/.kaggle/kaggle.json
```

### 3. Download datasets
```bash
python data_pipeline/download_datasets.py --output ./datasets/raw
# Downloads: FoodSight-100, SohlHealth HF, rajistics HF, Food-101
```

### 4. Preprocess
```bash
python data_pipeline/preprocess.py \
  --input ./datasets/raw/merged \
  --output ./datasets/processed \
  --target-per-class 300
```

### 5. Train
```bash
# MVP: MobileNetV3-Small for Android (fastest)
python training/train.py --model mobilenet_v3_small --epochs 30 --batch-size 32

# Server: EfficientNet-B0 (best accuracy/speed)
python training/train.py --model efficientnet_b0 --epochs 40 --batch-size 32

# Research: EfficientNet-B3 (best accuracy)
python training/train.py --model efficientnet_b3 --epochs 50 --batch-size 16
```

### 6. Evaluate
```bash
python training/evaluate.py \
  --model-path ./models/best.pth \
  --model-name efficientnet_b0 \
  --benchmark
```

### 7. Export
```bash
# Export to ONNX (FastAPI) + TFLite (Android) + quantized variants
python training/export.py \
  --model-path ./models/best.pth \
  --model-name efficientnet_b0 \
  --formats onnx tflite quantized
```

---

## Quick Start — Inference

```python
from fastapi_integration.model_inference import KineticFoodModel

model = KineticFoodModel(
    model_path="./models/kinetic_food_v1.onnx",
    class_mapping_path="./data_pipeline/class_mapping.json"
)

from PIL import Image
image = Image.open("dosa.jpg")
results = model.predict(image, top_k=3)

# Returns:
# [
#   FoodPrediction(label="dosa_masala", confidence=0.87, region_adjusted_name="Masala Dosa", ifct_id="masala_dosa", typical_calories_per_100g=149.0),
#   FoodPrediction(label="dosa_plain", confidence=0.08, region_adjusted_name="Plain Dosa", ...),
#   FoodPrediction(label="uttapam", confidence=0.03, ...),
# ]
```

---

## Quick Start — FastAPI Integration (Drop-in Gemini Replacement)

```python
from fastapi_integration.model_inference import KineticFoodModel, HybridFoodRecognizer

kinetic_model = KineticFoodModel("./models/kinetic_food_v1.onnx", "./data_pipeline/class_mapping.json")

# Start with 0% custom model traffic (safe rollout)
recognizer = HybridFoodRecognizer(
    kinetic_model=kinetic_model,
    gemini_client=existing_gemini_client,
    custom_model_pct=0.0  # 0% custom, 100% Gemini initially
)

# In your FastAPI /scan route:
results = await recognizer.recognize(image, region_hint="south_india")

# Increase custom traffic as accuracy improves:
recognizer.set_rollout_percentage(0.1)  # 10% custom
recognizer.set_rollout_percentage(0.5)  # 50% custom
recognizer.set_rollout_percentage(1.0)  # 100% custom (Gemini retired)
```

---

## Project Structure

```
calorie-ai/
├── data_pipeline/
│   ├── download_datasets.py    # Download from Kaggle + HuggingFace
│   ├── preprocess.py           # Resize, augment, split, balance
│   ├── class_mapping.py        # 200-class IFCT 2017 mapping
│   └── scrape_augment.py       # Synthetic augmentation for rare classes
│
├── training/
│   ├── train.py                # Main training script
│   ├── evaluate.py             # Metrics + confusion matrix
│   ├── export.py               # ONNX + TFLite + TorchScript export
│   ├── active_learning.py      # User corrections → model improvement
│   └── dataset.py              # PyTorch Dataset classes
│
├── fastapi_integration/
│   ├── model_inference.py      # KineticFoodModel + HybridFoodRecognizer
│   ├── gemini_adapter.py       # Gemini Vision wrapper (same interface)
│   ├── nutrition_calculator.py # IFCT 2017 nutrition lookup
│   └── logging_middleware.py   # Privacy-preserving inference logging
│
├── tests/
│   ├── test_preprocess.py
│   ├── test_class_mapping.py
│   ├── test_model_inference.py
│   └── test_nutrition_calculator.py
│
├── models/                     # Saved model checkpoints (gitignored)
├── datasets/                   # Downloaded datasets (gitignored)
├── RESEARCH_REPORT.md          # Full dataset + model research
├── requirements.txt
└── pyproject.toml
```

---

## Datasets Used

| Dataset | Classes | Images | License |
|---------|---------|--------|---------|
| FoodSight-100 (Kaggle) | 100 | ~55,000 | CC BY 4.0 ✅ |
| SohlHealth Enhanced Indian Food (HuggingFace) | 43 | 15,404 | CC BY 4.0 ✅ |
| rajistics/indian_food_images (HuggingFace) | 20 | 6,000 | Apache 2.0 ✅ |
| Food-101 (ETH Zurich) | 4 Indian classes | 4,000 | MIT ✅ |

See `RESEARCH_REPORT.md` for full dataset analysis and license compliance details.

---

## Model Performance

*Will be updated after training. Expected targets:*

| Model | Top-1 (80 classes) | Top-3 (80 classes) | Inference (CPU) | Size |
|-------|--------------------|--------------------|-----------------|------|
| MobileNetV3-Small | ~80% | ~95% | ~45ms | ~2.5 MB |
| EfficientNet-B0 | ~85% | ~97% | ~60ms | ~5 MB |

---

## Deployment — Swapping Gemini → Custom Model

### Step 1: Build + export model
```bash
python training/train.py --model efficientnet_b0 --epochs 40
python training/evaluate.py --model-path ./models/best.pth --model-name efficientnet_b0
# Verify top-3 accuracy > 85% before proceeding
python training/export.py --model-path ./models/best.pth --model-name efficientnet_b0
```

### Step 2: Deploy model file to FastAPI server
```bash
scp ./models/kinetic_food_v1.onnx server:/app/models/
scp ./data_pipeline/class_mapping.json server:/app/models/
```

### Step 3: Update FastAPI configuration
```python
# In your FastAPI app startup:
from fastapi_integration.model_inference import KineticFoodModel, HybridFoodRecognizer

app.state.recognizer = HybridFoodRecognizer(
    kinetic_model=KineticFoodModel("./models/kinetic_food_v1.onnx", "./models/class_mapping.json"),
    gemini_client=app.state.gemini,
    custom_model_pct=0.1  # Start with 10%
)
```

### Step 4: Monitor and ramp up
```bash
# Check A/B metrics:
curl http://localhost:8000/api/model-metrics
# {"custom_requests": 1204, "gemini_requests": 10836, "custom_accuracy_estimate": 0.87}

# When satisfied, set to 100%:
curl -X POST http://localhost:8000/api/model-rollout -d '{"pct": 1.0}'
```

### Step 5: Android TFLite (offline fallback)
Copy `./models/kinetic_food_v1_quant.tflite` to `app/src/main/assets/`.
The Android `AICalorieScannerScreen` will detect and use it automatically when offline.

---

## Active Learning — Continuous Improvement

```bash
# Run weekly (cron job)
python training/active_learning.py \
  --since 2024-01-01 \
  --min-corrections 50

# This:
# 1. Fetches user corrections from Firestore
# 2. Adds corrected images to training set
# 3. Incrementally retrains the model
# 4. Deploys if accuracy improved
```

---

## Privacy

- **No images stored:** Food photos are deleted from memory immediately after inference
- **No user tracking:** Logs contain hashed user IDs (SHA-256), not originals
- **Correction opt-in:** Only users who explicitly tap "Was this wrong?" contribute training data
- **GDPR compliant:** Data deletion supported, no PII in model
- See `fastapi_integration/logging_middleware.py` for implementation

---

## Attribution

Datasets: FoodSight-100 (CC BY 4.0), SohlHealth Enhanced Indian Food Classification (CC BY 4.0), rajistics/indian_food_images (Apache 2.0), Food-101 (MIT).

Pretrained weights: ImageNet-1K via torchvision (BSD 3-Clause).
