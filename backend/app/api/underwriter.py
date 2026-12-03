"""Underwriting queue, telemetry strip and insights endpoints.

The queue is the left rail of wireframe B; telemetry feeds the latency / cost
strip; insights answers plain-language questions over aggregated stats.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_service
from app.core import trust
from app.core.guard import compute_lock
from app.core.metrics import latency_summary
from app.core.policy_kb import get_product
from app.domain.models import Metrics, SessionStatus, UnderwriterDecision
from app.services.insights_service import build_stats
from app.services.session_service import SessionService

router = APIRouter(prefix="/api", tags=["underwriter"])

_STATUS_LABEL = {
    SessionStatus.SUBMITTED: "Awaiting customer",
    SessionStatus.CALLBACK_OPEN: "Question raised",
    SessionStatus.CONFIRMED: "Confirmed",
}


@router.get("/underwriter/queue")
def queue(svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    """Lists every case for the underwriter, grouped for review."""
    rows = []
    for s in svc.repo.list(limit=10_000):
        lock = compute_lock(s)
        if s.status in (SessionStatus.LIVE, SessionStatus.PAUSED):
            label = f"{s.status.value.title()} · {len(lock.open_items)} open"
        else:
            label = _STATUS_LABEL[s.status]
        if s.decision != UnderwriterDecision.PENDING:
            group = "decided"
        elif s.status in (SessionStatus.LIVE, SessionStatus.PAUSED):
            group = "in_sale"
        else:
            group = "to_review"
        rows.append(
            {
                "session_id": s.id,
                "case_no": s.case_no,
                "group": group,
                "created_at": s.created_at,
                "updated_at": s.audit_log[-1]["at"]
                if s.audit_log
                else s.created_at,
                "decision_note": s.decision_note,
                "customer": s.customer.name,
                "language": s.customer.speech_style,
                "points": f"{lock.done}/{lock.total}",
                "status": s.status.value,
                "decision": s.decision.value,
                "label": label,
                "fast_track": trust.fast_track_eligible(s),
                "product": get_product(s.product_id).product_name,
            }
        )
    return {
        "rows": rows,
        "fast_track_count": sum(r["fast_track"] for r in rows),
    }


@router.get("/telemetry")
def telemetry(svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    """Returns latency and cost across all sessions (the demo strip)."""
    agg = Metrics()
    background = "unknown"
    for s in svc.repo.list():
        agg.latencies_ms += s.metrics.latencies_ms
        agg.assistant_latencies_ms += s.metrics.assistant_latencies_ms
        agg.cost_inr += s.metrics.cost_inr
        if s.metrics.background != "unknown" and background == "unknown":
            background = s.metrics.background
    return {
        "latency": latency_summary(agg),
        "cost_inr": round(agg.cost_inr, 2),
        "background": background,
    }


class InsightQuery(BaseModel):
    """A plain-language insights question."""

    question: str = Field(min_length=3, max_length=500)


@router.get("/insights/stats")
def insight_stats(svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    """Returns the aggregated statistics the insights model sees."""
    return build_stats(svc.repo.list())


@router.post("/insights/query")
async def insight_query(
    body: InsightQuery, svc: SessionService = Depends(get_service)
) -> dict[str, Any]:
    """Answers a manager's question over aggregated stats.

    Raises:
        ProviderError: The AI could not answer (502).
    """
    stats = build_stats(svc.repo.list())
    ans = await svc.provider.insights.answer(body.question, stats)
    return {
        "question": body.question,
        **ans.model_dump(exclude={"usage"}),
        "provider": svc.provider.name,
    }
