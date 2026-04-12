"""Shared dependencies: rate limiter, auth, and audit logging."""
import hmac
import logging
import os
import time
from typing import Optional, TYPE_CHECKING

from fastapi import HTTPException, Header
from slowapi import Limiter
from slowapi.util import get_remote_address

if TYPE_CHECKING:
    import firebase_admin

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)

# ---------------------------------------------------------------------------
# Firebase Admin SDK initialisation (lazy, singleton)
# ---------------------------------------------------------------------------

_firebase_app: Optional[object] = None  # firebase_admin.App


def _get_firebase_app():
    """Lazily initialise the Firebase Admin SDK singleton."""
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    import firebase_admin  # noqa: PLC0415
    from firebase_admin import credentials  # noqa: PLC0415
    try:
        _firebase_app = firebase_admin.get_app()
    except ValueError:
        cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        if cred_path:
            cred = credentials.Certificate(cred_path)
        else:
            # On Cloud Run the default service account is used automatically
            cred = credentials.ApplicationDefault()
        _firebase_app = firebase_admin.initialize_app(cred)
    return _firebase_app


# ---------------------------------------------------------------------------
# Auth context
# ---------------------------------------------------------------------------

class AuthContext:
    """Carries the authenticated principal for the current request."""

    def __init__(self, uid: Optional[str], is_service: bool) -> None:
        self.uid = uid        # Firebase UID when token auth is used
        self.is_service = is_service  # True when X-API-Key server-to-server auth


async def verify_auth(
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None),
) -> "AuthContext":
    """
    Accept EITHER:
      - Authorization: Bearer <Firebase ID token>   — for mobile/web clients
      - X-API-Key: <SERVICE_API_KEY>                — trusted server-to-server calls

    If neither is supplied or both fail, raises 401.
    """
    has_authorization_header = bool(authorization)
    has_bearer = bool(authorization and authorization.startswith("Bearer "))

    # Policy: either credential path can authenticate the request.
    # If bearer verification fails, evaluate API key as a fallback before denying.
    bearer_invalid = False
    if has_bearer:
        token = authorization[len("Bearer "):]
        try:
            from firebase_admin import auth as firebase_auth  # noqa: PLC0415
            app = _get_firebase_app()
            decoded = firebase_auth.verify_id_token(token, app=app, check_revoked=True)
            return AuthContext(uid=decoded["uid"], is_service=False)
        except Exception as exc:
            bearer_invalid = True
            logger.warning("Firebase token verification failed: %s", exc)

    api_key_invalid = False
    if x_api_key:
        expected = os.getenv("SERVICE_API_KEY")
        if not expected:
            raise HTTPException(status_code=500, detail="Service not configured")
        if hmac.compare_digest(x_api_key, expected):
            return AuthContext(uid=None, is_service=True)
        api_key_invalid = True

    if bearer_invalid and api_key_invalid:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    if bearer_invalid:
        raise HTTPException(status_code=401, detail="Invalid or expired Firebase token")
    if api_key_invalid:
        raise HTTPException(status_code=401, detail="Invalid API key")
    if has_authorization_header and not has_bearer:
        raise HTTPException(status_code=401, detail="Invalid Authorization header format")

    raise HTTPException(status_code=401, detail="Authentication required")


# ---------------------------------------------------------------------------
# Audit logging
# ---------------------------------------------------------------------------

def log_audit_event(
    endpoint: str,
    auth: "AuthContext",
    success: bool,
    extra: Optional[dict] = None,
) -> None:
    """
    Write a structured audit event to Firestore audit_logs/{auto-id}.
    Non-blocking: failures are logged but never propagate to the caller.
    """
    try:
        from firebase_admin import firestore as fb_firestore  # noqa: PLC0415
        app = _get_firebase_app()
        db = fb_firestore.client(app=app)
        event = {
            "endpoint": endpoint,
            "uid": auth.uid,
            "is_service": auth.is_service,
            "success": success,
            "timestampMs": int(time.time() * 1000),
            **(extra or {}),
        }
        db.collection("audit_logs").add(event)
    except Exception as exc:
        logger.warning("Audit log write failed (non-fatal): %s", exc)


# ---------------------------------------------------------------------------
# Magic byte validation for uploaded images
# ---------------------------------------------------------------------------

_MAGIC_BYTES = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}


def validate_image_magic_bytes(data: bytes, allowed_types: set[str]) -> None:
    """
    Raise HTTPException 400 if the file bytes do not match any allowed image type.
    Handles JPEG, PNG, and WebP (RIFF....WEBP container).
    """
    if len(data) < 12:
        raise HTTPException(status_code=400, detail="File too small to be a valid image")

    if "image/jpeg" in allowed_types and data[:3] == b"\xff\xd8\xff":
        return
    if "image/png" in allowed_types and data[:8] == b"\x89PNG\r\n\x1a\n":
        return
    if "image/webp" in allowed_types and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return

    raise HTTPException(
        status_code=400,
        detail="File content does not match a supported image format (JPEG, PNG, or WebP)",
    )
