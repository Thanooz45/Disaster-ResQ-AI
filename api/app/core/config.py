"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the SDP FastAPI modular monolith."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="SDP Disaster Intelligence API")
    app_version: str = Field(default="1.0.0")
    log_level: str = Field(default="INFO")
    data_mode_default: str = Field(default="demo")

    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Local dev/test default uses SQLite when PostgreSQL is not configured,
    # while Docker Compose sets PostgreSQL + PostGIS via DATABASE_URL.
    database_url: str = Field(default="sqlite:///./storage/sdp_dev.db")

    upload_dir: str = Field(default="./storage/uploads")
    max_upload_bytes: int = Field(default=26_214_400)

    # Auth & rate limits
    enable_demo_auth: bool = Field(default=True)
    auth_secret_key: str = Field(default="dev-only-change-before-production-0000")
    session_ttl_minutes: int = Field(default=480)
    rate_limit_auth_per_min: int = Field(default=60)
    rate_limit_upload_per_min: int = Field(default=30)

    # Capability & integration switches (safe defaults)
    flood_model_path: Optional[str] = Field(default=None)
    damage_model_path: Optional[str] = Field(default=None)
    risk_model_path: Optional[str] = Field(default=None)
    routing_provider: str = Field(default="road_graph")
    alert_provider: str = Field(default="mock")
    weather_provider: str = Field(default="none")
    imagery_provider: str = Field(default="none")
    optimiser_algorithm: str = Field(default="ortools_min_cost")
    llm_provider: str = Field(default="none")
    llm_model: str = Field(default="gemini-2.5-flash")
    llm_api_key: Optional[str] = Field(default=None)

    # Freshness thresholds (minutes)
    stale_threshold_minutes: int = Field(default=120)

    @property
    def cors_origin_list(self) -> List[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
