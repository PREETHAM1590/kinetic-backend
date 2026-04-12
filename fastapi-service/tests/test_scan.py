import io
import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

# env vars set by conftest.py before this import
from main import app

client = TestClient(app, raise_server_exceptions=False)

# Mock now includes portion_g + calories_per_100g so enrichment runs
MOCK_SCAN_RESPONSE = {
    "results": [
        {
            "label": "dosa_plain",
            "confidence": 0.8,
            "region_adjusted_name": "Plain Dosa",
            "portion_g": 100,
            "calories_per_100g": 112,
        },
        {
            "label": "idli",
            "confidence": 0.15,
            "region_adjusted_name": "Idli",
            "portion_g": 150,
            "calories_per_100g": 58,
        },
        {
            "label": "uttapam",
            "confidence": 0.05,
            "region_adjusted_name": "Uttapam",
            "portion_g": 120,
            "calories_per_100g": 107,
        },
    ]
}

MOCK_SCAN_RESPONSE_MIXED_LABELS = {
    "results": [
        {
            "label": "Ragi-Dosa 2.0",
            "confidence": 0.81,
            "region_adjusted_name": "Ragi Dosa 2.0",
            "portion_g": 110,
            "calories_per_100g": 121,
        },
        {
            "label": "Paneer/Tikka",
            "confidence": 0.74,
            "region_adjusted_name": "Paneer Tikka",
            "portion_g": 140,
            "calories_per_100g": 190,
        },
        {
            "label": "Idli-2",
            "confidence": 0.62,
            "region_adjusted_name": "Idli 2",
            "portion_g": 150,
            "calories_per_100g": 58,
        },
    ]
}


def _make_jpeg_bytes(width=100, height=100) -> bytes:
    img = Image.new("RGB", (width, height), color="red")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


def _make_webp_bytes(width=100, height=100) -> bytes:
    img = Image.new("RGB", (width, height), color="green")
    buf = io.BytesIO()
    img.save(buf, format="WEBP")
    buf.seek(0)
    return buf.read()


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def test_scan_missing_api_key():
    """POST /scan without X-API-Key header must return 401."""
    response = client.post("/scan")
    assert response.status_code == 401


def test_scan_wrong_api_key():
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------

def test_scan_wrong_file_type():
    response = client.post(
        "/scan",
        files={"file": ("test.pdf", b"fake pdf content", "application/pdf")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 400


def test_scan_oversized_image(monkeypatch):
    monkeypatch.setenv("MAX_IMAGE_SIZE_MB", "0")
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_valid_image(mock_gemini):
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["results"]) == 3
    assert data["results"][0]["label"] == "dosa_plain"


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_with_region_hint(mock_gemini):
    response = client.post(
        "/scan",
        data={"state": "Tamil Nadu", "district": "Chennai"},
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["region_hint"]["state"] == "Tamil Nadu"
    assert data["region_hint"]["district"] == "Chennai"


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_png_accepted(mock_gemini):
    img = Image.new("RGB", (50, 50), color="blue")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    response = client.post(
        "/scan",
        files={"file": ("test.png", buf.read(), "image/png")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_webp_accepted(mock_gemini):
    """Android often sends WebP — must be accepted."""
    response = client.post(
        "/scan",
        files={"file": ("photo.webp", _make_webp_bytes(), "image/webp")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# Nutrition enrichment
# ---------------------------------------------------------------------------

@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_returns_nutrition_fields(mock_gemini):
    """Scan response must include IFCT-enriched macro fields."""
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    first = response.json()["results"][0]
    assert first["calories_per_100g"] > 0, "calories_per_100g should be populated"
    assert first["calories_per_serving"] > 0, "calories_per_serving should be populated"
    assert first["portion_g"] > 0, "portion_g should be populated"
    assert "protein_g" in first
    assert "carbs_g" in first
    assert "fat_g" in first
    assert "fiber_g" in first


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_ifct_overrides_gemini_for_known_label(mock_gemini):
    """For a known IFCT label, authoritative calories override Gemini estimate."""
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    first = response.json()["results"][0]
    # dosa_plain IFCT value = 112.0 kcal/100g
    assert first["calories_per_100g"] == pytest.approx(112.0, abs=0.1)


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE)
def test_scan_serving_calories_calculated_from_portion(mock_gemini):
    """calories_per_serving = calories_per_100g * portion_g / 100."""
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )
    first = response.json()["results"][0]
    # dosa_plain: 112 kcal/100g * 100g portion = 112 kcal serving
    assert first["calories_per_serving"] == pytest.approx(112.0, abs=0.5)


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE_MIXED_LABELS)
def test_scan_normalizes_mixed_label_formats_without_dropping_results(mock_gemini):
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )

    assert response.status_code == 200
    data = response.json()
    labels = [item["label"] for item in data["results"]]
    assert labels == ["ragi_dosa_2_0", "paneer_tikka", "idli_2"]


@patch("routers.scan.analyze_food_image", return_value=MOCK_SCAN_RESPONSE_MIXED_LABELS)
def test_scan_keeps_human_readable_display_labels_alongside_canonical_keys(mock_gemini):
    response = client.post(
        "/scan",
        files={"file": ("test.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )

    assert response.status_code == 200
    first = response.json()["results"][0]
    assert first["label"] == "ragi_dosa_2_0"
    assert first["region_adjusted_name"] == "Ragi Dosa 2.0"

