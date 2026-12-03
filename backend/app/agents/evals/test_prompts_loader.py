"""Unit tests for persona prompt loading and T1.1 orchestrator_persona.md invariants."""

import pytest

from app.agents.prompts import load_persona, render_template
from app.agents.schemas.rti_state import LanguageCode, SessionStage


@pytest.mark.unit
def test_load_orchestrator_persona_resolves_all_name_forms() -> None:
    """Verify loader resolves 'orchestrator', 'orchestrator_persona', and '.md' identically."""
    by_short = load_persona("orchestrator")
    by_stem = load_persona("orchestrator_persona")
    by_filename = load_persona("orchestrator_persona.md")

    assert by_short == by_stem == by_filename
    assert "RTI Sahayak" in by_short


@pytest.mark.unit
def test_orchestrator_persona_injects_runtime_variables_and_preserves_braces() -> None:
    """Verify language, stage, and statutory_rules substitute cleanly without breaking literal braces."""
    rendered = load_persona(
        "orchestrator",
        language=LanguageCode.HI,
        stage=SessionStage.CAPTURE,
        statutory_rules="Section 7(1) 30-day clock active.",
    )

    assert "Preferred Citizen Language: `hi`" in rendered
    assert "Current Pipeline Stage: `CAPTURE`" in rendered
    assert "Additional Statutory Guidance: `Section 7(1) 30-day clock active.`" in rendered
    assert "{language?}" not in rendered
    assert "{stage?}" not in rendered
    assert "{statutory_rules?}" not in rendered

    literal_check = render_template('{"role": "citizen"} -> {language?}', language="mr")
    assert literal_check == '{"role": "citizen"} -> mr'


@pytest.mark.unit
def test_orchestrator_persona_enforces_core_t1_1_guardrails() -> None:
    """Verify required T1.1 persona traits, pipeline stages, tool delegation, and safety gates."""
    prompt = load_persona("orchestrator")

    # Persona, disclosure, and zero-legalese rules
    assert "AI RTI drafting and filing assistant" in prompt
    assert "zero legalese" in prompt.lower()

    # 5-stage pipeline coverage
    for stage in ("CAPTURE", "ROUTE", "DRAFT", "CONFIRM", "FILE_TRACK"):
        assert stage in prompt

    # Specialist tool delegation
    for tool_name in (
        "extract_and_update_facts",
        "route_pio",
        "draft_rti_application",
        "lint_rti_draft",
        "confirm_rti_draft",
    ):
        assert tool_name in prompt

    # Hard confirmation & zero-fabrication rules
    assert "NEVER skip confirmation" in prompt
    assert "Zero Fabrication" in prompt
