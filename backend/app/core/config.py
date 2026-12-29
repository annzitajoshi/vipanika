from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "MSME Business Digital Twin API"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'msme_digital_twin.db').as_posix()}"

    secret_key: str = "dev-only-secret-change-in-production-0123456789abcdef"
    access_token_expire_minutes: int = 60
    jwt_algorithm: str = "HS256"

    cors_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    upload_temp_dir: Path = BACKEND_ROOT / "uploads"

    # Optional external LLM for copilot phrasing/intent routing.
    # Default "none" uses the deterministic, fully grounded tool router & template synthesizer.
    llm_provider: str = "none"  # none | openai_compatible | gemini
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""

    # Background jobs
    enable_scheduler: bool = False

    # Configurable business defaults
    slow_moving_velocity_threshold: float = 0.2  # units/day
    non_moving_lookback_days: int = 30
    near_expiry_days: int = 14
    excess_stock_days_cover: int = 60

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: object) -> List[str]:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        if isinstance(v, list):
            return [str(x) for x in v]
        return ["*"]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_temp_dir.mkdir(parents=True, exist_ok=True)
    return settings
