"""Domain vocabulary shared by every layer.

Mirrored in `frontend/src/api/types.ts`: change both together.

These are plain Pydantic models: they hold state, they do not make decisions.
Decisions (what a status may change to, whether the lock is open) live in
`app/core/guard.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def now_utc() -> datetime:
    """Returns the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


# ------------------------------------------------------------------------------
# Enums
# ------------------------------------------------------------------------------
class Speaker(StrEnum):
    """Who said an utterance. Only EXECUTIVE speech can change a point."""

    EXECUTIVE = "EXECUTIVE"
    CUSTOMER = "CUSTOMER"
    UNKNOWN = "UNKNOWN"


class PointStatus(StrEnum):
    """Status of one must-explain checklist point."""

    NOT_EXPLAINED = "NOT_EXPLAINED"
    EXPLAINED = "EXPLAINED"
    SAID_WRONGLY = "SAID_WRONGLY"


class AlertKind(StrEnum):
    """Kinds of alert that keep the submission lock closed until resolved."""

    WRONG_PROMISE = "WRONG_PROMISE"
    FORM_MISMATCH = "FORM_MISMATCH"


class SessionStatus(StrEnum):
    """Lifecycle status of a sale (see `services/session_service.py`)."""

    # Sale in progress, witness listening.
    LIVE = "LIVE"
    # Customer had to leave; resumes later, the lock is never skipped.
    PAUSED = "PAUSED"
    # Sent to underwriting; customer link issued.
    SUBMITTED = "SUBMITTED"
    # Customer raised a question -> Executive / insurer callback.
    CALLBACK_OPEN = "CALLBACK_OPEN"
    # Customer confirmed; Trust Record sealed.
    CONFIRMED = "CONFIRMED"


class UnderwriterDecision(StrEnum):
    """The underwriter's decision. The AI never sets this."""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REQUIREMENT_RAISED = "REQUIREMENT_RAISED"


# ------------------------------------------------------------------------------
# Policy knowledge (parsed from data/policies/*.md)
# ------------------------------------------------------------------------------
class Clause(BaseModel):
    """One clause of the approved policy wording, e.g. `[CL-4.2]`."""

    # e.g. "CL-4.2"
    clause_id: str
    title: str
    # Set when this clause is a must-explain checklist point.
    point_id: str | None = None
    mandatory: bool = False
    # Compact label for the Executive checklist row.
    short_label: str
    rule: str
    # "Common misstatement" / "Wrong-promise trigger".
    misstatement: str | None = None
    # How spoken disclosures map to proposal form fields.
    form_check: str | None = None
    form_fields: list[str] = Field(default_factory=list)
    # Language code -> customer summary line.
    summaries: dict[str, str] = Field(default_factory=dict)


class ProposalField(BaseModel):
    """One proposal-form field the Executive fills for this product.

    Declared in the policy frontmatter.
    """

    key: str
    label: str
    default: str = ""
    # Non-empty -> rendered as a dropdown.
    options: list[str] = Field(default_factory=list)


class Product(BaseModel):
    """One exact, versioned product with its approved clauses."""

    product_id: str
    product_name: str
    version: str
    product_type: str
    insurer_name: str
    # e.g. "₹50 lakh · 25 yrs"
    headline: str
    # Short name shown on the policy picker, e.g. "Term life".
    category: str = ""
    proposal_fields: list[ProposalField] = Field(default_factory=list)
    # Language -> approved "about your policy" lines.
    overview: dict[str, list[str]] = Field(default_factory=dict)
    meta: dict[str, Any] = Field(default_factory=dict)
    clauses: list[Clause]

    @property
    def checklist(self) -> list[Clause]:
        """The must-explain clauses, in policy order."""
        return [c for c in self.clauses if c.mandatory and c.point_id]

    def clause(self, clause_id: str) -> Clause | None:
        """Returns the clause with this ID, or None if there is none."""
        return next((c for c in self.clauses if c.clause_id == clause_id), None)

    def point(self, point_id: str) -> Clause | None:
        """Returns the clause behind a checklist point, or None."""
        return next((c for c in self.clauses if c.point_id == point_id), None)


# ------------------------------------------------------------------------------
# Session state
# ------------------------------------------------------------------------------
class Party(BaseModel):
    """A person in the sale: the Executive or the customer."""

    name: str
    city: str = ""
    state: str = ""
    # Customer summary language code: hi | ta | bn | en.
    language: str = "hi"
    # What is spoken in the shop: Hinglish, Tanglish, ...
    speech_style: str = "Hinglish"
    phone: str = ""


class Segment(BaseModel):
    """One utterance: original words (true record) + English translation."""

    id: str
    speaker: Speaker
    original: str
    english: str
    # e.g. "hi-en" (Hinglish), "ta-en" (Tanglish).
    language: str = ""
    # Milliseconds since session start.
    offset_ms: int = 0
    # Audio clip on disk (None for typed / simulated input).
    clip_id: str | None = None
    # Fingerprint of the clip, sealed into the Trust Record.
    clip_sha256: str | None = None
    # Utterance end -> checklist updated.
    latency_ms: int | None = None
    # audio | text
    source: str = "audio"


class Evidence(BaseModel):
    """The words (and clip) that justify a point status or an alert."""

    segment_id: str
    # Original words.
    quote: str
    english: str
    offset_ms: int
    clip_id: str | None = None


class PointState(BaseModel):
    """Live state of one must-explain point in a sale."""

    point_id: str
    clause_id: str
    label: str
    status: PointStatus = PointStatus.NOT_EXPLAINED
    # Was SAID_WRONGLY, later explained correctly.
    corrected: bool = False
    # Customer confirmed the summary line (after submission, customer page).
    acknowledged: bool = False
    # In-sale: the CUSTOMER said they understood this point ("haan, samajh
    # gaya") right after the Executive explained it. Reset if the point is
    # later said wrongly.
    understood: bool = False
    understood_evidence: Evidence | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    updated_at: datetime | None = None


class Alert(BaseModel):
    """A wrong promise or form mismatch that must be resolved before submit."""

    id: str
    kind: AlertKind
    point_id: str | None
    clause_id: str
    # What went wrong, for the Executive.
    message: str
    # What to say / do to fix it.
    hint: str
    evidence: Evidence | None = None
    # FORM_MISMATCH only.
    field: str | None = None
    form_value: str | None = None
    spoken_value: str | None = None
    resolved: bool = False
    # "Corrected" | "Form updated"
    resolution: str | None = None
    created_at: datetime = Field(default_factory=now_utc)
    resolved_at: datetime | None = None


class CallbackCase(BaseModel):
    """A question the customer raised instead of confirming."""

    id: str
    question: str
    created_at: datetime = Field(default_factory=now_utc)
    answer: str | None = None
    resolved_at: datetime | None = None


class Confirmation(BaseModel):
    """The customer's acknowledgement.

    `mode="voice"` carries their own recorded voice note.
    """

    channel: str = "WhatsApp"
    confirmed: bool
    at: datetime = Field(default_factory=now_utc)
    # voice | tap
    mode: str = "tap"
    voice_clip_id: str | None = None
    voice_sha256: str | None = None
    voice_seconds: float | None = None
    # What the customer said, in the original language.
    transcript: str | None = None
    english: str | None = None


class NeedsLine(BaseModel):
    """One turn of the needs conversation (original words are the record)."""

    speaker: Speaker
    original: str
    english: str


class NeedsDiscovery(BaseModel):
    """The customer saying what they want, recorded BEFORE any policy is chosen.

    It is the testament for the policy selection: the Executive picks a policy
    afterwards, and the underwriter can hear (and the Trust Record seals) what
    the customer actually asked for. `looking_for` holds insurance TYPES the
    customer asked about, never a product the AI picked.
    """

    id: str
    # Customer agreed to this short recording.
    consent_at: datetime
    recorded_at: datetime = Field(default_factory=now_utc)
    # discovery/needs_<id>.wav inside the sale folder.
    clip_id: str | None = None
    clip_sha256: str | None = None
    seconds: float = 0.0
    speech_style: str = ""
    transcript: list[NeedsLine] = Field(default_factory=list)
    # English, for the Executive and the underwriter.
    summary: str = ""
    # Same summary in the customer's language.
    summary_local: str = ""
    # NEED_TYPES keys, e.g. ["health"].
    looking_for: list[str] = Field(default_factory=list)
    # Family, age, budget, worries … (English).
    key_facts: list[str] = Field(default_factory=list)


class Metrics(BaseModel):
    """Per-sale latency, token and cost counters."""

    latencies_ms: list[int] = Field(default_factory=list)
    assistant_latencies_ms: list[int] = Field(default_factory=list)
    cost_inr: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0
    # Acoustic condition reported by the analyzer.
    background: str = "unknown"


class TrustRecord(BaseModel):
    """The sealed record: one SHA-256 over the canonical payload."""

    sha256: str
    sealed_at: datetime
    payload: dict[str, Any]


class Session(BaseModel):
    """One sale, from consent to the sealed Trust Record."""

    id: str
    # Human ID, e.g. UW-2207.
    case_no: str
    created_at: datetime = Field(default_factory=now_utc)
    product_id: str
    scenario_id: str | None = None
    executive: Party
    customer: Party
    proposal_form: dict[str, str]
    consent_at: datetime | None = None
    # What the customer asked for before the policy was chosen, and the
    # Executive's reason.
    needs: NeedsDiscovery | None = None
    selection_reason: str = ""
    status: SessionStatus = SessionStatus.LIVE
    points: list[PointState]
    alerts: list[Alert] = Field(default_factory=list)
    transcript: list[Segment] = Field(default_factory=list)
    # The must-explain point the Executive tapped the mic on and is explaining
    # right now. A hint for the analyzer (speaker + which point an
    # acknowledgement refers to), never a status.
    focus_point_id: str | None = None
    form_history: list[dict[str, Any]] = Field(default_factory=list)
    metrics: Metrics = Field(default_factory=Metrics)
    submitted_at: datetime | None = None
    confirmations: list[Confirmation] = Field(default_factory=list)
    callbacks: list[CallbackCase] = Field(default_factory=list)
    trust_record: TrustRecord | None = None
    # Folder under the recordings directory holding the full conversation,
    # utterance clips, the customer's voice confirmation and manifest.json.
    recording_folder: str | None = None
    # Total conversation audio captured.
    recording_ms: int = 0
    # Fingerprint of conversation.wav at submission.
    recording_sha256: str | None = None
    decision: UnderwriterDecision = UnderwriterDecision.PENDING
    decision_note: str | None = None
    # Append-only action log.
    audit_log: list[dict[str, Any]] = Field(default_factory=list)

    def point(self, point_id: str) -> PointState | None:
        """Returns this sale's state for a checklist point, or None."""
        return next((p for p in self.points if p.point_id == point_id), None)


# ------------------------------------------------------------------------------
# Lock view (computed, never stored)
# ------------------------------------------------------------------------------
class LockItem(BaseModel):
    """One thing that keeps the submission lock closed."""

    # "POINT" | "WRONG_PROMISE" | "FORM_MISMATCH"
    kind: str
    ref: str
    clause_id: str
    label: str


class LockState(BaseModel):
    """Whether submission is allowed, and what is still open."""

    locked: bool
    open_items: list[LockItem]
    done: int
    total: int
