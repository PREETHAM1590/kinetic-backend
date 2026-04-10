import io
import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

# env vars set by conftest.py before this import
from main import app

client = TestClient(app, raise_server_exceptions=False)

MOCK_SCAN_RESPONSE = {
    "results": [
        {"label": "Dosa", "confidence": 0.8, "region_adjusted_name": "Plain Dosa"},
        {"label": "Idli", "confidence": 0.15, "region_adjusted_name": "Idli"},
        {"label": "Uttapam", "confidence": 0.05, "region_adjusted_name": "Uttapam"},
    ]
}


def _make_jpeg_bytes(width=100, height=100) -> bytes:
    img = Image.new("RGB", (width, height), color="red")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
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
    assert data["results"][0]["label"] == "Dosa"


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
