"""
config.py — Pydantic Settings and business config loader for DispatchAI

Usage:
    from config import get_settings, get_business_config

    settings = get_settings()
    biz_cfg = await get_business_config("business_id_here")
"""

import logging
from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables / .env file.

    All fields have defaults so the app starts in dev without a full .env.
    Production must set all required fields.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Telnyx ---
    TELNYX_API_KEY: str = Field(default="", description="Telnyx API key (v2)")
    TELNYX_CONNECTION_ID: str = Field(default="", description="Telnyx Call Control connection ID")
    TELNYX_PUBLIC_KEY: str = Field(
        default="",
        description="Ed25519 public key for webhook signature verification (base64)",
    )
    TELNYX_FROM_NUMBER: str = Field(
        default="",
        description="Default outbound phone number (E.164 format, e.g. +18005550100)",
    )

    # --- Stripe ---
    STRIPE_SECRET_KEY: str = Field(default="", description="Stripe secret key")

    # --- Supabase ---
    SUPABASE_URL: str = Field(default="", description="Supabase project URL")
    SUPABASE_KEY: str = Field(default="", description="Supabase anon or service role key")

    # --- Hermes AI ---
    HERMES_WEBHOOK_SECRET: str = Field(
        default="", description="Shared secret for Hermes AI webhook callbacks"
    )

    # --- App ---
    PORT: int = Field(default=8000, description="HTTP server port")
    LOG_LEVEL: str = Field(default="INFO", description="Python logging level")
    ENVIRONMENT: str = Field(default="development", description="deployment environment")

    # --- Per-tenant defaults (single-tenant mode) ---
    OWNER_PHONE: str = Field(default="", description="Business owner phone number (E.164)")
    OWNER_NAME: str = Field(default="Business Owner", description="Business owner name")
    TECH_PHONE: str = Field(default="", description="On-call technician phone number (E.164)")
    DEFAULT_BUSINESS_ID: str = Field(
        default="default", description="Default business ID for single-tenant deployments"
    )

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"LOG_LEVEL must be one of {valid}")
        return upper

    @field_validator("ENVIRONMENT")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        valid = {"development", "staging", "production"}
        lower = v.lower()
        if lower not in valid:
            raise ValueError(f"ENVIRONMENT must be one of {valid}")
        return lower

    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    def is_telnyx_configured(self) -> bool:
        return bool(self.TELNYX_API_KEY and self.TELNYX_CONNECTION_ID)

    def is_supabase_configured(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_KEY)

    def is_stripe_configured(self) -> bool:
        return bool(self.STRIPE_SECRET_KEY)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    Using lru_cache ensures we only read the environment once.
    Call get_settings.cache_clear() in tests to reset.
    """
    return Settings()


# ---------------------------------------------------------------------------
# Business config loader
# ---------------------------------------------------------------------------

async def get_business_config(business_id: str) -> dict[str, Any]:
    """
    Load per-tenant business configuration from Supabase.

    Returns a dict with keys:
        - owner_phone: str
        - owner_name: str
        - tech_phone: str
        - business_hours: dict  (e.g. {"start": "08:00", "end": "18:00", "tz": "America/Chicago"})
        - greeting_script: str
        - fsm_platform: str  ("servicetitan" | "jobber" | "housecall_pro" | "mock")
        - telnyx_from_number: str

    Falls back to Settings defaults if Supabase is not configured or business not found.
    """
    settings = get_settings()

    default_config: dict[str, Any] = {
        "business_id": business_id,
        "owner_phone": settings.OWNER_PHONE,
        "owner_name": settings.OWNER_NAME,
        "tech_phone": settings.TECH_PHONE,
        "telnyx_from_number": settings.TELNYX_FROM_NUMBER,
        "business_hours": {
            "start": "08:00",
            "end": "18:00",
            "tz": "America/Chicago",
            "days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
        },
        "greeting_script": (
            "Thank you for calling. I'm an AI assistant helping schedule your service. "
            "Please tell me your name, the address where service is needed, "
            "and what the problem is."
        ),
        "fsm_platform": "mock",
        "after_hours_enabled": True,
    }

    if not settings.is_supabase_configured():
        logger.debug("Supabase not configured — using default business config")
        return default_config

    try:
        from supabase import create_client

        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
        response = (
            supabase.table("businesses")
            .select("*")
            .eq("id", business_id)
            .single()
            .execute()
        )

        if response.data:
            # Merge Supabase data over defaults
            merged = {**default_config, **response.data}
            logger.info("Loaded business config for %s from Supabase", business_id)
            return merged
        else:
            logger.warning("Business %s not found in Supabase — using defaults", business_id)
            return default_config

    except Exception as exc:
        logger.error(
            "Failed to load business config for %s from Supabase: %s", business_id, exc
        )
        return default_config


def configure_logging(settings: Settings) -> None:
    """Configure Python logging based on settings."""
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    # Quieten noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
