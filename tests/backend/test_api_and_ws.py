"""Integration tests for RTI REST API, ownership isolation, guest claiming, PIO search, and WS."""

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import Base, get_db
from app.main import app
from app.models.pio import PIO_FTS_DDL, PIODirectory
from app.ws import voice as voice_ws


@pytest.fixture
async def db_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Provide an isolated in-memory SQLite DB with FTS5 tables for each test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for ddl in PIO_FTS_DDL:
            await conn.execute(text(ddl))

    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield factory
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.unit
async def test_user_ownership_isolation_on_rti_endpoints(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """User A cannot read, edit, or confirm User B's RTI application."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Origin": "http://test"},
    ) as client_a:
        reg_a = await client_a.post(
            "/api/auth/register",
            json={"email": "usera@example.com", "password": "StrongPassword123!"},
        )
        assert reg_a.status_code == 201
        create_resp = await client_a.post(
            "/api/rtis",
            json={"spoken_language": "hi", "output_language": "en"},
        )
        assert create_resp.status_code == 201
        rti_id = create_resp.json()["id"]

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Origin": "http://test"},
    ) as client_b:
        reg_b = await client_b.post(
            "/api/auth/register",
            json={"email": "userb@example.com", "password": "StrongPassword123!"},
        )
        assert reg_b.status_code == 201

        assert (await client_b.get(f"/api/rtis/{rti_id}")).status_code == 403
        assert (
            await client_b.patch(
                f"/api/rtis/{rti_id}/draft",
                json={"draft_text": "Tampered draft"},
            )
        ).status_code == 403
        assert (
            await client_b.post(
                f"/api/rtis/{rti_id}/confirm",
                json={"confirmed": True},
            )
        ).status_code == 403


@pytest.mark.unit
async def test_guest_draft_creation_and_claiming_on_register(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Guest RTI created with rti_guest cookie is claimed on registration."""
    guest_token = "guest-secret-token-xyz"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set("rti_guest", guest_token)
        create_resp = await client.post(
            "/api/rtis",
            json={"spoken_language": "mr", "output_language": "en"},
        )
        assert create_resp.status_code == 201
        rti_id = create_resp.json()["id"]
        assert create_resp.json()["user_id"] is None

        reg_resp = await client.post(
            "/api/auth/register",
            json={
                "email": "claimed@example.com",
                "password": "StrongPassword123!",
                "guest_token": guest_token,
            },
        )
        assert reg_resp.status_code == 201
        assert reg_resp.json()["claimed_drafts"] == 1

        get_resp = await client.get(f"/api/rtis/{rti_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["user_id"] == reg_resp.json()["user"]["id"]


@pytest.mark.unit
async def test_pio_search_and_rti_pio_override(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """GET /api/pios/search returns FTS5 matches and PATCH /api/rtis/{id}/pio updates PIO."""
    async with db_session_factory() as session:
        session.add(
            PIODirectory(
                tier="central",
                state_code="DL",
                district="New Delhi",
                ministry_or_dept="Ministry of Railways",
                public_authority="Northern Railway HQ",
                pio_designation="CPIO (Personnel)",
                pio_address="Baroda House, New Delhi 110001",
                keywords="railway ticket refund train",
            )
        )
        await session.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set("rti_guest", "guest-pio-test")
        search_resp = await client.get("/api/pios/search", params={"q": "railway delhi"})
        assert search_resp.status_code == 200
        results = search_resp.json()
        assert len(results) == 1
        assert results[0]["public_authority"] == "Northern Railway HQ"

        rti_resp = await client.post("/api/rtis", json={"spoken_language": "en"})
        rti_id = rti_resp.json()["id"]

        patch_resp = await client.patch(
            f"/api/rtis/{rti_id}/pio",
            json={"pio_json": results[0], "pio_confidence": "verified"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["pio_confidence"] == "verified"
        assert patch_resp.json()["pio_json"]["public_authority"] == "Northern Railway HQ"


@pytest.mark.unit
def test_ws_voice_event_framing(monkeypatch: pytest.MonkeyPatch) -> None:
    """WS /ws/voice/{rti_id} bridges PCM frames and emits expected JSON UI events."""

    class _MockLiveSession:
        def __init__(self, **_kwargs: object) -> None:
            self._got_pcm = asyncio.Event()

        async def send_pcm_chunk(self, _pcm: bytes) -> None:
            self._got_pcm.set()

        async def iter_events(self) -> AsyncIterator[object]:
            await self._got_pcm.wait()
            yield SimpleNamespace(
                input_transcription=SimpleNamespace(text="water supply issue", finished=True),
                output_transcription=None,
                actions=SimpleNamespace(
                    state_delta={
                        "stage": "draft",
                        "rti_state": {
                            "facts": {"department": "Jal Board"},
                            "draft_text": "To The PIO, Delhi Jal Board...",
                            "stage": "confirm",
                        },
                    }
                ),
            )

        async def close(self, _reason: str = "explicit_close") -> None:
            return None

    monkeypatch.setattr(voice_ws, "create_voice_session", lambda **kw: _MockLiveSession(**kw))

    client = TestClient(app)
    client.cookies.set("rti_guest", "guest-ws-frame")
    with client.websocket_connect("/ws/voice/rti-ws-1") as ws:
        ws.send_bytes(b"\x00\x01" * 160)
        frames = [ws.receive_json() for _ in range(4)]

    assert [f["type"] for f in frames] == [
        "transcript",
        "stage_changed",
        "facts_updated",
        "draft_ready",
    ]
