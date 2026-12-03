"""Root Google ADK orchestrator agent, typed session store, and stage-transition guards."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import uuid4

from google.adk.agents import Agent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.events import Event, EventActions
from google.adk.sessions import BaseSessionService, InMemorySessionService, Session

from app.agents.config import AgentSettings, get_agent_settings
from app.agents.prompts.loader import load_persona
from app.agents.schemas.rti_state import LanguageCode, RTISessionState, SessionStage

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


def create_orchestrator_agent(
    *,
    model: str | None = None,
    tools: Sequence[Any] | None = None,
    settings: AgentSettings | None = None,
) -> Agent:
    """Create the root Google ADK Agent bound to orchestrator_persona.md."""
    resolved_settings = settings or get_agent_settings()
    resolved_model = model or resolved_settings.gemini_live_model

    return Agent(
        name=ORCHESTRATOR_NAME,
        model=resolved_model,
        description=(
            "Voice-first RTI Sahayak root orchestrator managing the 5-stage "
            "RTI Act, 2005 pipeline and delegating structured work to specialist tools."
        ),
        instruction=build_orchestrator_instruction,
        tools=list(tools) if tools else [],
    )


session_service: BaseSessionService = InMemorySessionService()
session_store = RTISessionStore(session_service=session_service)
root_agent: Agent = create_orchestrator_agent()
