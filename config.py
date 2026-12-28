"""Centralized configuration for UZCURRENCY platform."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import dotenv_values, load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _parse_admin_ids(raw: str) -> List[int]:
    ids: List[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            ids.append(int(cleaned))
    return ids


class Settings:
    """Application settings loaded from environment variables."""

    def __init__(self) -> None:
        self.bot_token: str = os.getenv("BOT_TOKEN", "").strip()
        self.admin_ids: List[int] = _parse_admin_ids(os.getenv("ADMIN_IDS", ""))
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./currency.db").strip()
        # Railway exposes PostgreSQL URLs as ``postgresql://``. SQLAlchemy 2
        # needs an installed driver explicitly, so route those URLs to psycopg 3.
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[
                len("postgres://"):
            ]
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[
                len("postgresql://"):
            ]
        self._mini_app_url: str = os.getenv("MINI_APP_URL", "").strip()
        self.cbu_api_url: str = os.getenv(
            "CBU_API_URL", "https://cbu.uz/uz/arkhiv-kursov-valyut/json/"
        ).strip()
        self.secondary_api_key: str = os.getenv("SECONDARY_API_KEY", "").strip()
        self.secondary_api_url: str = os.getenv(
            "SECONDARY_API_URL", "https://v6.exchangerate-api.com/v6"
        ).strip()
        self.sync_interval_minutes: int = max(
            5, min(60, int(os.getenv("SYNC_INTERVAL_MINUTES", "20") or "20"))
        )
        self.api_host: str = os.getenv("API_HOST", "0.0.0.0").strip()
        self.api_port: int = int(os.getenv("PORT") or os.getenv("API_PORT", "8000") or "8000")
        self.rate_limit_per_minute: int = int(
            os.getenv("RATE_LIMIT_PER_MINUTE", "120") or "120"
        )
        self.admin_api_key: str = os.getenv("ADMIN_API_KEY", "").strip()
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"
        self.gemini_api_base_url: str = os.getenv(
            "GEMINI_API_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        ).strip() or "https://generativelanguage.googleapis.com/v1beta"

    @property
    def mini_app_url(self) -> str:
        env_vals = dotenv_values(BASE_DIR / ".env")
        fresh = (env_vals.get("MINI_APP_URL") or "").strip()
        return fresh or self._mini_app_url

    @property
    def has_valid_bot_token(self) -> bool:
        return bool(self.bot_token and ":" in self.bot_token)

    @property
    def has_https_mini_app(self) -> bool:
        return self.mini_app_url.lower().startswith("https://")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
