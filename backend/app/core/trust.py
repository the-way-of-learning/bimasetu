"""Reports and the Trust Record. Deterministic — no model calls.

* underwriter_report()  English Disclosure Report for the underwriter (wireframe B)
* customer_summary()    Plain-language summary in the customer's language, built from the
APPROVED per-clause summaries in the policy file (wireframe C).
Each line links to the Executive's own voice clip — never an AI voice.
* seal()                One SHA-256 fingerprint over a canonical JSON payload.
The customer and the insurer receive the identical record.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.guard import compute_lock
from app.core.metrics import latency_summary
from app.core.policy_kb import NEED_TYPES, need_type
from app.domain.models import (
    AlertKind,
    PointStatus,
    Product,
    Session,
    SessionStatus,
    TrustRecord,
    now_utc,
)

# Fixed UI strings for the customer page, per language. Approved wording only.
CUSTOMER_STRINGS: dict[str, dict[str, str]] = {
    "hi": {
        "greeting": "नमस्ते {customer} जी, {executive} जी ने आपको ये बातें समझाईं:",
        "question": "क्या ये सब सही है?",
        "yes": "हाँ, सब सही है",
        "ask": "मुझे सवाल पूछना है",
        "declared": "{value}: फ़ॉर्म में दर्ज",
        "sealed": "Trust Record सील हो गया",
        "callback": "आपका सवाल भेज दिया गया है। जारी होने से पहले कंपनी आपको कॉल करेगी।",
    },
    "ta": {
        "greeting": "வணக்கம் {customer}, {executive} உங்களுக்கு இவற்றை விளக்கினார்:",
        "question": "இவை எல்லாம் சரியா?",
        "yes": "ஆம், எல்லாம் சரி",
        "ask": "எனக்கு கேள்வி உள்ளது",
        "declared": "{value}: படிவத்தில் பதிவு செய்யப்பட்டது",
        "sealed": "Trust Record முத்திரையிடப்பட்டது",
        "callback": "உங்கள் கேள்வி அனுப்பப்பட்டது. பாலிசி வழங்கும் முன் நிறுவனம் உங்களை அழைக்கும்.",
    },
    "en": {
        "greeting": "Hello {customer}, {executive} explained these points to you:",
        "question": "Is all of this correct?",
        "yes": "Yes, all correct",
        "ask": "I have a question",
        "declared": "{value}: recorded in your form",
        "sealed": "Trust Record sealed",
        "callback": "Your question has been sent. The insurer will call you before the policy is issued.",
    },
}

# Voice-confirmation step + policy overview on the customer page.
CUSTOMER_STRINGS_VOICE: dict[str, dict[str, str]] = {
    "hi": {
        "overview_title": "आपकी पॉलिसी के बारे में",
        "say_prompt": "अगर सब सही है, तो रिकॉर्ड बटन दबाकर अपनी आवाज़ में बोलिए: “हाँ, मुझे सब समझ आ गया, सब सही है।”",
        "record": "आवाज़ में पुष्टि रिकॉर्ड करें",
        "stop": "रोकें",
        "send": "पुष्टि भेजें",
        "rerecord": "फिर से रिकॉर्ड करें",
        "tap_confirm": "माइक नहीं चल रहा? टैप करके पुष्टि करें",
        "voice_note": "आवाज़ में पुष्टि",
    },
    "ta": {
        "overview_title": "உங்கள் பாலிசி பற்றி",
        "say_prompt": "எல்லாம் சரி என்றால், ரெக்கார்ட் பொத்தானை அழுத்தி உங்கள் குரலில் சொல்லுங்கள்: “ஆம், எனக்கு எல்லாம் புரிந்தது, எல்லாம் சரி.”",
        "record": "குரலில் உறுதிப்படுத்தலைப் பதிவு செய்யுங்கள்",
        "stop": "நிறுத்து",
        "send": "உறுதிப்படுத்தலை அனுப்பு",
        "rerecord": "மீண்டும் பதிவு செய்",
        "tap_confirm": "மைக் வேலை செய்யவில்லையா? தட்டி உறுதிப்படுத்துங்கள்",
        "voice_note": "குரல் உறுதிப்படுத்தல்",
    },
    "en": {
        "overview_title": "About your policy",
        "say_prompt": (
            "If everything is correct, press record and say in your own voice: "
            "“Yes, I understood everything, it is all correct.”"
        ),
        "record": "Record your confirmation",
        "stop": "Stop",
        "send": "Send confirmation",
        "rerecord": "Record again",
        "tap_confirm": "Mic not working? Tap to confirm",
        "voice_note": "Voice confirmation",
    },
}
for _lang, _extra in CUSTOMER_STRINGS_VOICE.items():
    CUSTOMER_STRINGS[_lang].update(_extra)


def _mmss(ms: int) -> str:
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"


def first_name(name: str) -> str:
    """Returns the first word of a name (or the name itself if empty)."""
    return name.split()[0] if name else name


# ------------------------------------------------------------------------------
# Underwriter report
# ------------------------------------------------------------------------------
def fast_track_eligible(session: Session) -> bool:
    """Returns True for a clean case the underwriter can fast-track.

    Clean means: lock released, customer confirmed, no open callback and no
    open requirement.
    """
    return (
        not compute_lock(session).locked
        and session.status == SessionStatus.CONFIRMED
        and all(cb.resolved_at for cb in session.callbacks)
    )


def underwriter_report(session: Session, product: Product) -> dict[str, Any]:
    """Builds the English Disclosure Report for the underwriter (screen B).

    Args:
        session: The sale.
        product: The exact product version that was sold.

    Returns:
        Point-by-point checks with evidence, alerts, form changes, needs,
        confirmation, recording and metrics, as JSON-ready data.
    """
    lock = compute_lock(session)
    rows = []
    for p in session.points:
        clause = product.point(p.point_id)
        final = next((e for e in reversed(p.evidence)), None)
        wrong = next(
            (
                a.evidence
                for a in session.alerts
                if a.kind == AlertKind.WRONG_PROMISE
                and a.point_id == p.point_id
            ),
            None,
        )
        rows.append(
            {
                "point_id": p.point_id,
                "label": p.label,
                "clause_id": p.clause_id,
                "clause_title": clause.title if clause else "",
                "status": p.status.value,
                "corrected": p.corrected,
                "acknowledged": p.acknowledged,
                "understood": p.understood,
                "at": _mmss(final.offset_ms) if final else None,
                "quote": final.quote if final else None,
                "english": final.english if final else None,
                "clip_id": final.clip_id if final else None,
                "wrong_quote": wrong.quote if wrong and p.corrected else None,
                "wrong_english": wrong.english
                if wrong and p.corrected
                else None,
            }
        )
    mismatches = [
        {
            "field": a.field,
            "clause_id": a.clause_id,
            "form_value": a.form_value,
            "spoken_value": a.spoken_value,
            "quote": a.evidence.quote if a.evidence else None,
            "english": a.evidence.english if a.evidence else None,
            "at": _mmss(a.evidence.offset_ms) if a.evidence else None,
            "resolved": a.resolved,
            "resolution": a.resolution,
            "current_form_value": session.proposal_form.get(a.field or "", ""),
        }
        for a in session.alerts
        if a.kind == AlertKind.FORM_MISMATCH
    ]
    duration_ms = session.transcript[-1].offset_ms if session.transcript else 0
    confirmation = session.confirmations[-1] if session.confirmations else None
    return {
        "case_no": session.case_no,
        "session_id": session.id,
        "product": {
            "id": product.product_id,
            "name": product.product_name,
            "version": product.version,
            "headline": product.headline,
            "insurer": product.insurer_name,
        },
        "customer": session.customer.model_dump(),
        "executive": session.executive.model_dump(),
        "consent_at": session.consent_at,
        "duration": _mmss(duration_ms),
        "status": session.status.value,
        "decision": session.decision.value,
        "decision_note": session.decision_note,
        "points_done": lock.done,
        "points_total": lock.total,
        "corrections": sum(1 for p in session.points if p.corrected),
        "mismatches_fixed": sum(1 for m in mismatches if m["resolved"]),
        "locked": lock.locked,
        "rows": rows,
        "mismatches": mismatches,
        "proposal_form": session.proposal_form,
        "form_history": session.form_history,
        "confirmation": confirmation.model_dump() if confirmation else None,
        "callbacks": [cb.model_dump() for cb in session.callbacks],
        "latency": latency_summary(session.metrics),
        "cost_inr": round(session.metrics.cost_inr, 2),
        "background": session.metrics.background,
        "fast_track": fast_track_eligible(session),
        "trust_record": session.trust_record.model_dump()
        if session.trust_record
        else None,
        "recording": {
            "folder": session.recording_folder,
            "duration": _mmss(session.recording_ms),
            "sha256": session.recording_sha256,
        },
        "customer_voice": next(
            (
                c.model_dump(mode="json")
                for c in reversed(session.confirmations)
                if c.mode == "voice"
            ),
            None,
        ),
        "needs": needs_view(session, product),
        "selection_reason": session.selection_reason,
        "english_summary": english_summary(
            session, product, lock.done, lock.total
        ),
        "checks": checks(session, lock.locked, product),
    }


def needs_view(session: Session, product: Product) -> dict[str, Any] | None:
    """What the customer asked for before the policy was chosen, and whether the choice fits."""
    n = session.needs
    if not n:
        return None
    return {
        **n.model_dump(mode="json"),
        "looking_for_labels": [
            NEED_TYPES[k] for k in n.looking_for if k in NEED_TYPES
        ],
        "product_need": need_type(product),
        "product_need_label": NEED_TYPES.get(need_type(product), "Other"),
        # Deterministic set lookup; None when the customer named no type (nothing to compare).
        "matches": need_type(product) in n.looking_for
        if n.looking_for
        else None,
    }


def english_summary(
    session: Session, product: Product, done: int, total: int
) -> str:
    """Plain-English narrative of the sale for the underwriter. Built from facts, not generated."""
    ex, cu = session.executive.name, session.customer.name
    parts: list[str] = []
    if session.needs:
        asked = ", ".join(
            NEED_TYPES[k].lower()
            for k in session.needs.looking_for
            if k in NEED_TYPES
        )
        parts.append(
            f"Before a policy was chosen, {cu} was recorded saying what they need"
            f"{f' ({asked})' if asked else ''}; {ex} then chose {product.product_name}"
            f"{f' because: {session.selection_reason}' if session.selection_reason else ''}."
        )
    parts += [
        f"{ex} explained {done} of {total} must-explain points of {product.product_name} "
        f"to {cu} ({session.customer.city or 'location not given'}) in {session.customer.speech_style}"
        f"{f', over {_mmss(session.recording_ms)} min of recorded conversation' if session.recording_ms else ''}."
    ]
    corrected = [p for p in session.points if p.corrected]
    if corrected:
        items = ", ".join(
            f"{p.label.lower()} ({p.clause_id})" for p in corrected
        )
        parts.append(
            f"{len(corrected)} wrong statement(s) were made and corrected on the spot: {items}."
        )
    else:
        parts.append("No wrong statements were detected.")
    mism = [a for a in session.alerts if a.kind == AlertKind.FORM_MISMATCH]
    for a in mism:
        state = (
            "the proposal form was updated"
            if a.resolved
            else "the form is NOT yet updated"
        )
        parts.append(
            f'The customer disclosed "{a.spoken_value}" ({a.field.replace("_", " ") if a.field else ""}), '
            f'which the form recorded as "{a.form_value}"; {state}.'
        )
    if not mism:
        parts.append(
            "Spoken health and habit details matched the proposal form."
        )
    voice = next(
        (c for c in reversed(session.confirmations) if c.confirmed), None
    )
    if voice and voice.mode == "voice":
        parts.append(
            f'The customer confirmed the summary in their own voice on {voice.channel}: "{voice.transcript}" '
            f"(English: {voice.english})."
        )
    elif voice:
        parts.append(
            f"The customer confirmed the summary on {voice.channel} by tap (no voice note)."
        )
    elif session.submitted_at:
        parts.append("Customer confirmation is pending.")
    open_cb = [c for c in session.callbacks if not c.resolved_at]
    if open_cb:
        parts.append(
            f"{len(open_cb)} customer question(s) await an Executive callback."
        )
    return " ".join(parts)


def checks(
    session: Session, locked: bool, product: Product | None = None
) -> list[dict[str, Any]]:
    """The underwriter's checklist of hard facts, each true/false."""
    voice = next(
        (c for c in reversed(session.confirmations) if c.confirmed), None
    )
    wrong_open = any(
        a.kind == AlertKind.WRONG_PROMISE and not a.resolved
        for a in session.alerts
    )
    mism_open = any(
        a.kind == AlertKind.FORM_MISMATCH and not a.resolved
        for a in session.alerts
    )
    needs_checks: list[dict[str, Any]] = [
        {
            "label": "Customer's needs recorded before the policy was chosen",
            "ok": session.needs is not None,
        }
    ]
    if session.needs and session.needs.looking_for and product:
        needs_checks.append(
            {
                "label": "Chosen policy type matches what the customer asked for",
                "ok": need_type(product) in session.needs.looking_for,
            }
        )
    return [
        *needs_checks,
        {"label": "Recording consent captured", "ok": bool(session.consent_at)},
        {
            "label": "Every must-explain point explained",
            "ok": all(
                p.status == PointStatus.EXPLAINED for p in session.points
            ),
        },
        {"label": "Wrong statements corrected", "ok": not wrong_open},
        {
            "label": "Spoken disclosures match the proposal form",
            "ok": not mism_open,
        },
        {"label": "Submission lock released on the server", "ok": not locked},
        {
            "label": "Conversation recording saved",
            "ok": bool(session.recording_sha256),
        },
        {
            "label": "Customer confirmed in their own voice",
            "ok": bool(voice and voice.mode == "voice"),
        },
        {
            "label": "No open customer questions",
            "ok": all(c.resolved_at for c in session.callbacks),
        },
        {
            "label": "Trust Record sealed",
            "ok": session.trust_record is not None,
        },
    ]


# ------------------------------------------------------------------------------
# Customer summary
# ------------------------------------------------------------------------------
def customer_summary(
    session: Session, product: Product, lang: str | None = None
) -> dict[str, Any]:
    """Builds the customer's policy summary in their language (screen C).

    Args:
        session: The sale.
        product: The exact product version that was sold.
        lang: Language code; defaults to the customer's, else English.

    Returns:
        Approved overview lines, per-point summaries with the Executive's
        voice clips, and the UI strings for that language.
    """
    lang = lang or session.customer.language
    if lang not in CUSTOMER_STRINGS:
        lang = "en"
    strings = CUSTOMER_STRINGS[lang]
    items = []
    for p in session.points:
        clause = product.point(p.point_id)
        if not clause:
            continue
        explained = (
            next((e for e in reversed(p.evidence)), None)
            if p.status == PointStatus.EXPLAINED
            else None
        )
        items.append(
            {
                "point_id": p.point_id,
                "clause_id": p.clause_id,
                "text": clause.summaries.get(lang)
                or clause.summaries.get("en")
                or clause.short_label,
                # The Executive's own recorded voice explaining this point (None for typed demo input)
                "clip_id": explained.clip_id if explained else None,
                "acknowledged": p.acknowledged,
            }
        )
    for a in session.alerts:
        if a.kind == AlertKind.FORM_MISMATCH and a.resolved:
            items.append(
                {
                    "point_id": a.point_id,
                    "clause_id": a.clause_id,
                    "text": strings["declared"].format(value=a.spoken_value),
                    "clip_id": a.evidence.clip_id if a.evidence else None,
                    "acknowledged": False,
                }
            )
    return {
        "lang": lang,
        "available_langs": sorted({session.customer.language, "en"}),
        "insurer": product.insurer_name,
        "product_name": product.product_name,
        "case_no": session.case_no,
        "overview": product.overview.get(lang)
        or product.overview.get("en", []),
        "greeting": strings["greeting"].format(
            customer=first_name(session.customer.name),
            executive=first_name(session.executive.name),
        ),
        "items": items,
        "strings": strings,
        "status": session.status.value,
        "callbacks": [cb.model_dump() for cb in session.callbacks],
        "confirmations": [c.model_dump() for c in session.confirmations],
        "trust_record": {
            "sha256": session.trust_record.sha256,
            "sealed_at": session.trust_record.sealed_at,
        }
        if session.trust_record
        else None,
    }


# ------------------------------------------------------------------------------
# Trust Record
# ------------------------------------------------------------------------------
def canonical_json(payload: dict[str, Any]) -> str:
    """Serialises a payload deterministically (sorted keys, no spaces).

    The Trust Record hash is computed over this exact string, so both sides
    can recompute it from the same data.
    """
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def trust_payload(session: Session, product: Product) -> dict[str, Any]:
    """Everything both sides need to prove what was said. Order-independent (sorted keys)."""
    return {
        "schema": "bimasetu.trust_record/v1",
        "case_no": session.case_no,
        "session_id": session.id,
        "product": {"id": product.product_id, "version": product.version},
        "executive": session.executive.name,
        "customer": session.customer.name,
        "consent_at": session.consent_at,
        "submitted_at": session.submitted_at,
        "needs_discovery": (
            {
                "recorded_at": session.needs.recorded_at,
                "consent_at": session.needs.consent_at,
                "clip_sha256": session.needs.clip_sha256,
                "seconds": session.needs.seconds,
                "transcript": [
                    t.model_dump(mode="json") for t in session.needs.transcript
                ],
                "summary": session.needs.summary,
                "looking_for": session.needs.looking_for,
            }
            if session.needs
            else None
        ),
        "selection_reason": session.selection_reason,
        "transcript": [
            {
                "id": s.id,
                "speaker": s.speaker.value,
                "offset_ms": s.offset_ms,
                "original": s.original,
                "english": s.english,
                "clip_sha256": s.clip_sha256,
            }
            for s in session.transcript
        ],
        "points": [
            {
                "point_id": p.point_id,
                "clause_id": p.clause_id,
                "status": p.status.value,
                "corrected": p.corrected,
                "acknowledged": p.acknowledged,
            }
            for p in session.points
        ],
        "alerts": [
            {
                "kind": a.kind.value,
                "clause_id": a.clause_id,
                "field": a.field,
                "spoken_value": a.spoken_value,
                "resolved": a.resolved,
                "resolution": a.resolution,
            }
            for a in session.alerts
        ],
        "proposal_form": session.proposal_form,
        "form_history": session.form_history,
        "conversation_recording": {
            "sha256": session.recording_sha256,
            "duration_ms": session.recording_ms,
        },
        "callbacks": [cb.model_dump() for cb in session.callbacks],
        "confirmations": [c.model_dump() for c in session.confirmations],
        "audit_log": session.audit_log,
    }


def seal(session: Session, product: Product) -> TrustRecord:
    """Seals the Trust Record: one SHA-256 over the canonical payload.

    Computed once, in code, never by a model (AGENTS.md rule 4).

    Args:
        session: The confirmed sale.
        product: The exact product version that was sold.

    Returns:
        The record with its hash, seal time and the hashed payload.
    """
    payload = trust_payload(session, product)
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return TrustRecord(
        sha256=digest,
        sealed_at=now_utc(),
        payload=json.loads(canonical_json(payload)),
    )


def verify(record: TrustRecord) -> bool:
    """Anyone holding the record can recompute the fingerprint."""
    return (
        hashlib.sha256(
            canonical_json(record.payload).encode("utf-8")
        ).hexdigest()
        == record.sha256
    )
