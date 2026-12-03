"""Administrator JWT authentication and password verification for TraceGuard."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-insecure-change-me")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
_RAW_ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "TraceGuardAdmin2026!")
_SALT = secrets.token_bytes(16)
_ADMIN_PASSWORD_DK = hashlib.pbkdf2_hmac(
    "sha256", _RAW_ADMIN_PASSWORD.encode("utf-8"), _SALT, 120000
)

security = HTTPBearer(auto_error=False)


def verify_admin_credentials(username: str, password: str) -> bool:
    """Verify administrator username and password securely via constant-time PBKDF2."""
    if not hmac.compare_digest(username, ADMIN_USERNAME):
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), _SALT, 120000
    )
    return hmac.compare_digest(candidate, _ADMIN_PASSWORD_DK)


def create_access_token(subject: str) -> Dict[str, Any]:
    """Create a signed JWT token for an authenticated administrator."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": subject,
        "role": "admin",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "username": subject,
    }


def decode_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT bearer token."""
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        if payload.get("role") != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for administrator resource.",
            )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator session token has expired. Please log in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator authentication token.",
        ) from exc


def require_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    token: str | None = Query(default=None, description="Optional bearer token for direct file downloads"),
) -> Dict[str, Any]:
    """FastAPI dependency protecting admin and dataset export endpoints."""
    raw_token = credentials.credentials if credentials else token
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
        )
    return decode_token(raw_token)
