"""Guard engine: the deterministic checklist state machine and submit lock.

🔒 No model calls in this file. It is the single place that decides:
  * which point statuses may change, and how (only Executive speech changes a
    point);
  * when a point counts as understood (only CUSTOMER speech, only for an
    EXPLAINED point);
  * when a wrong promise / form mismatch alert is opened or resolved;
  * whether the case is locked.

Model output arrives here as untrusted input. Every point_id and clause_id is
checked against the parsed approved policy wording; anything unknown is
dropped and noted in the audit log.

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
from app.errors import (
    InvalidTransitionError,
    NotFoundError,
    SubmissionLockedError,
)


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def audit(session: Session, action: str, **details: Any) -> None:
    """Append-only action log (part of the sealed Trust Record)."""
    session.audit_log.append(
        {"at": now_utc().isoformat(), "action": action, **details}
    )


# ------------------------------------------------------------------------------
# Construction
# ------------------------------------------------------------------------------
def initial_points(product: Product) -> list[PointState]:
    """Builds the empty must-explain checklist for a product version.

    Args:
        product: The approved product whose checklist clauses to use.

    Returns:
        One NOT_EXPLAINED point per checklist clause, in policy order.
    """
    return [
        PointState(
            point_id=c.point_id, clause_id=c.clause_id, label=c.short_label
        )
        for c in product.checklist
    ]


# ------------------------------------------------------------------------------
# Lock
# ------------------------------------------------------------------------------
def compute_lock(session: Session) -> LockState:
    """Computes whether the sale may be submitted, and what blocks it.

    Args:
        session: The sale to evaluate.

    Returns:
        The lock state: every point not yet EXPLAINED and every unresolved
        alert is an open item; the lock is closed while any item is open.
    """
    items: list[LockItem] = []
    for p in session.points:
        if p.status != PointStatus.EXPLAINED:
            items.append(
                LockItem(
                    kind="POINT",
                    ref=p.point_id,
                    clause_id=p.clause_id,
                    label=p.label,
                )
            )
    for a in session.alerts:
        if not a.resolved:
            items.append(
                LockItem(
                    kind=a.kind.value,
                    ref=a.id,
                    clause_id=a.clause_id,
                    label=a.message,
                )
            )
    done = sum(1 for p in session.points if p.status == PointStatus.EXPLAINED)
    return LockState(
        locked=bool(items),
        open_items=items,
        done=done,
        total=len(session.points),
    )


def assert_can_submit(session: Session) -> None:
    """Enforces the server-side submission lock.

    Args:
        session: The sale the Executive wants to submit.

    Raises:
        InvalidTransitionError: The sale is not live or consent is missing.
        SubmissionLockedError: Must-explain items or alerts are still open.
    """
    if session.status != SessionStatus.LIVE:
        raise InvalidTransitionError(
            f"Cannot submit a case in status {session.status}"
        )
    if not session.consent_at:
        raise InvalidTransitionError("Recording consent missing")
    lock = compute_lock(session)
    if lock.locked:
        raise SubmissionLockedError(lock)


# ------------------------------------------------------------------------------
# Applying an analysis result
# ------------------------------------------------------------------------------
def _evidence(seg: Segment) -> Evidence:
    return Evidence(
        segment_id=seg.id,
        quote=seg.original,
        english=seg.english,
        offset_ms=seg.offset_ms,
        clip_id=seg.clip_id,
    )


def apply_analysis(
    session: Session,
    product: Product,
    result: AnalysisResult,
    segments: list[Segment],
) -> list[dict[str, Any]]:
    """Apply a validated analysis to the session.

    `segments` are the Segment objects already appended to the transcript, in
    the same order as `result.segments`.

    Returns UI events (e.g. {"kind": "alert", ...}) for the live console to
    toast.
    """
    if session.status != SessionStatus.LIVE:
        # Paused / submitted cases never change state from new audio.
        return []

    events: list[dict[str, Any]] = []
    points_by_id = {p.point_id: p for p in session.points}

    def seg_at(i: int) -> Segment | None:
        return (
            segments[i]
            if 0 <= i < len(segments)
            else (segments[-1] if segments else None)
        )

    # ---- point updates -------------------------------------------------------
    for upd in result.point_updates:
        point = points_by_id.get(upd.point_id)
        seg = seg_at(upd.segment_index)
        if point is None or seg is None:
            audit(
                session,
                "ignored_model_output",
                reason="unknown point_id",
                point_id=upd.point_id,
            )
            continue
        if seg.speaker != Speaker.EXECUTIVE:
            # Rule: only what the Executive says can explain (or mis-explain) a
            # point. A customer asking "paisa wapas milega?" is a question, not
            # a wrong promise.
            continue
        clause = product.point(upd.point_id)
        if clause is None:
            # Unreachable while session.points mirrors product.checklist; kept
            # as a hard guard because model output is untrusted.
            audit(
                session,
                "ignored_model_output",
                reason="point not in product checklist",
                point_id=upd.point_id,
            )
            continue
        if upd.clause_id != clause.clause_id:
            audit(
                session,
                "clause_id_corrected",
                given=upd.clause_id,
                canonical=clause.clause_id,
            )

        point.evidence.append(_evidence(seg))
        point.updated_at = now_utc()

        if upd.status == "SAID_WRONGLY":
            point.status = PointStatus.SAID_WRONGLY
            # Whatever the customer "understood" before was wrong information.
            point.understood, point.understood_evidence = False, None
            already_open = any(
                a.kind == AlertKind.WRONG_PROMISE
                and a.point_id == point.point_id
                and not a.resolved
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
            audit(
                session,
                "point_said_wrongly",
                point_id=point.point_id,
                clause_id=clause.clause_id,
                segment=seg.id,
            )

        else:  # EXPLAINED
            was_wrong = point.status == PointStatus.SAID_WRONGLY
            point.status = PointStatus.EXPLAINED
            if was_wrong:
                point.corrected = True
                for a in session.alerts:
                    if (
                        a.kind == AlertKind.WRONG_PROMISE
                        and a.point_id == point.point_id
                        and not a.resolved
                    ):
                        a.resolved, a.resolution, a.resolved_at = (
                            True,
                            "Corrected",
                            now_utc(),
                        )
                events.append({"kind": "corrected", "point_id": point.point_id})
            events.append({"kind": "tick", "point_id": point.point_id})
            audit(
                session,
                "point_explained",
                point_id=point.point_id,
                clause_id=clause.clause_id,
                segment=seg.id,
            )

    # ---- customer acknowledgements ("haan, samajh gaya") ---------------------
    for ack in result.acknowledgements:
        point = points_by_id.get(ack.point_id)
        seg = seg_at(ack.segment_index)
        if point is None or seg is None:
            audit(
                session,
                "ignored_model_output",
                reason="unknown point_id in acknowledgement",
                point_id=ack.point_id,
            )
            continue
        # Only the customer can say they understood, and only something already
        # explained correctly.
        if (
            seg.speaker != Speaker.CUSTOMER
            or point.status != PointStatus.EXPLAINED
            or point.understood
        ):
            continue
        point.understood, point.understood_evidence = True, _evidence(seg)
        events.append({"kind": "understood", "point_id": point.point_id})
        audit(
            session,
            "customer_understood",
            point_id=point.point_id,
            clause_id=point.clause_id,
            segment=seg.id,
        )

    # ---- disclosures vs proposal form ----------------------------------------
    for d in result.disclosures:
        seg = seg_at(d.segment_index)
        if seg is None or not d.contradicts_form:
            continue
        clause = next(
            (c for c in product.clauses if d.field in c.form_fields), None
        )
        if clause is None or d.field not in session.proposal_form:
            audit(
                session,
                "ignored_model_output",
                reason="unknown form field",
                field=d.field,
            )
            continue
        if any(
            a.kind == AlertKind.FORM_MISMATCH
            and a.field == d.field
            and not a.resolved
            for a in session.alerts
        ):
            continue
        form_value = session.proposal_form[d.field]
        alert = Alert(
            id=_id("al"),
            kind=AlertKind.FORM_MISMATCH,
            point_id=clause.point_id,
            clause_id=clause.clause_id,
            message=(
                f'Form mismatch: heard "{d.spoken_value}", '
                f'form says "{form_value}"'
            ),
            hint=(
                "Confirm with the customer and update "
                f"'{d.field.replace('_', ' ')}' on the proposal form."
            ),
            evidence=_evidence(seg),
            field=d.field,
            form_value=form_value,
            spoken_value=d.spoken_value,
        )
        session.alerts.append(alert)
        events.append({"kind": "alert", "alert_id": alert.id})
        audit(
            session,
            "form_mismatch",
            field=d.field,
            form_value=form_value,
            spoken=d.spoken_value,
            segment=seg.id,
        )

    if result.background and result.background != "unknown":
        session.metrics.background = result.background
    return events


# ------------------------------------------------------------------------------
# Executive actions
# ------------------------------------------------------------------------------
def update_form(
    session: Session, field: str, value: str, by: str = "executive"
) -> list[Alert]:
    """Applies the Executive's correction to the proposal form.

    Any open form-mismatch alert on that field is resolved.

    Args:
        session: The live sale.
        field: Proposal form field to change.
        value: The corrected value.
        by: Who made the change, recorded in the form history.

    Returns:
        The alerts that this change resolved.

    Raises:
        InvalidTransitionError: The sale is not live.
        NotFoundError: The field is not on this proposal form.
    """
    if session.status != SessionStatus.LIVE:
        raise InvalidTransitionError(
            "The proposal form can only be edited while the sale is live"
        )
    if field not in session.proposal_form:
        raise NotFoundError(f"form field {field}")
    old = session.proposal_form[field]
    session.proposal_form[field] = value
    session.form_history.append(
        {
            "at": now_utc().isoformat(),
            "field": field,
            "old": old,
            "new": value,
            "by": by,
        }
    )
    resolved = []
    for a in session.alerts:
        if (
            a.kind == AlertKind.FORM_MISMATCH
            and a.field == field
            and not a.resolved
        ):
            a.resolved, a.resolution, a.resolved_at = (
                True,
                "Form updated",
                now_utc(),
            )
            resolved.append(a)
    audit(session, "form_updated", field=field, old=old, new=value)
    return resolved


def set_focus(session: Session, point_id: str | None) -> None:
    """Which point the Executive is explaining now.

    Only a hint for the analyzer; changes no status.

    Args:
        session: The live sale.
        point_id: The point being explained, or None to clear the focus.

    Raises:
        InvalidTransitionError: The sale is not live.
        NotFoundError: The point is not on this sale's checklist.
    """
    if session.status != SessionStatus.LIVE:
        raise InvalidTransitionError(
            "Focus can only change while the sale is live"
        )
    if point_id is not None and session.point(point_id) is None:
        raise NotFoundError(f"point {point_id}")
    if session.focus_point_id != point_id:
        session.focus_point_id = point_id
        audit(session, "focus_point", point_id=point_id)


def pause(session: Session) -> None:
    """Pauses a live sale; new audio no longer changes its state.

    Raises:
        InvalidTransitionError: The sale is not live.
    """
    if session.status != SessionStatus.LIVE:
        raise InvalidTransitionError("Only a live sale can be paused")
    session.status = SessionStatus.PAUSED
    audit(session, "paused")


def resume(session: Session) -> None:
    """Resumes a paused sale.

    Raises:
        InvalidTransitionError: The sale is not paused.
    """
    if session.status != SessionStatus.PAUSED:
        raise InvalidTransitionError("Only a paused sale can be resumed")
    session.status = SessionStatus.LIVE
    audit(session, "resumed")
