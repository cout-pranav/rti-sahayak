"""Focused admin seeding, RBAC, PII masking, and debug-gating tests."""

from collections.abc import AsyncGenerator
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.db import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.rti import AgentEvalRun, RTIApplication
from app.models.user import User
from seeds.seed_admin import seed_admin


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide an isolated in-memory SQLite async session per test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_local = async_sessionmaker(engine, expire_on_commit=False)

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_local() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with session_local() as session:
        yield session
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an AsyncClient wired to the FastAPI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="https://testserver") as ac:
        yield ac


@pytest.mark.asyncio
async def test_seed_admin_idempotent(db_session: AsyncSession) -> None:
    """Running seed_admin twice creates once and updates idempotently."""
    created_first = await seed_admin(db_session, email="admin@example.com", password="AdminPassword123!")
    created_second = await seed_admin(db_session, email="admin@example.com", password="AdminPassword456!")

    assert created_first is True
    assert created_second is False

    count = (await db_session.execute(select(func.count(User.id)))).scalar_one()
    assert count == 1


@pytest.mark.asyncio
async def test_citizen_rejected_at_admin_login_and_routes(client: AsyncClient) -> None:
    """Citizen accounts are rejected at /api/admin/auth/login and receive 403 on /api/admin/*."""
    reg = await client.post(
        "/api/auth/register",
        json={"email": "citizen@example.com", "password": "CitizenPassword123!"},
    )
    assert reg.status_code == 201
    citizen_id = reg.json()["user"]["id"]

    admin_login = await client.post(
        "/api/admin/auth/login",
        json={"identifier": "citizen@example.com", "password": "CitizenPassword123!"},
    )
    assert admin_login.status_code == 403

    for path in ("/api/admin/overview", "/api/admin/users", f"/api/admin/users/{citizen_id}"):
        res = await client.get(path)
        assert res.status_code == 403


@pytest.mark.asyncio
async def test_admin_overview_and_users_pii_masked(client: AsyncClient, db_session: AsyncSession) -> None:
    """Admin can log in and view overview + paginated users with PII masked by default."""
    await seed_admin(db_session, email="admin@example.com", password="AdminPassword123!")

    citizen = User(
        email="asha.devi@example.com",
        phone="9876543210",
        password_hash=hash_password("CitizenPass123!"),
        role="citizen",
        full_name="Asha Devi",
        preferred_language="hi",
    )
    db_session.add(citizen)
    await db_session.flush()

    rti = RTIApplication(
        user_id=citizen.id,
        status="draft",
        spoken_language="hi",
        output_language="en",
        pio_confidence="verified",
        facts_json={"department": "PWD"},
    )
    db_session.add(rti)
    await db_session.flush()

    db_session.add(
        AgentEvalRun(
            rti_id=rti.id,
            user_id=citizen.id,
            agent_name="FactExtractor",
            stage="capture",
            language="hi",
            latency_ms=420,
            input_tokens=100,
            output_tokens=50,
            est_cost_usd=0.0002,
            lint_passed=True,
            status="success",
        )
    )
    await db_session.commit()

    login_res = await client.post(
        "/api/admin/auth/login",
        json={"identifier": "admin@example.com", "password": "AdminPassword123!"},
    )
    assert login_res.status_code == 200

    overview_res = await client.get("/api/admin/overview")
    assert overview_res.status_code == 200
    overview = overview_res.json()
    assert overview["total_users"] == 2
    assert overview["active_users"] == 1
    assert overview["lint_pass_rate"] == 1.0
    assert overview["pio_verified_rate"] == 1.0

    users_res = await client.get("/api/admin/users")
    assert users_res.status_code == 200
    items = users_res.json()["items"]
    citizen_row = next(u for u in items if u["id"] == citizen.id)
    assert citizen_row["email_masked"] == "as***@example.com"
    assert citizen_row["phone_masked"] == "******3210"
    assert "email" not in citizen_row


@pytest.mark.asyncio
async def test_admin_user_detail_debug_strictly_gated(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """debug=true is ignored when settings.debug is False and only unmasks when settings.debug is True."""
    await seed_admin(db_session, email="admin@example.com", password="AdminPassword123!")
    citizen = User(
        email="secret.user@example.com",
        password_hash=hash_password("CitizenPass123!"),
        role="citizen",
        full_name="Secret User",
    )
    db_session.add(citizen)
    await db_session.commit()

    await client.post(
        "/api/admin/auth/login",
        json={"identifier": "admin@example.com", "password": "AdminPassword123!"},
    )

    settings = get_settings()
    monkeypatch.setattr(settings, "debug", False)
    res_prod = await client.get(f"/api/admin/users/{citizen.id}?debug=true")
    assert res_prod.status_code == 200
    assert res_prod.json()["user"]["debug_unmasked"] is False
    assert "email" not in res_prod.json()["user"]

    monkeypatch.setattr(settings, "debug", True)
    res_dev = await client.get(f"/api/admin/users/{citizen.id}?debug=true")
    assert res_dev.status_code == 200
    assert res_dev.json()["user"]["debug_unmasked"] is True
    assert res_dev.json()["user"]["email"] == "secret.user@example.com"
