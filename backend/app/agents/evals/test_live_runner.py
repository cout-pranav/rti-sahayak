"""Deterministic unit tests for the Gemini Live ADK runner & session lifecycle (T1.3)."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from google.adk.agents.run_config import StreamingMode
from google.adk.events import Event, EventActions
from google.adk.sessions import InMemorySessionService

from app.agents.orchestrator import (
    PCM_AUDIO_MIME_TYPE,
    LiveSessionManager,
    RTISessionStore,
    TeardownReason,
    build_live_run_config,
    create_live_runner,
    live_runner,
)
from app.agents.schemas.rti_state import LanguageCode, SessionStage


class _StubRunner:
    """Offline stub mimicking ADK Runner.run_live without hitting Gemini Live."""

    def __init__(self, events_fn: Any) -> None:
        self.app_name = "rti_sahayak"
        self.session_service = InMemorySessionService()
        self._events_fn = events_fn

    def run_live(
        self,
        *,
        user_id: str,
        session_id: str,
        live_request_queue: Any,
        run_config: Any = None,
    ) -> AsyncIterator[Event]:
        return self._events_fn(live_request_queue)


@pytest.mark.unit
async def test_live_runner_init_and_16khz_pcm_enqueue() -> None:
    """Verify ADK Runner initialization, BIDI RunConfig, and 16 kHz PCM blob enqueueing."""
    assert live_runner.app_name == "rti_sahayak"
    assert live_runner.agent.name == "rti_orchestrator"

    run_config = build_live_run_config()
    assert run_config.streaming_mode == StreamingMode.BIDI
    assert run_config.save_live_audio is False
    assert run_config.save_live_blob is False

    custom_runner = create_live_runner(session_service=InMemorySessionService())
    manager = LiveSessionManager(runner=custom_runner)
    session = await manager.start_session(user_id="citizen-1", language=LanguageCode.HI)

    pcm_chunk = b"\x00\x01" * 160  # 10 ms of 16 kHz 16-bit mono PCM
    assert session.send_pcm_audio(pcm_chunk) is True
    queued = await session.live_request_queue.get()
    assert queued.blob is not None
    assert queued.blob.mime_type == PCM_AUDIO_MIME_TYPE
    assert queued.blob.data == pcm_chunk

    await manager.close_all()
    assert session.closed is True
    assert manager.active_session_ids == ()


@pytest.mark.unit
async def test_live_session_teardown_on_client_disconnect() -> None:
    """Verify disconnect closes LiveRequestQueue, unregisters session, and drops late audio."""
    runner = create_live_runner(session_service=InMemorySessionService())
    manager = LiveSessionManager(runner=runner)
    session = await manager.start_session(user_id="citizen-2", session_id="sess-dc")

    assert "sess-dc" in manager.active_session_ids
    reason = await manager.disconnect_session("sess-dc", reason=TeardownReason.CLIENT_DISCONNECT)

    assert reason == TeardownReason.CLIENT_DISCONNECT
    assert session.closed is True
    assert session.live_request_queue.closed is True
    assert session.teardown_reason == TeardownReason.CLIENT_DISCONNECT
    assert manager.get_session("sess-dc") is None
    assert session.send_pcm_audio(b"\x01\x02") is False


@pytest.mark.unit
async def test_live_session_teardown_on_confirmation_event() -> None:
    """Verify stream_events cleanly tears down the live session once RTI is confirmed."""

    async def fake_stream(queue: Any) -> AsyncIterator[Event]:
        yield Event(invocation_id="inv-1", author="rti_orchestrator")
        yield Event(
            invocation_id="inv-2",
            author="rti_orchestrator",
            actions=EventActions(
                state_delta={
                    "stage": SessionStage.FILE_TRACK.value,
                    "rti_state": {"confirmed": True, "stage": SessionStage.FILE_TRACK.value},
                }
            ),
        )
        # Should never be reached after confirmation teardown
        yield Event(invocation_id="inv-3", author="rti_orchestrator")

    stub_runner = _StubRunner(fake_stream)
    store = RTISessionStore(session_service=stub_runner.session_service)
    manager = LiveSessionManager(runner=stub_runner, session_store=store)  # type: ignore[arg-type]
    session = await manager.start_session(user_id="citizen-3", session_id="sess-confirm")

    received = [ev async for ev in session.stream_events()]
    assert len(received) == 2
    assert session.closed is True
    assert session.teardown_reason == TeardownReason.CONFIRMED
    assert manager.get_session("sess-confirm") is None


@pytest.mark.unit
async def test_live_session_idle_timeout_closes_queue() -> None:
    """Verify idle watchdog closes LiveRequestQueue cleanly after inactivity timeout."""

    async def idle_stream(queue: Any) -> AsyncIterator[Event]:
        while True:
            req = await queue.get()
            if req.close:
                return
            yield Event(invocation_id="inv-echo", author="rti_orchestrator")

    stub_runner = _StubRunner(idle_stream)
    store = RTISessionStore(session_service=stub_runner.session_service)
    manager = LiveSessionManager(
        runner=stub_runner,  # type: ignore[arg-type]
        session_store=store,
        default_idle_timeout_seconds=0.05,
    )
    session = await manager.start_session(user_id="citizen-4", session_id="sess-idle")

    received = await asyncio.wait_for(_collect(session.stream_events()), timeout=2.0)
    assert received == []
    assert session.closed is True
    assert session.teardown_reason == TeardownReason.IDLE_TIMEOUT
    assert manager.get_session("sess-idle") is None


async def _collect(stream: AsyncIterator[Event]) -> list[Event]:
    return [ev async for ev in stream]
