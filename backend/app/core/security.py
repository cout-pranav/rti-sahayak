"""Security utilities: Argon2 password hashing, SHA-256 session tokens, and cookie helpers."""

import hashlib
import secrets

from fastapi import Response
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

SESSION_COOKIE_NAME = "rti_session"
DEFAULT_SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 days

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2 via pwdlib."""
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return _password_hash.verify(plain_password, hashed_password)
    except (UnknownHashError, HashVerificationError):
        return False


def generate_session_token() -> str:
    """Generate a cryptographically secure URL-safe opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Return the SHA-256 hex digest of an opaque session token for DB storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def set_session_cookie(
    response: Response,
    token: str,
    *,
    debug: bool = False,
    max_age: int = DEFAULT_SESSION_MAX_AGE_SECONDS,
) -> None:
    """Attach the rti_session HttpOnly cookie to a FastAPI response."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=not debug,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def clear_session_cookie(response: Response, *, debug: bool = False) -> None:
    """Delete the rti_session cookie from a FastAPI response."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=not debug,
        samesite="lax",
        path="/",
    )
