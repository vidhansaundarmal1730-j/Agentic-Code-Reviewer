
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_ignore_empty=True,
    )

    # Application
    app_name: str = "Agentic Code Reviewer"
    app_env: str = "development"
    debug: bool = True

    # API
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Gemini
    gemini_api_key: SecretStr | None = None
    gemini_primary_model: str | None = None
    gemini_escalation_model: str | None = None

    # RAG embeddings
    gemini_embedding_model: str = "gemini-embedding-001"
    rag_embedding_dimensions: int = 768

    # GitHub
    github_token: SecretStr | None = None
    github_webhook_secret: SecretStr | None = None

    # Database
    database_url: SecretStr

    # Redis
    redis_url: SecretStr | None = None

    # Observability
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "agentic-code-reviewer"


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
