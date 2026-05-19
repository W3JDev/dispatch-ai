"""
main.py — FastAPI application entry point for DispatchAI

Routes:
    POST /webhooks          — Telnyx webhook handler
    GET  /health            — Liveness probe
    POST /provision-number  — On-demand phone number provisioning

Startup/shutdown managed via lifespan context manager.
"""

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import Settings, configure_logging, get_settings
from telnyx_client import TelnyxClient
from webhooks import router as webhooks_router

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan: startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Manage application lifecycle.

    Startup:
    - Configure logging
    - Validate required settings
    - Log readiness

    Shutdown:
    - Clean up any open resources
    """
    settings = get_settings()
    configure_logging(settings)

    logger.info("DispatchAI starting up (env=%s)", settings.ENVIRONMENT)

    # Warn about missing critical config
    if not settings.is_telnyx_configured():
        logger.warning(
            "Telnyx is not fully configured (TELNYX_API_KEY or TELNYX_CONNECTION_ID missing). "
            "Webhook handling will work but call actions will fail."
        )

    if not settings.is_supabase_configured():
        logger.warning(
            "Supabase is not configured. Call records will NOT be persisted."
        )

    if not settings.is_stripe_configured():
        logger.info("Stripe is not configured (billing disabled).")

    logger.info("DispatchAI ready on port %s", settings.PORT)

    yield  # Application runs here

    logger.info("DispatchAI shutting down")


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="DispatchAI",
        description="24/7 AI phone dispatcher for home service trades businesses",
        version="0.1.0",
        docs_url="/docs" if not settings.is_production() else None,
        redoc_url="/redoc" if not settings.is_production() else None,
        lifespan=lifespan,
    )

    # --- CORS ---
    # In production, restrict origins to your frontend domain
    allow_origins = (
        ["*"] if not settings.is_production()
        else [
            "https://app.dispatchai.io",
            "https://dispatchai.io",
        ]
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # --- Routers ---
    app.include_router(webhooks_router, tags=["webhooks"])

    return app


app = create_app()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health", tags=["ops"])
async def health_check() -> dict[str, Any]:
    """
    Liveness probe.

    Returns 200 with service status. Used by Railway health checks.
    """
    settings = get_settings()
    return {
        "status": "ok",
        "service": "dispatch-ai",
        "version": "0.1.0",
        "environment": settings.ENVIRONMENT,
        "telnyx_configured": settings.is_telnyx_configured(),
        "supabase_configured": settings.is_supabase_configured(),
    }


class ProvisionNumberRequest(BaseModel):
    area_code: str
    features: list[str] = ["voice", "sms"]
    connection_id: str | None = None


class ProvisionNumberResponse(BaseModel):
    phone_number: str | None
    status: str
    detail: dict[str, Any] = {}


@app.post("/provision-number", response_model=ProvisionNumberResponse, tags=["admin"])
async def provision_number(request: ProvisionNumberRequest) -> ProvisionNumberResponse:
    """
    Provision a new phone number for a business.

    Searches Telnyx for available numbers in the given area code,
    orders the first result, and returns the provisioned number.

    Requires TELNYX_API_KEY and TELNYX_CONNECTION_ID to be set.
    """
    settings = get_settings()
    if not settings.is_telnyx_configured():
        raise HTTPException(
            status_code=503,
            detail="Telnyx is not configured. Set TELNYX_API_KEY and TELNYX_CONNECTION_ID.",
        )

    if len(request.area_code) != 3 or not request.area_code.isdigit():
        raise HTTPException(status_code=400, detail="area_code must be a 3-digit US area code")

    client = TelnyxClient()
    result = await client.provision_number(
        area_code=request.area_code,
        features=request.features,
        connection_id=request.connection_id,
    )

    if result.get("error"):
        raise HTTPException(
            status_code=502,
            detail=f"Telnyx provisioning failed: {result.get('body') or result.get('detail') or result}",
        )

    # Extract provisioned number from Telnyx response
    phone_numbers = result.get("data", [])
    if isinstance(phone_numbers, list) and phone_numbers:
        phone_number = phone_numbers[0].get("phone_number")
    elif isinstance(phone_numbers, dict):
        phone_number = phone_numbers.get("phone_number")
    else:
        phone_number = None

    return ProvisionNumberResponse(
        phone_number=phone_number,
        status="provisioned" if phone_number else "unknown",
        detail=result,
    )


# ---------------------------------------------------------------------------
# Entry point (for local dev: python main.py)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=True,
        log_level=settings.LOG_LEVEL.lower(),
    )
