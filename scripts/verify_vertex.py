"""Local CLI smoke check verifying ADC + Vertex AI Gemini Flash connectivity."""

import sys
from pathlib import Path

from google import genai

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402


def main() -> int:
    settings = Settings(_env_file=BACKEND_DIR / ".env")
    client = genai.Client(
        vertexai=True,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
    )
    response = client.models.generate_content(
        model=settings.gemini_flash_model,
        contents="Reply with exactly: VERTEX_OK",
    )
    print((response.text or "").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

