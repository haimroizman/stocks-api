"""Application configuration via environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configurable values. Loaded from env vars; defaults shown."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    polygon_api_key: str = Field(
        default="bs1n5Vdqoi_NOvmCZ_85rrcvtFnYN3vm",
        description="Polygon.io API key. Default is the key provided in the assignment PDF.",
    )
    polygon_timeout_seconds: float = 10.0
    polygon_date_fallback_days: int = 7

    marketwatch_timeout_seconds: float = 15.0

    cache_ttl_polygon_seconds: int = 300
    cache_ttl_marketwatch_seconds: int = 600

    # Default is CWD-relative so `uv run uvicorn ...` works out of the box on a
    # developer machine. The Dockerfile overrides this with `/data/stocks.db`
    # (an in-container path, mounted as a VOLUME for persistence).
    database_url: str = "sqlite+aiosqlite:///./stocks.db"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Singleton accessor used by route dependencies."""
    return Settings()
