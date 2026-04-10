# KINETIC Backend

White-label fitness SaaS backend for Indian gyms. Multi-tenant architecture — each gym has its own isolated `gymId` namespace in Firestore.

---

## Services

| Service | Tech | Purpose |
|---|---|---|
| **FastAPI** | Python 3.11, FastAPI, Gemini Vision | AI food scan, treadmill scan |
| **Firebase CF** | Node.js 18, TypeScript, Firestore | Nutrition lookup, bookings, memberships, E2E chat |

---

## Quick Start

### FastAPI (Vision AI Service)

```bash
cd fastapi-service
cp .env.example .env        # Add GEMINI_API_KEY and SERVICE_API_KEY
pip install -r requirements.txt
uvicorn main:app --reload   # http://localhost:8000
```

**Run tests:**
```bash
pytest tests/ -v
```

**Docker:**
```bash
docker compose up --build
```

---

### Firebase Cloud Functions

```bash
cd firebase-functions/functions
npm install
npm run build

# Start emulator (requires Firebase CLI)
firebase emulators:start --only functions,firestore
```

**Run tests:**
```bash
npm test
```

---

## Environment Variables

### FastAPI `.env`
| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Google AI Studio API key |
| `SERVICE_API_KEY` | Secret key clients send in `X-API-Key` header |
| `ENVIRONMENT` | `development` or `production` |
| `MAX_IMAGE_SIZE_MB` | Max upload size (default: 10) |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins |

### Firebase CF (set via `firebase functions:config:set` or `.env`)
| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Google AI Studio API key |
| `RAZORPAY_KEY_ID` | Razorpay API key ID |
| `RAZORPAY_KEY_SECRET` | Razorpay API secret |
| `RAZORPAY_WEBHOOK_SECRET` | Webhook HMAC secret |

---

## API Reference

### FastAPI Endpoints

All endpoints require: `X-API-Key: <SERVICE_API_KEY>` header.  
Rate limit: **100 requests/minute** per IP.

---

#### `GET /health`
Health check.

**Response:**
```json
{ "status": "ok", "version": "1.0.0" }
```

---

#### `POST /scan`
Identify food from an image using Gemini Vision. Returns top 3 candidates with Indian regional context.

**Request:** `multipart/form-data`
| Field | Type | Required | Description |
|---|---|---|---|
| `file` | File | ✅ | JPEG or PNG, max 10MB |
| `state` | string | ❌ | Indian state for regional context |
| `district` | string | ❌ | District for regional context |

**Response:**
```json
{
  "results": [
    { "label": "Pesarattu", "confidence": 0.82, "region_adjusted_name": "Pesarattu" },
    { "label": "Dosa", "confidence": 0.11, "region_adjusted_name": "Dosa" },
    { "label": "Uttapam", "confidence": 0.07, "region_adjusted_name": "Uttapam" }
  ],
  "region_hint": { "state": "Andhra Pradesh", "district": "Tirunelveli" }
}
```

**Errors:**
- `400` — non-JPEG/PNG file or image > 10MB
- `401` — missing or invalid `X-API-Key`
- `429` — rate limit exceeded
- `502` — Gemini API error

---

#### `POST /treadmill` (or `/scan-treadmill`)
Extract workout metrics from a treadmill display photo.

**Request:** `multipart/form-data`
| Field | Type | Required | Description |
|---|---|---|---|
| `file` | File | ✅ | JPEG or PNG of treadmill screen |
| `user_weight_kg` | float | ❌ | User weight (default: 70kg) |

**Response:**
```json
{
  "speed_kmh": 8.5,
  "incline_pct": 5.0,
  "duration_mins": 30,
  "estimated_steps": 4250,
  "estimated_calories": 280,
  "confidence": "high"
}
```

**Confidence levels:** `high` (all 3 metrics visible) / `medium` (2 visible) / `low` (1 visible)

**Calories formula:**
- MET = 6.0 base (8km/h flat) ± 0.3 per km/h ± 0.5 per 5% incline
- `calories = MET × weight_kg × (duration_mins / 60)`

---

### Firebase Cloud Functions

Deployed as HTTPS Cloud Functions. Base URL: `https://<region>-<project>.cloudfunctions.net`

---

#### `GET /getNutrition`
Get nutritional data for an Indian dish, adjusted for regional cooking style.

**Query params:**
| Param | Required | Description |
|---|---|---|
| `dish` | ✅ | Dish name (e.g. `dosa`, `pesarattu`) |
| `state` | ✅ | Indian state |
| `district` | ✅ | District |
| `lang` | ❌ | Language (default: `en`) |

**Response:**
```json
{
  "dish": "dosa",
  "state": "Tamil Nadu",
  "district": "Chennai",
  "calories": 168,
  "protein_g": 3.4,
  "carbs_g": 30.1,
  "fat_g": 3.7,
  "fiber_g": 0.8,
  "portion_size_g": 80,
  "region_note": "Chennai-style dosas use more oil; ghee variant adds ~15 kcal",
  "source": "IFCT",
  "last_updated": 1717200000000
}
```

**Cache:** Results cached in Firestore for 30 days.  
**Sources:** `IFCT` (Indian Food Composition Tables 2017) → `GEMINI` fallback

---

#### `POST /createBooking`
Create a gym class/service booking.

**Body:**
```json
{
  "gymId": "gym_mumbai_01",
  "userId": "user_abc",
  "serviceId": "yoga_morning",
  "slotTime": 1717200000000,
  "bookingType": "INSTANT"
}
```

**Booking types:**
- `INSTANT` — confirmed immediately (if tier includes service)
- `APPROVAL` — pending gym owner approval
- `PREPAID` — requires Razorpay payment first

**Response (INSTANT/APPROVAL):**
```json
{ "bookingId": "bk_xyz", "status": "CONFIRMED" }
```

**Response (PREPAID or non-tier member):**
```json
{
  "bookingId": "bk_xyz",
  "status": "PAYMENT_PENDING",
  "razorpayOrderId": "order_xyz",
  "amount": 49900,
  "currency": "INR"
}
```

---

#### `POST /manageMembership`
Pause, resume, renew, or upgrade a membership.

**Body:**
```json
{
  "gymId": "gym_mumbai_01",
  "userId": "user_abc",
  "action": "PAUSE",
  "pauseUntilMs": 1720000000000
}
```

**Actions:**
| Action | Required fields | Effect |
|---|---|---|
| `PAUSE` | `pauseUntilMs` | Pauses billing, blocks bookings |
| `RESUME` | — | Restores active status |
| `RENEW` | — | Returns Razorpay order for current tier |
| `UPGRADE` | `targetTier` | Returns Razorpay order for new tier |

**Tier prices (INR):** BASIC ₹499 / STANDARD ₹999 / ELITE ₹1999

---

#### `POST /storeChatMessage`
Store an E2E-encrypted message between a trainer and member.

> **Privacy:** The server stores ONLY ciphertext. Plaintext is never transmitted to or stored on the server. FCM push notifications contain no message content.

**Body:**
```json
{
  "fromUserId": "trainer_xyz",
  "toUserId": "member_abc",
  "gymId": "gym_mumbai_01",
  "ciphertextBase64": "<Signal Protocol ciphertext>",
  "timestamp": 1717200000000
}
```

**Validation:** Both users must exist in the same gym and have a trainer–member relationship.

---

#### `POST /razorpayWebhook`
Internal webhook for Razorpay payment events. **Not for client use.**

- Verifies HMAC-SHA256 signature via `X-Razorpay-Signature` header
- Updates booking/membership status on `payment.captured` event

---

## Firestore Schema

```
gyms/{gymId}/
  members/{userId}         membershipTier, trainerId, joinDate, pausedUntilMs
  trainers/{trainerId}     name, specialization, clientIds, rating
  services/{serviceId}     name, category, bookingType, includedInTiers, payPerUsePrice, isActive
  bookings/{bookingId}     userId, serviceId, slotTime, status, paymentId
  analytics/{YYYY-MM-DD}   revenue, newMembers, bookings, attendance

users/{userId}/
  profile/data             goal, targetCalories, region, injuryFlags, bmi, fcmToken
  workouts/{sessionId}     exercises (prescribed vs actual), completedAt
  meals/{mealId}           dish, calories, macros, loggedAt
  messages/{convId}/msgs/  ciphertextBase64, timestamp, fromUserId, toUserId

nutrition_cache/{dish_district}
  dish, district, state, calories, protein_g, carbs_g, fat_g, fiber_g,
  region_note, last_updated, source

ifct_data/{dish}
  50 Indian dishes from IFCT 2017 (seed data)
```

---

## Security

| Control | Implementation |
|---|---|
| API key auth | `X-API-Key` header on all FastAPI endpoints |
| Rate limiting | slowapi: 100 req/min per IP |
| Image validation | Max 10MB, JPEG/PNG only |
| Multi-tenant isolation | Firestore rules enforce gymId boundaries via custom JWT claims |
| E2E chat privacy | Only ciphertext stored; server is zero-knowledge |
| Razorpay webhooks | HMAC-SHA256 signature verification mandatory |
| CORS | Allowlist from env var; no wildcard in production |
| Input validation | Pydantic (FastAPI) + Zod (Firebase CF) on all inputs |
| DPDP Act (India) | User PII restricted to owner + assigned trainer only |

---

## Architecture Diagram

```
Android App (KINETIC)
       │
       ├──► FastAPI (Python)          — Gemini Vision AI
       │     ├── POST /scan           — Food recognition
       │     └── POST /treadmill      — Treadmill metrics
       │
       └──► Firebase Cloud Functions  — Business logic
             ├── GET  /getNutrition   — IFCT + Gemini nutrition
             ├── POST /createBooking  — Slots + Razorpay
             ├── POST /manageMembership — Pause/Renew/Upgrade
             ├── POST /storeChatMessage — E2E encrypted chat
             └── POST /razorpayWebhook  — Payment webhook
```

---

## Project Structure

```
kinetic-backend/
├── fastapi-service/         Python FastAPI (Vision AI)
│   ├── main.py
│   ├── deps.py              Shared auth + rate limiter
│   ├── routers/
│   ├── services/
│   ├── models/
│   ├── tests/               19 tests
│   ├── Dockerfile
│   └── requirements.txt
│
└── firebase-functions/      Firebase Cloud Functions (TypeScript)
    ├── functions/src/
    │   ├── index.ts
    │   ├── nutrition.ts
    │   ├── booking.ts
    │   ├── membership.ts
    │   ├── chat.ts
    │   ├── razorpayWebhook.ts
    │   └── services/        gemini, ifct, razorpay
    ├── firestore.rules       Multi-tenant security rules
    └── firestore.indexes.json
```
