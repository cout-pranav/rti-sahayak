"""RTI application CRUD, manual editing + re-lint, and explicit confirmation API."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_optional_user, verify_csrf
from app.core.db import get_db
from app.core.security import hash_session_token
from app.models.rti import RTIApplication
from app.models.user import User

router = APIRouter(
    prefix="/api/rtis",
    tags=["rtis"],
    dependencies=[Depends(verify_csrf)],
)

_WHY_PATTERN = re.compile(r"\bwhy\b", re.IGNORECASE)


class RTICreateRequest(BaseModel):
    spoken_language: str = Field(default="hi", max_length=8)
    output_language: str = Field(default="en", max_length=8)
    facts_json: dict[str, Any] | None = None
    is_life_or_liberty: bool = False
    fee_type: str = Field(default="standard_10", max_length=32)


class FactsUpdateRequest(BaseModel):
    facts_json: dict[str, Any]
    spoken_language: str | None = Field(default=None, max_length=8)
    output_language: str | None = Field(default=None, max_length=8)
    is_life_or_liberty: bool | None = None


class DraftUpdateRequest(BaseModel):
    draft_text: str = Field(min_length=1)
    subject: str | None = None


class ConfirmRequest(BaseModel):
    confirmed: bool = True


class RTIResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None
    status: str
    spoken_language: str
    output_language: str
    facts_json: dict[str, Any] | None
    draft_json: dict[str, Any] | None
    compliance_json: dict[str, Any] | None
    pio_json: dict[str, Any] | None
    pio_confidence: str | None
    fee_type: str
    payment_status: str
    is_life_or_liberty: bool
    created_at: datetime
    updated_at: datetime


def _get_actor(request: Request, user: User | None) -> tuple[str | None, str | None]:
    """Return (user_id, guest_token_hash) or raise 401 if neither is present."""
    if user is not None:
        return user.id, None

    raw_guest = (
        request.cookies.get("rti_guest")
        or request.cookies.get("guest_token")
        or request.headers.get("x-guest-token")
    )
    if raw_guest and raw_guest.strip():
        return None, hash_session_token(raw_guest.strip())

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication or guest token required",
    )


async def _get_owned_rti(
    db: AsyncSession,
    rti_id: str,
    user_id: str | None,
    guest_hash: str | None,
) -> RTIApplication:
    """Fetch an RTIApplication and strictly enforce user or guest ownership."""
    result = await db.execute(select(RTIApplication).where(RTIApplication.id == rti_id))
    rti = result.scalar_one_or_none()
    if rti is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="RTI not found")

    if user_id is not None:
        if rti.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this RTI",
            )
    elif rti.user_id is not None or rti.guest_token_hash != guest_hash:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this RTI",
        )

    return rti


def _lint_draft(draft_text: str) -> dict[str, Any]:
    """Run deterministic Section 6(1) / 2(f) & 500-word compliance checks."""
    words = draft_text.split()
    word_count = len(words)
    issues: list[str] = []
    if word_count > 500:
        issues.append(f"Draft exceeds 500-word limit ({word_count} words)")
    if _WHY_PATTERN.search(draft_text):
        issues.append("Avoid 'why' questions under Section 2(f); request specific records")
    return {
        "passed": len(issues) == 0,
        "word_count": word_count,
        "issues": issues,
    }


@router.post("", response_model=RTIResponse, status_code=status.HTTP_201_CREATED)
async def create_rti(
    body: RTICreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> RTIApplication:
    """Create a new RTI application owned by the authenticated user or guest token."""
    user_id, guest_hash = _get_actor(request, user)
    rti = RTIApplication(
        user_id=user_id,
        guest_token_hash=guest_hash,
        spoken_language=body.spoken_language,
        output_language=body.output_language,
        facts_json=body.facts_json,
        is_life_or_liberty=body.is_life_or_liberty,
        fee_type=body.fee_type,
    )
    db.add(rti)
    await db.commit()
    await db.refresh(rti)
    return rti


@router.get("", response_model=list[RTIResponse])
async def list_rtis(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> list[RTIApplication]:
    """List RTI applications owned by the current user or guest token."""
    user_id, guest_hash = _get_actor(request, user)
    if user_id is not None:
        stmt = select(RTIApplication).where(RTIApplication.user_id == user_id)
    else:
        stmt = select(RTIApplication).where(
            RTIApplication.user_id.is_(None),
            RTIApplication.guest_token_hash == guest_hash,
        )
    result = await db.execute(stmt.order_by(RTIApplication.updated_at.desc()))
    return list(result.scalars().all())


@router.get("/{rti_id}", response_model=RTIResponse)
async def get_rti(
    rti_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> RTIApplication:
    """Fetch a single RTI application after ownership verification."""
    user_id, guest_hash = _get_actor(request, user)
    return await _get_owned_rti(db, rti_id, user_id, guest_hash)


@router.patch("/{rti_id}/facts", response_model=RTIResponse)
async def update_rti_facts(
    rti_id: str,
    body: FactsUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> RTIApplication:
    """Update extracted facts (manual fallback) for an owned RTI application."""
    user_id, guest_hash = _get_actor(request, user)
    rti = await _get_owned_rti(db, rti_id, user_id, guest_hash)
    rti.facts_json = body.facts_json
    if body.spoken_language is not None:
        rti.spoken_language = body.spoken_language
    if body.output_language is not None:
        rti.output_language = body.output_language
    if body.is_life_or_liberty is not None:
        rti.is_life_or_liberty = body.is_life_or_liberty
    await db.commit()
    await db.refresh(rti)
    return rti


@router.patch("/{rti_id}/draft", response_model=RTIResponse)
async def update_rti_draft(
    rti_id: str,
    body: DraftUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> RTIApplication:
    """Update draft text manually and re-run Section 6(1)/2(f) compliance linting."""
    user_id, guest_hash = _get_actor(request, user)
    rti = await _get_owned_rti(db, rti_id, user_id, guest_hash)
    draft_payload = dict(rti.draft_json or {})
    draft_payload["draft_text"] = body.draft_text
    if body.subject is not None:
        draft_payload["subject"] = body.subject
    rti.draft_json = draft_payload
    rti.compliance_json = _lint_draft(body.draft_text)
    await db.commit()
    await db.refresh(rti)
    return rti


@router.post("/{rti_id}/confirm", response_model=RTIResponse)
async def confirm_rti(
    rti_id: str,
    body: ConfirmRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> RTIApplication:
    """Record explicit citizen approval before filing/export."""
    if not body.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirmed=true) is required",
        )
    user_id, guest_hash = _get_actor(request, user)
    rti = await _get_owned_rti(db, rti_id, user_id, guest_hash)
    rti.status = "confirmed"
    compliance = dict(rti.compliance_json or {})
    compliance["confirmed_at"] = datetime.now(timezone.utc).isoformat()
    rti.compliance_json = compliance
    await db.commit()
    await db.refresh(rti)
    return rti
