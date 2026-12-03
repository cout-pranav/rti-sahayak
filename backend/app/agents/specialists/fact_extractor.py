"""Pydantic AI specialist agent for colloquial/code-mixed RTI fact extraction (T2.3)."""

from pydantic_ai import Agent
from pydantic_ai.models import Model

from app.agents.config import AgentSettings, get_agent_settings
from app.agents.prompts.loader import load_persona
from app.agents.schemas.rti_state import (
    FactExtractionResult,
    GrievanceFacts,
    LanguageCode,
    SessionStage,
)


def _resolve_flash_model_name(settings: AgentSettings) -> str:
    """Return Pydantic AI model identifier for text-mode Gemini Flash."""
    provider = "google-cloud" if settings.is_vertex_ai else "google-gla"
    return f"{provider}:{settings.gemini_flash_model}"


def create_fact_extractor_agent(
    *,
    model: str | Model | None = None,
    language: str | LanguageCode = LanguageCode.EN,
    settings: AgentSettings | None = None,
) -> Agent[None, FactExtractionResult]:
    """Create the Pydantic AI `fact_extractor_agent` bound to `fact_extractor_persona.md`."""
    resolved_settings = settings or get_agent_settings()
    resolved_model = model if model is not None else _resolve_flash_model_name(resolved_settings)
    lang_str = language.value if isinstance(language, LanguageCode) else str(language)

    instructions = load_persona(
        "fact_extractor",
        language=lang_str,
        stage=SessionStage.CAPTURE.value,
    )

    return Agent(
        resolved_model,
        output_type=FactExtractionResult,
        instructions=instructions,
        defer_model_check=True,
    )


async def run_fact_extractor(
    utterance: str,
    *,
    existing_facts: GrievanceFacts | None = None,
    language: str | LanguageCode = LanguageCode.EN,
    agent: Agent[None, FactExtractionResult] | None = None,
) -> FactExtractionResult:
    """Run `fact_extractor_agent` on a citizen utterance with optional prior facts."""
    target_agent = agent or fact_extractor_agent
    lang_str = language.value if isinstance(language, LanguageCode) else str(language)

    prompt_parts = [f"Spoken language: {lang_str}", f"Citizen utterance: {utterance.strip()}"]
    if existing_facts is not None:
        prompt_parts.append(
            f"Already confirmed facts (preserve unless corrected): {existing_facts.model_dump_json()}"
        )

    result = await target_agent.run("\n".join(prompt_parts))
    return result.output


fact_extractor_agent: Agent[None, FactExtractionResult] = create_fact_extractor_agent()
