"""Unit tests for PII-safe ADK & Pydantic AI telemetry persistence (T1.6)."""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import aiosqlite
import pytest
from google.adk.events import Event, EventActions
from google.genai import types
from pydantic import ValidationError
from pydantic_ai import Agent

from app.agents.orchestrator import (
    AgentEvalRunRecord,
    InMemoryTelemetrySink,
    SQLiteTelemetrySink,
    TelemetryRecorder,
    sanitize_error_code,
)
from app.agents.schemas.rti_state import ComplianceReport, LanguageCode, SessionStage

_SENSITIVE_PII_TOKENS = (
    "Ramesh Sharma",
    "9876543210",
    "42 MG Road Pune",
    "1234-5678-9012",
    "BPL-MH-9988",
)


@pytest.mark.unit
async def test_adk_stream_telemetry_persists_metrics_with_zero_raw_pii(
    tmp_path: Path,
) -> None:
    """Verify ADK Runner stream hook persists metrics to agent_eval_runs with zero raw PII."""
    db_path = tmp_path / "eval_runs.db"
    sink = SQLiteTelemetrySink(db_path)
    recorder = TelemetryRecorder(sink=sink)

    async def fake_adk_stream() -> AsyncIterator[Event]:
        yield Event(
            invocation_id="inv-pii-1",
            author="rti_orchestrator",
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        text=(
                            "Namaste Ramesh Sharma, 42 MG Road Pune, phone 9876543210, "
                            "Aadhaar 1234-5678-9012, BPL-MH-9988."
                        )
                    )
                ],
            ),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=420,
                candidates_token_count=180,
            ),
            actions=EventActions(
                state_delta={
                    "stage": SessionStage.DRAFT.value,
                    "language": LanguageCode.HI.value,
                    "rti_state": {
                        "stage": SessionStage.DRAFT.value,
                        "language": LanguageCode.HI.value,
                        "facts": {
                            "applicant_name": "Ramesh Sharma",
                            "applicant_address": "42 MG Road Pune",
                        },
                        "compliance": {"passed": True, "risk_score": 0.0},
                        "pio_routing": {"confidence": "verified"},
                    },
                }
            ),
        )

    events = [
        ev
        async for ev in recorder.trace_adk_stream(
            fake_adk_stream(),
            rti_id="rti-101",
            user_id="user-42",
            agent_name="rti_orchestrator",
            stage=SessionStage.CAPTURE,
            language=LanguageCode.HI,
            model_name="gemini-3.8-live",
        )
    ]
    assert len(events) == 1

    runs = await sink.list_runs(user_id="user-42", rti_id="rti-101")
    assert len(runs) == 1
    row = runs[0]
    assert row.agent_name == "rti_orchestrator"
    assert row.stage == SessionStage.DRAFT
    assert row.language == LanguageCode.HI
    assert row.input_tokens == 420
    assert row.output_tokens == 180
    assert row.est_cost_usd > 0.0
    assert row.lint_passed is True
    assert row.pio_confidence == "verified"
    assert row.eval_score == 1.0
    assert row.status == "ok"

    # Inspect raw SQLite row bytes/strings to prove zero raw PII is stored
    async with aiosqlite.connect(str(db_path)) as conn:
        async with conn.execute("SELECT * FROM agent_eval_runs") as cursor:
            raw_rows = await cursor.fetchall()
    serialized = json.dumps(raw_rows, default=str) + row.model_dump_json()
    for secret in _SENSITIVE_PII_TOKENS:
        assert secret not in serialized


@pytest.mark.unit
async def test_pydantic_ai_specialist_hook_records_tokens_and_eval_signals(
    test_model: Any,
) -> None:
    """Verify Pydantic AI specialist hook captures token usage, lint_passed, and zero PII."""
    sink = InMemoryTelemetrySink()
    recorder = TelemetryRecorder(sink=sink)
    linter_agent = Agent(test_model, output_type=ComplianceReport)

    pii_prompt = (
        "Audit draft for Ramesh Sharma at 42 MG Road Pune, phone 9876543210, "
        "Aadhaar 1234-5678-9012, BPL-MH-9988."
    )
    result = await recorder.run_pydantic_specialist(
        linter_agent,
        pii_prompt,
        agent_name="legal_linter_agent",
        rti_id="rti-202",
        user_id="user-99",
        stage=SessionStage.DRAFT,
        language=LanguageCode.MR,
        model_name="gemini-3.5-flash",
    )
    assert isinstance(result.output, ComplianceReport)

    runs = await sink.list_runs(user_id="user-99")
    assert len(runs) == 1
    row = runs[0]
    assert row.agent_name == "legal_linter_agent"
    assert row.stage == SessionStage.DRAFT
    assert row.language == LanguageCode.MR
    assert row.status == "ok"
    assert row.lint_passed == result.output.passed
    assert row.eval_score is not None
    assert row.input_tokens >= 0 and row.output_tokens >= 0

    dumped = row.model_dump_json()
    for secret in _SENSITIVE_PII_TOKENS:
        assert secret not in dumped


@pytest.mark.unit
async def test_error_telemetry_redacts_pii_from_exception_messages() -> None:
    """Verify failed specialist runs store only sanitized error class/code, never PII."""
    sink = InMemoryTelemetrySink()
    recorder = TelemetryRecorder(sink=sink)

    class _FailingAgent:
        async def run(self, prompt: str, **kwargs: Any) -> Any:
            raise ValueError(
                "Parsing failed for Ramesh Sharma phone 9876543210 Aadhaar 1234-5678-9012"
            )

    with pytest.raises(ValueError):
        await recorder.run_pydantic_specialist(
            _FailingAgent(),
            "Ramesh Sharma 9876543210",
            agent_name="fact_extractor_agent",
            rti_id="rti-303",
            user_id="user-77",
            stage=SessionStage.CAPTURE,
            language=LanguageCode.HI,
        )

    runs = await sink.list_runs(rti_id="rti-303")
    assert len(runs) == 1
    row = runs[0]
    assert row.status == "error"
    assert row.error_code == "ValueError"
    assert sanitize_error_code("Failed for Ramesh Sharma 9876543210") == "INTERNAL_ERROR"

    dumped = row.model_dump_json()
    for secret in _SENSITIVE_PII_TOKENS:
        assert secret not in dumped


@pytest.mark.unit
def test_telemetry_record_forbids_extra_pii_fields() -> None:
    """Verify AgentEvalRunRecord strictly rejects extra PII keys or free-text agent names."""
    with pytest.raises(ValidationError):
        AgentEvalRunRecord(
            agent_name="fact_extractor_agent",
            latency_ms=15,
            applicant_name="Ramesh Sharma",  # type: ignore[call-arg]
        )

    with pytest.raises(ValidationError):
        AgentEvalRunRecord(
            agent_name="Ramesh Sharma 9876543210",
            latency_ms=15,
        )
