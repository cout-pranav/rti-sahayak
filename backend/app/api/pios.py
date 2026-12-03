"""PIO directory FTS5 search and RTI PIO confirmation/override endpoints."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rtis import RTIResponse, _get_actor, _get_owned_rti
from app.auth.dependencies import get_optional_user, verify_csrf
from app.core.db import get_db
from app.models.rti import RTIApplication
from app.models.user import User

router = APIRouter(tags=["pios"])

_TOKEN_RE = re.compile(r"[0-9A-Za-z_]+")


class PIOSearchResult(BaseModel):
    id: int
    tier: str
    state_code: str | None
    district: str | None
    ministry_or_dept: str
    public_authority: str
    pio_designation: str
    pio_address: str
    pio_email: str | None
    faa_designation: str | None
    faa_address: str | None
    portal_url: str | None
    verified_at: datetime | None


class PIOOverrideRequest(BaseModel):
    pio_json: dict[str, Any]
    pio_confidence: str = Field(default="verified", pattern="^(verified|needs_verification)$")


def _build_fts_query(raw_query: str) -> str:
    """Convert raw user search text into a safe FTS5 prefix-AND query."""
    tokens = _TOKEN_RE.findall(raw_query)
    if not tokens:
        return ""
    return " AND ".join(f'"{tok}"*' for tok in tokens)


@router.get("/api/pios/search", response_model=list[PIOSearchResult])
async def search_pios(
    q: str = Query(..., min_length=1, max_length=200, description="Search query for PIO directory"),
    limit: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> list[PIOSearchResult]:
    """Search the curated PIO directory using SQLite FTS5 (pio_fts)."""
    match_query = _build_fts_query(q)
    if not match_query:
        return []

    sql = text(
        """
        SELECT p.id, p.tier, p.state_code, p.district, p.ministry_or_dept,
               p.public_authority, p.pio_designation, p.pio_address, p.pio_email,
               p.faa_designation, p.faa_address, p.portal_url, p.verified_at
        FROM pio_fts f
        JOIN pio_directory p ON p.id = f.rowid
        WHERE pio_fts MATCH :match_query
        ORDER BY rank
        LIMIT :limit
        """
    )
    result = await db.execute(sql, {"match_query": match_query, "limit": limit})
    rows = result.mappings().all()
    return [PIOSearchResult(**dict(row)) for row in rows]


@router.patch(
    "/api/rtis/{rti_id}/pio",
    response_model=RTIResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_rti_pio(
    rti_id: str,
    body: PIOOverrideRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> RTIApplication:
    """Confirm or manually override the routed PIO details for an owned RTI."""
    user_id, guest_hash = _get_actor(request, user)
    rti = await _get_owned_rti(db, rti_id, user_id, guest_hash)
    rti.pio_json = body.pio_json
    rti.pio_confidence = body.pio_confidence
    await db.commit()
    await db.refresh(rti)
    return rti
