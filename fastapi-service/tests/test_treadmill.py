import io
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from main import app

client = TestClient(app, raise_server_exceptions=False)

MOCK_TREADMILL_RESPONSE = {
    "speed_kmh": 10.0,
    "incline_pct": 5.0,
    "duration_mins": 45.0,
    "confidence": "high",
}

MOCK_TREADMILL_PARTIAL = {
    "speed_kmh": None,
    "incline_pct": 2.0,
    "duration_mins": 20.0,
    "confidence": "medium",
}


def _make_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (100, 100), color="green")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def test_treadmill_missing_api_key():
    response = client.post("/treadmill")
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------

def test_treadmill_wrong_file_type():
    response = client.post(
        "/treadmill",
        files={"file": ("data.txt", b"not an image", "text/plain")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

@patch("routers.treadmill.analyze_treadmill_image", return_value=MOCK_TREADMILL_RESPONSE)
def test_treadmill_valid_image(mock_gemini):
    response = client.post(
        "/treadmill",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["speed_kmh"] == 10.0
    assert data["incline_pct"] == 5.0
    assert data["duration_mins"] == 45.0
    assert data["estimated_steps"] > 0
    assert data["estimated_calories"] > 0
    assert data["confidence"] == "high"


@patch("routers.treadmill.analyze_treadmill_image", return_value=MOCK_TREADMILL_RESPONSE)
def test_treadmill_heavier_user(mock_gemini):
    def post_with_weight(w):
        return client.post(
            "/treadmill",
            data={"user_weight_kg": str(w)},
            files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
            headers={"X-API-Key": "test-key"},
        )

    light = post_with_weight(60.0).json()
    heavy = post_with_weight(100.0).json()
    assert heavy["estimated_calories"] > light["estimated_calories"]


@patch("routers.treadmill.analyze_treadmill_image", return_value=MOCK_TREADMILL_PARTIAL)
def test_treadmill_partial_metrics_use_defaults(mock_gemini):
    """When Gemini returns null for speed, defaults applied and confidence → low."""
    response = client.post(
        "/treadmill",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["confidence"] == "low"
    assert data["speed_kmh"] == 8.0  # default
    assert data["estimated_steps"] > 0
