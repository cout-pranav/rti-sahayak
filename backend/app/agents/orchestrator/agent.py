"""Root Google ADK orchestrator agent, typed session store, and stage-transition guards."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import uuid4

from google.adk.agents import Agent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.events import Event, EventActions
from google.adk.models.base_llm import BaseLlm
from google.adk.sessions import BaseSessionService, InMemorySessionService, Session
from google.adk.tools import ToolContext

from app.agents.config import AgentSettings, get_agent_settings
from app.agents.prompts.loader import load_persona
from app.agents.schemas.rti_state import (
    ComplianceReport,
    GrievanceFacts,
    LanguageCode,
    PIORoutingResult,
    RTIDraft,
    RTISessionState,
    SessionStage,
)
from app.agents.specialists.fact_extractor import run_fact_extractor

APP_NAME = "rti_sahayak"
ORCHESTRATOR_NAME = "rti_orchestrator"
RTI_STATE_KEY = "rti_state"

ALLOWED_STAGE_TRANSITIONS: dict[SessionStage, frozenset[SessionStage]] = {
    SessionStage.CAPTURE: frozenset(
        {
            SessionStage.CAPTURE,
            SessionStage.ROUTE,
            SessionStage.DRAFT,  # Permitted for MVP 1 before PIO Router is enabled
        }
    ),
    SessionStage.ROUTE: frozenset(
        {
            SessionStage.ROUTE,
            SessionStage.CAPTURE,
            SessionStage.DRAFT,
        }
    ),
    SessionStage.DRAFT: frozenset(
        {
            SessionStage.DRAFT,
            SessionStage.CAPTURE,
            SessionStage.ROUTE,
            SessionStage.CONFIRM,
        }
    ),
    SessionStage.CONFIRM: frozenset(
        {
            SessionStage.CONFIRM,
            SessionStage.CAPTURE,
            SessionStage.DRAFT,
            SessionStage.FILE_TRACK,
        }
    ),
    SessionStage.FILE_TRACK: frozenset(
        {
            SessionStage.FILE_TRACK,
            SessionStage.APPEAL,
        }
    ),
    SessionStage.APPEAL: frozenset(
        {
            SessionStage.APPEAL,
            SessionStage.CONFIRM,
            SessionStage.FILE_TRACK,
        }
    ),
}


class InvalidStageTransitionError(ValueError):
    """Raised when a session attempts an illegal or unguarded stage transition."""


def validate_stage_transition(
    state: RTISessionState,
    target_stage: SessionStage,
) -> None:
    """Enforce pipeline ordering and mandatory draft/confirmation gates."""
    allowed = ALLOWED_STAGE_TRANSITIONS.get(state.stage, frozenset())
    if target_stage not in allowed:
        raise InvalidStageTransitionError(
            f"Illegal stage transition: {state.stage.value} -> {target_stage.value}."
        )

    if target_stage == SessionStage.CONFIRM and state.stage != SessionStage.APPEAL:
        if state.draft is None:
            raise InvalidStageTransitionError(
                "Cannot enter CONFIRM stage without a generated RTIDraft."
            )

    if target_stage == SessionStage.FILE_TRACK and state.stage != SessionStage.FILE_TRACK:
        if state.draft is None:
            raise InvalidStageTransitionError(
                "Cannot enter FILE_TRACK stage without a generated RTIDraft."
            )
        if not state.confirmed:
            raise InvalidStageTransitionError(
                "Cannot enter FILE_TRACK stage without explicit citizen confirmation (confirmed=True)."
            )

    if target_stage == SessionStage.APPEAL and not state.confirmed:
        raise InvalidStageTransitionError(
            "Cannot enter APPEAL stage before the original RTI application is confirmed."
        )


def transition_session_stage(
    state: RTISessionState,
    target_stage: SessionStage,
) -> RTISessionState:
    """Validate and return a copy of RTISessionState updated to target_stage."""
    validate_stage_transition(state, target_stage)
    return state.model_copy(update={"stage": target_stage})


def serialize_rti_state(state: RTISessionState) -> dict[str, Any]:
    """Serialize RTISessionState into JSON-safe ADK session state keys."""
    return {
        RTI_STATE_KEY: state.model_dump(mode="json"),
        "stage": state.stage.value,
        "language": state.language.value,
    }


def deserialize_rti_state(
    session_state: Mapping[str, Any],
    *,
    session_id: str | None = None,
) -> RTISessionState:
    """Rehydrate a typed RTISessionState from an ADK session.state mapping."""
    raw = session_state.get(RTI_STATE_KEY)
    if isinstance(raw, RTISessionState):
        return raw
    if isinstance(raw, Mapping):
        return RTISessionState.model_validate(raw)

    resolved_id = session_id or str(session_state.get("session_id") or uuid4().hex)
    stage_raw = session_state.get("stage", SessionStage.CAPTURE)
    lang_raw = session_state.get("language", LanguageCode.EN)
    return RTISessionState(
        session_id=resolved_id,
        stage=SessionStage(stage_raw),
        language=LanguageCode(lang_raw),
    )


def build_orchestrator_instruction(readonly_context: ReadonlyContext) -> str:
    """ADK InstructionProvider rendering orchestrator_persona.md from session state."""
    state = readonly_context.state
    raw_rti_state = state.get(RTI_STATE_KEY)

    language = state.get("language")
    stage = state.get("stage")
    if isinstance(raw_rti_state, Mapping):
        language = language or raw_rti_state.get("language")
        stage = stage or raw_rti_state.get("stage")

    statutory_rules = state.get("statutory_rules") or (
        "Enforce RTI Act, 2005 Section 6(1)/2(f) objective record requests, "
        "Section 8(1)(j) privacy screening, Section 7(5) BPL ₹0 exemption, "
        "Section 6(3) 5-day transfer awareness, and Section 7(1) 30-day/48-hr deadlines."
    )

    return load_persona(
        "orchestrator",
        language=str(language or LanguageCode.EN.value),
        stage=str(stage or SessionStage.CAPTURE.value),
        statutory_rules=str(statutory_rules),
    )


class RTISessionStore:
    """Typed RTISessionState persistence wrapper over an ADK BaseSessionService."""

    def __init__(
        self,
        session_service: BaseSessionService | None = None,
        *,
        app_name: str = APP_NAME,
    ) -> None:
        self.session_service: BaseSessionService = (
            session_service if session_service is not None else InMemorySessionService()
        )
        self.app_name = app_name

    async def create_session(
        self,
        *,
        user_id: str,
        session_id: str | None = None,
        language: LanguageCode = LanguageCode.EN,
        initial_state: RTISessionState | None = None,
    ) -> tuple[Session, RTISessionState]:
        """Create an ADK Session initialized with a typed RTISessionState."""
        resolved_session_id = session_id or (
            initial_state.session_id if initial_state is not None else uuid4().hex
        )
        rti_state = (
            initial_state.model_copy(update={"session_id": resolved_session_id})
            if initial_state is not None
            else RTISessionState(session_id=resolved_session_id, language=language)
        )
        session = await self.session_service.create_session(
            app_name=self.app_name,
            user_id=user_id,
            session_id=resolved_session_id,
            state=serialize_rti_state(rti_state),
        )
        return session, rti_state

    async def get_state(
        self,
        *,
        user_id: str,
        session_id: str,
    ) -> RTISessionState | None:
        """Load and validate the typed RTISessionState for an existing ADK session."""
        session = await self.session_service.get_session(
            app_name=self.app_name,
            user_id=user_id,
            session_id=session_id,
        )
        if session is None:
            return None
        return deserialize_rti_state(session.state, session_id=session.id)

    async def save_state(
        self,
        *,
        user_id: str,
        state: RTISessionState,
        author: str = ORCHESTRATOR_NAME,
    ) -> RTISessionState:
        """Persist updated RTISessionState via ADK append_event after checking stage guards."""
        session = await self.session_service.get_session(
            app_name=self.app_name,
            user_id=user_id,
            session_id=state.session_id,
        )
        if session is None:
            raise LookupError(
                f"Session {state.session_id!r} not found for user {user_id!r}."
            )

        current = deserialize_rti_state(session.state, session_id=session.id)
        if state.stage != current.stage:
            # Validate transition using the incoming payload (e.g. newly attached draft or confirmed=True)
            # anchored at the previously persisted stage.
            candidate = state.model_copy(update={"stage": current.stage})
            validate_stage_transition(candidate, state.stage)

        event = Event(
            invocation_id=f"state-update-{uuid4().hex}",
            author=author,
            actions=EventActions(state_delta=serialize_rti_state(state)),
        )
        await self.session_service.append_event(session, event)
        return state

    async def advance_stage(
        self,
        *,
        user_id: str,
        session_id: str,
        target_stage: SessionStage,
        author: str = ORCHESTRATOR_NAME,
    ) -> RTISessionState:
        """Guard-checked stage transition persisted to the ADK SessionService."""
        current = await self.get_state(user_id=user_id, session_id=session_id)
        if current is None:
            raise LookupError(f"Session {session_id!r} not found for user {user_id!r}.")
        updated = transition_session_stage(current, target_stage)
        return await self.save_state(user_id=user_id, state=updated, author=author)


def _read_tool_state(tool_context: ToolContext | None) -> RTISessionState:
    """Read typed RTISessionState from ADK ToolContext or return a fresh default."""
    if tool_context is None:
        return RTISessionState(session_id=uuid4().hex)
    return deserialize_rti_state(tool_context.state)


def _write_tool_state(
    tool_context: ToolContext | None,
    previous: RTISessionState,
    updated: RTISessionState,
) -> RTISessionState:
    """Validate stage transitions and write serialized RTISessionState into ToolContext."""
    if updated.stage != previous.stage:
        candidate = updated.model_copy(update={"stage": previous.stage})
        validate_stage_transition(candidate, updated.stage)

    if tool_context is not None:
        for key, value in serialize_rti_state(updated).items():
            tool_context.state[key] = value
    return updated


def merge_grievance_facts(
    existing: GrievanceFacts,
    incoming: GrievanceFacts,
) -> GrievanceFacts:
    """Safely merge incoming facts into existing ones without overwriting with None/empty."""
    merged_data = existing.model_dump()
    for field_name in (
        "applicant_name",
        "applicant_address",
        "bpl_status",
        "department_or_office",
        "office_location",
        "district_state",
        "application_date",
        "acknowledgment_number",
        "grievance_summary",
        "subject_category",
    ):
        val = getattr(incoming, field_name)
        if val is None:
            continue
        if isinstance(val, str) and not val.strip():
            continue
        merged_data[field_name] = val

    merged_data["is_life_or_liberty"] = (
        existing.is_life_or_liberty or incoming.is_life_or_liberty
    )
    merged_details = dict(existing.additional_details)
    for k, v in incoming.additional_details.items():
        if v is not None and str(v).strip():
            merged_details[k] = v
    merged_data["additional_details"] = merged_details
    return GrievanceFacts.model_validate(merged_data)


async def extract_and_update_facts(
    utterance: str,
    language: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Extract stated grievance facts via `fact_extractor_agent` and merge non-destructively.

    Args:
        utterance: Raw citizen speech transcript for this turn.
        language: Optional detected/preferred ISO language code (hi, mr, ta, te, bn, kn, en).
    """
    current = _read_tool_state(tool_context)
    resolved_lang = current.language
    if language:
        try:
            resolved_lang = LanguageCode(language.strip().lower())
        except ValueError:
            pass

    extraction = await run_fact_extractor(
        utterance=utterance,
        existing_facts=current.facts,
        language=resolved_lang,
    )
    merged_facts = merge_grievance_facts(current.facts, extraction.facts)

    updated = current.model_copy(
        update={
            "language": resolved_lang,
            "facts": merged_facts,
        }
    )
    _write_tool_state(tool_context, current, updated)

    return {
        "status": "ok",
        "tool": "extract_and_update_facts",
        "stage": updated.stage.value,
        "language": updated.language.value,
        "facts": updated.facts.model_dump(mode="json"),
        "follow_up_questions": list(extraction.follow_up_plan.questions),
        "missing_slots": list(extraction.follow_up_plan.missing_slots),
        "is_ready_for_drafting": extraction.is_ready_for_drafting,
    }


async def route_pio(
    department_hint: str | None = None,
    location_hint: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Stub specialist tool: resolve Central/State/Municipal PIO with explicit confidence flag.

    Args:
        department_hint: Optional public authority or department mentioned by the citizen.
        location_hint: Optional city, tehsil, district, or state mentioned by the citizen.
    """
    current = _read_tool_state(tool_context)
    routing = PIORoutingResult(
        confidence="needs_verification",
        tier="unknown",
        public_authority=department_hint or current.facts.department_or_office,
        district=location_hint or current.facts.district_state,
        section_6_3_transfer_note=(
            "If this office is not the concerned public authority, please transfer "
            "the application under Section 6(3) of the RTI Act, 2005 within 5 days."
        ),
    )
    updated = current.model_copy(
        update={
            "stage": SessionStage.ROUTE,
            "pio_routing": routing,
        }
    )
    _write_tool_state(tool_context, current, updated)

    return {
        "status": "stub",
        "tool": "route_pio",
        "stage": updated.stage.value,
        "pio_routing": routing.model_dump(mode="json"),
    }


async def draft_rti_application(
    output_language: str = "en",
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Stub specialist tool: draft a concise Section 6(1)/2(f) RTI application.

    Args:
        output_language: Target formal draft language code (default 'en').
    """
    current = _read_tool_state(tool_context)
    try:
        draft_lang = LanguageCode(output_language.strip().lower())
    except ValueError:
        draft_lang = LanguageCode.EN

    pio_name = (
        current.pio_routing.public_authority
        if current.pio_routing and current.pio_routing.public_authority
        else "[Public Authority / PIO Office]"
    )
    applicant = current.facts.applicant_name or "[Applicant Full Name]"
    summary = current.facts.grievance_summary or "[Brief Grievance Summary]"
    fee_clause = (
        "Applicant belongs to Below Poverty Line (BPL) category; fee exempted under Section 7(5)."
        if current.facts.bpl_status is True
        else "Statutory application fee of Rs. 10 is enclosed under Section 6(1)."
    )
    queries = [
        "Certified copy of the daily progress report and action taken on the referenced matter.",
        "Name and official designation of the officers responsible for processing this matter.",
    ]
    full_text = (
        f"To: Public Information Officer, {pio_name}\n"
        f"Applicant: {applicant}\n"
        f"Subject: Request for official records under Section 6(1) of the RTI Act, 2005\n"
        f"Context: {summary}\n"
        f"1. {queries[0]}\n"
        f"2. {queries[1]}\n"
        f"{fee_clause}"
    )
    placeholders = [
        marker
        for marker in ("[Public Authority / PIO Office]", "[Applicant Full Name]", "[Brief Grievance Summary]")
        if marker in full_text
    ]

    draft = RTIDraft(
        subject="Request for official records under Section 6(1) of the RTI Act, 2005",
        pio_block=f"Public Information Officer, {pio_name}",
        facts_summary=summary,
        queries=queries,
        fee_bpl_clause=fee_clause,
        full_text=full_text,
        language=draft_lang,
        word_count=len(full_text.split()),
        placeholders=placeholders,
    )
    updated = current.model_copy(
        update={
            "stage": SessionStage.DRAFT,
            "draft": draft,
            "confirmed": False,
        }
    )
    _write_tool_state(tool_context, current, updated)

    return {
        "status": "stub",
        "tool": "draft_rti_application",
        "stage": updated.stage.value,
        "draft": draft.model_dump(mode="json"),
    }


async def lint_rti_draft(
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Stub specialist tool: audit the current RTIDraft for RTI Act, 2005 compliance."""
    current = _read_tool_state(tool_context)
    if current.draft is None:
        return {
            "status": "error",
            "tool": "lint_rti_draft",
            "error": "No RTIDraft present in session state to lint.",
        }

    report = ComplianceReport(
        passed=True,
        risk_score=0.0,
        violations=[],
        revised_queries=list(current.draft.queries),
        notes="Stub compliance check passed.",
    )
    updated = current.model_copy(update={"compliance": report})
    _write_tool_state(tool_context, current, updated)

    return {
        "status": "stub",
        "tool": "lint_rti_draft",
        "stage": updated.stage.value,
        "compliance": report.model_dump(mode="json"),
    }


async def confirm_rti_draft(
    action: str,
    edit_note: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Stub specialist tool: process explicit citizen confirmation or voice edit intent.

    Args:
        action: One of APPROVE, EDIT_FACT, REMOVE_QUERY, ADD_QUERY, REPEAT, CANCEL.
        edit_note: Optional spoken revision note when editing facts or queries.
    """
    current = _read_tool_state(tool_context)
    if current.draft is None:
        return {
            "status": "error",
            "tool": "confirm_rti_draft",
            "confirmed": False,
            "error": "Cannot confirm before an RTIDraft has been generated.",
        }

    normalized = action.strip().upper()
    working = current
    if working.stage == SessionStage.DRAFT:
        working = transition_session_stage(working, SessionStage.CONFIRM)
        _write_tool_state(tool_context, current, working)

    if normalized == "APPROVE":
        updated = working.model_copy(
            update={"confirmed": True, "stage": SessionStage.FILE_TRACK}
        )
        _write_tool_state(tool_context, working, updated)
        return {
            "status": "stub",
            "tool": "confirm_rti_draft",
            "action": normalized,
            "confirmed": True,
            "stage": updated.stage.value,
        }

    if normalized in {"EDIT_FACT", "REMOVE_QUERY", "ADD_QUERY"}:
        updated = working.model_copy(
            update={"confirmed": False, "stage": SessionStage.DRAFT}
        )
        _write_tool_state(tool_context, working, updated)
        return {
            "status": "stub",
            "tool": "confirm_rti_draft",
            "action": normalized,
            "edit_note": edit_note,
            "confirmed": False,
            "stage": updated.stage.value,
        }

    if normalized in {"REPEAT", "CANCEL"}:
        updated = working.model_copy(update={"confirmed": False})
        _write_tool_state(tool_context, working, updated)
        return {
            "status": "stub",
            "tool": "confirm_rti_draft",
            "action": normalized,
            "confirmed": False,
            "stage": updated.stage.value,
        }

    return {
        "status": "rejected",
        "tool": "confirm_rti_draft",
        "action": normalized,
        "confirmed": False,
        "stage": working.stage.value,
        "error": "Explicit APPROVE is required to confirm and proceed to FILE_TRACK.",
    }


DEFAULT_SPECIALIST_TOOLS: tuple[Any, ...] = (
    extract_and_update_facts,
    route_pio,
    draft_rti_application,
    lint_rti_draft,
    confirm_rti_draft,
)


def create_orchestrator_agent(
    *,
    model: str | BaseLlm | None = None,
    tools: Sequence[Any] | None = None,
    settings: AgentSettings | None = None,
) -> Agent:
    """Create the root Google ADK Agent bound to orchestrator_persona.md."""
    resolved_settings = settings or get_agent_settings()
    resolved_model = model or resolved_settings.gemini_live_model
    resolved_tools = list(DEFAULT_SPECIALIST_TOOLS) if tools is None else list(tools)

    return Agent(
        name=ORCHESTRATOR_NAME,
        model=resolved_model,
        description=(
            "Voice-first RTI Sahayak root orchestrator managing the 5-stage "
            "RTI Act, 2005 pipeline and delegating structured work to specialist tools."
        ),
        instruction=build_orchestrator_instruction,
        tools=resolved_tools,
    )


session_service: BaseSessionService = InMemorySessionService()
session_store = RTISessionStore(session_service=session_service)
root_agent: Agent = create_orchestrator_agent()
