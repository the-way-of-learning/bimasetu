"""BimaSetu FastAPI application factory.

Run:  uv run uvicorn app.main:app --reload --port 8000
Docs: http://localhost:8000/docs

Wiring only, no business logic: logging, middleware, exception handlers,
routers and the startup lifespan. Domain errors are mapped to HTTP status
codes in `app/api/errors.py`.

Probes for deployments:
  GET /api/health  liveness: the process is up (no dependencies checked).
  GET /api/ready   readiness: policies loaded and the session store answers.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.factory import get_provider
from app.api import catalog, customer, needs, sessions, underwriter, ws
from app.api.errors import register_exception_handlers
from app.api.middleware import RequestContextMiddleware
from app.config import get_settings
from app.core.policy_kb import load_products
from app.logging_config import configure_logging
from app.services.event_bus import bus
from app.services.session_service import SessionService
from app.store.recordings import RecordingStore
from app.store.repository import SessionRepository

APP_VERSION = "0.1.0"

log = logging.getLogger("bimasetu")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Builds the long-lived services at startup.

    Fails fast (and the process exits) on a malformed policy file or a
    misconfigured AI provider, so a broken deployment never takes traffic.
    """
    settings = get_settings()
    products = load_products()
    provider = get_provider()
    repo = SessionRepository(settings.db_path)
    recordings = RecordingStore(
        settings.recordings_dir, settings.vad_sample_rate
    )
    app.state.service = SessionService(
        repo, recordings, provider, settings, bus
    )
    log.info(
        "BimaSetu %s ready | env=%s | provider=%s models=%s | products=%s",
        APP_VERSION,
        settings.environment,
        provider.name,
        provider.models,
        list(products),
    )
    yield
    log.info("BimaSetu shutting down")


def create_app() -> FastAPI:
    """Creates and wires the FastAPI application.

    Returns:
        The app, with logging configured, middleware, exception handlers and
        all routers registered.
    """
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="BimaSetu API",
        version=APP_VERSION,
        lifespan=lifespan,
        description="Silent AI witness for insurance point-of-sale.",
    )
    # Order matters: the request-context middleware is added last so it runs
    # first, and its request ID is set before CORS or any route runs.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        """Liveness probe: the process is up."""
        return {"status": "ok"}

    @app.get("/api/ready", tags=["meta"], response_model=None)
    def ready(request: Request) -> dict[str, str] | JSONResponse:
        """Readiness probe: startup finished and the session store answers."""
        service: SessionService | None = getattr(
            request.app.state, "service", None
        )
        if service is None:
            return JSONResponse({"status": "starting"}, status_code=503)
        service.repo.list(limit=1)
        return {"status": "ready", "provider": service.provider.name}

    for r in (
        catalog.router,
        needs.router,
        sessions.router,
        customer.router,
        underwriter.router,
        ws.router,
    ):
        app.include_router(r)
    return app


app = create_app()
