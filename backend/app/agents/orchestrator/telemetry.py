"""PII-safe per-user/per-RTI telemetry and online eval recorder for ADK & Pydantic AI."""

import re
import time
from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable
from uuid import uuid4

import aiosqlite
from google.adk.events import Event
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agents.orchestrator.agent import ORCHESTRATOR_NAME, RTI_STATE_KEY
from app.agents.schemas.rti_state import (
    ComplianceReport,
    LanguageCode,
    PIORoutingResult,
    SessionStage,
)

RunStatus = Literal["ok", "error", "timeout", "blocked"]
PIOConfidence = Literal["verified", "needs_verification"]

_SAFE_CODE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

# Approximate USD per 1M tokens (input, output) for cost budgeting (~$0.04-$0.08/RTI target).
_MODEL_PRICING_PER_MILLION: dict[str, tuple[float, float]] = {
    "flash": (0.15, 0.60),
    "live": (0.50, 2.00),
    "pro": (1.25, 5.00),
}

AGENT_EVAL_RUNS_DDL = """
CREATE TABLE IF NOT EXISTS agent_eval_runs (
    id TEXT PRIMARY KEY,
    rti_id TEXT,
    user_id TEXT,
    agent_name TEXT NOT NULL,
    stage TEXT NOT NULL,
    language TEXT NOT NULL,
    latency_ms INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    est_cost_usd REAL NOT NULL DEFAULT 0.0,
    lint_passed INTEGER,
    pio_confidence TEXT,
    eval_score REAL,
    status TEXT NOT NULL,
    error_code TEXT,
    created_at TEXT NOT NULL
);
"""


def sanitize_error_code(error: BaseException | str | None) -> str | None:
    """Return a short, PII-free error code; never persist raw exception text or user data."""
    if error is None:
        return None
    if isinstance(error, BaseException):
        candidate = type(error).__name__
    else:
        candidate = error.strip()
    if _SAFE_CODE_RE.fullmatch(candidate):
        return candidate
    return "INTERNAL_ERROR"


def estimate_cost_usd(
    model_name: str | None,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """Estimate USD cost for a Gemini Live or Flash invocation from token counts."""
    lowered = (model_name or "").lower()
    if "live" in lowered:
        in_rate, out_rate = _MODEL_PRICING_PER_MILLION["live"]
    elif "pro" in lowered:
        in_rate, out_rate = _MODEL_PRICING_PER_MILLION["pro"]
    else:
        in_rate, out_rate = _MODEL_PRICING_PER_MILLION["flash"]

    cost = (max(0, input_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000.0
    return round(cost, 6)


class AgentEvalRunRecord(BaseModel):
    """Strict PII-safe telemetry row matching the `agent_eval_runs` table contract."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: uuid4().hex)
    rti_id: str | None = None
    user_id: str | None = None
    agent_name: str = Field(min_length=1, max_length=64)
    stage: SessionStage = SessionStage.CAPTURE
    language: LanguageCode = LanguageCode.EN
    latency_ms: int = Field(ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    est_cost_usd: float = Field(default=0.0, ge=0.0)
    lint_passed: bool | None = None
    pio_confidence: PIOConfidence | None = None
    eval_score: float | None = Field(default=None, ge=0.0, le=1.0)
    status: RunStatus = "ok"
    error_code: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("agent_name")
    @classmethod
    def _validate_agent_name(cls, value: str) -> str:
        clean = value.strip()
        if not _SAFE_CODE_RE.fullmatch(clean):
            raise ValueError("agent_name must be a short identifier without spaces or PII.")
        return clean

    @field_validator("error_code")
    @classmethod
    def _validate_error_code(cls, value: str | None) -> str | None:
        return sanitize_error_code(value)


@runtime_checkable
class TelemetrySink(Protocol):
    """Persistence interface for PII-safe `agent_eval_runs` rows."""

    async def write_run(self, record: AgentEvalRunRecord) -> None:
        """Persist a single telemetry record."""
        ...

    async def list_runs(
        self,
        *,
        user_id: str | None = None,
        rti_id: str | None = None,
    ) -> list[AgentEvalRunRecord]:
        """Return persisted telemetry records optionally filtered by user or RTI ID."""
        ...


class InMemoryTelemetrySink:
    """In-memory sink for deterministic unit/eval testing and local prototyping."""

    def __init__(self) -> None:
        self._records: list[AgentEvalRunRecord] = []

    async def write_run(self, record: AgentEvalRunRecord) -> None:
        self._records.append(record)

    async def list_runs(
        self,
        *,
        user_id: str | None = None,
        rti_id: str | None = None,
    ) -> list[AgentEvalRunRecord]:
        results = list(self._records)
        if user_id is not None:
            results = [r for r in results if r.user_id == user_id]
        if rti_id is not None:
            results = [r for r in results if r.rti_id == rti_id]
        return results

    def clear(self) -> None:
        """Clear all in-memory telemetry rows."""
        self._records.clear()


class SQLiteTelemetrySink:
    """Async SQLite sink persisting rows directly into `agent_eval_runs`."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._initialized = False

    async def ensure_table(self) -> None:
        """Create `agent_eval_runs` if it does not yet exist."""
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(AGENT_EVAL_RUNS_DDL)
            await conn.commit()
        self._initialized = True

    async def write_run(self, record: AgentEvalRunRecord) -> None:
        if not self._initialized:
            await self.ensure_table()

        async with aiosqlite.connect(self.db_path) as conn:
            await conn.execute(
                """
                INSERT INTO agent_eval_runs (
                    id, rti_id, user_id, agent_name, stage, language,
                    latency_ms, input_tokens, output_tokens, est_cost_usd,
                    lint_passed, pio_confidence, eval_score, status,
                    error_code, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.rti_id,
                    record.user_id,
                    record.agent_name,
                    record.stage.value,
                    record.language.value,
                    record.latency_ms,
                    record.input_tokens,
                    record.output_tokens,
                    record.est_cost_usd,
                    None if record.lint_passed is None else int(record.lint_passed),
                    record.pio_confidence,
                    record.eval_score,
                    record.status,
                    record.error_code,
                    record.created_at.isoformat(),
                ),
            )
            await conn.commit()

    async def list_runs(
        self,
        *,
        user_id: str | None = None,
        rti_id: str | None = None,
    ) -> list[AgentEvalRunRecord]:
        if not self._initialized:
            await self.ensure_table()

        clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            clauses.append("user_id = ?")
            params.append(user_id)
        if rti_id is not None:
            clauses.append("rti_id = ?")
            params.append(rti_id)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = (
            "SELECT id, rti_id, user_id, agent_name, stage, language, latency_ms, "
            "input_tokens, output_tokens, est_cost_usd, lint_passed, pio_confidence, "
            f"eval_score, status, error_code, created_at FROM agent_eval_runs {where} "
            "ORDER BY created_at ASC"
        )
        async with aiosqlite.connect(self.db_path) as conn:
            async with conn.execute(query, params) as cursor:
                rows = await cursor.fetchall()

        return [
            AgentEvalRunRecord(
                id=row[0],
                rti_id=row[1],
                user_id=row[2],
                agent_name=row[3],
                stage=SessionStage(row[4]),
                language=LanguageCode(row[5]),
                latency_ms=int(row[6]),
                input_tokens=int(row[7]),
                output_tokens=int(row[8]),
                est_cost_usd=float(row[9]),
                lint_passed=None if row[10] is None else bool(row[10]),
                pio_confidence=row[11],
                eval_score=row[12],
                status=row[13],
                error_code=row[14],
                created_at=datetime.fromisoformat(row[15]),
            )
            for row in rows
        ]


def _extract_adk_event_metrics(event: Event) -> dict[str, Any]:
    """Pull only safe numeric/enum telemetry fields from an ADK Event (zero PII)."""
    metrics: dict[str, Any] = {
        "input_tokens": 0,
        "output_tokens": 0,
        "stage": None,
        "language": None,
        "lint_passed": None,
        "pio_confidence": None,
    }

    usage = getattr(event, "usage_metadata", None)
    if usage is not None:
        metrics["input_tokens"] = int(getattr(usage, "prompt_token_count", 0) or 0)
        metrics["output_tokens"] = int(getattr(usage, "candidates_token_count", 0) or 0)

    actions = getattr(event, "actions", None)
    delta = getattr(actions, "state_delta", None)
    if isinstance(delta, Mapping):
        if delta.get("stage"):
            metrics["stage"] = delta["stage"]
        if delta.get("language"):
            metrics["language"] = delta["language"]

        raw_rti = delta.get(RTI_STATE_KEY)
        if isinstance(raw_rti, Mapping):
            if raw_rti.get("stage"):
                metrics["stage"] = raw_rti["stage"]
            if raw_rti.get("language"):
                metrics["language"] = raw_rti["language"]
            compliance = raw_rti.get("compliance")
            if isinstance(compliance, Mapping) and isinstance(compliance.get("passed"), bool):
                metrics["lint_passed"] = compliance["passed"]
            pio = raw_rti.get("pio_routing")
            if isinstance(pio, Mapping) and pio.get("confidence") in (
                "verified",
                "needs_verification",
            ):
                metrics["pio_confidence"] = pio["confidence"]

    return metrics


def _extract_specialist_eval_signals(
    output: Any,
) -> tuple[bool | None, PIOConfidence | None, float | None]:
    """Extract safe online eval signals (lint_passed, pio_confidence, eval_score) from output."""
    lint_passed: bool | None = None
    pio_confidence: PIOConfidence | None = None
    eval_score: float | None = None

    if isinstance(output, ComplianceReport):
        lint_passed = output.passed
        eval_score = round(max(0.0, min(1.0, 1.0 - output.risk_score)), 4)
    elif isinstance(output, PIORoutingResult):
        pio_confidence = output.confidence
        eval_score = 1.0 if output.confidence == "verified" else 0.5
    else:
        raw_passed = getattr(output, "passed", None)
        if isinstance(raw_passed, bool):
            lint_passed = raw_passed
        raw_conf = getattr(output, "confidence", None)
        if raw_conf in ("verified", "needs_verification"):
            pio_confidence = raw_conf

    return lint_passed, pio_confidence, eval_score


class TelemetryRecorder:
    """Hooks Google ADK Runner streams and Pydantic AI specialists into `agent_eval_runs`."""

    def __init__(self, sink: TelemetrySink | None = None) -> None:
        self.sink: TelemetrySink = sink if sink is not None else InMemoryTelemetrySink()

    async def record(self, record: AgentEvalRunRecord) -> AgentEvalRunRecord:
        """Persist a pre-built PII-safe AgentEvalRunRecord."""
        await self.sink.write_run(record)
        return record

    async def trace_adk_stream(
        self,
        event_stream: AsyncIterator[Event],
        *,
        rti_id: str | None = None,
        user_id: str | None = None,
        agent_name: str = ORCHESTRATOR_NAME,
        stage: SessionStage = SessionStage.CAPTURE,
        language: LanguageCode = LanguageCode.EN,
        model_name: str | None = "gemini-live",
    ) -> AsyncIterator[Event]:
        """Wrap an ADK `Runner.run_async` / `run_live` stream and persist a PII-safe run row."""
        started = time.perf_counter()
        total_in = 0
        total_out = 0
        final_stage = stage
        final_lang = language
        lint_passed: bool | None = None
        pio_confidence: PIOConfidence | None = None
        status: RunStatus = "ok"
        error_code: str | None = None

        try:
            async for event in event_stream:
                em = _extract_adk_event_metrics(event)
                total_in += em["input_tokens"]
                total_out += em["output_tokens"]
                if em["stage"] is not None:
                    try:
                        final_stage = SessionStage(em["stage"])
                    except ValueError:
                        pass
                if em["language"] is not None:
                    try:
                        final_lang = LanguageCode(em["language"])
                    except ValueError:
                        pass
                if em["lint_passed"] is not None:
                    lint_passed = em["lint_passed"]
                if em["pio_confidence"] is not None:
                    pio_confidence = em["pio_confidence"]
                yield event
        except TimeoutError as exc:
            status = "timeout"
            error_code = sanitize_error_code(exc)
            raise
        except Exception as exc:
            status = "error"
            error_code = sanitize_error_code(exc)
            raise
        finally:
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            eval_score: float | None = None
            if lint_passed is not None:
                eval_score = 1.0 if lint_passed else 0.0
            elif pio_confidence is not None:
                eval_score = 1.0 if pio_confidence == "verified" else 0.5

            record = AgentEvalRunRecord(
                rti_id=rti_id,
                user_id=user_id,
                agent_name=agent_name,
                stage=final_stage,
                language=final_lang,
                latency_ms=latency_ms,
                input_tokens=total_in,
                output_tokens=total_out,
                est_cost_usd=estimate_cost_usd(model_name, total_in, total_out),
                lint_passed=lint_passed,
                pio_confidence=pio_confidence,
                eval_score=eval_score,
                status=status,
                error_code=error_code,
            )
            await self.sink.write_run(record)

    async def run_pydantic_specialist(
        self,
        agent: Any,
        prompt: str,
        *,
        agent_name: str,
        rti_id: str | None = None,
        user_id: str | None = None,
        stage: SessionStage = SessionStage.CAPTURE,
        language: LanguageCode = LanguageCode.EN,
        model_name: str | None = "gemini-flash",
        **run_kwargs: Any,
    ) -> Any:
        """Execute a Pydantic AI specialist agent and persist PII-safe run telemetry."""
        started = time.perf_counter()
        input_tokens = 0
        output_tokens = 0
        lint_passed: bool | None = None
        pio_confidence: PIOConfidence | None = None
        eval_score: float | None = None
        status: RunStatus = "ok"
        error_code: str | None = None

        try:
            result = await agent.run(prompt, **run_kwargs)
            usage = getattr(result, "usage", None)
            if usage is not None:
                input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
                output_tokens = int(getattr(usage, "output_tokens", 0) or 0)

            output = getattr(result, "output", None)
            lint_passed, pio_confidence, eval_score = _extract_specialist_eval_signals(output)
            return result
        except TimeoutError as exc:
            status = "timeout"
            error_code = sanitize_error_code(exc)
            raise
        except Exception as exc:
            status = "error"
            error_code = sanitize_error_code(exc)
            raise
        finally:
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            record = AgentEvalRunRecord(
                rti_id=rti_id,
                user_id=user_id,
                agent_name=agent_name,
                stage=stage,
                language=language,
                latency_ms=latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                est_cost_usd=estimate_cost_usd(model_name, input_tokens, output_tokens),
                lint_passed=lint_passed,
                pio_confidence=pio_confidence,
                eval_score=eval_score,
                status=status,
                error_code=error_code,
            )
            await self.sink.write_run(record)


default_telemetry_sink = InMemoryTelemetrySink()
telemetry_recorder = TelemetryRecorder(sink=default_telemetry_sink)
