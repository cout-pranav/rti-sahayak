"""WebSocket endpoint bridging 16 kHz PCM audio with Gemini Live / ADK orchestrator."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator.agent import RTI_STATE_KEY, RTISessionStore, session_service
from app.agents.orchestrator.live_runner import (
    DEFAULT_IDLE_TIMEOUT_SECONDS,
    LiveVoiceSession,
    TeardownReason,
    create_live_runner,
)
from app.auth.service import validate_session
from app.core.db import get_db
from app.core.security import SESSION_COOKIE_NAME, hash_session_token

router = APIRouter(tags=["voice-ws"])

GUEST_COOKIE_NAME = "rti_guest"


async def _authenticate_websocket(websocket: WebSocket, db: AsyncSession) -> str | None:
    """Authenticate via rti_session cookie or guest cookie; return user_id or None."""
    session_token = websocket.cookies.get(SESSION_COOKIE_NAME)
    if session_token:
        session = await validate_session(db, session_token)
        if session is not None:
            return session.user.id

    guest_token = (
        websocket.cookies.get(GUEST_COOKIE_NAME)
        or websocket.cookies.get("guest_token")
    )
    if guest_token and guest_token.strip():
        return f"guest:{hash_session_token(guest_token.strip())[:16]}"

    return None


def create_voice_session(
    *,
    user_id: str,
    session_id: str,
    idle_timeout_seconds: float = DEFAULT_IDLE_TIMEOUT_SECONDS,
) -> LiveVoiceSession:
    """Create a LiveVoiceSession wired to the ADK runner and session store."""
    runner = create_live_runner(session_service=session_service)
    store = RTISessionStore(session_service=session_service)
    return LiveVoiceSession(
        user_id=user_id,
        session_id=session_id,
        runner=runner,
        session_store=store,
        idle_timeout_seconds=idle_timeout_seconds,
    )


def adk_event_to_ui_events(event: Any) -> list[dict[str, Any]]:
    """Map an ADK Event into zero or more JSON UI events for the frontend."""
    ui_events: list[dict[str, Any]] = []

    # 1. Transcript events (input/output transcriptions or text parts)
    input_tx = getattr(event, "input_transcription", None)
    if input_tx and getattr(input_tx, "text", None):
        ui_events.append({
            "type": "transcript",
            "role": "user",
            "text": input_tx.text,
            "finished": bool(getattr(input_tx, "finished", False)),
        })

    output_tx = getattr(event, "output_transcription", None)
    if output_tx and getattr(output_tx, "text", None):
        ui_events.append({
            "type": "transcript",
            "role": "assistant",
            "text": output_tx.text,
            "finished": bool(getattr(output_tx, "finished", False)),
        })

    # 2. State delta events (stage_changed, facts_updated, draft_ready)
    actions = getattr(event, "actions", None)
    state_delta = getattr(actions, "state_delta", None)
    if isinstance(state_delta, Mapping):
        if "stage" in state_delta:
            ui_events.append({
                "type": "stage_changed",
                "stage": state_delta["stage"],
            })

        raw_rti = state_delta.get(RTI_STATE_KEY)
        if isinstance(raw_rti, Mapping):
            if "facts" in raw_rti or "grievance_summary" in raw_rti:
                ui_events.append({
                    "type": "facts_updated",
                    "rti_state": dict(raw_rti),
                })
            if raw_rti.get("draft_text") or raw_rti.get("stage") in ("confirm", "file_track"):
                ui_events.append({
                    "type": "draft_ready",
                    "draft_text": raw_rti.get("draft_text"),
                    "stage": raw_rti.get("stage"),
                })

    return ui_events


@router.websocket("/ws/voice/{rti_id}")
async def voice_websocket(
    websocket: WebSocket,
    rti_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Bridge 16 kHz PCM frames with LiveVoiceSession and emit JSON UI events."""
    user_id = await _authenticate_websocket(websocket, db)
    if user_id is None:
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Authentication or guest cookie required",
        )
        return

    await websocket.accept()
    live_session = create_voice_session(user_id=user_id, session_id=rti_id)
    teardown_reason = TeardownReason.CLIENT_DISCONNECT

    async def _receive_loop() -> None:
        nonlocal teardown_reason
        while True:
            message = await websocket.receive()
            msg_type = message.get("type")
            if msg_type == "websocket.disconnect":
                teardown_reason = TeardownReason.CLIENT_DISCONNECT
                break
            if message.get("bytes") is not None:
                await live_session.send_pcm_chunk(message["bytes"])
            elif message.get("text") is not None:
                with contextlib.suppress(json.JSONDecodeError):
                    payload = json.loads(message["text"])
                    if isinstance(payload, dict) and payload.get("type") == "close":
                        teardown_reason = TeardownReason.EXPLICIT_CLOSE
                        break

    async def _send_loop() -> None:
        async for event in live_session.iter_events():
            for ui_event in adk_event_to_ui_events(event):
                await websocket.send_json(ui_event)

    receive_task = asyncio.create_task(_receive_loop())
    send_task = asyncio.create_task(_send_loop())
    try:
        done, pending = await asyncio.wait(
            {receive_task, send_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        for task in done:
            exc = task.exception()
            if exc is not None and not isinstance(exc, WebSocketDisconnect):
                teardown_reason = TeardownReason.ERROR
    except WebSocketDisconnect:
        teardown_reason = TeardownReason.CLIENT_DISCONNECT
    finally:
        await live_session.close(teardown_reason)
        with contextlib.suppress(Exception):
            await websocket.close()
