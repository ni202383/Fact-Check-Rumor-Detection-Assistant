"""Centralized runtime configuration."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from factcheck.schemas import SearchProviderName


load_dotenv()


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="https://api.siliconflow.cn/v1", alias="OPENAI_BASE_URL")
    openai_model: str | None = Field(default=None, alias="OPENAI_MODEL")
    tavily_api_key: str | None = Field(default=None, alias="TAVILY_API_KEY")
    search_provider: SearchProviderName = Field(default=SearchProviderName.AUTO, alias="SEARCH_PROVIDER")
    max_input_chars: int = Field(default=12000, alias="MAX_INPUT_CHARS")
    request_timeout_seconds: int = Field(default=12, alias="REQUEST_TIMEOUT_SECONDS")
    max_fetch_bytes: int = Field(default=2_000_000, alias="MAX_FETCH_BYTES")
    cache_ttl_hours: int = Field(default=24, alias="CACHE_TTL_HOURS")
    database_path: str = Field(default="data/factcheck.sqlite3", alias="DATABASE_PATH")
    max_fetch_concurrency: int = Field(default=5, alias="MAX_FETCH_CONCURRENCY")

    def __init__(self, **data: object) -> None:
        super().__init__(**data)
        if not self.openai_api_key:
            self.openai_api_key = os.getenv("DEEPSEEK-V4-API")

    @field_validator("openai_api_key", "tavily_api_key", mode="before")
    @classmethod
    def normalize_blank_secret(cls, value: object) -> object:
        if isinstance(value, str) and (not value.strip() or value.strip() == "replace_me"):
            return None
        return value

    @property
    def database_file(self) -> Path:
        return Path(self.database_path)


def get_settings() -> Settings:
    """Return settings, allowing tests to monkeypatch this function."""

    return Settings()
