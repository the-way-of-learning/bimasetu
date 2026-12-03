"""
Domain vocabulary shared by every layer (and mirrored in `frontend/src/api/types.ts`).

These are plain Pydantic models: they hold state, they do not make decisions.
Decisions (what a status may change to, whether the lock is open) live in `app/core/guard.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def now_utc() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------------------
# Enums
# --------------------------------------------------------------------------------------
class Speaker(StrEnum):
    EXECUTIVE = "EXECUTIVE"
    CUSTOMER = "CUSTOMER"
    UNKNOWN = "UNKNOWN"


class PointStatus(StrEnum):
    NOT_EXPLAINED = "NOT_EXPLAINED"
    EXPLAINED = "EXPLAINED"
    SAID_WRONGLY = "SAID_WRONGLY"


class AlertKind(StrEnum):
    WRONG_PROMISE = "WRONG_PROMISE"
    FORM_MISMATCH = "FORM_MISMATCH"


class SessionStatus(StrEnum):
    LIVE = "LIVE"  # sale in progress, witness listening
    PAUSED = "PAUSED"  # customer had to leave; resumes later, lock never skipped
    SUBMITTED = "SUBMITTED"  # sent to underwriting; customer link issued
    CALLBACK_OPEN = "CALLBACK_OPEN"  # customer raised a question -> Executive/insurer callback
    CONFIRMED = "CONFIRMED"  # customer confirmed; Trust Record sealed


class UnderwriterDecision(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REQUIREMENT_RAISED = "REQUIREMENT_RAISED"


# --------------------------------------------------------------------------------------
# Policy knowledge (parsed from data/policies/*.md)
# --------------------------------------------------------------------------------------
class Clause(BaseModel):
    clause_id: str  # e.g. "CL-4.2"
    title: str
    point_id: str | None = None  # set when this clause is a must-explain checklist point
    mandatory: bool = False
    short_label: str  # compact label for the Executive checklist row
    rule: str
    misstatement: str | None = None  # "Common misstatement" / "Wrong-promise trigger"
    form_check: str | None = None  # how spoken disclosures map to proposal form fields
    form_fields: list[str] = Field(default_factory=list)
    summaries: dict[str, str] = Field(default_factory=dict)  # lang code -> customer summary line


class ProposalField(BaseModel):
    """One proposal-form field the Executive fills for this product (declared in the policy frontmatter)."""

    key: str
    label: str
    default: str = ""
    options: list[str] = Field(default_factory=list)  # non-empty -> rendered as a dropdown


class Product(BaseModel):
    product_id: str
    product_name: str
    version: str
    product_type: str
    insurer_name: str
    headline: str  # e.g. "₹50 lakh · 25 yrs"
    category: str = ""  # short name shown on the policy picker, e.g. "Term life"
    proposal_fields: list[ProposalField] = Field(default_factory=list)
    overview: dict[str, list[str]] = Field(default_factory=dict)  # lang -> approved "about your policy" lines
    meta: dict[str, Any] = Field(default_factory=dict)
    clauses: list[Clause]

    @property
    def checklist(self) -> list[Clause]:
        return [c for c in self.clauses if c.mandatory and c.point_id]

    def clause(self, clause_id: str) -> Clause | None:
        return next((c for c in self.clauses if c.clause_id == clause_id), None)

    def point(self, point_id: str) -> Clause | None:
        return next((c for c in self.clauses if c.point_id == point_id), None)


# --------------------------------------------------------------------------------------
# Session state
# --------------------------------------------------------------------------------------
class Party(BaseModel):
    name: str
    city: str = ""
    state: str = ""
    language: str = "hi"  # customer summary language code: hi | ta | bn | en
    speech_style: str = "Hinglish"  # what is spoken in the shop: Hinglish, Tanglish, ...
    phone: str = ""


class Segment(BaseModel):
    """One utterance: original words (true record) + English translation."""

    id: str
    speaker: Speaker
    original: str
    english: str
    language: str = ""  # e.g. "hi-en" (Hinglish), "ta-en" (Tanglish)
    offset_ms: int = 0  # ms since session start
    clip_id: str | None = None  # audio clip on disk (None for typed/simulated input)
    clip_sha256: str | None = None  # fingerprint of the clip, sealed into the Trust Record
    latency_ms: int | None = None  # utterance-end -> checklist-updated
    source: str = "audio"  # audio | text


class Evidence(BaseModel):
    segment_id: str
    quote: str  # original words
    english: str
    offset_ms: int
    clip_id: str | None = None


class PointState(BaseModel):
    point_id: str
    clause_id: str
    label: str
    status: PointStatus = PointStatus.NOT_EXPLAINED
    corrected: bool = False  # was SAID_WRONGLY, later explained correctly
    acknowledged: bool = False  # customer confirmed the summary line (after submission, customer page)
    # In-sale: the CUSTOMER said they understood this point ("haan, samajh gaya") right after the
    # Executive explained it. Reset if the point is later said wrongly.
    understood: bool = False
    understood_evidence: Evidence | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    updated_at: datetime | None = None


class Alert(BaseModel):
    id: str
    kind: AlertKind
    point_id: str | None
    clause_id: str
    message: str  # what went wrong, for the Executive
    hint: str  # what to say / do to fix it
    evidence: Evidence | None = None
    field: str | None = None  # FORM_MISMATCH only
    form_value: str | None = None
    spoken_value: str | None = None
    resolved: bool = False
    resolution: str | None = None  # "Corrected" | "Form updated"
    created_at: datetime = Field(default_factory=now_utc)
    resolved_at: datetime | None = None


class CallbackCase(BaseModel):
    id: str
    question: str
    created_at: datetime = Field(default_factory=now_utc)
    answer: str | None = None
    resolved_at: datetime | None = None


class Confirmation(BaseModel):
    """The customer's acknowledgement. `mode="voice"` carries their own recorded voice note."""

    channel: str = "WhatsApp"
    confirmed: bool
    at: datetime = Field(default_factory=now_utc)
    mode: str = "tap"  # voice | tap
    voice_clip_id: str | None = None
    voice_sha256: str | None = None
    voice_seconds: float | None = None
    transcript: str | None = None  # what the customer said, original language
    english: str | None = None


class NeedsLine(BaseModel):
    """One turn of the needs conversation (original words are the record)."""

    speaker: Speaker
    original: str
    english: str


class NeedsDiscovery(BaseModel):
    """
    The customer saying what they want, recorded BEFORE any policy is chosen.

    It is the testament for the policy selection: the Executive picks a policy afterwards, and
    the underwriter can hear (and the Trust Record seals) what the customer actually asked for.
    `looking_for` holds insurance TYPES the customer asked about, never a product the AI picked.
    """

    id: str
    consent_at: datetime  # customer agreed to this short recording
    recorded_at: datetime = Field(default_factory=now_utc)
    clip_id: str | None = None  # discovery/needs_<id>.wav inside the sale folder
    clip_sha256: str | None = None
    seconds: float = 0.0
    speech_style: str = ""
    transcript: list[NeedsLine] = Field(default_factory=list)
    summary: str = ""  # English, for the Executive and the underwriter
    summary_local: str = ""  # same summary in the customer's language
    looking_for: list[str] = Field(default_factory=list)  # NEED_TYPES keys, e.g. ["health"]
    key_facts: list[str] = Field(default_factory=list)  # family, age, budget, worries … (English)


class Metrics(BaseModel):
    latencies_ms: list[int] = Field(default_factory=list)
    assistant_latencies_ms: list[int] = Field(default_factory=list)
    cost_inr: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0
    background: str = "unknown"  # acoustic condition reported by the analyzer


class TrustRecord(BaseModel):
    sha256: str
    sealed_at: datetime
    payload: dict[str, Any]


class Session(BaseModel):
    id: str
    case_no: str  # human id, e.g. UW-2207
    created_at: datetime = Field(default_factory=now_utc)
    product_id: str
    scenario_id: str | None = None
    executive: Party
    customer: Party
    proposal_form: dict[str, str]
    consent_at: datetime | None = None
    # What the customer asked for before the policy was chosen, and the Executive's reason.
    needs: NeedsDiscovery | None = None
    selection_reason: str = ""
    status: SessionStatus = SessionStatus.LIVE
    points: list[PointState]
    alerts: list[Alert] = Field(default_factory=list)
    transcript: list[Segment] = Field(default_factory=list)
    # The must-explain point the Executive tapped the mic on and is explaining right now.
    # A hint for the analyzer (speaker + which point an acknowledgement refers to), never a status.
    focus_point_id: str | None = None
    form_history: list[dict[str, Any]] = Field(default_factory=list)
    metrics: Metrics = Field(default_factory=Metrics)
    submitted_at: datetime | None = None
    confirmations: list[Confirmation] = Field(default_factory=list)
    callbacks: list[CallbackCase] = Field(default_factory=list)
    trust_record: TrustRecord | None = None
    # Folder under app/data/recordings/ holding the full conversation, utterance clips,
    # the customer's voice confirmation and manifest.json for this sale.
    recording_folder: str | None = None
    recording_ms: int = 0  # total conversation audio captured
    recording_sha256: str | None = None  # fingerprint of conversation.wav at submission
    decision: UnderwriterDecision = UnderwriterDecision.PENDING
    decision_note: str | None = None
    audit_log: list[dict[str, Any]] = Field(default_factory=list)  # append-only action log

    def point(self, point_id: str) -> PointState | None:
        return next((p for p in self.points if p.point_id == point_id), None)


# --------------------------------------------------------------------------------------
# Lock view (computed, never stored)
# --------------------------------------------------------------------------------------
class LockItem(BaseModel):
    kind: str  # "POINT" | "WRONG_PROMISE" | "FORM_MISMATCH"
    ref: str
    clause_id: str
    label: str


class LockState(BaseModel):
    locked: bool
    open_items: list[LockItem]
    done: int
    total: int
