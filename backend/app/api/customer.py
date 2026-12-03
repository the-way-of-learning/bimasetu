"""
Customer-facing endpoints (the page behind the WhatsApp/SMS link) and the Trust Record.

The customer only ever sees approved summary wording + the Executive's own voice clips.
No AI voice is ever generated for the customer.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import get_service
from app.core import trust
from app.core.policy_kb import get_product
from app.domain.models import SessionStatus
from app.services.session_service import SessionService

router = APIRouter(prefix="/api", tags=["customer"])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@router.get("/verify/{session_id}")
def verify_page(session_id: str, lang: str | None = None, svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    s = svc.get(session_id)
    if s.status in (SessionStatus.LIVE, SessionStatus.PAUSED):
        raise HTTPException(409, "This sale has not been submitted yet")
    return trust.customer_summary(s, get_product(s.product_id), lang)


@router.post("/verify/{session_id}/confirm")
async def confirm(session_id: str, svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    await svc.customer_confirm(session_id)
    s = svc.get(session_id)
    return trust.customer_summary(s, get_product(s.product_id))


@router.post("/verify/{session_id}/confirm-voice")
async def confirm_voice(
    session_id: str, request: Request, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """
    The customer's spoken confirmation: raw PCM16 mono 16 kHz in the request body
    (application/octet-stream, max ~60 s). Saved, transcribed and sealed into the Trust Record.
    """
    pcm = await request.body()
    if len(pcm) < 16_000:  # < 0.5 s
        raise HTTPException(422, "Voice note too short")
    if len(pcm) > 16_000 * 2 * 60:
        raise HTTPException(413, "Voice note too long (max 60 s)")
    await svc.customer_confirm(session_id, voice_pcm=pcm[: len(pcm) - len(pcm) % 2])
    s = svc.get(session_id)
    return trust.customer_summary(s, get_product(s.product_id))


@router.post("/verify/{session_id}/question")
async def question(session_id: str, body: Question, svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    await svc.customer_question(session_id, body.question)
    s = svc.get(session_id)
    return trust.customer_summary(s, get_product(s.product_id))


@router.get("/records/{session_id}")
def record(session_id: str, svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    s = svc.get(session_id)
    if not s.trust_record:
        raise HTTPException(404, "Trust Record not sealed yet (customer has not confirmed)")
    return {
        "record": s.trust_record.model_dump(mode="json"),
        "valid": trust.verify(s.trust_record),
        "report": trust.underwriter_report(s, get_product(s.product_id)),
    }
