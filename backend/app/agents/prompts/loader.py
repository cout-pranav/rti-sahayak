"""Safe loader for versioned *_persona.md agent prompt files."""

import re
from pathlib import Path
from typing import Any

PROMPTS_DIR = Path(__file__).resolve().parent

_PLACEHOLDER_PATTERN = re.compile(
    r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\??\}\}|\{([a-zA-Z_][a-zA-Z0-9_]*)\??\}"
)


def _resolve_persona_path(name: str, prompts_dir: Path = PROMPTS_DIR) -> Path:
    """Resolve a persona name or filename safely within prompts_dir."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Persona name must not be empty.")
    if "/" in clean_name or "\\" in clean_name or ".." in clean_name:
        raise ValueError(f"Invalid persona name: {name!r}")

    if clean_name.endswith(".md"):
        filename = clean_name
    elif clean_name.endswith("_persona"):
        filename = f"{clean_name}.md"
    else:
        filename = f"{clean_name}_persona.md"

    path = (prompts_dir / filename).resolve()
    if path.parent != prompts_dir.resolve():
        raise ValueError(f"Persona path escapes prompts directory: {name!r}")
    if not path.is_file():
        raise FileNotFoundError(f"Persona prompt not found: {path}")
    return path


def render_template(template: str, **variables: Any) -> str:
    """Substitute known {var} / {{var}} placeholders without failing on literal braces."""
    if not variables:
        return template

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1) or match.group(2)
        if key in variables and variables[key] is not None:
            return str(variables[key])
        return match.group(0)

    return _PLACEHOLDER_PATTERN.sub(_replace, template)


def load_persona(
    name: str,
    *,
    language: str | None = None,
    stage: str | None = None,
    statutory_rules: str | None = None,
    prompts_dir: Path = PROMPTS_DIR,
    **extra: Any,
) -> str:
    """Load a *_persona.md file and safely inject template variables."""
    path = _resolve_persona_path(name, prompts_dir=prompts_dir)
    raw = path.read_text(encoding="utf-8")

    variables: dict[str, Any] = dict(extra)
    if language is not None:
        variables["language"] = language
    if stage is not None:
        variables["stage"] = stage
    if statutory_rules is not None:
        variables["statutory_rules"] = statutory_rules

    return render_template(raw, **variables)
