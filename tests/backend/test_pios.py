"""Unit tests for GET /api/pios/search FTS5 query execution."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import Base, get_db
from app.main import app
from app.models.pio import PIO_FTS_DDL, PIODirectory


@pytest.mark.unit
async def test_pio_fts_search_returns_matching_entry() -> None:
    """GET /api/pios/search queries pio_fts and returns matching PIO records."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for ddl in PIO_FTS_DDL:
            await conn.execute(text(ddl))

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        session.add(
            PIODirectory(
                tier="state",
                state_code="MH",
                district="Mumbai",
                ministry_or_dept="Food, Civil Supplies and Consumer Protection",
                public_authority="Controller of Rationing, Mumbai",
                pio_designation="Public Information Officer (Rationing)",
                pio_address="4th Floor, Old Custom House, Fort, Mumbai 400001",
                keywords="ration card pds food grain",
            )
        )
        await session.commit()

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/pios/search", params={"q": "rationing mumbai"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["public_authority"] == "Controller of Rationing, Mumbai"
        assert data[0]["state_code"] == "MH"
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
