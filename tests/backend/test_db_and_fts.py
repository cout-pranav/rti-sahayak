"""Database schema, foreign-key cascade, and SQLite FTS5 PIO search tests."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Base, build_engine
from app.models.pio import PIO_FTS_DDL, PIODirectory  # noqa: F401
from app.models.rti import Attachment, RTIApplication, RTIMilestone
from app.models.user import Session, User
from seeds.seed_pios import seed_pios


@pytest.fixture
async def mem_session() -> AsyncSession:
    """Create an in-memory SQLite async engine with schema + FTS5 triggers."""
    engine = build_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in PIO_FTS_DDL:
            await conn.execute(text(stmt))

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


async def test_schema_and_foreign_keys_enabled(mem_session: AsyncSession) -> None:
    """Verify foreign_keys pragma is ON and pio_fts virtual table exists."""
    fk = (await mem_session.execute(text("PRAGMA foreign_keys"))).scalar_one()
    assert fk == 1

    fts_table = (
        await mem_session.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='pio_fts'")
        )
    ).scalar_one_or_none()
    assert fts_table == "pio_fts"


async def test_foreign_key_cascades(mem_session: AsyncSession) -> None:
    """Deleting a User cascades to Sessions; deleting RTIApplication cascades to Milestones/Attachments."""
    user = User(email="citizen@example.com", password_hash="hash", role="citizen")
    mem_session.add(user)
    await mem_session.flush()

    sess = Session(
        token_hash="a" * 64,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    rti = RTIApplication(user_id=user.id, spoken_language="hi", output_language="en")
    mem_session.add_all([sess, rti])
    await mem_session.flush()

    milestone = RTIMilestone(rti_id=rti.id, milestone_type="filed", title="Filed online")
    attachment = Attachment(rti_id=rti.id, kind="PACKET_PDF", storage_uri="gs://bucket/p.pdf")
    mem_session.add_all([milestone, attachment])
    await mem_session.commit()

    await mem_session.delete(user)
    await mem_session.commit()
    assert (await mem_session.execute(select(Session))).scalars().all() == []

    await mem_session.delete(rti)
    await mem_session.commit()
    assert (await mem_session.execute(select(RTIMilestone))).scalars().all() == []
    assert (await mem_session.execute(select(Attachment))).scalars().all() == []


async def test_pio_fts_search_ranking_on_seeded_departments(mem_session: AsyncSession) -> None:
    """Seeding PIOs populates pio_fts via triggers and ranks relevant departments first."""
    inserted = await seed_pios(mem_session)
    assert inserted == 10

    rows = (
        await mem_session.execute(
            text(
                "SELECT p.ministry_or_dept, bm25(pio_fts) AS rank "
                "FROM pio_fts JOIN pio_directory p ON pio_fts.rowid = p.id "
                "WHERE pio_fts MATCH :q ORDER BY rank"
            ),
            {"q": "mumbai OR bmc"},
        )
    ).all()
    assert len(rows) >= 1
    assert "Brihanmumbai Municipal Corporation" in rows[0][0]

    rail_rows = (
        await mem_session.execute(
            text(
                "SELECT p.ministry_or_dept "
                "FROM pio_fts JOIN pio_directory p ON pio_fts.rowid = p.id "
                "WHERE pio_fts MATCH :q ORDER BY bm25(pio_fts)"
            ),
            {"q": "railway"},
        )
    ).all()
    assert len(rail_rows) >= 1
    assert "Railways" in rail_rows[0][0]
