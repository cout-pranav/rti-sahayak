"""Smoke tests verifying the Phase 0 evaluation harness, fixtures, and markers."""

from typing import Any

import pytest
from pydantic_ai import Agent, ModelMessage, ModelResponse, TextPart, models
from pydantic_ai.models.function import AgentInfo

from app.agents.evals.conftest import ADKEvalHelper
from app.agents.schemas.rti_state import GrievanceFacts, LanguageCode, RTISessionState


@pytest.mark.unit
async def test_pydantic_ai_test_and_function_model_fixtures(
    test_model: Any,
    make_function_model: Any,
) -> None:
    """Verify TestModel/FunctionModel fixtures run offline with live calls blocked."""
    assert models.ALLOW_MODEL_REQUESTS is False

    agent = Agent(test_model)
    res_test = await agent.run("Namaste")
    assert isinstance(res_test.output, str)

    def echo_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart("deterministic-ok")])

    with agent.override(model=make_function_model(echo_fn)):
        res_fn = await agent.run("Check")
    assert res_fn.output == "deterministic-ok"


@pytest.mark.eval
def test_adk_eval_helper_builds_eval_set(adk_eval_helper: ADKEvalHelper) -> None:
    """Verify ADKEvalHelper constructs valid ADK EvalSet and EvalConfig objects."""
    eval_set = adk_eval_helper.build_single_turn_eval_set(
        eval_set_id="smoke_set",
        eval_id="pension_intake",
        user_prompt="Mere pitaji ki pension transfer nahi hui.",
        expected_response="Main aapki RTI likhne mein madad karunga.",
    )
    eval_config = adk_eval_helper.build_eval_config()
    assert eval_set.eval_set_id == "smoke_set"
    assert len(eval_set.eval_cases) == 1
    assert eval_config.criteria is not None


@pytest.mark.unit
def test_golden_fathers_pension_fixture_zero_hallucination(
    fathers_pension_fixture: dict[str, Any],
    fathers_pension_facts: GrievanceFacts,
    fathers_pension_session_state: RTISessionState,
) -> None:
    """Verify golden father's pension fixture preserves null acknowledgment_number."""
    assert "Treasury Office" in fathers_pension_fixture["spoken_transcript"]
    assert fathers_pension_facts.applicant_name == "Ramesh Sharma"
    assert fathers_pension_facts.acknowledgment_number is None
    assert fathers_pension_session_state.language == LanguageCode.HI
