"""Shared dependencies: rate limiter and API key auth."""
import hmac
import os
from fastapi import HTTPException, Header
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)


async def verify_api_key(x_api_key: str = Header(None)):
    expected = os.getenv("SERVICE_API_KEY")
    if not expected:
        raise HTTPException(status_code=500, detail="Service not configured")
    # Constant-time comparison prevents timing side-channel attacks
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return x_api_key
