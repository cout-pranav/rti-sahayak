"""FastAPI authentication, admin authorization, and CSRF guard dependencies."""

from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.service import validate_session
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import SESSION_COOKIE_NAME
from app.models.user import User

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def get_optional_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Return the authenticated User if a valid rti_session cookie is present, else None."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    session = await validate_session(db, token)
    if session is None:
        return None
    return session.user


async def get_current_user(
    user: User | None = Depends(get_optional_user),
) -> User:
    """Require an authenticated user; raise 401 on missing, invalid, or revoked session."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user


async def require_admin(
    user: User = Depends(get_current_user),
) -> User:
    """Require an authenticated admin user; raise 403 for non-admin users."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return user


def _extract_origin(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


async def verify_csrf(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Guard mutating cookie-authenticated requests via Origin or X-CSRF-Token."""
    if request.method in _SAFE_METHODS:
        return
    if SESSION_COOKIE_NAME not in request.cookies:
        return

    origin = request.headers.get("origin") or _extract_origin(request.headers.get("referer", ""))
    if origin:
        allowed = set(settings.cors_origins_list)
        base_origin = _extract_origin(str(request.base_url))
        if base_origin:
            allowed.add(base_origin)
        if origin in allowed:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF origin check failed",
        )

    csrf_header = request.headers.get("x-csrf-token", "").strip()
    if not csrf_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing CSRF token or Origin header",
        )
