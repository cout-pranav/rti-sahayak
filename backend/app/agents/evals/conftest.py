"""Shared pytest fixtures for deterministic Pydantic AI and Google ADK evaluations."""

from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from google.adk.evaluation import AgentEvaluator
from google.adk.evaluation.eval_case import EvalCase, Invocation
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_set import EvalSet
from google.genai import types as genai_types
from pydantic_ai import ModelMessage, ModelResponse, models
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app.agents.evals.fixtures import FIXTURES_DIR, load_json_fixture
from app.agents.schemas.rti_state import (
    GrievanceFacts,
    LanguageCode,
    RTISessionState,
    SessionStage,
)

ModelFn = Callable[
    [list[ModelMessage], AgentInfo],
    ModelResponse | Awaitable[ModelResponse],
]


@pytest.fixture(autouse=True)
def guard_live_model_requests(request: pytest.FixtureRequest) -> Iterator[None]:
    """Block accidental network LLM requests unless a test is marked `@pytest.mark.live`."""
    previous = models.ALLOW_MODEL_REQUESTS
    is_live = request.node.get_closest_marker("live") is not None
    models.ALLOW_MODEL_REQUESTS = is_live
    try:
        yield
    finally:
        models.ALLOW_MODEL_REQUESTS = previous


@pytest.fixture
def test_model() -> TestModel:
    """Return a default Pydantic AI `TestModel` instance."""
    return TestModel()


@pytest.fixture
def make_test_model() -> Callable[..., TestModel]:
    """Factory fixture creating configured Pydantic AI `TestModel` instances."""

    def _factory(**kwargs: Any) -> TestModel:
        return TestModel(**kwargs)

    return _factory


@pytest.fixture
def make_function_model() -> Callable[[ModelFn], FunctionModel]:
    """Factory fixture wrapping a sync or async handler in a Pydantic AI `FunctionModel`."""

    def _factory(fn: ModelFn) -> FunctionModel:
        return FunctionModel(fn)

    return _factory


class ADKEvalHelper:
    """Thin convenience wrapper around Google ADK `AgentEvaluator`."""

    @staticmethod
    def build_single_turn_eval_set(
        *,
        eval_set_id: str,
        eval_id: str,
        user_prompt: str,
        expected_response: str | None = None,
    ) -> EvalSet:
        """Build an in-memory ADK `EvalSet` for a single-turn evaluation."""
        final_response = (
            genai_types.Content(
                role="model",
                parts=[genai_types.Part(text=expected_response)],
            )
            if expected_response is not None
            else None
        )
        return EvalSet(
            eval_set_id=eval_set_id,
            eval_cases=[
                EvalCase(
                    eval_id=eval_id,
                    conversation=[
                        Invocation(
                            user_content=genai_types.Content(
                                role="user",
                                parts=[genai_types.Part(text=user_prompt)],
                            ),
                            final_response=final_response,
                        )
                    ],
                )
            ],
        )

    @staticmethod
    def build_eval_config(criteria: dict[str, float] | None = None) -> EvalConfig:
        """Build an ADK `EvalConfig` with default response/trajectory thresholds."""
        return EvalConfig(
            criteria=criteria or {"response_match_score": 0.6},
        )

    async def evaluate_set(
        self,
        *,
        agent_module: Any,
        eval_set: EvalSet,
        criteria: dict[str, float] | None = None,
        num_runs: int = 1,
    ) -> Any:
        """Run `AgentEvaluator.evaluate_eval_set` against an agent module or runtime agent."""
        eval_config = self.build_eval_config(criteria)
        return await AgentEvaluator.evaluate_eval_set(
            agent_module=agent_module,
            eval_set=eval_set,
            eval_config=eval_config,
            num_runs=num_runs,
        )

    async def evaluate_path(
        self,
        *,
        agent_module: str,
        dataset_path: str | Path,
        num_runs: int = 1,
    ) -> Any:
        """Run `AgentEvaluator.evaluate` on a `.test.json` / `.evalset.json` file or folder."""
        return await AgentEvaluator.evaluate(
            agent_module=agent_module,
            eval_dataset_file_path_or_dir=str(dataset_path),
            num_runs=num_runs,
        )


@pytest.fixture
def adk_eval_helper() -> ADKEvalHelper:
    """Provide the Google ADK `AgentEvaluator` helper."""
    return ADKEvalHelper()


@pytest.fixture
def fixtures_dir() -> Path:
    """Return the path to `backend/app/agents/evals/fixtures/`."""
    return FIXTURES_DIR


@pytest.fixture
def fathers_pension_fixture() -> dict[str, Any]:
    """Load the canonical golden father's pension transfer grievance fixture."""
    return load_json_fixture("fathers_pension_transfer.json")


@pytest.fixture
def fathers_pension_facts(fathers_pension_fixture: dict[str, Any]) -> GrievanceFacts:
    """Return validated `GrievanceFacts` for the golden father's pension transfer case."""
    return GrievanceFacts.model_validate(fathers_pension_fixture["expected_facts"])


@pytest.fixture
def fathers_pension_session_state(
    fathers_pension_fixture: dict[str, Any],
    fathers_pension_facts: GrievanceFacts,
) -> RTISessionState:
    """Return an initialized `RTISessionState` seeded with the golden pension fixture."""
    return RTISessionState(
        session_id=fathers_pension_fixture["case_id"],
        stage=SessionStage.CAPTURE,
        language=LanguageCode(fathers_pension_fixture["language"]),
        facts=fathers_pension_facts,
    )
