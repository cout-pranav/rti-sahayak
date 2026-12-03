"""Shared Pydantic v2 state contracts for the RTI Sahayak agent pipeline."""

import re
from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SessionStage(StrEnum):
    """Pipeline stages for an RTI citizen session."""

    CAPTURE = "CAPTURE"
    ROUTE = "ROUTE"
    DRAFT = "DRAFT"
    CONFIRM = "CONFIRM"
    FILE_TRACK = "FILE_TRACK"
    APPEAL = "APPEAL"


class LanguageCode(StrEnum):
    """Supported spoken Indic + English language codes."""

    HI = "hi"
    MR = "mr"
    TA = "ta"
    TE = "te"
    BN = "bn"
    KN = "kn"
    EN = "en"


class GrievanceFacts(BaseModel):
    """Extracted citizen grievance facts; unmentioned fields MUST remain None."""

    model_config = ConfigDict(extra="forbid")

    applicant_name: str | None = None
    applicant_address: str | None = None
    bpl_status: bool | None = None
    department_or_office: str | None = None
    office_location: str | None = None
    district_state: str | None = None
    application_date: date | None = None
    acknowledgment_number: str | None = None
    grievance_summary: str | None = None
    subject_category: str | None = None
    is_life_or_liberty: bool = False
    additional_details: dict[str, str] = Field(default_factory=dict)


class FollowUpPlan(BaseModel):
    """Bounded follow-up questions (<=3) for missing high-value intake slots."""

    model_config = ConfigDict(extra="forbid")

    questions: list[str] = Field(default_factory=list, max_length=3)
    missing_slots: list[str] = Field(default_factory=list)


class FactExtractionResult(BaseModel):
    """Structured output contract for `fact_extractor_agent`."""

    model_config = ConfigDict(extra="forbid")

    facts: GrievanceFacts = Field(default_factory=GrievanceFacts)
    follow_up_plan: FollowUpPlan = Field(default_factory=FollowUpPlan)
    is_ready_for_drafting: bool = False


class PIORoutingResult(BaseModel):
    """Public Information Officer routing output with explicit confidence flag."""

    model_config = ConfigDict(extra="forbid")

    confidence: Literal["verified", "needs_verification"] = "needs_verification"
    tier: Literal["central", "state", "municipal", "unknown"] = "unknown"
    pio_id: str | None = None
    designation: str | None = None
    public_authority: str | None = None
    office_address: str | None = None
    state: str | None = None
    district: str | None = None
    section_6_3_transfer_note: str | None = None
    faa_designation: str | None = None
    faa_address: str | None = None


class RTIDraft(BaseModel):
    """Formal Section 6(1) RTI application draft."""

    model_config = ConfigDict(extra="forbid")

    subject_line: str
    pio_addressee_block: str
    numbered_queries: list[str] = Field(default_factory=list)
    fee_or_bpl_clause: str
    output_language: LanguageCode = LanguageCode.EN
    missing_placeholders: list[str] = Field(default_factory=list)
    full_text: str
    word_count: int = Field(default=0, ge=0)

    @field_validator("numbered_queries")
    @classmethod
    def validate_no_why_queries(cls, queries: list[str]) -> list[str]:
        """Reject any query prefixed with 'why' under Section 2(f)."""
        for q in queries:
            if re.match(r"^\s*(?:\d+[.)]\s*)?why\b", q, re.IGNORECASE):
                raise ValueError(
                    f"Section 2(f) violation: 'why'-prefixed query is not permitted: {q!r}"
                )
        return queries

    @field_validator("full_text")
    @classmethod
    def validate_draft_length(cls, text: str) -> str:
        """Reject drafts exceeding 3,000 characters or 500 words."""
        if len(text) > 3000:
            raise ValueError(
                f"Draft exceeds maximum length of 3,000 characters (got {len(text)})."
            )
        words = len(text.split())
        if words > 500:
            raise ValueError(
                f"Draft exceeds maximum word count of 500 words (got {words})."
            )
        return text


class ComplianceViolation(BaseModel):
    """Single statutory or formatting violation detected by the Legal Linter."""

    model_config = ConfigDict(extra="forbid")

    rule_code: str
    statutory_citation: str
    description: str
    offending_text: str | None = None
    suggested_fix: str | None = None


class ComplianceReport(BaseModel):
    """Legal compliance audit output for an RTI draft."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    risk_score: float = Field(default=0.0, ge=0.0, le=1.0)
    violations: list[ComplianceViolation] = Field(default_factory=list)
    revised_queries: list[str] = Field(default_factory=list)
    notes: str | None = None


class QueryGrade(StrEnum):
    """Per-query response grade for a PIO reply."""

    ANSWERED = "ANSWERED"
    PARTIAL = "PARTIAL"
    EVASIVE = "EVASIVE"
    REFUSED = "REFUSED"
    TRANSFERRED_6_3 = "TRANSFERRED_6_3"


class QueryGradeItem(BaseModel):
    """Assessment of an individual RTI query against the PIO reply."""

    model_config = ConfigDict(extra="forbid")

    query_number: int = Field(ge=1)
    grade: QueryGrade
    summary: str
    exemption_cited: str | None = None


class PIOReplySummary(BaseModel):
    """Structured analysis of a PIO reply letter and statutory deadlines."""

    model_config = ConfigDict(extra="forbid")

    reply_date: date | None = None
    query_grades: list[QueryGradeItem] = Field(default_factory=list)
    invoked_exemptions: list[str] = Field(default_factory=list)
    first_appeal_eligible: bool = False
    eligibility_reason: str | None = None
    native_summary: str = ""
    language: LanguageCode = LanguageCode.EN
    days_elapsed: int | None = None
    deadline_date: date | None = None


class FirstAppealDraft(BaseModel):
    """Section 19(1) First Appeal draft."""

    model_config = ConfigDict(extra="forbid")

    original_registration_number: str | None = None
    original_filing_date: date | None = None
    pio_designation: str | None = None
    faa_designation: str | None = None
    faa_address: str | None = None
    faa_confidence: Literal["verified", "needs_verification"] = "needs_verification"
    unanswered_query_numbers: list[int] = Field(default_factory=list)
    grounds: str = ""
    full_text: str = ""
    language: LanguageCode = LanguageCode.EN
    word_count: int = Field(default=0, ge=0)


class RTISessionState(BaseModel):
    """Typed session state persisted across the 5-stage RTI pipeline."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    stage: SessionStage = SessionStage.CAPTURE
    language: LanguageCode = LanguageCode.EN
    facts: GrievanceFacts = Field(default_factory=GrievanceFacts)
    pio_routing: PIORoutingResult | None = None
    draft: RTIDraft | None = None
    compliance: ComplianceReport | None = None
    confirmed: bool = False
    filed_date: date | None = None
    registration_number: str | None = None
    reply_summary: PIOReplySummary | None = None
    first_appeal: FirstAppealDraft | None = None
