"""Deterministic & golden-rubric evals for `rti_drafter_agent` (T3.5)."""

import pytest
from pydantic import ValidationError
from pydantic_ai.models.test import TestModel

from app.agents.schemas.rti_state import GrievanceFacts, LanguageCode, RTIDraft
from app.agents.specialists.rti_drafter import create_rti_drafter_agent, run_rti_drafter


def _build_golden_draft(
    *,
    subject_line: str,
    pio_addressee_block: str,
    numbered_queries: list[str],
    fee_or_bpl_clause: str,
    output_language: LanguageCode,
    missing_placeholders: list[str],
) -> dict:
    full_text = (
        f"To: {pio_addressee_block}\n"
        f"Subject: {subject_line}\n"
        + "\n".join(numbered_queries)
        + f"\n{fee_or_bpl_clause}"
    )
    return {
        "subject_line": subject_line,
        "pio_addressee_block": pio_addressee_block,
        "numbered_queries": numbered_queries,
        "fee_or_bpl_clause": fee_or_bpl_clause,
        "output_language": output_language.value,
        "missing_placeholders": missing_placeholders,
        "full_text": full_text,
        "word_count": len(full_text.split()),
    }


def test_rti_draft_rejects_why_queries_and_excess_length() -> None:
    """Deterministic guardrails: 0 'why' queries and <=500 words / <=3000 chars."""
    with pytest.raises(ValidationError):
        RTIDraft(
            subject_line="RTI Application",
            pio_addressee_block="The PIO, [Department]",
            numbered_queries=["Why was my pension delayed?"],
            fee_or_bpl_clause="Rs. 10 IPO enclosed.",
            full_text="Short valid text.",
        )

    with pytest.raises(ValidationError):
        RTIDraft(
            subject_line="RTI Application",
            pio_addressee_block="The PIO, [Department]",
            numbered_queries=["1. Provide daily progress report."],
            fee_or_bpl_clause="Rs. 10 IPO enclosed.",
            full_text=" ".join(["record"] * 501),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "summary", "language", "bpl", "placeholders"),
    [
        (
            "pension_en_hi",
            "Senior citizen pension stopped for 6 months without notice",
            LanguageCode.HI,
            True,
            ["[Applicant Name]", "[PPO Number]"],
        ),
        (
            "land_record_mr",
            "7/12 extract mutation pending at Talathi office",
            LanguageCode.MR,
            False,
            ["[Survey Number]", "[Application Date]"],
        ),
        (
            "passport_en",
            "Passport police verification pending for 4 months",
            LanguageCode.EN,
            False,
            ["[File Number]", "[Police Station]"],
        ),
        (
            "unpaid_wages_ta_en",
            "MGNREGA wages unpaid for 3 months in Gram Panchayat",
            LanguageCode.TA,
            True,
            ["[Job Card Number]", "[Work Period]"],
        ),
    ],
)
async def test_rti_drafter_golden_scenarios(
    scenario: str,
    summary: str,
    language: LanguageCode,
    bpl: bool,
    placeholders: list[str],
) -> None:
    """Golden scenario rubrics: <=500 words, 0 'why' queries, placeholders & BPL/fee preserved."""
    fee_clause = (
        "Section 7(5) BPL exemption: Rs. 0 fee applicable."
        if bpl
        else "Rs. 10 application fee enclosed under Section 6(1)."
    )
    payload = _build_golden_draft(
        subject_line=f"Section 6(1) RTI Application ({scenario})",
        pio_addressee_block="The Public Information Officer, [Office Address]",
        numbered_queries=[
            f"1. Certified copy of daily progress report for {placeholders[0]}.",
            f"2. Certified copy of file movement register for {placeholders[1]}.",
            "3. Names and designations of officers responsible for processing.",
        ],
        fee_or_bpl_clause=fee_clause,
        output_language=language,
        missing_placeholders=placeholders,
    )
    agent = create_rti_drafter_agent(
        model=TestModel(custom_output_args=payload),
        language=language,
    )
    facts = GrievanceFacts(grievance_summary=summary, bpl_status=bpl)
    draft = await run_rti_drafter(facts, language=language, agent=agent)

    assert isinstance(draft, RTIDraft)
    assert draft.output_language == language
    assert draft.word_count <= 500
    assert all(not q.lower().lstrip().startswith("why") for q in draft.numbered_queries)
    for marker in placeholders:
        assert marker in draft.missing_placeholders
        assert marker in draft.full_text
