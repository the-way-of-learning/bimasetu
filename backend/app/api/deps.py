"""FastAPI dependency helpers: pull the singletons created in main.lifespan off app.state."""

from __future__ import annotations

from fastapi import Request

from app.services.session_service import SessionService


def get_service(request: Request) -> SessionService:
    return request.app.state.service
