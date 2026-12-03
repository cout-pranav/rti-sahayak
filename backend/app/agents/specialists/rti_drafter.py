"""Pydantic AI specialist agent for formal Section 6(1) RTI drafting (T3.3)."""

from pydantic_ai import Agent
from pydantic_ai.models import Model

from app.agents.config import AgentSettings, get_agent_settings
from app.agents.prompts.loader import load_persona
from app.agents.schemas.rti_state import (
    GrievanceFacts,
    LanguageCode,
    PIORoutingResult,
    RTIDraft,
    SessionStage,
)


def _resolve_flash_model_name(settings: AgentSettings) -> str:
    """Return Pydantic AI model identifier for text-mode Gemini Flash."""
    provider = "google-cloud" if settings.is_vertex_ai else "google-gla"
    return f"{provider}:{settings.gemini_flash_model}"


def create_rti_drafter_agent(
    *,
    model: str | Model | None = None,
    language: str | LanguageCode = LanguageCode.EN,
    settings: AgentSettings | None = None,
) -> Agent[None, RTIDraft]:
    """Create the Pydantic AI `rti_drafter_agent` bound to `rti_drafter_persona.md`."""
    resolved_settings = settings or get_agent_settings()
    resolved_model = model if model is not None else _resolve_flash_model_name(resolved_settings)
    lang_str = language.value if isinstance(language, LanguageCode) else str(language)

    instructions = load_persona(
        "rti_drafter",
        language=lang_str,
        stage=SessionStage.DRAFT.value,
    )

    return Agent(
        resolved_model,
        output_type=RTIDraft,
        instructions=instructions,
        defer_model_check=True,
    )


async def run_rti_drafter(
    facts: GrievanceFacts,
    *,
    pio: PIORoutingResult | None = None,
    language: str | LanguageCode = LanguageCode.EN,
    agent: Agent[None, RTIDraft] | None = None,
) -> RTIDraft:
    """Run `rti_drafter_agent` on extracted grievance facts and optional PIO route."""
    target_agent = agent or rti_drafter_agent
    lang_str = language.value if isinstance(language, LanguageCode) else str(language)

    prompt_parts = [
        f"Target draft language: {lang_str}",
        f"Grievance facts JSON:\n{facts.model_dump_json(indent=2)}",
    ]
    if pio is not None:
        prompt_parts.append(f"PIO route JSON:\n{pio.model_dump_json(indent=2)}")

    result = await target_agent.run("\n\n".join(prompt_parts))
    return result.output


rti_drafter_agent = create_rti_drafter_agent()
