# Kaggle Training Setup — KINETIC Food Classifier

## Quick Start (Free T4 GPU)

### Step 1: Get the Dataset
1. Go to https://www.kaggle.com/datasets — search **"foodsight-100"** (100 classes, CC BY 4.0) ⭐ Recommended  
   OR search **"food-101"** (101 classes, 101k images, free) — excellent fallback  
   OR search **"indian-food-images"** for a pure South Asian focus  
2. Click **+ Add Data** inside your notebook and attach the dataset  
3. The notebook auto-detects the path — no code change needed

### Step 2: Create Notebook
1. Go to https://www.kaggle.com/code → **New Notebook**
2. Enable GPU: **Settings → Accelerator → GPU T4 x2** (free, 30 hrs/week)
3. Enable Internet: **Settings → Internet → On** (needed to download pretrained weights)
4. Copy/paste cells from `kaggle_notebook.ipynb` **OR** upload the `.ipynb` directly
5. Click **Run All**

### Step 3: Training Time
| Dataset      | Images  | Epochs | T4 Time  | Expected Top-1 |
|-------------|---------|--------|----------|----------------|
| FoodSight-100 | 95k   | 20     | ~3–4 hrs | 82–87%         |
| Food-101      | 101k  | 20     | ~3–4 hrs | 82–86%         |
| Indian Food   | ~5k   | 20     | ~30 min  | 70–78%*        |

> *Indian Food Images dataset is small — use as fine-tuning supplement, not primary

### Step 4: Download Outputs
Files saved to `/kaggle/working/`:
- `kinetic_food_model.pt` — PyTorch checkpoint with class names embedded
- `kinetic_food_model.onnx` — ONNX model (~20 MB, use this for Android)
- `class_mapping.json` — `{index: class_name}` dict
- `training_curves.png` — Loss/accuracy plots
- `training_history.json` — Full epoch metrics

### Step 5: Deploy to KINETIC
```
1. Download kinetic_food_model.onnx  (~20 MB)
2. Download class_mapping.json
3. Place at: kinetic-backend/calorie-ai/models/kinetic_food_model.onnx
4. Update HybridFoodRecognizer to load ONNX model via onnxruntime
5. Rollout strategy: 10% → test accuracy → 50% → 100%
```

---

## Dataset Options (ranked by South Asian relevance)

| Rank | Dataset              | Classes | Images | Source    | Notes                          |
|------|---------------------|---------|--------|-----------|-------------------------------|
| 1    | FoodSight-100       | 100     | 95k    | Kaggle    | Best: includes Indian foods   |
| 2    | Food-101            | 101     | 101k   | Kaggle    | Excellent quality, global mix |
| 3    | Indian Food Images  | 20      | ~5k    | Kaggle    | Indian-only, small dataset    |
| 4    | UEC Food-256        | 256     | 31k    | Research  | Japanese + some Asian foods   |

### Combining Datasets (Advanced)
To get both Indian and global coverage, merge Food-101 + Indian Food Images:
```python
# After training on Food-101, fine-tune on Indian foods
# Cell 5 change: freeze all but last 3 layers, lr=1e-5
for name, param in model.named_parameters():
    if "blocks.6" not in name and "classifier" not in name:
        param.requires_grad = False
```

---

## Cost Breakdown

| Service      | Cost         | GPU Hours  | Notes                          |
|-------------|--------------|------------|-------------------------------|
| Kaggle       | **FREE**     | 30 hr/week | No credit card needed          |
| Google Colab | ~$0–2/run    | Pay-as-go  | T4 free tier, A100 paid        |
| Lambda Cloud | ~$0.50/hr    | Unlimited  | Cheapest dedicated GPU         |

**Recommended**: Kaggle free tier is sufficient for 20-epoch training.

---

## Switch Threshold

| Metric            | Current (Gemini Vision) | Target (Custom Model) |
|-------------------|------------------------|-----------------------|
| Top-3 Accuracy    | ~92%                   | ≥ 85%                 |
| Cost per scan     | $0.003                 | ~$0.00001             |
| Latency           | ~800ms                 | ~50ms (on-device)     |
| Works offline     | ❌                     | ✅                    |

**Deploy when: Top-3 accuracy ≥ 85%** (current target)

---

## Troubleshooting

### "CUDA out of memory"
```python
# Reduce batch size in Cell 2
BATCH_SIZE = 16  # down from 32
```

### Dataset path not found
```python
# List available Kaggle inputs
import os
print(os.listdir("/kaggle/input"))
# Update CANDIDATE_PATHS in Cell 2 to match
```

### Accuracy stuck below 70%
- Check dataset quality: `print(full_dataset.classes[:10])`
- Try longer warmup: change `LR = 3e-5` for first 3 epochs
- Verify class count matches `NUM_CLASSES`

### Slow training (no GPU)
- Confirm GPU is enabled: Settings → Accelerator → GPU T4 x2
- Check: `torch.cuda.is_available()` must return `True`
