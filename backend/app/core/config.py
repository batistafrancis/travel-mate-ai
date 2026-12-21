"""Application configuration and environment settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralised application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    ENVIRONMENT: str = Field(default="development")
    APP_NAME: str = Field(default="Travel Mate AI Orchestrator")
    API_V1_PREFIX: str = Field(default="/api/v1")
    PORT: int = Field(default=8000)

    # Vertex AI / Gemini settings
    GOOGLE_GENAI_USE_VERTEXAI: bool = Field(default=True)
    GCP_PROJECT_ID: str = Field(default="local-dev")
    GCP_LOCATION: str = Field(default="us-central1")
    GEMINI_MODEL_NAME: str = Field(default="gemini-1.5-flash")

    # External APIs
    TAVILY_API_KEY: str = Field(default="")

    # Guardrail thresholds
    MAX_TRIP_DURATION_DAYS: int = Field(default=30, ge=1, le=90)
    MAX_BUDGET_USD: float = Field(default=50000.0, gt=0)
    ALLOWED_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:8000", "http://10.0.2.2:8000"]
    )

    WORKFLOW_TIMEOUT_SECONDS: float = 45.0


@lru_cache
def get_settings() -> Settings:
    """Return a cached instance of application settings."""
    return Settings()
