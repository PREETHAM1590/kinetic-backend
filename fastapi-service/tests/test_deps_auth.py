import asyncio
import io
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from deps import AuthContext, verify_auth
from main import app


client = TestClient(app, raise_server_exceptions=False)


def _make_jpeg_bytes(width=64, height=64) -> bytes:
    img = Image.new("RGB", (width, height), color="yellow")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


async def _call_verify_auth(authorization=None, x_api_key=None):
    return await verify_auth(authorization=authorization, x_api_key=x_api_key)


def test_verify_auth_accepts_valid_bearer_without_api_key():
    with patch("firebase_admin.auth.verify_id_token", return_value={"uid": "user-123"}):
        auth = asyncio.run(_call_verify_auth(authorization="Bearer valid-token", x_api_key=None))

    assert isinstance(auth, AuthContext)
    assert auth.uid == "user-123"
    assert auth.is_service is False


def test_verify_auth_accepts_valid_api_key_without_bearer():
    auth = asyncio.run(_call_verify_auth(authorization=None, x_api_key="test-key"))

    assert isinstance(auth, AuthContext)
    assert auth.uid is None
    assert auth.is_service is True


def test_verify_auth_falls_back_to_api_key_when_bearer_invalid():
    with patch("firebase_admin.auth.verify_id_token", side_effect=Exception("invalid token")):
        auth = asyncio.run(_call_verify_auth(authorization="Bearer bad-token", x_api_key="test-key"))

    assert isinstance(auth, AuthContext)
    assert auth.uid is None
    assert auth.is_service is True


def test_verify_auth_rejects_when_bearer_and_api_key_are_both_invalid():
    with patch("firebase_admin.auth.verify_id_token", side_effect=Exception("invalid token")):
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(_call_verify_auth(authorization="Bearer bad-token", x_api_key="wrong-key"))

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid authentication credentials"


@patch(
    "routers.scan.analyze_food_image",
    return_value={
        "results": [
            {
                "label": "Paneer/Tikka",
                "confidence": 0.92,
                "region_adjusted_name": "Paneer Tikka",
                "portion_g": 140,
                "calories_per_100g": 190,
            }
        ]
    },
)
def test_scan_with_valid_service_key_passes_auth_and_returns_normalized_labels(mock_scan):
    response = client.post(
        "/scan",
        files={"file": ("scan.jpg", _make_jpeg_bytes(), "image/jpeg")},
        headers={"X-API-Key": "test-key"},
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["label"] == "paneer_tikka"


@patch("routers.scan.analyze_food_image")
def test_scan_with_invalid_mixed_auth_fails_before_processing(mock_scan):
    with patch("firebase_admin.auth.verify_id_token", side_effect=Exception("invalid token")):
        response = client.post(
            "/scan",
            files={"file": ("scan.jpg", _make_jpeg_bytes(), "image/jpeg")},
            headers={"Authorization": "Bearer bad-token", "X-API-Key": "wrong-key"},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authentication credentials"}
    mock_scan.assert_not_called()
