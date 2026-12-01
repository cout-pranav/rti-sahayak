"""Typed configuration for ADK and Pydantic AI agents."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    """Runtime settings for Google ADK orchestrator and Pydantic AI specialists."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Toggle between AI Studio (dev, False) and Vertex AI (prod, True)
    google_genai_use_vertexai: bool = False

    # AI Studio credentials (dev)
    gemini_api_key: SecretStr | None = None

    # Vertex AI / Google Cloud settings (prod)
    google_cloud_project: str = ""
    google_cloud_region: str = Field(
        default="asia-south1",
        validation_alias=AliasChoices("GOOGLE_CLOUD_REGION", "GOOGLE_CLOUD_LOCATION"),
    )

    # Gemini model identifiers
    gemini_live_model: str = "gemini-3.8-live"
    gemini_flash_model: str = "gemini-3.5-flash"

    @property
    def ai_backend(self) -> Literal["vertexai", "ai_studio"]:
        """Return active Gemini backend mode."""
        return "vertexai" if self.google_genai_use_vertexai else "ai_studio"

    @property
    def is_vertex_ai(self) -> bool:
        """Whether Vertex AI is enabled instead of AI Studio."""
        return self.google_genai_use_vertexai


@lru_cache
def get_agent_settings() -> AgentSettings:
    """Return cached AgentSettings instance."""
    return AgentSettings()
