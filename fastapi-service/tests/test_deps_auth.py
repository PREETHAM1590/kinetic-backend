import asyncio
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from deps import AuthContext, verify_auth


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
