"""Local email/password authentication and multi-account session management.

Purpose: Provides local account registration, password sign-in, logout, and /me.
Supports 2-3+ isolated local accounts with strict HttpOnly JWT + CSRF double-submit cookies.
Inputs: RegisterRequest, LoginRequest, and authenticated session cookies.
Outputs: Session cookies and UserResponse JSON.
Architecture role: Exclusive authentication entry point for JobRadar.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import (
    clear_auth_cookies,
    get_current_user,
    hash_password,
    set_auth_cookies,
    verify_csrf,
    verify_password,
)
from app.models.user import User
from app.schemas.common import LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])
EMAIL_FORMAT_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str) -> str:
    """Trim, lowercase, and validate basic email syntax."""
    normalized = email.strip().lower()
    if not EMAIL_FORMAT_PATTERN.match(normalized):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a valid email address.",
        )
    return normalized


def _to_user_response(user: User) -> UserResponse:
    """Serialize a User ORM entity to UserResponse without exposing password_hash."""
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        created_at=user.created_at,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    """Create a new isolated local account and issue HttpOnly JWT + CSRF cookies."""
    email = _normalize_email(payload.email)
    display_name = payload.display_name.strip() or email.split("@")[0]

    existing = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please sign in instead.",
        )

    now = datetime.now(UTC)
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=display_name,
        avatar_url=None,
        is_active=True,
        created_at=now,
        last_login_at=now,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    set_auth_cookies(response, user.id, settings)
    return _to_user_response(user)


@router.post("/login", response_model=UserResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    """Verify local email and password credentials and issue session cookies."""
    email = _normalize_email(payload.email)
    user = (
        await db.execute(select(User).where(User.email == email, User.is_active.is_(True)))
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user.last_login_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(user)

    set_auth_cookies(response, user.id, settings)
    return _to_user_response(user)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Clear authentication and CSRF cookies so another local account can sign in."""
    if settings.yaml.auth.session_cookie_name in request.cookies:
        verify_csrf(request, settings)
    clear_auth_cookies(response, settings)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    """Return the currently authenticated user profile."""
    return _to_user_response(current_user)
