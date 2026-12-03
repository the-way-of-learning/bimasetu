"""Needs discovery API: the "what is the customer looking for?" recording.

Recorded on the New-sale screen.

It runs BEFORE a sale exists (the Executive has not chosen a policy yet), so the
recording is kept as a pending draft and handed to POST /api/sessions as
`needs_id`, which moves it into the sale's folder. The transcript and summary
stay on the server: the client only ever passes the id, so what the underwriter
sees is exactly what was recorded and transcribed.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import get_service, read_pcm_body
from app.errors import NotFoundError
from app.services.session_service import SessionService

router = APIRouter(prefix="/api/needs", tags=["needs"])

_MAX_SECONDS = 5 * 60


@router.post("")
async def record_needs(
    request: Request,
    consent: bool = Query(
        False, description="Customer agreed to this recording"
    ),
    customer: str = Query("", max_length=120),
    executive: str = Query("", max_length=120),
    speech_style: str = Query("Hinglish", max_length=40),
    language: str = Query("hi", max_length=5),
    svc: SessionService = Depends(get_service),
) -> dict[str, Any]:
    """Records, transcribes and summarises the needs conversation.

    Body: raw PCM16 mono 16 kHz (application/octet-stream), 2 s to 5 min.
    """
    pcm = await read_pcm_body(
        request,
        min_seconds=2,
        max_seconds=_MAX_SECONDS,
        too_short=(
            "Recording too short — ask the customer what they are looking for"
        ),
        too_long="Recording too long (max 5 minutes)",
    )
    needs = await svc.record_needs(
        pcm,
        consent=consent,
        customer_name=customer.strip() or "Customer",
        executive_name=executive.strip() or "Executive",
        speech_style=speech_style,
        language=language,
    )
    return needs.model_dump(mode="json")


@router.get("/{needs_id}/audio")
def needs_audio(
    needs_id: str, svc: SessionService = Depends(get_service)
) -> FileResponse:
    """Plays back a pending needs recording (before the sale is created)."""
    path = svc.recordings.pending_needs_audio(needs_id)
    if not path.exists():
        raise NotFoundError(needs_id, "Recording not found")
    return FileResponse(path, media_type="audio/wav")


@router.delete("/{needs_id}", status_code=204)
def discard_needs(
    needs_id: str, svc: SessionService = Depends(get_service)
) -> None:
    """Drops the pending draft when the Executive chooses "Record again"."""
    svc.discard_needs(needs_id)
