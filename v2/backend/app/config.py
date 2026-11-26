"""Application settings, read from environment variables (or a local .env file)."""

import os
from dataclasses import dataclass, field
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def _normalise_database_url(url: str) -> str:
    """Make provider URLs (e.g. Supabase's `postgresql://...`) use the psycopg 3 driver."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # Local development falls back to a SQLite file; production uses Supabase Postgres.
    database_url: str = field(
        default_factory=lambda: _normalise_database_url(
            os.getenv("DATABASE_URL", "sqlite:///./arthiksetu.db")
        )
    )

    # Supabase Auth. Tokens are verified with the project's JWKS (asymmetric keys)
    # when SUPABASE_URL is set, otherwise with the legacy shared JWT secret.
    supabase_url: str = field(default_factory=lambda: os.getenv("SUPABASE_URL", "").rstrip("/"))
    supabase_jwt_secret: str = field(default_factory=lambda: os.getenv("SUPABASE_JWT_SECRET", ""))
    jwt_audience: str = field(default_factory=lambda: os.getenv("JWT_AUDIENCE", "authenticated"))

    # Local-only escape hatch: accept `Authorization: Bearer dev:<user-id>` tokens.
    # Never enable this on a deployed server.
    auth_dev_mode: bool = field(default_factory=lambda: _bool("AUTH_DEV_MODE"))

    cors_origins: list[str] = field(
        default_factory=lambda: _list("CORS_ORIGINS", "http://localhost:5173,http://localhost:8081")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
