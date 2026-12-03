"""
Provider-agnostic AI interfaces.  ⚡ THE SWAP POINT ⚡

Everything outside `app/ai/<provider>/` depends only on the classes in this file. To add a new
provider (OpenAI, a self-hosted model, ...) implement these three interfaces and register the
implementation in `app/ai/factory.py`:

  ConversationAnalyzer  - "Listener + translator + checklist agent" in ONE model call per utterance:
                          audio/text -> original transcript, English translation, speaker,
                          point updates and disclosures (each citing a clause ID).
                          One call instead of two keeps sentence-to-tick latency low.
                          Also transcribes the customer's voice confirmation and summarises the
                          pre-sale "what are you looking for?" conversation (needs discovery).
  PrivateAssistant      - Real-time voice assistant that speaks ONLY to the Executive (earphone),
                          supports barge-in. Gemini Live API in the Gemini provider.
  InsightsEngine        - Natural-language questions over aggregated compliance stats.

Model output is treated as untrusted: `app/core/guard.py` validates every point/clause ID.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.models import PointState, Product, Segment, Speaker


# --------------------------------------------------------------------------------------
# Shared DTOs
# --------------------------------------------------------------------------------------
class Usage(BaseModel):
    """Token usage reported by a provider call; the cost meter converts it to INR."""

    kind: Literal["analysis", "live", "insights"] = "analysis"
    input_tokens: int = 0
    audio_input_tokens: int = 0  # subset of input_tokens that were audio
    output_tokens: int = 0
    audio_seconds: float = 0.0


class AnalyzedSegment(BaseModel):
    speaker: Speaker
    original: str = Field(description="Exact words in the language/script spoken (true record)")
    english: str = Field(description="Faithful English translation")
    language: str = Field(default="", description="e.g. hi-en for Hinglish, ta-en for Tanglish")


class PointUpdate(BaseModel):
    segment_index: int = 0
    point_id: str
    clause_id: str
    status: Literal["EXPLAINED", "SAID_WRONGLY"]
    reason: str = ""


class Disclosure(BaseModel):
    segment_index: int = 0
    field: str = Field(description="Proposal form field the spoken fact relates to")
    spoken_value: str
    contradicts_form: bool
    clause_id: str = ""


class Acknowledgement(BaseModel):
    """The customer clearly said they understood a point (\"haan, samajh gaya\", \"puriyudhu\")."""

    segment_index: int = 0
    point_id: str


class AnalysisResult(BaseModel):
    segments: list[AnalyzedSegment] = Field(default_factory=list)
    point_updates: list[PointUpdate] = Field(default_factory=list)
    disclosures: list[Disclosure] = Field(default_factory=list)
    acknowledgements: list[Acknowledgement] = Field(default_factory=list)
    background: str = "unknown"  # acoustic setting heard: quiet | market | shop | street | call
    usage: Usage = Field(default_factory=Usage)


@dataclass
class AnalysisContext:
    """Everything an analyzer needs to judge one utterance against the approved wording."""

    product: Product
    points: list[PointState]
    proposal_form: dict[str, str]
    recent: list[Segment]  # last few segments, for conversational context
    speech_style: str  # "Hinglish", "Tanglish", ...
    executive_name: str
    customer_name: str
    focus_point_id: str | None = None  # point the Executive tapped the mic on and is explaining now
    scenario_hints: dict[str, Any] = field(default_factory=dict)  # mock-only deterministic hints


class ConfirmationTranscript(BaseModel):
    """The customer's spoken acknowledgement, transcribed and judged."""

    original: str = Field(description="Exact words in the language spoken")
    english: str = Field(description="Faithful English translation")
    affirmative: bool = Field(description="True only if the customer clearly confirms they understood and agree")
    usage: Usage = Field(default_factory=Usage)


class NeedsSummary(BaseModel):
    """
    The needs conversation (before a policy is chosen), transcribed and summarised.
    It records what the CUSTOMER asked for; it never names or ranks a product.
    """

    segments: list[AnalyzedSegment] = Field(default_factory=list)
    summary: str = Field(default="", description="2-3 sentence English summary of what the customer wants")
    summary_local: str = Field(default="", description="Same summary in the customer's language")
    looking_for: list[str] = Field(default_factory=list, description="Need-type keys the customer asked about")
    key_facts: list[str] = Field(default_factory=list, description="Short English facts: family, age, budget, worries")
    usage: Usage = Field(default_factory=Usage)


@dataclass
class NeedsContext:
    speech_style: str  # "Hinglish", "Tamil", ...
    customer_language: str  # summary_local language code: hi | ta | en
    executive_name: str
    customer_name: str
    need_types: dict[str, str]  # allowed `looking_for` keys -> label


class InsightAnswer(BaseModel):
    answer: str
    highlights: list[str] = Field(default_factory=list)
    chart_title: str = ""
    chart: list[dict[str, Any]] = Field(default_factory=list)  # [{"label": str, "value": number}]
    clause_ids: list[str] = Field(default_factory=list)
    usage: Usage = Field(default_factory=lambda: Usage(kind="insights"))


# --------------------------------------------------------------------------------------
# Private assistant event stream
# --------------------------------------------------------------------------------------
AssistantEventType = Literal[
    "audio",  # PCM16 mono 24 kHz chunk for the Executive's earphone
    "text",  # assistant text (transcript of its speech, or text-only reply)
    "input_transcript",  # what the Executive said to the assistant
    "interrupted",  # barge-in: client must flush queued audio immediately
    "turn_complete",
    "tool",  # assistant called a grounded tool (shown in the UI for transparency)
    "usage",
    "error",
]


@dataclass
class AssistantEvent:
    type: AssistantEventType
    data: bytes | None = None
    text: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
    usage: Usage | None = None


@dataclass
class AssistantTools:
    """
    Grounded, read-only tools the assistant may call. They are backed by the deterministic
    guard, so the assistant's answer to "Kya baaki hai?" comes from server state, not memory.
    """

    get_checklist_status: Callable[[], dict[str, Any]]
    get_clause: Callable[[str], dict[str, Any]]
    system_context: Callable[[], str]  # fresh snapshot for the system prompt


class AssistantSession(ABC):
    """One open private-voice conversation with the Executive."""

    @abstractmethod
    async def send_audio(self, pcm16_16k: bytes) -> None:
        """Stream Executive microphone audio (PCM16 mono 16 kHz)."""

    @abstractmethod
    async def send_text(self, text: str) -> None:
        """Typed question (fallback when the shop is too loud to speak)."""

    @abstractmethod
    async def end_audio_turn(self) -> None:
        """Executive released the push-to-talk button."""

    @abstractmethod
    def events(self) -> AsyncIterator[AssistantEvent]:
        """Async stream of assistant events until the session closes."""

    @abstractmethod
    async def close(self) -> None: ...


# --------------------------------------------------------------------------------------
# The three interfaces
# --------------------------------------------------------------------------------------
class ConversationAnalyzer(ABC):
    @abstractmethod
    async def analyze_audio(self, wav: bytes, ctx: AnalysisContext) -> AnalysisResult:
        """Analyze one VAD-segmented utterance (16 kHz mono WAV)."""

    @abstractmethod
    async def analyze_text(self, speaker: Speaker, text: str, ctx: AnalysisContext) -> AnalysisResult:
        """Analyze a typed / simulated utterance (demo control, accessibility, tests)."""

    @abstractmethod
    async def transcribe_confirmation(self, wav: bytes, language: str) -> ConfirmationTranscript:
        """Transcribe the customer's voice confirmation and judge whether it is a clear 'yes'."""

    @abstractmethod
    async def summarize_needs(self, wav: bytes, ctx: NeedsContext) -> NeedsSummary:
        """Transcribe + summarise the pre-sale needs conversation. Must never recommend a product."""


class PrivateAssistant(ABC):
    #: "audio" -> provider returns synthesized speech; "text" -> client speaks it locally
    output_mode: Literal["audio", "text"] = "audio"

    @abstractmethod
    async def open(self, tools: AssistantTools) -> AssistantSession: ...


class InsightsEngine(ABC):
    @abstractmethod
    async def answer(self, question: str, stats: dict[str, Any]) -> InsightAnswer: ...


@dataclass
class AIProvider:
    """Bundle returned by the factory."""

    name: str
    analyzer: ConversationAnalyzer
    assistant: PrivateAssistant
    insights: InsightsEngine
    models: dict[str, str] = field(default_factory=dict)
    note: str = ""
