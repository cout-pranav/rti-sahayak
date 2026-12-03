"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the RTI Sahayak backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    debug: bool = False
    google_genai_use_vertexai: bool = True
    google_cloud_project: str = ""
    google_cloud_location: str = "asia-south1"
    gemini_api_key: str | None = None
    gemini_flash_model: str = "gemini-3.5-flash"
    gemini_live_model: str = "gemini-3.8-live"
    gcs_bucket_name: str = ""
    storage_backend: str = "local"
    local_storage_path: str = "./storage"
    database_url: str = "sqlite+aiosqlite:///./rti_sahayak.db"
    database_auth_token: str | None = None
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
