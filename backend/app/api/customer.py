"""Customer-facing endpoints and the Trust Record.

These serve the page behind the WhatsApp/SMS link. The customer only ever sees
approved summary wording + the Executive's own voice clips. No AI voice is ever
generated for the customer.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import get_service, read_pcm_body
from app.core import trust
from app.core.policy_kb import get_product
from app.domain.models import SessionStatus
from app.errors import InvalidTransitionError, NotFoundError
from app.services.session_service import SessionService

router = APIRouter(prefix="/api", tags=["customer"])


class Question(BaseModel):
    """A question the customer asks instead of confirming."""

    question: str = Field(min_length=1, max_length=1000)


@router.get("/verify/{session_id}")
def verify_page(
    session_id: str,
    lang: str | None = None,
    svc: SessionService = Depends(get_service),
) -> dict[str, Any]:
    """Returns the customer's policy summary in their language.

    Raises:
        InvalidTransitionError: The sale has not been submitted (409).
    """
    s = svc.get(session_id)
    if s.status in (SessionStatus.LIVE, SessionStatus.PAUSED):
        raise InvalidTransitionError("This sale has not been submitted yet")
    return trust.customer_summary(s, get_product(s.product_id), lang)


@router.post("/verify/{session_id}/confirm")
async def confirm(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Records a tap confirmation and seals the Trust Record."""
    await svc.customer_confirm(session_id)
    s = svc.get(session_id)
    return trust.customer_summary(s, get_product(s.product_id))


@router.post("/verify/{session_id}/confirm-voice")
async def confirm_voice(
    session_id: str,
    request: Request,
    svc: SessionService = Depends(get_service),
) -> dict[str, Any]:
    """Records the customer's spoken confirmation.

    Body: raw PCM16 mono 16 kHz (application/octet-stream), 0.5 to 60 s.
    Saved, transcribed and sealed into the Trust Record.
    """
    pcm = await read_pcm_body(
        request,
        min_seconds=0.5,
        max_seconds=60,
        too_short="Voice note too short",
        too_long="Voice note too long (max 60 s)",
    )
    await svc.customer_confirm(session_id, voice_pcm=pcm)
    s = svc.get(session_id)
    return trust.customer_summary(s, get_product(s.product_id))


@router.post("/verify/{session_id}/question")
async def question(
    session_id: str, body: Question, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Opens a callback case with the customer's question."""
    await svc.customer_question(session_id, body.question)
    s = svc.get(session_id)
    return trust.customer_summary(s, get_product(s.product_id))


@router.get("/records/{session_id}")
def record(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Returns the sealed Trust Record, its validity and the report.

    Raises:
        NotFoundError: The record is not sealed yet (404).
    """
    s = svc.get(session_id)
    if not s.trust_record:
        raise NotFoundError(
            f"trust record {session_id}",
            "Trust Record not sealed yet (customer has not confirmed)",
        )
    return {
        "record": s.trust_record.model_dump(mode="json"),
        "valid": trust.verify(s.trust_record),
        "report": trust.underwriter_report(s, get_product(s.product_id)),
    }
