"""Application settings loaded from environment variables.

All configuration lives here. Never hardcode credentials or infrastructure
paths in application code — read them from `Settings`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings object.

    Values are loaded from environment variables (or an adjacent `.env` file).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Application ----
    app_name: str = Field(default="Predictive Insight Dashboard - Ingestion API")
    app_env: str = Field(default="development")
    # Loopback by default: sign-in is only enforced once Supabase Auth is
    # configured, so don't expose a local-mode API to the network.
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000)
    app_log_level: str = Field(default="INFO")
    app_cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    # External-SQL ingestion lets the caller choose any database URL, so it is off unless explicitly enabled.
    sql_ingestion_enabled: bool = Field(default=False)

    # ---- Supabase ----
    supabase_url: Optional[str] = Field(default=None)
    supabase_service_role_key: Optional[str] = Field(default=None)
    supabase_anon_key: Optional[str] = Field(default=None)
    supabase_storage_bucket: str = Field(default="datasets")

    # ---- Authentication (Supabase Auth) ----
    # When true and SUPABASE_URL + SUPABASE_ANON_KEY are set, every data route
    # requires "Authorization: Bearer <Supabase access token>".
    auth_required: bool = Field(default=True)
    # Optional: Settings -> API -> JWT secret (legacy HS256 projects). When set,
    # tokens are verified locally; otherwise each new token is checked once
    # against Supabase's /auth/v1/user endpoint and cached until it expires.
    supabase_jwt_secret: Optional[str] = Field(default=None)

    # ---- Rate limiting (per caller, per minute; 0 disables a bucket) ----
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_ai_per_minute: int = Field(default=20)        # Groq-backed routes
    rate_limit_heavy_per_minute: int = Field(default=60)     # uploads, analysis runs
    rate_limit_default_per_minute: int = Field(default=300)  # everything else

    # ---- Ingestion limits ----
    max_upload_size_mb: int = Field(default=200)
    max_zip_uncompressed_size_mb: int = Field(default=1024)
    max_zip_file_count: int = Field(default=200)

    # ---- Local storage fallback ----
    local_storage_dir: str = Field(default="./.local_storage")
    # When set explicitly (true/false) it wins; when left unset we derive
    # the effective value from `app_env` (see `allow_local_fallback`).
    local_fallback_enabled: Optional[bool] = Field(default=None)

    # ---- AI Analyst (Groq) ----
    # The AI analyst agents explain analysis results in plain language.
    # Leave GROQ_API_KEY empty to disable them (the rest of the app still works).
    groq_api_key: Optional[str] = Field(default=None)
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")
    groq_model: str = Field(default="openai/gpt-oss-120b")
    # Tried in order if the primary model is unavailable / rate-limited.
    groq_fallback_models: str = Field(default="llama-3.3-70b-versatile,openai/gpt-oss-20b")
    # Fast model for the Data Understanding agent. It runs in parallel with the
    # analyst on a different model, so the two don't share a rate limit.
    groq_fast_model: str = Field(default="openai/gpt-oss-20b")
    # "low" keeps gpt-oss reasoning short, which makes replies much faster.
    groq_reasoning_effort: str = Field(default="low")
    groq_timeout_seconds: float = Field(default=45.0)
    groq_connect_timeout_seconds: float = Field(default=8.0)
    # Optional proxy for Groq calls, e.g. http://127.0.0.1:7890 (if your network needs one).
    groq_proxy: Optional[str] = Field(default=None)
    # Also use the analyst agent to explain answers in the chat assistant.
    ai_chat_enabled: bool = Field(default=True)

    # ---- Derived helpers ----
    @property
    def groq_configured(self) -> bool:
        return _looks_real(self.groq_api_key)

    @property
    def groq_models(self) -> List[str]:
        models = [self.groq_model.strip()]
        models += [m.strip() for m in self.groq_fallback_models.split(",") if m.strip()]
        seen: List[str] = []
        for m in models:
            if m and m not in seen:
                seen.append(m)
        return seen

    @property
    def groq_fast_models(self) -> List[str]:
        """Models for the Data Understanding agent: the fast model first."""
        out = [self.groq_fast_model.strip()] if self.groq_fast_model.strip() else []
        return out + [m for m in reversed(self.groq_models) if m not in out]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_zip_uncompressed_size_bytes(self) -> int:
        return self.max_zip_uncompressed_size_mb * 1024 * 1024

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.app_cors_origins.split(",") if o.strip() and o.strip() != "*"]
        # Never fall back to "*": credentials are allowed, so a wildcard would let any site call the API.
        return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def supabase_configured(self) -> bool:
        """True only when both URL and service key look like real values.

        `.env.example` placeholders like 'your-service-role-key' are treated
        as unset so a fresh `copy .env.example .env` doesn't crash startup —
        the local fallback engages instead.
        """
        return _looks_real(self.supabase_url) and _looks_real(self.supabase_service_role_key)

    @property
    def auth_enabled(self) -> bool:
        """Supabase Auth is enforced: required by config and fully configured."""
        return (
            self.auth_required
            and _looks_real(self.supabase_url)
            and _looks_real(self.supabase_anon_key)
        )

    @property
    def local_storage_path(self) -> Path:
        return Path(self.local_storage_dir).resolve()

    @property
    def allow_local_fallback(self) -> bool:
        """Whether the SupabaseService may fall back to the local backend.

        The fallback is convenient for local dev + tests but must not silently
        engage in production. Precedence:

        * ``LOCAL_FALLBACK_ENABLED=true`` explicitly opts in (any env).
        * ``LOCAL_FALLBACK_ENABLED=false`` explicitly opts out (any env).
        * Otherwise: allowed when ``APP_ENV`` is anything other than
          ``"production"``.
        """
        if self.local_fallback_enabled is not None:
            return self.local_fallback_enabled
        return self.app_env.strip().lower() != "production"

    @field_validator("app_log_level")
    @classmethod
    def _upper_log_level(cls, v: str) -> str:
        return v.upper()


_PLACEHOLDER_TOKENS = ("your-", "your_", "changeme", "xxxx", "todo")


def _looks_real(value: Optional[str]) -> bool:
    if not value:
        return False
    v = value.strip().lower()
    if not v:
        return False
    return not any(v.startswith(token) or token in v for token in _PLACEHOLDER_TOKENS)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor — one instance for the process lifetime."""
    return Settings()
