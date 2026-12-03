"""Executive-side REST API for a sale.

Create a sale, the recent-sales list (paged) and delete-draft, feed typed
utterances, fix the form, pause/resume, submit (server lock), plus the
underwriter report, decision, callback resolution and audio clips.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.deps import get_service
from app.core import trust
from app.core.guard import compute_lock
from app.core.policy_kb import get_product
from app.domain.models import (
    Party,
    Session,
    SessionStatus,
    Speaker,
    UnderwriterDecision,
)
from app.errors import NotFoundError
from app.services.session_service import SessionService

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


class CreateSession(BaseModel):
    """Request body for starting a sale."""

    product_id: str
    consent: bool = Field(description="Customer agreed to recording. Required.")
    scenario_id: str | None = None
    executive: Party | None = None
    customer: Party | None = None
    proposal_form: dict[str, str] | None = None
    needs_id: str | None = Field(
        default=None,
        description="Pending needs recording from POST /api/needs",
    )
    selection_reason: str | None = Field(default=None, max_length=500)


class Utterance(BaseModel):
    """A typed or scripted line (demo control)."""

    speaker: Speaker
    text: str = Field(min_length=1, max_length=2000)


class FormUpdate(BaseModel):
    """A proposal form correction."""

    field: str
    value: str = Field(max_length=500)


class Decision(BaseModel):
    """The underwriter's decision and optional note."""

    decision: UnderwriterDecision
    note: str | None = None


class CallbackAnswer(BaseModel):
    """The answer to a customer's callback question."""

    answer: str = Field(min_length=1, max_length=2000)


@router.post("")
async def create(
    body: CreateSession, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Starts a sale (consent required) and returns its first snapshot."""
    s = await svc.create(
        **{name: getattr(body, name) for name in CreateSession.model_fields}
    )
    return svc.snapshot(s)


@router.get("")
def list_sessions(
    svc: SessionService = Depends(get_service),
) -> list[dict[str, Any]]:
    """Returns snapshots of the most recent sales."""
    return [svc.snapshot(s) for s in svc.repo.list()]


# Recent-sales groups on the New-sale screen.
_GROUPS: dict[str, tuple[SessionStatus, ...]] = {
    "in_progress": (SessionStatus.LIVE, SessionStatus.PAUSED),
    "with_customer": (SessionStatus.SUBMITTED, SessionStatus.CALLBACK_OPEN),
    "done": (SessionStatus.CONFIRMED,),
}


def _recent_row(s: Session) -> dict[str, Any]:
    """Returns one row of the recent-sales list."""
    lock = compute_lock(s)
    return {
        "session_id": s.id,
        "case_no": s.case_no,
        "created_at": s.created_at,
        "customer": s.customer.name,
        "phone": s.customer.phone,
        "product": get_product(s.product_id).product_name,
        "status": s.status.value,
        "decision": s.decision.value,
        "points": f"{lock.done}/{lock.total}",
        "submitted": s.submitted_at is not None,
        "has_needs": s.needs is not None,
        "deletable": s.status in _GROUPS["in_progress"],
    }


@router.get("/recent")
def recent(
    group: str = Query("all", pattern="^(all|in_progress|with_customer|done)$"),
    q: str = Query("", max_length=80),
    offset: int = Query(0, ge=0),
    limit: int = Query(6, ge=1, le=50),
    svc: SessionService = Depends(get_service),
) -> dict[str, Any]:
    """Lists recent sales, newest first, one page at a time.

    Filtered by group and by a name / case / phone search.
    """
    every = svc.repo.list(limit=10_000)
    needle = q.strip().lower()
    if needle:
        every = [
            s
            for s in every
            if needle
            in f"{s.case_no} {s.customer.name} {s.customer.phone}".lower()
        ]
    counts = {
        "all": len(every),
        **{g: sum(s.status in st for s in every) for g, st in _GROUPS.items()},
    }
    rows = (
        every
        if group == "all"
        else [s for s in every if s.status in _GROUPS[group]]
    )
    return {
        "items": [_recent_row(s) for s in rows[offset : offset + limit]],
        "total": len(rows),
        "counts": counts,
    }


@router.get("/{session_id}")
def get_session(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Returns a sale's current snapshot."""
    return svc.snapshot(svc.get(session_id))


@router.delete("/{session_id}", status_code=204)
async def delete_session(
    session_id: str, svc: SessionService = Depends(get_service)
) -> None:
    """Deletes an unfinished (LIVE / PAUSED) sale with all its clips.

    Submitted sales: 409.
    """
    await svc.delete(session_id)


@router.post("/{session_id}/utterances")
async def add_utterance(
    session_id: str, body: Utterance, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Analyses a typed line through the same pipeline as audio."""
    return await svc.analyze_text(session_id, body.speaker, body.text)


@router.patch("/{session_id}/form")
async def update_form(
    session_id: str,
    body: FormUpdate,
    svc: SessionService = Depends(get_service),
) -> dict[str, Any]:
    """Corrects a proposal form field; resolves matching mismatches."""
    return await svc.update_form(session_id, body.field, body.value)


@router.post("/{session_id}/pause")
async def pause(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Pauses a live sale."""
    return await svc.pause(session_id)


@router.post("/{session_id}/resume")
async def resume(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Resumes a paused sale."""
    return await svc.resume(session_id)


@router.post("/{session_id}/submit")
async def submit(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Submits the sale to underwriting.

    Returns 423 Locked with the open items if anything is still unexplained
    or unresolved.
    """
    return await svc.submit(session_id)


@router.get("/{session_id}/report")
def report(
    session_id: str, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Returns the underwriter's Disclosure Report."""
    s = svc.get(session_id)
    return trust.underwriter_report(s, get_product(s.product_id))


@router.post("/{session_id}/decision")
async def decide(
    session_id: str, body: Decision, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Records the underwriter's decision."""
    return await svc.decide(session_id, body.decision, body.note)


@router.post("/{session_id}/callbacks/{callback_id}/resolve")
async def resolve_callback(
    session_id: str,
    callback_id: str,
    body: CallbackAnswer,
    svc: SessionService = Depends(get_service),
) -> dict[str, Any]:
    """Answers a customer's callback question."""
    return await svc.resolve_callback(session_id, callback_id, body.answer)


@router.get("/{session_id}/clips/{clip_id}")
def clip(
    session_id: str, clip_id: str, svc: SessionService = Depends(get_service)
) -> FileResponse:
    """Streams one clip: an utterance or the customer's voice note.

    Utterance clips are the Executive's own voice.
    """
    path = svc.recordings.clip_path(svc.get(session_id), clip_id)
    if not path.exists():
        raise NotFoundError(clip_id, "Clip not found")
    return FileResponse(path, media_type="audio/wav")


@router.get("/{session_id}/conversation.wav")
def conversation(
    session_id: str, svc: SessionService = Depends(get_service)
) -> FileResponse:
    """Streams the full recorded conversation (the true record)."""
    path = svc.recordings.conversation_path(svc.get(session_id))
    if not path.exists():
        raise NotFoundError(session_id, "No conversation recorded yet")
    return FileResponse(path, media_type="audio/wav")
