"""Golden evaluation fixtures for RTI Sahayak agents."""

import json
from pathlib import Path
from typing import Any

FIXTURES_DIR = Path(__file__).resolve().parent


def load_json_fixture(filename: str) -> dict[str, Any]:
    """Load a JSON evaluation fixture from the fixtures directory."""
    path = FIXTURES_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Evaluation fixture not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))
