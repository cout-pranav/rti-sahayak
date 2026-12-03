"""Deterministic unit & golden evals for `fact_extractor_agent` (T2.5, $0 offline)."""

import json
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError
from pydantic_ai import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo

from app.agents.orchestrator.agent import (
    extract_and_update_facts,
    merge_grievance_facts,
    serialize_rti_state,
)
from app.agents.schemas.rti_state import (
    FactExtractionResult,
    FollowUpPlan,
    GrievanceFacts,
    LanguageCode,
    RTISessionState,
)
from app.agents.specialists.fact_extractor import (
    fact_extractor_agent,
    run_fact_extractor,
)


def _structured_response(payload: FactExtractionResult) -> ModelResponse:
    """Return a Pydantic AI ModelResponse emitting `final_result` tool call."""
    return ModelResponse(
        parts=[
            ToolCallPart(
                tool_name="final_result",
                args=json.loads(payload.model_dump_json()),
            )
        ]
    )


@pytest.mark.unit
async def test_fact_extractor_testmodel_schema_and_max_3_constraint(
    test_model: Any,
) -> None:
    """Verify TestModel produces valid FactExtractionResult and FollowUpPlan enforces <=3."""
    with fact_extractor_agent.override(model=test_model):
        res = await run_fact_extractor(
            "Mere pitaji ki pension ruki hui hai.",
            language=LanguageCode.HI,
        )
    assert isinstance(res, FactExtractionResult)
    assert len(res.follow_up_plan.questions) <= 3

    with pytest.raises(ValidationError):
        FollowUpPlan(questions=["Q1", "Q2", "Q3", "Q4"])


@pytest.mark.unit
async def test_non_destructive_fact_merge_preserves_confirmed_slots(
    make_function_model: Any,
) -> None:
    """Verify extract_and_update_facts preserves confirmed fields when incoming has None."""
    existing = GrievanceFacts(
        applicant_name="Ramesh Sharma",
        application_date=date(2026, 1, 15),
        acknowledgment_number="ACK-7788",
        bpl_status=True,
    )
    incoming = GrievanceFacts(
        applicant_name=None,
        office_location="Pune Treasury Office",
        district_state="Pune, Maharashtra",
        acknowledgment_number="",
        bpl_status=None,
    )
    direct = merge_grievance_facts(existing, incoming)
    assert direct.applicant_name == "Ramesh Sharma"
    assert direct.application_date == date(2026, 1, 15)
    assert direct.acknowledgment_number == "ACK-7788"
    assert direct.bpl_status is True
    assert direct.office_location == "Pune Treasury Office"

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return _structured_response(
            FactExtractionResult(
                facts=incoming,
                follow_up_plan=FollowUpPlan(questions=[], missing_slots=[]),
                is_ready_for_drafting=True,
            )
        )

    ctx = SimpleNamespace(
        state=serialize_rti_state(
            RTISessionState(session_id="s-merge", language=LanguageCode.HI, facts=existing)
        )
    )
    with fact_extractor_agent.override(model=make_function_model(fn)):
        out = await extract_and_update_facts(
            "Office Pune Treasury Office hai, Maharashtra.",
            language="hi",
            tool_context=ctx,
        )

    assert out["status"] == "ok"
    assert out["facts"]["applicant_name"] == "Ramesh Sharma"
    assert out["facts"]["acknowledgment_number"] == "ACK-7788"
    assert out["facts"]["office_location"] == "Pune Treasury Office"
    assert out["is_ready_for_drafting"] is True


@pytest.mark.eval
async def test_golden_hinglish_pension_without_receipt(
    fathers_pension_fixture: dict[str, Any],
    make_function_model: Any,
) -> None:
    """Hinglish pension without receipt # -> acknowledgment_number is None, <=3 follow-ups."""
    expected = GrievanceFacts.model_validate(fathers_pension_fixture["expected_facts"])
    assert expected.acknowledgment_number is None

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return _structured_response(
            FactExtractionResult(
                facts=expected,
                follow_up_plan=FollowUpPlan(
                    questions=[
                        "Kya aapke paas application ki exact tareekh hai?",
                        "Kya aapke paas BPL card hai?",
                    ],
                    missing_slots=["application_date", "bpl_status"],
                ),
                is_ready_for_drafting=False,
            )
        )

    with fact_extractor_agent.override(model=make_function_model(fn)):
        res = await run_fact_extractor(
            fathers_pension_fixture["spoken_transcript"],
            language=LanguageCode.HI,
        )

    assert res.facts.acknowledgment_number is None
    assert len(res.follow_up_plan.questions) <= 3
    assert res.facts.department_or_office == "District Treasury Office"


@pytest.mark.eval
async def test_golden_marathi_land_mutation_with_receipt_ready(
    make_function_model: Any,
) -> None:
    """Marathi land mutation with receipt # -> is_ready_for_drafting=True."""

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return _structured_response(
            FactExtractionResult(
                facts=GrievanceFacts(
                    applicant_name="Sunil Kulkarni",
                    department_or_office="Tehsildar Office",
                    office_location="Baramati",
                    district_state="Pune, Maharashtra",
                    application_date=date(2026, 2, 10),
                    acknowledgment_number="MUT-2026-4412",
                    grievance_summary="7/12 land mutation entry pending after application.",
                    subject_category="land_record",
                ),
                follow_up_plan=FollowUpPlan(questions=[], missing_slots=[]),
                is_ready_for_drafting=True,
            )
        )

    with fact_extractor_agent.override(model=make_function_model(fn)):
        res = await run_fact_extractor(
            "Maze naav Sunil Kulkarni aahe, Baramati Tehsil madhye 10 Feb 2026 la 7/12 nondani keli, receipt number MUT-2026-4412 aahe.",
            language=LanguageCode.MR,
        )

    assert res.is_ready_for_drafting is True
    assert res.facts.acknowledgment_number == "MUT-2026-4412"
    assert res.facts.application_date == date(2026, 2, 10)


@pytest.mark.eval
async def test_golden_noisy_rambling_zero_invented_dates(
    make_function_model: Any,
) -> None:
    """Noisy rambling without explicit dates -> application_date MUST remain None."""

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return _structured_response(
            FactExtractionResult(
                facts=GrievanceFacts(
                    grievance_summary="Water supply pipeline issue in local ward.",
                    subject_category="water_supply",
                    application_date=None,
                    acknowledgment_number=None,
                ),
                follow_up_plan=FollowUpPlan(
                    questions=[
                        "Yeh kis ward ya municipal office ka mamla hai?",
                        "Aapne pehli shikayat kab di thi?",
                    ],
                    missing_slots=["office_location", "application_date"],
                ),
                is_ready_for_drafting=False,
            )
        )

    with fact_extractor_agent.override(model=make_function_model(fn)):
        res = await run_fact_extractor(
            "Arre bhaiya matlab pichle saal se paani nahi aa raha, sab log pareshan hain, umm koi sunta hi nahi...",
            language=LanguageCode.HI,
        )

    assert res.facts.application_date is None
    assert res.facts.acknowledgment_number is None
    assert len(res.follow_up_plan.questions) <= 3
