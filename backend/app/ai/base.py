"""Provider-agnostic AI interfaces: the swap point between AI providers.

Everything outside `app/ai/<provider>/` depends only on the classes in this
file. To add a provider (OpenAI, a self-hosted model, ...) implement these
three interfaces and register the implementation in `app/ai/factory.py`:

  ConversationAnalyzer
      "Listener + translator + checklist agent" in ONE model call per
      utterance: audio/text -> original transcript, English translation,
      speaker, point updates and disclosures (each citing a clause ID). One
      call instead of two keeps sentence-to-tick latency low. Also transcribes
      the customer's voice confirmation and summarises the pre-sale "what are
      you looking for?" conversation (needs discovery).
  PrivateAssistant
      Real-time voice assistant that speaks ONLY to the Executive (earphone)
      and supports barge-in. Gemini Live API in the Gemini provider.
  InsightsEngine
      Natural-language questions over aggregated compliance stats.

Model output is treated as untrusted: `app/core/guard.py` validates every
point and clause ID.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.models import PointState, Product, Segment, Speaker


# ------------------------------------------------------------------------------
# Shared DTOs
# ------------------------------------------------------------------------------
class Usage(BaseModel):
    """Token usage reported by a provider call.

    The cost meter converts it to INR.
    """

    kind: Literal["analysis", "live", "insights"] = "analysis"
    input_tokens: int = 0
    # Subset of input_tokens that were audio.
    audio_input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0


class AnalyzedSegment(BaseModel):
    """One speaker turn as the model heard it (untrusted until validated)."""

    speaker: Speaker
    original: str = Field(
        description="Exact words in the language/script spoken (true record)"
    )
    english: str = Field(description="Faithful English translation")
    language: str = Field(
        default="", description="e.g. hi-en for Hinglish, ta-en for Tanglish"
    )


class PointUpdate(BaseModel):
    """A model's claim that the Executive explained (or misstated) a point."""

    segment_index: int = 0
    point_id: str
    clause_id: str
    status: Literal["EXPLAINED", "SAID_WRONGLY"]
    reason: str = ""


class Disclosure(BaseModel):
    """A health / habit / occupation fact heard, mapped to a form field."""

    segment_index: int = 0
    field: str = Field(
        description="Proposal form field the spoken fact relates to"
    )
    spoken_value: str
    contradicts_form: bool
    clause_id: str = ""


class Acknowledgement(BaseModel):
    """The customer clearly said they understood a point.

    For example "haan, samajh gaya" or "puriyudhu".
    """

    segment_index: int = 0
    point_id: str


class AnalysisResult(BaseModel):
    """Structured output of one analyzer call, validated by the guard."""

    segments: list[AnalyzedSegment] = Field(default_factory=list)
    point_updates: list[PointUpdate] = Field(default_factory=list)
    disclosures: list[Disclosure] = Field(default_factory=list)
    acknowledgements: list[Acknowledgement] = Field(default_factory=list)
    # acoustic setting heard: quiet | market | shop | street | call
    background: str = "unknown"
    usage: Usage = Field(default_factory=Usage)


@dataclass
class AnalysisContext:
    """Everything an analyzer needs to judge one utterance.

    Carries the approved wording, the checklist state and recent context.
    """

    product: Product
    points: list[PointState]
    proposal_form: dict[str, str]
    # Last few segments, for conversational context.
    recent: list[Segment]
    # "Hinglish", "Tanglish", ...
    speech_style: str
    executive_name: str
    customer_name: str
    # Point the Executive tapped the mic on and is explaining now.
    focus_point_id: str | None = None
    # Mock-only deterministic hints.
    scenario_hints: dict[str, Any] = field(default_factory=dict)


class ConfirmationTranscript(BaseModel):
    """The customer's spoken acknowledgement, transcribed and judged."""

    original: str = Field(description="Exact words in the language spoken")
    english: str = Field(description="Faithful English translation")
    affirmative: bool = Field(
        description=(
            "True only if the customer clearly confirms they understood "
            "and agree"
        )
    )
    usage: Usage = Field(default_factory=Usage)


class NeedsSummary(BaseModel):
    """The needs conversation, transcribed and summarised.

    Recorded before a policy is chosen. It records what the CUSTOMER asked
    for; it never names or ranks a product.
    """

    segments: list[AnalyzedSegment] = Field(default_factory=list)
    summary: str = Field(
        default="",
        description="2-3 sentence English summary of what the customer wants",
    )
    summary_local: str = Field(
        default="", description="Same summary in the customer's language"
    )
    looking_for: list[str] = Field(
        default_factory=list,
        description="Need-type keys the customer asked about",
    )
    key_facts: list[str] = Field(
        default_factory=list,
        description="Short English facts: family, age, budget, worries",
    )
    usage: Usage = Field(default_factory=Usage)


@dataclass
class NeedsContext:
    """Inputs for summarising the pre-sale needs conversation."""

    # "Hinglish", "Tamil", ...
    speech_style: str
    # summary_local language code: hi | ta | en.
    customer_language: str
    executive_name: str
    customer_name: str
    # Allowed `looking_for` keys -> label.
    need_types: dict[str, str]


class InsightAnswer(BaseModel):
    """A plain-language answer to an insights question, with a chart."""

    answer: str
    highlights: list[str] = Field(default_factory=list)
    chart_title: str = ""
    # [{"label": str, "value": number}]
    chart: list[dict[str, Any]] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)
    usage: Usage = Field(default_factory=lambda: Usage(kind="insights"))


# ------------------------------------------------------------------------------
# Private assistant event stream
# ------------------------------------------------------------------------------
# audio:            PCM16 mono 24 kHz chunk for the Executive's earphone.
# text:             assistant text (transcript of its speech, or a text reply).
# input_transcript: what the Executive said to the assistant.
# interrupted:      barge-in; the client must flush queued audio immediately.
# tool:             the assistant called a grounded tool (shown in the UI).
AssistantEventType = Literal[
    "audio",
    "text",
    "input_transcript",
    "interrupted",
    "turn_complete",
    "tool",
    "usage",
    "error",
]


@dataclass
class AssistantEvent:
    """One event from the private assistant to the Executive's console."""

    type: AssistantEventType
    data: bytes | None = None
    text: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
    usage: Usage | None = None


@dataclass
class AssistantTools:
    """Grounded, read-only tools the assistant may call.

    They are backed by the deterministic guard, so the assistant's answer to
    "Kya baaki hai?" comes from server state, not memory.
    """

    get_checklist_status: Callable[[], dict[str, Any]]
    get_clause: Callable[[str], dict[str, Any]]
    # Fresh snapshot for the system prompt.
    system_context: Callable[[], str]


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
    async def close(self) -> None:
        """Closes the conversation and releases provider resources."""


# ------------------------------------------------------------------------------
# The three interfaces
# ------------------------------------------------------------------------------
class ConversationAnalyzer(ABC):
    """Listener + translator + checklist agent (one model call per turn)."""

    @abstractmethod
    async def analyze_audio(
        self, wav: bytes, ctx: AnalysisContext
    ) -> AnalysisResult:
        """Analyzes one VAD-segmented utterance.

        Args:
            wav: The utterance as 16 kHz mono WAV bytes.
            ctx: Approved wording, checklist state and recent context.

        Returns:
            Segments, point updates, disclosures and acknowledgements.
        """

    @abstractmethod
    async def analyze_text(
        self, speaker: Speaker, text: str, ctx: AnalysisContext
    ) -> AnalysisResult:
        """Analyzes a typed or simulated utterance.

        Used by the demo script panel, for accessibility and in tests.

        Args:
            speaker: Who said the line (known for typed input).
            text: The words, as typed.
            ctx: Approved wording, checklist state and recent context.

        Returns:
            Exactly one segment plus any point updates and disclosures.
        """

    @abstractmethod
    async def transcribe_confirmation(
        self, wav: bytes, language: str
    ) -> ConfirmationTranscript:
        """Transcribes the customer's voice confirmation.

        Args:
            wav: The voice note as WAV bytes.
            language: The customer's language code.

        Returns:
            The words, an English translation, and whether it is a clear yes.
        """

    @abstractmethod
    async def summarize_needs(
        self, wav: bytes, ctx: NeedsContext
    ) -> NeedsSummary:
        """Transcribes and summarises the pre-sale needs conversation.

        Must never recommend a product.

        Args:
            wav: The needs conversation as WAV bytes.
            ctx: Names, languages and the allowed need-type keys.

        Returns:
            Transcript, summaries and the need types the customer asked about.
        """


class PrivateAssistant(ABC):
    """Voice assistant that speaks ONLY to the Executive."""

    #: "audio": the provider returns synthesized speech.
    #: "text": the browser speaks the reply locally.
    output_mode: Literal["audio", "text"] = "audio"

    @abstractmethod
    async def open(self, tools: AssistantTools) -> AssistantSession:
        """Opens a private conversation grounded in the given tools."""


class InsightsEngine(ABC):
    """Natural-language questions over aggregated compliance stats."""

    @abstractmethod
    async def answer(
        self, question: str, stats: dict[str, Any]
    ) -> InsightAnswer:
        """Answers one question.

        Args:
            question: The manager's question in plain language.
            stats: Aggregated statistics (no transcripts, no customer PII).

        Returns:
            A short answer, highlights and an optional chart.
        """


@dataclass
class AIProvider:
    """Bundle returned by the factory."""

    name: str
    analyzer: ConversationAnalyzer
    assistant: PrivateAssistant
    insights: InsightsEngine
    models: dict[str, str] = field(default_factory=dict)
    note: str = ""
