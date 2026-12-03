"""Google ADK Runner and LiveRequestQueue wrapper for 16 kHz PCM Gemini Live streaming."""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Callable, Mapping
from enum import StrEnum
from typing import Any

from google.adk.agents import Agent, LiveRequestQueue, RunConfig
from google.adk.agents.run_config import StreamingMode
from google.adk.events import Event
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService
from google.genai import types

from app.agents.orchestrator.agent import (
    APP_NAME,
    RTI_STATE_KEY,
    RTISessionStore,
    root_agent,
    session_service as default_session_service,
)
from app.agents.schemas.rti_state import LanguageCode, SessionStage

PCM_SAMPLE_RATE_HZ = 16_000
PCM_AUDIO_MIME_TYPE = f"audio/pcm;rate={PCM_SAMPLE_RATE_HZ}"
DEFAULT_IDLE_TIMEOUT_SECONDS = 120.0


class TeardownReason(StrEnum):
    """Reason why a live voice streaming session was closed."""

    CONFIRMED = "confirmed"
    IDLE_TIMEOUT = "idle_timeout"
    CLIENT_DISCONNECT = "client_disconnect"
    EXPLICIT_CLOSE = "explicit_close"
    STREAM_ENDED = "stream_ended"
    ERROR = "error"


def build_live_run_config(
    *,
    response_modalities: list[types.Modality] | None = None,
    enable_transcriptions: bool = True,
) -> RunConfig:
    """Build ADK RunConfig for bidirectional 16 kHz PCM Gemini Live audio."""
    return RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=response_modalities or [types.Modality.AUDIO],
        input_audio_transcription=(
            types.AudioTranscriptionConfig() if enable_transcriptions else None
        ),
        output_audio_transcription=(
            types.AudioTranscriptionConfig() if enable_transcriptions else None
        ),
        save_live_blob=False,
        save_live_audio=False,
    )


def create_live_runner(
    *,
    agent: Agent | None = None,
    session_service: BaseSessionService | None = None,
    app_name: str = APP_NAME,
) -> Runner:
    """Instantiate an ADK Runner wired to the root orchestrator and SessionService."""
    return Runner(
        app_name=app_name,
        agent=agent or root_agent,
        session_service=session_service or default_session_service,
    )


def _event_indicates_confirmation(event: Event) -> bool:
    """Inspect an ADK Event's state_delta to detect explicit RTI confirmation."""
    actions = getattr(event, "actions", None)
    state_delta = getattr(actions, "state_delta", None)
    if not isinstance(state_delta, Mapping):
        return False

    if state_delta.get("stage") == SessionStage.FILE_TRACK.value:
        return True

    raw_rti_state = state_delta.get(RTI_STATE_KEY)
    if isinstance(raw_rti_state, Mapping):
        if raw_rti_state.get("confirmed") is True:
            return True
        if raw_rti_state.get("stage") == SessionStage.FILE_TRACK.value:
            return True
    return False


class LiveVoiceSession:
    """Manages a single 16 kHz PCM Gemini Live WebSocket session with timeout & teardown."""

    def __init__(
        self,
        *,
        user_id: str,
        session_id: str,
        runner: Runner,
        session_store: RTISessionStore,
        live_request_queue: LiveRequestQueue | None = None,
        run_config: RunConfig | None = None,
        idle_timeout_seconds: float = DEFAULT_IDLE_TIMEOUT_SECONDS,
        on_close: Callable[[str], None] | None = None,
    ) -> None:
        if idle_timeout_seconds <= 0:
            raise ValueError("idle_timeout_seconds must be positive.")

        self.user_id = user_id
        self.session_id = session_id
        self.runner = runner
        self.session_store = session_store
        self.live_request_queue = live_request_queue or LiveRequestQueue()
        self.run_config = run_config or build_live_run_config()
        self.idle_timeout_seconds = idle_timeout_seconds
        self._on_close = on_close

        self._last_activity_at = time.monotonic()
        self._teardown_reason: TeardownReason | None = None
        self._watchdog_task: asyncio.Task[None] | None = None

    @property
    def closed(self) -> bool:
        """Whether this live session and its LiveRequestQueue have been torn down."""
        return self._teardown_reason is not None or self.live_request_queue.closed

    @property
    def teardown_reason(self) -> TeardownReason | None:
        """Reason recorded when this session closed, or None while active."""
        return self._teardown_reason

    @property
    def idle_seconds(self) -> float:
        """Elapsed seconds since the last audio/text/event activity."""
        return max(0.0, time.monotonic() - self._last_activity_at)

    def touch(self) -> None:
        """Record activity to reset the idle timeout clock."""
        self._last_activity_at = time.monotonic()

    def send_pcm_audio(self, pcm_bytes: bytes) -> bool:
        """Enqueue a 16 kHz linear PCM audio chunk into LiveRequestQueue."""
        if self.closed or not pcm_bytes:
            return False
        self.touch()
        blob = types.Blob(data=pcm_bytes, mime_type=PCM_AUDIO_MIME_TYPE)
        self.live_request_queue.send_realtime(blob)
        return True

    def send_text(self, text: str) -> bool:
        """Enqueue a citizen text turn (fallback or dev harness) into LiveRequestQueue."""
        clean = text.strip()
        if self.closed or not clean:
            return False
        self.touch()
        content = types.Content(
            role="user",
            parts=[types.Part.from_text(text=clean)],
        )
        self.live_request_queue.send_content(content)
        return True

    def send_audio_stream_end(self) -> None:
        """Signal that the microphone stream ended without tearing down the session."""
        if not self.closed:
            self.touch()
            self.live_request_queue.send_audio_stream_end()

    async def is_confirmed(self) -> bool:
        """Check persisted RTISessionState for explicit citizen confirmation."""
        state = await self.session_store.get_state(
            user_id=self.user_id,
            session_id=self.session_id,
        )
        if state is None:
            return False
        return state.confirmed or state.stage == SessionStage.FILE_TRACK

    async def close(
        self,
        reason: TeardownReason = TeardownReason.EXPLICIT_CLOSE,
    ) -> TeardownReason:
        """Idempotently close LiveRequestQueue, stop watchdog, and run cleanup hook."""
        if self._teardown_reason is None:
            self._teardown_reason = reason

        if not self.live_request_queue.closed:
            self.live_request_queue.close()

        watchdog = self._watchdog_task
        self._watchdog_task = None
        if watchdog is not None and watchdog is not asyncio.current_task() and not watchdog.done():
            watchdog.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watchdog

        if self._on_close is not None:
            callback = self._on_close
            self._on_close = None
            callback(self.session_id)

        return self._teardown_reason

    async def _idle_watchdog(self) -> None:
        """Monitor inactivity and cleanly close the LiveRequestQueue on idle timeout."""
        try:
            while not self.closed:
                remaining = self.idle_timeout_seconds - self.idle_seconds
                if remaining <= 0:
                    await self.close(TeardownReason.IDLE_TIMEOUT)
                    return
                await asyncio.sleep(min(remaining, 1.0))
        except asyncio.CancelledError:
            return

    async def stream_events(self) -> AsyncIterator[Event]:
        """Run ADK bidirectional live streaming with idle-timeout & confirmation teardown."""
        self.touch()
        self._watchdog_task = asyncio.create_task(
            self._idle_watchdog(),
            name=f"live-idle-watchdog-{self.session_id}",
        )

        event_stream = self.runner.run_live(
            user_id=self.user_id,
            session_id=self.session_id,
            live_request_queue=self.live_request_queue,
            run_config=self.run_config,
        )
        try:
            async for event in event_stream:
                self.touch()
                yield event
                if _event_indicates_confirmation(event) or await self.is_confirmed():
                    await self.close(TeardownReason.CONFIRMED)
                    break
        except asyncio.CancelledError:
            await self.close(TeardownReason.CLIENT_DISCONNECT)
            raise
        except Exception:
            await self.close(TeardownReason.ERROR)
            raise
        finally:
            if hasattr(event_stream, "aclose"):
                with contextlib.suppress(Exception):
                    await event_stream.aclose()
            await self.close(TeardownReason.STREAM_ENDED)


class LiveSessionManager:
    """Registry creating, tracking, and cleanly tearing down LiveVoiceSession instances."""

    def __init__(
        self,
        *,
        runner: Runner | None = None,
        session_store: RTISessionStore | None = None,
        default_idle_timeout_seconds: float = DEFAULT_IDLE_TIMEOUT_SECONDS,
    ) -> None:
        self.runner = runner or create_live_runner(
            session_service=session_store.session_service if session_store else None
        )
        self.session_store = session_store or RTISessionStore(
            session_service=self.runner.session_service,
            app_name=self.runner.app_name,
        )
        self.default_idle_timeout_seconds = default_idle_timeout_seconds
        self._active_sessions: dict[str, LiveVoiceSession] = {}

    @property
    def active_session_ids(self) -> tuple[str, ...]:
        """IDs of currently open live voice sessions."""
        return tuple(self._active_sessions.keys())

    def get_session(self, session_id: str) -> LiveVoiceSession | None:
        """Look up an active LiveVoiceSession by ID."""
        return self._active_sessions.get(session_id)

    def _unregister(self, session_id: str) -> None:
        self._active_sessions.pop(session_id, None)

    async def start_session(
        self,
        *,
        user_id: str,
        session_id: str | None = None,
        language: LanguageCode = LanguageCode.EN,
        idle_timeout_seconds: float | None = None,
        run_config: RunConfig | None = None,
    ) -> LiveVoiceSession:
        """Ensure an ADK session exists and return a tracked LiveVoiceSession."""
        existing = (
            await self.session_store.get_state(user_id=user_id, session_id=session_id)
            if session_id is not None
            else None
        )
        if existing is None:
            session, _ = await self.session_store.create_session(
                user_id=user_id,
                session_id=session_id,
                language=language,
            )
            resolved_session_id = session.id
        else:
            resolved_session_id = existing.session_id

        previous = self._active_sessions.get(resolved_session_id)
        if previous is not None:
            await previous.close(TeardownReason.CLIENT_DISCONNECT)

        live_session = LiveVoiceSession(
            user_id=user_id,
            session_id=resolved_session_id,
            runner=self.runner,
            session_store=self.session_store,
            run_config=run_config,
            idle_timeout_seconds=(
                idle_timeout_seconds
                if idle_timeout_seconds is not None
                else self.default_idle_timeout_seconds
            ),
            on_close=self._unregister,
        )
        self._active_sessions[resolved_session_id] = live_session
        return live_session

    async def disconnect_session(
        self,
        session_id: str,
        *,
        reason: TeardownReason = TeardownReason.CLIENT_DISCONNECT,
    ) -> TeardownReason | None:
        """Tear down an active live voice session on WebSocket disconnect or cancel."""
        live_session = self._active_sessions.get(session_id)
        if live_session is None:
            return None
        return await live_session.close(reason)

    async def close_all(
        self,
        *,
        reason: TeardownReason = TeardownReason.EXPLICIT_CLOSE,
    ) -> None:
        """Gracefully close all active live sessions (e.g., on server shutdown)."""
        for live_session in list(self._active_sessions.values()):
            await live_session.close(reason)


live_runner: Runner = create_live_runner()
live_session_manager = LiveSessionManager(runner=live_runner)
