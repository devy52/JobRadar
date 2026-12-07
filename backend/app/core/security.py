"""Local password hashing, JWT session cookies, and CSRF protection.

Purpose: Implements stdlib hashlib.scrypt password hashing/verification supporting multiple
isolated local accounts, HttpOnly HS256 JWT sessions, and double-submit CSRF validation.
Inputs: Raw passwords and incoming FastAPI Request cookies/headers.
Outputs: Scrypt password hashes, verified boolean, authenticated User via get_current_user.
Architecture role: Security boundary enforcing strict per-user workspace isolation.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.models.user import User

JWT_ALGORITHM = "HS256"
CSRF_HEADER_NAME = "X-CSRF-Token"
SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_SALT_BYTES = 16


def hash_password(password: str) -> str:
    """Hash a plaintext password using stdlib hashlib.scrypt with a random salt."""
    salt = secrets.token_bytes(SCRYPT_SALT_BYTES)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n_val = int(parts[1])
        r_val = int(parts[2])
        p_val = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
    except ValueError:
        return False

    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n_val,
        r=r_val,
        p=p_val,
        dklen=len(expected),
    )
    return hmac.compare_digest(expected, actual)


def create_session_jwt(user_id: uuid.UUID, settings: Settings) -> str:
    """Create a signed HS256 JWT encoding the authenticated user's UUID."""
    now = datetime.now(UTC)
    exp = now + timedelta(hours=settings.yaml.auth.session_ttl_hours)
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.env.app_secret_key, algorithm=JWT_ALGORITHM)


def decode_session_jwt(token: str, settings: Settings) -> uuid.UUID:
    """Verify and decode a signed JWT cookie into the user UUID."""
    try:
        payload = jwt.decode(
            token,
            settings.env.app_secret_key,
            algorithms=[JWT_ALGORITHM],
        )
        sub = payload.get("sub")
        if not isinstance(sub, str):
            raise ValueError("Missing subject claim")
        return uuid.UUID(sub)
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        ) from exc


def set_auth_cookies(response: Response, user_id: uuid.UUID, settings: Settings) -> str:
    """Attach HttpOnly session JWT cookie and CSRF double-submit cookie to response."""
    jwt_token = create_session_jwt(user_id, settings)
    csrf_token = secrets.token_urlsafe(32)
    max_age = settings.yaml.auth.session_ttl_hours * 3600
    secure = settings.yaml.auth.cookie_secure

    response.set_cookie(
        key=settings.yaml.auth.session_cookie_name,
        value=jwt_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.yaml.auth.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=secure,
        max_age=max_age,
        path="/",
    )
    return csrf_token


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    """Clear session and CSRF cookies on logout or account switch."""
    response.delete_cookie(key=settings.yaml.auth.session_cookie_name, path="/")
    response.delete_cookie(key=settings.yaml.auth.csrf_cookie_name, path="/")


def verify_csrf(request: Request, settings: Settings) -> None:
    """Validate double-submit CSRF token on state-mutating requests."""
    if request.method in SAFE_HTTP_METHODS:
        return
    cookie_token = request.cookies.get(settings.yaml.auth.csrf_cookie_name)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if (
        not cookie_token
        or not header_token
        or not hmac.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid.",
        )


async def get_current_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Authenticate current user via HttpOnly JWT cookie and enforce CSRF on mutations."""
    cookie_name = settings.yaml.auth.session_cookie_name
    token = request.cookies.get(cookie_name)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    user_id = decode_session_jwt(token, settings)
    verify_csrf(request, settings)

    result = await db.execute(
        select(User).where(User.id == user_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user
