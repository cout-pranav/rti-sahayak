"""RTI application, milestone, attachment, and agent eval run ORM models."""

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid.uuid4())


class RTIApplication(Base):
    """Core RTI application lifecycle record."""

    __tablename__ = "rti_applications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    guest_token_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft", index=True
    )
    spoken_language: Mapped[str] = mapped_column(String(8), nullable=False, default="hi", server_default="hi")
    output_language: Mapped[str] = mapped_column(String(8), nullable=False, default="en", server_default="en")

    facts_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    draft_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    compliance_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    pio_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    pio_confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)

    fee_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="standard_10", server_default="standard_10"
    )
    payment_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unpaid", server_default="unpaid"
    )
    filing_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    registration_or_tracking_no: Mapped[str | None] = mapped_column(String(128), nullable=True)
    filed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    statutory_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_life_or_liberty: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    milestones: Mapped[list["RTIMilestone"]] = relationship(
        back_populates="rti", cascade="all, delete-orphan"
    )
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="rti", cascade="all, delete-orphan"
    )
    eval_runs: Mapped[list["AgentEvalRun"]] = relationship(back_populates="rti")


class RTIMilestone(Base):
    """Timeline milestone for an RTI application (filed, transferred, reply, appeal)."""

    __tablename__ = "rti_milestones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    rti_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("rti_applications.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    milestone_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    rti: Mapped["RTIApplication"] = relationship(back_populates="milestones")


class Attachment(Base):
    """Stored document attachment (PACKET_PDF | BPL_PROOF | PIO_REPLY | APPEAL_PDF)."""

    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    rti_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("rti_applications.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False, default="application/pdf")
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    rti: Mapped["RTIApplication"] = relationship(back_populates="attachments")


class AgentEvalRun(Base):
    """Per-user, per-agent telemetry and evaluation metrics."""

    __tablename__ = "agent_eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    rti_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("rti_applications.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="hi")
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    est_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    lint_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    pio_confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    eval_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )

    rti: Mapped["RTIApplication | None"] = relationship(back_populates="eval_runs")
