"""Focused authentication, session, CSRF, and guest-draft claiming tests."""

from collections.abc import AsyncGenerator
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.service import create_session
from app.core.db import Base, get_db
from app.core.security import SESSION_COOKIE_NAME, hash_password, hash_session_token
from app.main import app
from app.models.rti import RTIApplication
from app.models.user import User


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
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.mark.asyncio
async def test_register_me_logout_and_cookie_flags(client: AsyncClient) -> None:
    """Register sets HttpOnly/SameSite=lax cookie; logout immediately revokes session."""
    res = await client.post(
        "/api/auth/register",
        json={"email": "citizen@example.com", "password": "strongpassword123"},
    )
    assert res.status_code == 201
    set_cookie = res.headers.get("set-cookie", "").lower()
    assert f"{SESSION_COOKIE_NAME}=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    me_res = await client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "citizen@example.com"

    logout_res = await client.post(
        "/api/auth/logout",
        headers={"Origin": "http://localhost:5173"},
    )
    assert logout_res.status_code == 200

    # Cookie cleared and server-side session revoked
    assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_login_and_admin_login_role_guard(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Citizen login succeeds; admin login rejects citizen (403) and accepts admin (200)."""
    citizen = User(
        email="user@example.com",
        password_hash=hash_password("password123"),
        role="citizen",
    )
    admin = User(
        email="admin@example.com",
        password_hash=hash_password("adminpass123"),
        role="admin",
    )
    db_session.add_all([citizen, admin])
    await db_session.commit()

    res = await client.post(
        "/api/auth/login",
        json={"identifier": "user@example.com", "password": "password123"},
    )
    assert res.status_code == 200

    non_admin = await client.post(
        "/api/admin/auth/login",
        json={"identifier": "user@example.com", "password": "password123"},
    )
    assert non_admin.status_code == 403

    admin_ok = await client.post(
        "/api/admin/auth/login",
        json={"identifier": "admin@example.com", "password": "adminpass123"},
    )
    assert admin_ok.status_code == 200
    assert admin_ok.json()["user"]["role"] == "admin"


@pytest.mark.asyncio
async def test_expired_session_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Expired session tokens are rejected with 401."""
    user = User(email="exp@example.com", password_hash=hash_password("password123"))
    db_session.add(user)
    await db_session.flush()
    raw_token, _ = await create_session(db_session, user.id, ttl_seconds=-60)
    await db_session.commit()

    client.cookies.set(SESSION_COOKIE_NAME, raw_token)
    res = await client.get("/api/auth/me")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_csrf_enforced_on_logout(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Mutating cookie requests without Origin or X-CSRF-Token return 403."""
    user = User(email="csrf@example.com", password_hash=hash_password("password123"))
    db_session.add(user)
    await db_session.flush()
    raw_token, _ = await create_session(db_session, user.id)
    await db_session.commit()

    client.cookies.set(SESSION_COOKIE_NAME, raw_token)
    blocked = await client.post("/api/auth/logout")
    assert blocked.status_code == 403

    allowed = await client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": "valid-token"},
    )
    assert allowed.status_code == 200


@pytest.mark.asyncio
async def test_guest_draft_claimed_on_register(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Guest RTI drafts matching guest_token are claimed on registration."""
    guest_token = "guest-secret-token-xyz"
    draft = RTIApplication(guest_token_hash=hash_session_token(guest_token))
    db_session.add(draft)
    await db_session.commit()

    res = await client.post(
        "/api/auth/register",
        json={
            "phone": "+919876543210",
            "password": "strongpassword123",
            "guest_token": guest_token,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["claimed_drafts"] == 1

    await db_session.refresh(draft)
    assert draft.user_id == data["user"]["id"]
    assert draft.guest_token_hash is None
