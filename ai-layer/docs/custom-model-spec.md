# KINETIC Food Recognition Model — Custom Training Specification

**Version:** 1.0  
**Author:** KINETIC AI Team  
**Status:** Planning — Target Q3 2025  
**Last Updated:** 2025-07-01

---

## 1. Overview

This document specifies the architecture, training pipeline, evaluation criteria, and deployment strategy for KINETIC's custom Indian food recognition model.

### 1.1 Motivation

The current production system relies on Google Gemini Vision API for all food identification tasks. While this approach delivers high accuracy for a broad food vocabulary, it introduces three structural risks:

| Risk | Impact |
|------|--------|
| API latency (~500 ms round-trip) | Degrades real-time scanner UX |
| Per-scan cost (~$0.002 USD) | Scales poorly at 1M+ scans/month |
| Cloud dependency | Offline use-cases blocked entirely |

A purpose-built on-device model trained specifically on Indian cuisine eliminates all three risks for the 200 most common dishes (covering ~85 % of scan volume based on KINETIC usage telemetry from the first 90 days of beta).

### 1.2 Strategy Summary

```
Phase 1 (Now):   Gemini Vision API   →  100 % of scans
Phase 2 (Q3):    Custom Model        →  10 % (A/B test cohort)
Phase 3 (Q4):    Custom Model        →  80 % of scans (fallback: Gemini for unknowns)
Phase 4 (2026):  Custom Model        →  95 % of scans (fully offline capable)
```

### 1.3 Current vs. Target State

| Attribute | Current (Gemini) | Target (Custom) |
|-----------|-----------------|-----------------|
| Model | Gemini 1.5 Flash | MobileNetV3-Small |
| Inference location | Google Cloud | Android device |
| Latency (P50) | ~500 ms | < 200 ms |
| Latency (P99) | ~1 200 ms | < 350 ms |
| Cost per scan | ~$0.002 | ~$0.000 (post-training) |
| Offline support | ❌ | ✅ |
| Classes | Unlimited (LLM) | 200 (custom head) |
| Top-1 accuracy (Indian dishes) | ~91 % | Target ≥ 88 % |

---

## 2. Model Architecture

### 2.1 Primary Model: MobileNetV3-Small

MobileNetV3-Small is selected as the backbone for three reasons:

1. **Efficiency**: 2.5 M parameters, 56 MB FP32 / 14 MB INT8 post-quantisation — compatible with Android devices with as little as 3 GB RAM.
2. **Accuracy/latency trade-off**: Achieves ~67 % top-1 accuracy on ImageNet-1K while running at <20 ms on a mid-range Snapdragon 700 SoC.
3. **Transfer learning readiness**: The ImageNet-pretrained backbone provides strong low-level feature extractors (edges, textures, colours) that generalise effectively to food photography.

**Architecture layers:**

```
Input (224 × 224 × 3)
  → MobileNetV3-Small backbone (ImageNet pretrained, frozen for Phase 1)
  → Global Average Pooling 2D
  → Dropout (0.2)
  → Dense (512, ReLU)
  → Dropout (0.3)
  → Dense (200, Softmax)   ← custom classification head
Output: 200-class probability distribution
```

During fine-tuning Phase 2, the top 40 % of backbone layers are unfrozen for domain adaptation.

### 2.2 Input / Output Specification

**Input:**
- Format: RGB image tensor, shape `(1, 224, 224, 3)`
- Preprocessing: 
  - Resize to 256 × 256 (bilinear interpolation)
  - Centre-crop to 224 × 224
  - Normalize: `pixel = (pixel / 127.5) - 1.0` (scale to `[-1, 1]`)
  - No per-channel mean subtraction (MobileNetV3 normalisation convention)

**Output:**
- Shape: `(1, 200)` softmax probability vector
- Post-processing: Extract top-5 class indices and their probabilities
- Confidence threshold for "known dish": 0.60
- Below threshold: fall back to Gemini Vision API

**Output contract (JSON from Android ML Kit wrapper):**
```json
{
  "top_predictions": [
    {"label": "Dal Makhani",  "confidence": 0.87, "class_id": 42},
    {"label": "Rajma Chawal", "confidence": 0.06, "class_id": 93},
    ...
  ],
  "inference_ms": 145,
  "model_version": "1.0.3",
  "fallback_triggered": false
}
```

### 2.3 Hybrid Inference Strategy

The production inference pipeline uses a two-tier approach to balance accuracy with cost:

```
User scans food
       │
       ▼
┌─────────────────────────┐
│  On-device MobileNetV3  │
│  (200 Indian dishes)    │
└───────────┬─────────────┘
            │
     confidence ≥ 0.60?
      /            \
    YES              NO
     │               │
     ▼               ▼
Return result   Gemini Vision API
   locally      (cloud fallback)
```

Fallback rate is monitored; if it exceeds 25 % of scans, the training pipeline is triggered with the most-requested unknown dishes.

---

## 3. Dataset Requirements

### 3.1 Scale Requirements

| Parameter | Minimum | Target |
|-----------|---------|--------|
| Total images | 10 000 | 30 000 |
| Number of food classes | 150 | 200 |
| Images per class (min) | 50 | 100 |
| Images per class (target) | 100 | 200 |
| Unique geographic sources | 5 states/class | 10 states/class |
| Image resolution | 640 × 640 | 1080 × 1080 |

Training set: 80 %, Validation: 10 %, Test: 10 % (stratified by class and region).

### 3.2 Class List — 120 Seed Classes (IFCT 2017 Aligned)

The initial 120 classes are sourced from the IFCT 2017 database and KINETIC user scan history. Priority ordering reflects scan frequency in KINETIC beta telemetry:

**Tier 1 — High Frequency (>5 % of scans combined):**
Dal Tadka, Roti / Chapati, Steamed Rice, Rajma Curry, Chole, Paneer Butter Masala, Idli, Sambar, Dosa (Plain), Upma

**Tier 2 — Common (1–5 % each):**
Poha, Biryani (Veg), Biryani (Chicken), Palak Paneer, Aloo Sabji, Paratha (Plain), Paratha (Aloo), Uttapam, Pongal, Khichdi, Curd Rice, Rasam, Lemon Rice, Bhatura, Puri, Dhokla, Thepla, Missi Roti, Kadai Paneer, Matar Paneer

**Tier 3 — Regional staples (extending to 120 classes):**
Pav Bhaji, Vada Pav, Bhel Puri, Sev Puri, Dahi Puri, Masala Dosa, Rava Dosa, Pesarattu, Akki Roti, Ragi Mudde, Saaru, Gongura Dal, Fish Curry (coastal variants ×3), Chicken Curry, Mutton Curry, Egg Bhurji, Omelette, Tandoori Chicken, Butter Chicken, Malai Kofta, Dal Fry, Chana Dal, Moong Dal, Masoor Dal, Tur Dal, Baingan Bharta, Bhindi Masala, Lauki Dal, Kadhi, Shrikhand, Rabri, Kheer, Halwa (Suji / Carrot / Moong), Gulab Jamun, Jalebi, Barfi (Milk / Kaju), Rasgulla, Peda, Ladoo (Besan / Motichoor), Modak, Puran Poli, Payasam, Aamras, Lassi, Chaas, Masala Chai, Filter Coffee

Additional 80 classes in v2 to include: regional breakfast items, street food, festival sweets, snacks, and mixed plate (thali) detection.

### 3.3 Regional Diversity Requirements

Model must not exhibit regional accuracy bias. Each dish class requires images from at least 5 Indian states. Target distribution for common dishes:

| State/Region | Target % of images |
|---|---|
| Maharashtra | 15 % |
| Tamil Nadu | 12 % |
| Karnataka | 10 % |
| Gujarat | 10 % |
| West Bengal | 8 % |
| Uttar Pradesh | 8 % |
| Punjab | 7 % |
| Kerala | 7 % |
| Andhra Pradesh | 7 % |
| Other states | 16 % |

### 3.4 Quality Standards

- **Resolution**: Minimum 640 × 640 px; reject images below 480 × 480 px
- **Lighting**: Accept natural light, indoor tungsten, and flash; reject images with >30 % overexposed pixels
- **Single dish vs. thali**: 
  - Single-dish images: standard 200-class head
  - Thali / mixed plate: separate multi-label detection model (v2 scope)
- **Duplicate rejection**: Perceptual hash (pHash) with Hamming distance > 8 required between any two accepted images
- **Annotation confidence**: Images with Gemini confidence < 0.75 are queued for human review before inclusion

---

## 4. Data Collection Strategy

### Phase 1: Gemini-Assisted Crowd-Sourcing (Months 1–3)

**Mechanism:**
1. KINETIC users opt-in via in-app prompt: *"Help us improve Indian food recognition"*
2. On consent, each food scan is stored in Google Cloud Storage (encrypted, user ID hashed)
3. Gemini Vision API auto-labels with class + confidence
4. Confidence ≥ 0.85 → direct inclusion (auto-approved dataset)
5. Confidence 0.75–0.84 → human review queue (sampled 20 %)
6. Confidence < 0.75 → human review queue (100 %)

**Privacy:**
- All images stripped of EXIF metadata before storage
- User ID hashed with per-user salt; not reversible
- Images deleted from staging bucket after 90 days if not selected for training
- DPDPA (India) 2023 compliant data processing agreement with users

**Estimated yield:** ~5 000 images/month at 10 000 active users with 20 % opt-in rate and 2.5 scans/day.

### Phase 2: Public Dataset Integration (Month 2)

| Dataset | Size | Licence | Indian food coverage |
|---------|------|---------|----------------------|
| Food-101 (ETHZ) | 101 classes × 1 000 | MIT | ~8 classes |
| Indian Food Images (Kaggle) | ~4 000 images | CC BY 4.0 | ~80 classes |
| IndianFood52 (GitHub) | ~2 600 images | Apache 2.0 | ~52 classes |
| VIREO Food-172 | ~110 000 | Research | ~15 Indian classes |

Public dataset images are re-annotated using our taxonomy before inclusion to ensure label consistency with IFCT 2017 naming.

### Phase 3: In-Gym Data Collection (Month 4)

**Partner gym programme:**
- Recruit 20 partner gyms across 10 cities
- Provide standardised photography kit (neutral background mat, ring light)
- Each partner gym submits 50–100 images/week of their café menu items
- Signed consent and data processing agreements required
- KINETIC provides ₹2 000/month in app credit per participating gym

---

## 5. Training Pipeline (Autonomous Agent Design)

The training pipeline is modelled as five autonomous agents that can be orchestrated sequentially by a central training scheduler (Cloud Run Job triggered weekly or on correction threshold breach).

### 5.1 Data Collection Agent

**Responsibilities:**
- Poll Firestore `ml_training_data/food_scans` for new approved images
- Download from Cloud Storage to training bucket
- Run pHash deduplication against existing training set
- Validate image quality (resolution, exposure)
- Emit `dataset_ready` event when ≥ 500 new images are available

**Technology:** Python (Pillow, imagehash), Cloud Run

### 5.2 Preprocessing Agent

**Responsibilities:**
- Resize all images to 256 × 256
- Apply augmentation pipeline:
  - Random horizontal flip
  - Random rotation ±15°
  - Colour jitter (brightness ±20 %, contrast ±20 %, saturation ±15 %)
  - Random crop to 224 × 224
  - **No** vertical flip (food is always upright)
  - **No** grayscale (colour is a key discriminator for Indian dishes)
- Export as TFRecord shards (1 000 images/shard)
- Compute class weight vector to handle class imbalance

**Technology:** TensorFlow `tf.data`, Cloud Dataflow for large batches

### 5.3 Training Agent

**Stage 1 — Feature Extraction (10 epochs):**
```python
base_model = tf.keras.applications.MobileNetV3Small(
    input_shape=(224, 224, 3),
    include_top=False,
    weights="imagenet",
)
base_model.trainable = False   # frozen backbone

model = tf.keras.Sequential([
    base_model,
    tf.keras.layers.GlobalAveragePooling2D(),
    tf.keras.layers.Dropout(0.2),
    tf.keras.layers.Dense(512, activation="relu"),
    tf.keras.layers.Dropout(0.3),
    tf.keras.layers.Dense(200, activation="softmax"),
])
model.compile(
    optimizer=tf.keras.optimizers.Adam(1e-3),
    loss="categorical_crossentropy",
    metrics=["accuracy", tf.keras.metrics.TopKCategoricalAccuracy(k=5)],
)
```

**Stage 2 — Fine-Tuning (20 epochs):**
- Unfreeze top 40 % of backbone layers
- Reduce learning rate to 1e-5
- Apply cosine decay learning rate schedule
- Early stopping: patience = 5 epochs on validation accuracy

**Hardware:** Google Cloud A100 GPU (1×), estimated 4–6 hours per training run  
**Cost estimate:** ~$25 per training run (4h × $6.50/h A100 rate)

### 5.4 Evaluation Agent

Automatically runs after each training job and gates promotion to staging:

- Compute top-1 and top-5 accuracy on held-out test set
- Compute per-class accuracy (flag any class < 60 %)
- Run regional bias evaluation (accuracy by state)
- Run confusion matrix; flag top-10 most-confused pairs
- Compute expected calibration error (ECE) — target ECE < 0.05
- **Promotion criterion:** Top-1 ≥ 88 %, no class < 50 %, no state < 75 %

### 5.5 Export Agent

If evaluation passes, the Export Agent automatically:

1. **TFLite conversion** with INT8 post-training quantisation:
   ```bash
   tflite_convert \
     --saved_model_dir=./saved_model \
     --output_file=kinetic_food_v1.tflite \
     --optimizations=DEFAULT \
     --representative_dataset=representative_dataset.py
   ```
   Expected size reduction: FP32 56 MB → INT8 14 MB

2. **ONNX export** for FastAPI inference server:
   ```bash
   python -m tf2onnx.convert \
     --saved-model ./saved_model \
     --output kinetic_food_v1.onnx \
     --opset 13
   ```

3. Upload both artefacts to Firebase ML Model Distribution
4. Tag the Git release with version, accuracy metrics, and dataset hash
5. Notify engineering Slack channel with full evaluation report

---

## 6. Annotation Pipeline

```
User submits food photo
         │
         ▼
Gemini Vision API → Initial label + confidence
         │
    ┌────┴────────────────┐
    │                     │
conf ≥ 0.85          conf < 0.85
    │                     │
Auto-approved        Human review queue
    │                (KINETIC data team)
    │                     │
    └─────────┬───────────┘
              ▼
       Training dataset
              │
         App rollout
              │
     User sees prediction
              │
    Agrees? → done
              │
    Corrects? → CorrectionEvent logged
              │
    ┌─────────┴──────────┐
    │                    │
correction_type          correction_type
= "wrong_dish"           = "none_of_these"
    │                         │
Update existing          Flag for new
label in dataset         class discovery
```

**Human reviewer SLA:** 48-hour turnaround on queued images.  
**Target annotation accuracy (human):** > 98 % on single-dish images.

---

## 7. Model Evaluation

### 7.1 Primary Metrics

| Metric | Target | Blocking |
|--------|--------|---------|
| Top-1 accuracy (test set) | ≥ 88 % | Yes |
| Top-5 accuracy (test set) | ≥ 97 % | Yes |
| Inference latency P50 (Snapdragon 720G) | < 200 ms | Yes |
| Inference latency P99 (Snapdragon 720G) | < 350 ms | No |
| Model size (INT8 TFLite) | < 20 MB | Yes |
| Expected Calibration Error | < 0.05 | No |

### 7.2 Regional Accuracy Breakdown

Accuracy must be computed per state for the 10 highest-representation states in the test set. Acceptance criterion: no state should have accuracy more than **8 percentage points below** the overall average.

### 7.3 Bias Detection

- **Regional bias**: Detected via per-state accuracy delta (see above)
- **Economic bias**: Test subset images from rural vs. urban sources should have < 5 % accuracy gap
- **Plating style bias**: Traditional clay/steel vessels vs. modern crockery should have < 5 % accuracy gap

Any detected bias with delta > 10 pp triggers a targeted data collection sprint before promotion.

### 7.4 Safety Criteria (Calorie Accuracy)

The food recognition model feeds calorie estimates. An incorrect identification that leads to **systematic calorie undercounting for weight-critical users** is a safety issue.

Safety gates:
- **Never** misclassify a high-calorie dish (> 400 kcal/serving) as a low-calorie one (< 200 kcal) with confidence > 0.8
- Maximum allowable calorie error rate: 5 % of scans where estimated calories differ by > 30 % from ground truth
- Automatic flag: any confusion matrix pair where `actual_calories / predicted_calories > 2.0` and frequency > 50 occurrences/week

---

## 8. Android Integration

### 8.1 TFLite Conversion

Post-training quantisation pipeline:

```python
# representative_dataset.py
def representative_dataset():
    for image in calibration_images:          # 200 images from training set
        yield [preprocess(image)]             # same preprocessing as training

converter = tf.lite.TFLiteConverter.from_saved_model("./saved_model")
converter.optimizations = [tf.lite.Optimize.DEFAULT]
converter.representative_dataset = representative_dataset
converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
converter.inference_input_type  = tf.int8
converter.inference_output_type = tf.int8
tflite_model = converter.convert()
```

Expected accuracy drop from INT8 quantisation: < 1.5 % top-1 accuracy.

### 8.2 Android ML Kit Integration

```kotlin
// KineticFoodClassifier.kt
class KineticFoodClassifier(context: Context) {

    private val interpreter: Interpreter

    init {
        val model = FileUtil.loadMappedFile(context, "kinetic_food_v1.tflite")
        val options = Interpreter.Options().apply {
            numThreads = 4
            useNNAPI = true          // leverage Android Neural Networks API
        }
        interpreter = Interpreter(model, options)
    }

    fun classify(bitmap: Bitmap): List<FoodPrediction> {
        val input  = preprocessBitmap(bitmap)   // 224×224, normalised to [-1,1]
        val output = Array(1) { FloatArray(200) }
        interpreter.run(input, output)
        return output[0]
            .mapIndexed { idx, score -> FoodPrediction(CLASS_LABELS[idx], score) }
            .sortedByDescending { it.confidence }
            .take(5)
    }
}
```

**Performance targets on reference device (Pixel 7, Snapdragon 8 Gen 2):**
- Cold start: < 500 ms (model load)
- Warm inference: < 150 ms
- Memory footprint: < 80 MB RSS during inference

### 8.3 Model Update Strategy

Models are distributed via **Firebase ML Model Distribution** to decouple model updates from app releases:

```kotlin
// Model download in background on app launch
val remoteModel = CustomRemoteModel.Builder(FirebaseModelSource.Builder("kinetic_food_latest").build()).build()
val downloadConditions = DownloadConditions.Builder().requireWifi().build()
FirebaseModelManager.getInstance()
    .download(remoteModel, downloadConditions)
    .addOnSuccessListener { /* model updated */ }
```

**Rollout stages:**
1. Upload model to Firebase ML Console, tagged `canary`
2. Enable for 5 % of users → monitor correction rate for 72 hours
3. Promote to `stable` if correction rate ≤ previous model + 1 %
4. Full rollout within 7 days of canary promotion

---

## 9. A/B Testing & Rollout Plan

### 9.1 Experiment Design

| Group | n (users) | Model | Primary metric |
|-------|-----------|-------|----------------|
| Control | 90 % | Gemini Vision API | Correction rate |
| Treatment | 10 % | Custom MobileNetV3 | Correction rate |

**Randomisation:** User ID hashed modulo 100; users in bucket 0–9 → treatment.  
**Minimum experiment duration:** 14 days (power: 80 %, α = 0.05).  
**Minimum detectable effect:** +2 pp correction rate increase = reject custom model.

### 9.2 Success Criteria for Full Rollout

- Custom model correction rate ≤ Gemini correction rate + 1.5 pp
- P99 latency ≤ 350 ms on treatment devices
- Zero instances of safety-flagged calorie undercount events

### 9.3 Rollout Stages

```
Week 1:   10 % canary (A/B test begins)
Week 3:   Read out A/B results; if passing → 30 %
Week 5:   50 % (monitor P99 latency at scale)
Week 7:   80 % (Gemini retained as fallback for low-confidence predictions)
Month 4:  95 % + Gemini fallback for unknowns only
```

---

## 10. Cost Analysis

### 10.1 Current Gemini Cost (Monthly)

| Metric | Value |
|--------|-------|
| Average daily scans | 50 000 |
| Monthly scans | 1 500 000 |
| Cost per scan (Gemini 1.5 Flash) | $0.002 |
| **Monthly API cost** | **$3 000** |
| **Annual API cost** | **$36 000** |

### 10.2 Custom Model Development Cost (One-Time)

| Item | Cost (USD) |
|------|-----------|
| GPU training runs (20 × $25) | $500 |
| Human annotation (5 000 images × $0.10) | $500 |
| Engineering time (2 sprints × $8 000) | $16 000 |
| Data collection infrastructure (Cloud Storage, etc.) | $800 |
| **Total one-time cost** | **~$17 800** |

### 10.3 Custom Model Ongoing Cost (Monthly)

| Item | Cost (USD) |
|------|-----------|
| Gemini fallback (25 % of 1.5M scans) | $750 |
| Retraining (2 runs/month) | $50 |
| Cloud Storage for training data | $120 |
| **Monthly ongoing cost** | **~$920** |

### 10.4 Break-Even Analysis

```
Monthly savings = $3 000 − $920 = $2 080
Break-even = $17 800 / $2 080 ≈ 8.6 months
5-year NPV (10 % discount) ≈ $98 000 net saving
```

Custom model investment breaks even in Q2 2026 and saves approximately $2 000/month thereafter.

---

## 11. Timeline

| Month | Milestone | Deliverable |
|-------|-----------|-------------|
| **Month 1** | Dataset pipeline setup | Cloud Storage bucket, Firestore schema, consent flow in app |
| **Month 1** | Seed dataset assembly | 5 000 images from public datasets (Food-101, Kaggle Indian) |
| **Month 2** | Crowd-sourcing live | In-app opt-in banner; Gemini auto-labelling active |
| **Month 2** | Training pipeline v1 | First training run with seed data; baseline accuracy report |
| **Month 3** | Evaluation harness | Per-class, per-region accuracy dashboard in Looker Studio |
| **Month 3** | 10 000 images reached | Second training run; target > 82 % top-1 accuracy |
| **Month 4** | In-gym data programme | 20 partner gyms onboarded; +3 000 images |
| **Month 4** | Android integration | TFLite model integrated in `kinetic` app behind feature flag |
| **Month 5** | A/B test launch | 10 % canary; correction rate monitoring live |
| **Month 6** | A/B test read-out | Go/no-go decision for 50 % rollout |
| **Month 7** | 80 % rollout | Gemini retained as fallback only |
| **Month 8** | 95 % rollout + offline | Full offline support in Android app |
| **Month 9** | v2 planning | 200-class target; multi-label thali detection scoping |

### Key Risks & Mitigations

| Risk | Probability | Mitigation |
|------|-------------|-----------|
| Crowd-sourced data quality too low | Medium | Human review queue; strict quality gates |
| Custom model accuracy < 88 % target | Medium | Extend training data collection; do not roll back Gemini |
| Regional bias identified in evaluation | High | Targeted data collection sprint per flagged state |
| Android latency exceeds 350 ms on low-end devices | Low | Quantisation-aware training; NNAPI delegation |
| App Store / Play Store policy change on on-device ML | Low | Cloud inference fallback always retained |
