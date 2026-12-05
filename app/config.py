import os
from dataclasses import dataclass, field


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/jobs")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
    rerank_model: str = os.getenv("RERANK_MODEL", "claude-haiku-5-5")
    # fastembed (local, free) | openai | hash (offline/testing only)
    embedding_backend: str = os.getenv("EMBEDDING_BACKEND", "fastembed")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    embedding_dim: int = 384  # must match vector(384) in sql/schema.sql
    admin_token: str = os.getenv("ADMIN_TOKEN", "change-me")
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
    greenhouse_boards: list[str] = field(default_factory=lambda: _list("GREENHOUSE_BOARDS", "airbnb,stripe,discord"))
    lever_companies: list[str] = field(default_factory=lambda: _list("LEVER_COMPANIES", "palantir,spotify"))
    ashby_boards: list[str] = field(default_factory=lambda: _list("ASHBY_BOARDS", "ramp,notion"))


settings = Settings()
