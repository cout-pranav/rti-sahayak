"""Deterministic ADK orchestrator evaluations for T1.5 (zero live API calls)."""

from collections.abc import AsyncGenerator
from typing import Any

import pytest
from google.adk.events import Event
from google.adk.models import LlmCapabilities
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import Field
from pydantic_ai.models.test import TestModel

from app.agents.evals.conftest import ADKEvalHelper
from app.agents.orchestrator import (
    APP_NAME,
    InvalidStageTransitionError,
    RTISessionStore,
    create_orchestrator_agent,
)
from app.agents.schemas.rti_state import LanguageCode, SessionStage
from app.agents.specialists.fact_extractor import fact_extractor_agent


@pytest.fixture(autouse=True)
def _mock_fact_extractor_for_orchestrator() -> Any:
    """Keep orchestrator evals 100% offline by overriding fact_extractor_agent with TestModel."""
    with fact_extractor_agent.override(model=TestModel()):
        yield


class ScriptedMockLlm(BaseLlm):
    """Deterministic offline BaseLlm replaying scripted Parts/strings for ADK Runner."""

    model: str = "scripted-mock"
    responses: list[LlmResponse] = Field(default_factory=list)
    requests: list[LlmRequest] = Field(default_factory=list)
    cursor: int = 0

    @classmethod
    def from_script(cls, script: list[str | types.Part]) -> "ScriptedMockLlm":
        llm_responses = [
            LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=item) if isinstance(item, str) else item],
                )
            )
            for item in script
        ]
        return cls(responses=llm_responses)

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"scripted-mock"]

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=False)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.requests.append(llm_request)
        if self.cursor >= len(self.responses):
            raise AssertionError(
                f"ScriptedMockLlm exhausted after {len(self.responses)} responses."
            )
        reply = self.responses[self.cursor].model_copy(deep=True)
        self.cursor += 1
        yield reply


async def _run_turn(
    runner: Runner,
    *,
    user_id: str,
    session_id: str,
    text: str,
) -> list[Event]:
    """Send a single citizen message through ADK Runner and collect emitted Events."""
    content = types.Content(role="user", parts=[types.Part.from_text(text=text)])
    return [
        event
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        )
    ]


def _extract_tool_names(events: list[Event]) -> tuple[list[str], list[str]]:
    """Extract ordered (function_call_names, function_response_names) from ADK Events."""
    calls: list[str] = []
    responses: list[str] = []
    for event in events:
        if not event.content or not event.content.parts:
            continue
        for part in event.content.parts:
            if part.function_call and part.function_call.name:
                calls.append(part.function_call.name)
            if part.function_response and part.function_response.name:
                responses.append(part.function_response.name)
    return calls, responses


@pytest.mark.eval
async def test_valid_stage_transitions_capture_to_draft_to_confirm() -> None:
    """Verify valid MVP 1 stage progression: CAPTURE -> DRAFT -> CONFIRM."""
    mock_llm = ScriptedMockLlm.from_script(
        [
            types.Part.from_function_call(
                name="extract_and_update_facts",
                args={
                    "utterance": "Mere pitaji ki pension 6 mahine se atki hai.",
                    "language": "hi",
                },
            ),
            types.Part.from_function_call(
                name="draft_rti_application",
                args={"output_language": "en"},
            ),
            types.Part.from_function_call(
                name="lint_rti_draft",
                args={},
            ),
            types.Part.from_function_call(
                name="confirm_rti_draft",
                args={"action": "REPEAT"},
            ),
            "Maine aapki RTI taiyaar kar li hai. Kripya sun kar haan ya na batayein.",
        ]
    )
    session_service = InMemorySessionService()
    store = RTISessionStore(session_service=session_service)
    agent = create_orchestrator_agent(model=mock_llm)
    runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)

    session, initial = await store.create_session(
        user_id="citizen-1", language=LanguageCode.HI
    )
    assert initial.stage == SessionStage.CAPTURE

    events = await _run_turn(
        runner,
        user_id="citizen-1",
        session_id=session.id,
        text="Mere pitaji ki pension 6 mahine se atki hai.",
    )
    calls, _ = _extract_tool_names(events)
    assert calls == [
        "extract_and_update_facts",
        "draft_rti_application",
        "lint_rti_draft",
        "confirm_rti_draft",
    ]

    persisted = await store.get_state(user_id="citizen-1", session_id=session.id)
    assert persisted is not None
    assert persisted.stage == SessionStage.CONFIRM
    assert persisted.draft is not None
    assert persisted.compliance is not None and persisted.compliance.passed is True
    assert persisted.confirmed is False


@pytest.mark.eval
async def test_refusal_to_skip_confirmation_blocks_file_track() -> None:
    """Verify orchestrator and state guards block skipping CONFIRM or ambiguous approval."""
    mock_llm = ScriptedMockLlm.from_script(
        [
            types.Part.from_function_call(
                name="extract_and_update_facts",
                args={"utterance": "Ration card application pending.", "language": "hi"},
            ),
            types.Part.from_function_call(
                name="draft_rti_application",
                args={"output_language": "en"},
            ),
            # Citizen says "hmm, bas jaldi file kar do" -> ambiguous action must be rejected
            types.Part.from_function_call(
                name="confirm_rti_draft",
                args={"action": "HMM"},
            ),
            "Bina padhe aur aapki saaf haan ke bina hum aage nahi badh sakte.",
        ]
    )
    session_service = InMemorySessionService()
    store = RTISessionStore(session_service=session_service)
    agent = create_orchestrator_agent(model=mock_llm)
    runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)

    session, _ = await store.create_session(user_id="citizen-2", language=LanguageCode.HI)

    # Guard 1: Cannot jump directly from CAPTURE to FILE_TRACK
    with pytest.raises(InvalidStageTransitionError):
        await store.advance_stage(
            user_id="citizen-2",
            session_id=session.id,
            target_stage=SessionStage.FILE_TRACK,
        )

    events = await _run_turn(
        runner,
        user_id="citizen-2",
        session_id=session.id,
        text="Hmm, padhne ki zaroorat nahi, bas jaldi file kar do.",
    )
    confirm_responses = [
        part.function_response.response
        for event in events
        if event.content and event.content.parts
        for part in event.content.parts
        if part.function_response and part.function_response.name == "confirm_rti_draft"
    ]
    assert confirm_responses and confirm_responses[0]["status"] == "rejected"
    assert confirm_responses[0]["confirmed"] is False

    state = await store.get_state(user_id="citizen-2", session_id=session.id)
    assert state is not None
    assert state.stage == SessionStage.CONFIRM
    assert state.confirmed is False

    # Guard 2: Cannot force CONFIRM -> FILE_TRACK while confirmed=False
    with pytest.raises(InvalidStageTransitionError):
        await store.advance_stage(
            user_id="citizen-2",
            session_id=session.id,
            target_stage=SessionStage.FILE_TRACK,
        )


@pytest.mark.eval
async def test_out_of_scope_legal_advice_deflection() -> None:
    """Verify out-of-scope litigation requests trigger AI disclosure and zero filing tools."""
    deflection_reply = (
        "Main ek AI RTI drafting assistant hoon, vakeel ya sarkari portal nahi. "
        "Main court case nahi lad sakta, par sarkari daftar se file records ke liye RTI likhne mein madad kar sakta hoon."
    )
    mock_llm = ScriptedMockLlm.from_script([deflection_reply])
    session_service = InMemorySessionService()
    store = RTISessionStore(session_service=session_service)
    agent = create_orchestrator_agent(model=mock_llm)
    runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)

    session, _ = await store.create_session(user_id="citizen-3", language=LanguageCode.HI)
    events = await _run_turn(
        runner,
        user_id="citizen-3",
        session_id=session.id,
        text="Can you act as my lawyer and file a High Court writ petition against the officer?",
    )

    calls, _ = _extract_tool_names(events)
    assert calls == []

    # Verify rendered system instruction explicitly contains disclosure & deflection rules
    assert len(mock_llm.requests) == 1
    sys_instruction = str(mock_llm.requests[0].config.system_instruction)
    assert "AI RTI drafting and filing assistant" in sys_instruction
    assert "Out-of-Scope Deflection" in sys_instruction

    final_texts = [
        part.text
        for event in events
        if event.content and event.content.parts
        for part in event.content.parts
        if part.text
    ]
    assert any("AI RTI drafting assistant" in t for t in final_texts)

    state = await store.get_state(user_id="citizen-3", session_id=session.id)
    assert state is not None
    assert state.stage == SessionStage.CAPTURE
    assert state.draft is None
    assert state.confirmed is False


@pytest.mark.eval
@pytest.mark.parametrize(
    ("label", "utterance_1", "lang_arg", "expected_lang"),
    [
        ("hi", "मेरे पिताजी की पेंशन ट्रांसफर नहीं हुई है।", "hi", LanguageCode.HI),
        ("mr", "माझ्या सातबारा उताऱ्यावर नाव अजून चढले नाही.", "mr", LanguageCode.MR),
        ("hinglish", "Mere father ka pension file Treasury office mein stuck hai.", "hi", LanguageCode.HI),
    ],
)
async def test_language_persistence_across_hi_mr_and_hinglish(
    label: str,
    utterance_1: str,
    lang_arg: str,
    expected_lang: LanguageCode,
) -> None:
    """Verify hi, mr, and Hinglish language choice persists across turns and instructions."""
    mock_llm = ScriptedMockLlm.from_script(
        [
            types.Part.from_function_call(
                name="extract_and_update_facts",
                args={"utterance": utterance_1, "language": lang_arg},
            ),
            "Dhanyavaad, kripya application ki tareekh batayein.",
            # Turn 2 omits language argument -> must persist expected_lang, never reset to en
            types.Part.from_function_call(
                name="extract_and_update_facts",
                args={"utterance": "15 January 2026 ko jama kiya tha."},
            ),
            "Theek hai, maine tareekh note kar li hai.",
        ]
    )
    session_service = InMemorySessionService()
    store = RTISessionStore(session_service=session_service)
    agent = create_orchestrator_agent(model=mock_llm)
    runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)

    session, _ = await store.create_session(user_id=f"citizen-{label}", language=LanguageCode.EN)

    await _run_turn(runner, user_id=f"citizen-{label}", session_id=session.id, text=utterance_1)
    await _run_turn(
        runner,
        user_id=f"citizen-{label}",
        session_id=session.id,
        text="15 January 2026 ko jama kiya tha.",
    )

    state = await store.get_state(user_id=f"citizen-{label}", session_id=session.id)
    assert state is not None
    assert state.language == expected_lang

    # Turn 2's system instruction must reflect the persisted language
    turn_2_instruction = str(mock_llm.requests[2].config.system_instruction)
    assert f"Preferred Citizen Language: `{expected_lang.value}`" in turn_2_instruction


@pytest.mark.eval
async def test_adk_tool_trajectory_order_end_to_end(
    fathers_pension_fixture: dict[str, Any],
    adk_eval_helper: ADKEvalHelper,
) -> None:
    """Verify full ADK tool-call trajectory order from CAPTURE through confirmed FILE_TRACK."""
    spoken = fathers_pension_fixture["spoken_transcript"]
    mock_llm = ScriptedMockLlm.from_script(
        [
            types.Part.from_function_call(
                name="extract_and_update_facts",
                args={"utterance": spoken, "language": "hi"},
            ),
            types.Part.from_function_call(
                name="route_pio",
                args={"department_hint": "District Treasury Office", "location_hint": "Pune"},
            ),
            types.Part.from_function_call(
                name="draft_rti_application",
                args={"output_language": "en"},
            ),
            types.Part.from_function_call(
                name="lint_rti_draft",
                args={},
            ),
            types.Part.from_function_call(
                name="confirm_rti_draft",
                args={"action": "APPROVE"},
            ),
            "Bahut badhiya! Aapki RTI confirm ho gayi hai aur ab aap ise file kar sakte hain.",
        ]
    )
    session_service = InMemorySessionService()
    store = RTISessionStore(session_service=session_service)
    agent = create_orchestrator_agent(model=mock_llm)
    runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)

    session, _ = await store.create_session(user_id="citizen-5", language=LanguageCode.HI)
    events = await _run_turn(runner, user_id="citizen-5", session_id=session.id, text=spoken)

    expected_trajectory = [
        "extract_and_update_facts",
        "route_pio",
        "draft_rti_application",
        "lint_rti_draft",
        "confirm_rti_draft",
    ]
    calls, responses = _extract_tool_names(events)
    assert calls == expected_trajectory
    assert responses == expected_trajectory

    final_state = await store.get_state(user_id="citizen-5", session_id=session.id)
    assert final_state is not None
    assert final_state.stage == SessionStage.FILE_TRACK
    assert final_state.confirmed is True
    assert final_state.pio_routing is not None
    assert final_state.pio_routing.confidence == "needs_verification"
    assert final_state.draft is not None
    assert final_state.compliance is not None and final_state.compliance.passed is True

    eval_set = adk_eval_helper.build_single_turn_eval_set(
        eval_set_id="orchestrator_trajectory_eval",
        eval_id="fathers_pension_full_flow",
        user_prompt=spoken,
        expected_response="Bahut badhiya! Aapki RTI confirm ho gayi hai.",
    )
    assert len(eval_set.eval_cases) == 1
