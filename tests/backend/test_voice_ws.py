"""Unit tests for WS /ws/voice/{rti_id} handshake, event bridging, and cleanup."""

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.ws import voice as voice_ws


class _FakeLiveSession:
    def __init__(self, user_id: str, session_id: str) -> None:
        self.user_id = user_id
        self.session_id = session_id
        self.received_chunks: list[bytes] = []
        self.closed_reason: str | None = None
        self._chunk_received = asyncio.Event()

    async def send_pcm_chunk(self, pcm_bytes: bytes) -> None:
        self.received_chunks.append(pcm_bytes)
        self._chunk_received.set()

    async def iter_events(self) -> AsyncIterator[object]:
        await self._chunk_received.wait()
        yield SimpleNamespace(
            input_transcription=SimpleNamespace(text="mera ration card", finished=True),
            output_transcription=None,
            actions=SimpleNamespace(
                state_delta={
                    "stage": "draft",
                    "rti_state": {
                        "facts": {"department": "Food & Civil Supplies"},
                        "draft_text": "To The PIO...",
                        "stage": "confirm",
                    },
                }
            ),
        )

    async def close(self, reason: str = "explicit_close") -> None:
        self.closed_reason = str(reason)


@pytest.mark.unit
def test_voice_ws_rejects_unauthenticated_handshake() -> None:
    """WS /ws/voice/{rti_id} closes with 1008 when no session or guest cookie is present."""
    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/voice/rti-123"):
            pass
    assert exc_info.value.code == 1008


@pytest.mark.unit
def test_voice_ws_guest_handshake_bridges_pcm_and_emits_ui_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Guest cookie handshake accepts, forwards PCM, emits UI events, and cleans up."""
    created_sessions: list[_FakeLiveSession] = []

    def _fake_factory(*, user_id: str, session_id: str, **_kwargs: object) -> _FakeLiveSession:
        sess = _FakeLiveSession(user_id=user_id, session_id=session_id)
        created_sessions.append(sess)
        return sess

    monkeypatch.setattr(voice_ws, "create_voice_session", _fake_factory)

    client = TestClient(app)
    client.cookies.set("rti_guest", "guest-token-abc")
    with client.websocket_connect("/ws/voice/rti-456") as ws:
        ws.send_bytes(b"\x00\x01" * 160)
        events = [ws.receive_json() for _ in range(4)]

    types = [e["type"] for e in events]
    assert types == ["transcript", "stage_changed", "facts_updated", "draft_ready"]
    assert len(created_sessions) == 1
    assert created_sessions[0].user_id.startswith("guest:")
    assert created_sessions[0].session_id == "rti-456"
    assert created_sessions[0].received_chunks == [b"\x00\x01" * 160]
    assert created_sessions[0].closed_reason is not None
