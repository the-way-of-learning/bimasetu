"""
Guard engine — the deterministic checklist state machine and the SUBMISSION LOCK.

🔒 No model calls in this file. It is the single place that decides:
  * which point statuses may change, and how (only Executive speech changes a point);
  * when a point counts as understood (only CUSTOMER speech, only for an EXPLAINED point);
  * when a wrong promise / form mismatch alert is opened or resolved;
  * whether the case is locked.

Model output arrives here as untrusted input. Every point_id and clause_id is checked against
the parsed approved policy wording; anything unknown is dropped and noted in the audit log.

Lock rule (enforced on the server by `assert_can_submit`):
    unlocked  <=>  every mandatory point is EXPLAINED
                   AND no open WRONG_PROMISE alert
                   AND no open FORM_MISMATCH alert
"""

from __future__ import annotations

import uuid
from typing import Any

from app.ai.base import AnalysisResult
from app.domain.models import (
    Alert,
    AlertKind,
    Evidence,
    LockItem,
    LockState,
    PointState,
    PointStatus,
    Product,
    Segment,
    Session,
    SessionStatus,
    Speaker,
    now_utc,
)


class LockedError(Exception):
    """Raised when a submission is attempted while the lock is closed."""

    def __init__(self, lock: LockState):
        super().__init__(f"Submission locked: {len(lock.open_items)} open item(s)")
        self.lock = lock


class InvalidTransition(Exception):
    """Raised when an action is not allowed in the session's current status."""


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def audit(session: Session, action: str, **details: Any) -> None:
    """Append-only action log (part of the sealed Trust Record)."""
    session.audit_log.append({"at": now_utc().isoformat(), "action": action, **details})


# --------------------------------------------------------------------------------------
# Construction
# --------------------------------------------------------------------------------------
def initial_points(product: Product) -> list[PointState]:
    return [PointState(point_id=c.point_id, clause_id=c.clause_id, label=c.short_label) for c in product.checklist]


# --------------------------------------------------------------------------------------
# Lock
# --------------------------------------------------------------------------------------
def compute_lock(session: Session) -> LockState:
    items: list[LockItem] = []
    for p in session.points:
        if p.status != PointStatus.EXPLAINED:
            items.append(LockItem(kind="POINT", ref=p.point_id, clause_id=p.clause_id, label=p.label))
    for a in session.alerts:
        if not a.resolved:
            items.append(LockItem(kind=a.kind.value, ref=a.id, clause_id=a.clause_id, label=a.message))
    done = sum(1 for p in session.points if p.status == PointStatus.EXPLAINED)
    return LockState(locked=bool(items), open_items=items, done=done, total=len(session.points))


def assert_can_submit(session: Session) -> None:
    if session.status != SessionStatus.LIVE:
        raise InvalidTransition(f"Cannot submit a case in status {session.status}")
    if not session.consent_at:
        raise InvalidTransition("Recording consent missing")
    lock = compute_lock(session)
    if lock.locked:
        raise LockedError(lock)


# --------------------------------------------------------------------------------------
# Applying an analysis result
# --------------------------------------------------------------------------------------
def _evidence(seg: Segment) -> Evidence:
    return Evidence(
        segment_id=seg.id, quote=seg.original, english=seg.english, offset_ms=seg.offset_ms, clip_id=seg.clip_id
    )


def apply_analysis(
    session: Session, product: Product, result: AnalysisResult, segments: list[Segment]
) -> list[dict[str, Any]]:
    """
    Apply a validated analysis to the session. `segments` are the Segment objects already
    appended to the transcript, in the same order as `result.segments`.

    Returns UI events (e.g. {"kind": "alert", ...}) for the live console to toast.
    """
    if session.status != SessionStatus.LIVE:
        # Paused / submitted cases never change state from new audio.
        return []

    events: list[dict[str, Any]] = []
    points_by_id = {p.point_id: p for p in session.points}

    def seg_at(i: int) -> Segment | None:
        return segments[i] if 0 <= i < len(segments) else (segments[-1] if segments else None)

    # ---- point updates --------------------------------------------------------------
    for upd in result.point_updates:
        point = points_by_id.get(upd.point_id)
        seg = seg_at(upd.segment_index)
        if point is None or seg is None:
            audit(session, "ignored_model_output", reason="unknown point_id", point_id=upd.point_id)
            continue
        if seg.speaker != Speaker.EXECUTIVE:
            # Rule: only what the Executive says can explain (or mis-explain) a point.
            # A customer asking "paisa wapas milega?" is a question, not a wrong promise.
            continue
        clause = product.point(upd.point_id)
        assert clause is not None
        if upd.clause_id != clause.clause_id:
            audit(session, "clause_id_corrected", given=upd.clause_id, canonical=clause.clause_id)

        point.evidence.append(_evidence(seg))
        point.updated_at = now_utc()

        if upd.status == "SAID_WRONGLY":
            point.status = PointStatus.SAID_WRONGLY
            # Whatever the customer "understood" before was wrong information.
            point.understood, point.understood_evidence = False, None
            already_open = any(
                a.kind == AlertKind.WRONG_PROMISE and a.point_id == point.point_id and not a.resolved
                for a in session.alerts
            )
            if not already_open:
                alert = Alert(
                    id=_id("al"),
                    kind=AlertKind.WRONG_PROMISE,
                    point_id=point.point_id,
                    clause_id=clause.clause_id,
                    message=f"Said wrongly: {clause.short_label.lower()}",
                    hint=clause.rule,
                    evidence=_evidence(seg),
                )
                session.alerts.append(alert)
                events.append({"kind": "alert", "alert_id": alert.id})
            audit(session, "point_said_wrongly", point_id=point.point_id, clause_id=clause.clause_id, segment=seg.id)

        else:  # EXPLAINED
            was_wrong = point.status == PointStatus.SAID_WRONGLY
            point.status = PointStatus.EXPLAINED
            if was_wrong:
                point.corrected = True
                for a in session.alerts:
                    if a.kind == AlertKind.WRONG_PROMISE and a.point_id == point.point_id and not a.resolved:
                        a.resolved, a.resolution, a.resolved_at = True, "Corrected", now_utc()
                events.append({"kind": "corrected", "point_id": point.point_id})
            events.append({"kind": "tick", "point_id": point.point_id})
            audit(session, "point_explained", point_id=point.point_id, clause_id=clause.clause_id, segment=seg.id)

    # ---- customer acknowledgements ("haan, samajh gaya") ----------------------------
    for ack in result.acknowledgements:
        point = points_by_id.get(ack.point_id)
        seg = seg_at(ack.segment_index)
        if point is None or seg is None:
            audit(session, "ignored_model_output", reason="unknown point_id in acknowledgement", point_id=ack.point_id)
            continue
        # Only the customer can say they understood, and only something already explained correctly.
        if seg.speaker != Speaker.CUSTOMER or point.status != PointStatus.EXPLAINED or point.understood:
            continue
        point.understood, point.understood_evidence = True, _evidence(seg)
        events.append({"kind": "understood", "point_id": point.point_id})
        audit(session, "customer_understood", point_id=point.point_id, clause_id=point.clause_id, segment=seg.id)

    # ---- disclosures vs proposal form ----------------------------------------------
    for d in result.disclosures:
        seg = seg_at(d.segment_index)
        if seg is None or not d.contradicts_form:
            continue
        clause = next((c for c in product.clauses if d.field in c.form_fields), None)
        if clause is None or d.field not in session.proposal_form:
            audit(session, "ignored_model_output", reason="unknown form field", field=d.field)
            continue
        if any(a.kind == AlertKind.FORM_MISMATCH and a.field == d.field and not a.resolved for a in session.alerts):
            continue
        form_value = session.proposal_form[d.field]
        alert = Alert(
            id=_id("al"),
            kind=AlertKind.FORM_MISMATCH,
            point_id=clause.point_id,
            clause_id=clause.clause_id,
            message=f'Form mismatch: heard "{d.spoken_value}", form says "{form_value}"',
            hint=f"Confirm with the customer and update '{d.field.replace('_', ' ')}' on the proposal form.",
            evidence=_evidence(seg),
            field=d.field,
            form_value=form_value,
            spoken_value=d.spoken_value,
        )
        session.alerts.append(alert)
        events.append({"kind": "alert", "alert_id": alert.id})
        audit(session, "form_mismatch", field=d.field, form_value=form_value, spoken=d.spoken_value, segment=seg.id)

    if result.background and result.background != "unknown":
        session.metrics.background = result.background
    return events


# --------------------------------------------------------------------------------------
# Executive actions
# --------------------------------------------------------------------------------------
def update_form(session: Session, field: str, value: str, by: str = "executive") -> list[Alert]:
    """Executive corrects the proposal form; resolves open mismatches on that field."""
    if session.status != SessionStatus.LIVE:
        raise InvalidTransition("The proposal form can only be edited while the sale is live")
    if field not in session.proposal_form:
        raise KeyError(field)
    old = session.proposal_form[field]
    session.proposal_form[field] = value
    session.form_history.append({"at": now_utc().isoformat(), "field": field, "old": old, "new": value, "by": by})
    resolved = []
    for a in session.alerts:
        if a.kind == AlertKind.FORM_MISMATCH and a.field == field and not a.resolved:
            a.resolved, a.resolution, a.resolved_at = True, "Form updated", now_utc()
            resolved.append(a)
    audit(session, "form_updated", field=field, old=old, new=value)
    return resolved


def set_focus(session: Session, point_id: str | None) -> None:
    """Which point the Executive is explaining now. Only a hint for the analyzer; changes no status."""
    if session.status != SessionStatus.LIVE:
        raise InvalidTransition("Focus can only change while the sale is live")
    if point_id is not None and session.point(point_id) is None:
        raise KeyError(point_id)
    if session.focus_point_id != point_id:
        session.focus_point_id = point_id
        audit(session, "focus_point", point_id=point_id)


def pause(session: Session) -> None:
    if session.status != SessionStatus.LIVE:
        raise InvalidTransition("Only a live sale can be paused")
    session.status = SessionStatus.PAUSED
    audit(session, "paused")


def resume(session: Session) -> None:
    if session.status != SessionStatus.PAUSED:
        raise InvalidTransition("Only a paused sale can be resumed")
    session.status = SessionStatus.LIVE
    audit(session, "resumed")
