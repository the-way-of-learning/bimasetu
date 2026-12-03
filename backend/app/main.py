"""
BimaSetu FastAPI application.

Run:  uv run uvicorn app.main:app --reload --port 8000
Docs: http://localhost:8000/docs

Wiring only — no business logic here. Domain errors are mapped to HTTP codes:
    NotFound -> 404 | InvalidTransition -> 409 | LockedError -> 423 Locked (+ open items)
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
from app.config import get_settings
from app.core.guard import InvalidTransition, LockedError
from app.core.policy_kb import load_products
from app.services.event_bus import bus
from app.services.session_service import NotFound, SessionService
from app.store.recordings import RecordingStore
from app.store.repository import SessionRepository

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bimasetu")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    products = load_products()  # fail fast on a malformed policy file
    provider = get_provider()
    repo = SessionRepository(settings.db_path)
    recordings = RecordingStore(settings.recordings_dir, settings.vad_sample_rate)
    app.state.service = SessionService(repo, recordings, provider, settings, bus)
    log.info("BimaSetu ready · provider=%s models=%s · products=%s", provider.name, provider.models, list(products))
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="BimaSetu API",
        version="0.1.0",
        lifespan=lifespan,
        description="Silent AI witness for insurance point-of-sale.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(NotFound)
    async def _nf(_: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse({"detail": f"Not found: {exc}"}, status_code=404)

    @app.exception_handler(InvalidTransition)
    async def _it(_: Request, exc: InvalidTransition) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(LockedError)
    async def _locked(_: Request, exc: LockedError) -> JSONResponse:
        return JSONResponse({"detail": str(exc), "lock": exc.lock.model_dump()}, status_code=423)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for r in (catalog.router, needs.router, sessions.router, customer.router, underwriter.router, ws.router):
        app.include_router(r)
    return app


app = create_app()
