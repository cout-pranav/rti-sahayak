"""Session lifecycle and guest-RTI claiming service."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import (
    DEFAULT_SESSION_MAX_AGE_SECONDS,
    generate_session_token,
    hash_session_token,
)
from app.models.rti import RTIApplication
from app.models.user import Session


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def create_session(
    db: AsyncSession,
    user_id: str,
    *,
    user_agent: str | None = None,
    ttl_seconds: int = DEFAULT_SESSION_MAX_AGE_SECONDS,
) -> tuple[str, Session]:
    """Create a new DB session and return (raw_token, Session)."""
    raw_token = generate_session_token()
    session = Session(
        token_hash=hash_session_token(raw_token),
        user_id=user_id,
        expires_at=_utcnow() + timedelta(seconds=ttl_seconds),
        user_agent=user_agent,
    )
    db.add(session)
    await db.flush()
    return raw_token, session


async def validate_session(
    db: AsyncSession,
    raw_token: str,
    *,
    sliding_window_seconds: int = DEFAULT_SESSION_MAX_AGE_SECONDS,
    renew_threshold_seconds: int = DEFAULT_SESSION_MAX_AGE_SECONDS // 2,
) -> Session | None:
    """Validate an opaque session token, applying sliding-window renewal if near expiry."""
    if not raw_token:
        return None

    token_hash = hash_session_token(raw_token)
    stmt = (
        select(Session)
        .options(selectinload(Session.user))
        .where(Session.token_hash == token_hash)
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None or session.revoked_at is not None:
        return None

    now = _utcnow()
    expires_at = _as_utc(session.expires_at)
    if expires_at <= now:
        return None

    if (expires_at - now).total_seconds() < renew_threshold_seconds:
        session.expires_at = now + timedelta(seconds=sliding_window_seconds)
        await db.flush()

    return session


async def revoke_session(db: AsyncSession, raw_token: str) -> bool:
    """Revoke an active session by its raw token. Returns True if a session was revoked."""
    if not raw_token:
        return False

    token_hash = hash_session_token(raw_token)
    stmt = select(Session).where(
        Session.token_hash == token_hash,
        Session.revoked_at.is_(None),
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None:
        return False

    session.revoked_at = _utcnow()
    await db.flush()
    return True


async def claim_guest_rtis(db: AsyncSession, user_id: str, guest_token: str) -> int:
    """Transfer unowned guest RTI drafts matching guest_token to user_id."""
    if not guest_token:
        return 0

    guest_hash = hash_session_token(guest_token)
    stmt = (
        update(RTIApplication)
        .where(
            RTIApplication.guest_token_hash == guest_hash,
            RTIApplication.user_id.is_(None),
        )
        .values(user_id=user_id, guest_token_hash=None)
    )
    result = await db.execute(stmt)
    await db.flush()
    return int(result.rowcount or 0)
