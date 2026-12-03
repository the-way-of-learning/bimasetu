"""Gemini ConversationAnalyzer: listener + translator + checklist agent.

One Gemini Flash request per VAD utterance: the WAV audio + approved policy
wording + checklist state + proposal form go in; structured JSON (segments,
point updates, disclosures) comes out. Merging transcription, translation and
judgement into a single call is what keeps the sentence-to-tick latency low.
Thinking is disabled by default for the same reason.

Failures (API errors, network errors, output that does not match the schema)
are raised as `ProviderError`; the caller decides whether to retry, skip the
utterance or show an error. Audio and transcripts are never logged.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx2
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from app.ai.base import (
    Acknowledgement,
    AnalysisContext,
    AnalysisResult,
    AnalyzedSegment,
    ConfirmationTranscript,
    ConversationAnalyzer,
    Disclosure,
    NeedsContext,
    NeedsSummary,
    PointUpdate,
)
from app.ai.gemini.client import get_client, usage_from_metadata
from app.ai.prompts import (
    ANALYZER_SYSTEM,
    CONFIRMATION_SYSTEM,
    NEEDS_SYSTEM,
    analyzer_context_block,
    needs_context_block,
)
from app.config import get_settings
from app.domain.models import Speaker
from app.errors import ProviderError

log = logging.getLogger(__name__)

# PCM16 mono 16 kHz = 32 000 bytes per second; a WAV header is 44 bytes.
_BYTES_PER_SECOND = 32_000
_WAV_HEADER_BYTES = 44


class _AnalysisSchema(BaseModel):
    """Response schema handed to Gemini (structured output)."""

    segments: list[AnalyzedSegment] = Field(default_factory=list)
    point_updates: list[PointUpdate] = Field(default_factory=list)
    disclosures: list[Disclosure] = Field(default_factory=list)
    acknowledgements: list[Acknowledgement] = Field(default_factory=list)
    background: str = "unknown"


class _ConfirmationSchema(BaseModel):
    """Response schema for the customer's voice confirmation."""

    original: str
    english: str
    affirmative: bool


class _NeedsSchema(BaseModel):
    """Response schema for the pre-sale needs conversation."""

    segments: list[AnalyzedSegment] = Field(default_factory=list)
    summary: str = ""
    summary_local: str = ""
    looking_for: list[str] = Field(default_factory=list)
    key_facts: list[str] = Field(default_factory=list)


def _audio_seconds(wav: bytes) -> float:
    """Returns the duration of a 16 kHz mono PCM16 WAV in seconds."""
    return max(len(wav) - _WAV_HEADER_BYTES, 0) / _BYTES_PER_SECOND


def _parse[SchemaT: BaseModel](
    resp: types.GenerateContentResponse, schema: type[SchemaT]
) -> SchemaT:
    """Validates a structured-output response against its schema.

    Args:
        resp: The Gemini response.
        schema: The Pydantic schema the response must match.

    Returns:
        The parsed response.

    Raises:
        ProviderError: The model returned output that does not fit the schema.
    """
    if isinstance(resp.parsed, schema):
        return resp.parsed
    try:
        return schema.model_validate_json(resp.text or "{}")
    except ValidationError as e:
        log.warning(
            "Gemini output did not match %s (%d validation errors)",
            schema.__name__,
            e.error_count(),
        )
        raise ProviderError("The AI returned an unusable answer") from e


class GeminiAnalyzer(ConversationAnalyzer):
    """ConversationAnalyzer backed by Gemini Flash structured output."""

    def __init__(self) -> None:
        """Creates the analyzer for the configured analysis model."""
        self._model = get_settings().gemini_analysis_model
        # Flipped off if the model rejects thinking_budget.
        self._use_thinking_cfg = True

    def _config(self) -> types.GenerateContentConfig:
        """Builds the generation config for utterance analysis."""
        kwargs: dict[str, Any] = {
            "system_instruction": ANALYZER_SYSTEM,
            "response_mime_type": "application/json",
            "response_schema": _AnalysisSchema,
            "temperature": 0.1,
        }
        if self._use_thinking_cfg:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        return types.GenerateContentConfig(**kwargs)

    async def _generate(
        self, contents: list[Any], config: types.GenerateContentConfig
    ) -> types.GenerateContentResponse:
        """Sends one generate_content request.

        Raises:
            ProviderError: The API refused the request or was unreachable.
        """
        try:
            return await get_client().aio.models.generate_content(
                model=self._model, contents=contents, config=config
            )
        except genai_errors.APIError as e:
            log.warning("Gemini API error %s on %s", e.code, self._model)
            raise ProviderError(f"AI request failed ({e.code})") from e
        except httpx2.TransportError as e:
            log.warning("Gemini unreachable: %s", type(e).__name__)
            raise ProviderError("AI service unreachable") from e

    async def _call(
        self, contents: list[Any], audio_seconds: float = 0.0
    ) -> AnalysisResult:
        """Runs utterance analysis, retrying once without thinking config."""
        try:
            resp = await self._generate(contents, self._config())
        except ProviderError as e:
            # Newer models may not accept thinking_budget=0: retry once
            # without it and remember the answer for later calls.
            cause = e.__cause__
            if not (
                self._use_thinking_cfg
                and isinstance(cause, genai_errors.APIError)
                and "thinking" in str(cause).lower()
            ):
                raise
            log.warning("Model rejected thinking config; retrying without it")
            self._use_thinking_cfg = False
            resp = await self._generate(contents, self._config())
        parsed = _parse(resp, _AnalysisSchema)
        return AnalysisResult(
            **parsed.model_dump(),
            usage=usage_from_metadata(
                resp.usage_metadata, "analysis", audio_seconds
            ),
        )

    async def analyze_audio(
        self, wav: bytes, ctx: AnalysisContext
    ) -> AnalysisResult:
        """See base class."""
        contents = [
            analyzer_context_block(ctx),
            "NEW UTTERANCE (audio follows). "
            "Transcribe, translate and judge it:",
            types.Part.from_bytes(data=wav, mime_type="audio/wav"),
        ]
        return await self._call(contents, _audio_seconds(wav))

    async def analyze_text(
        self, speaker: Speaker, text: str, ctx: AnalysisContext
    ) -> AnalysisResult:
        """See base class."""
        contents = [
            analyzer_context_block(ctx),
            "NEW UTTERANCE (typed transcript, speaker is known: "
            f"{speaker.value}). Return exactly one segment with this "
            f"speaker. Translate and judge it:\n{text}",
        ]
        result = await self._call(contents)
        # The speaker of typed input is known: never let the model relabel it.
        for seg in result.segments:
            seg.speaker = speaker
        if not result.segments:
            result.segments = [
                AnalyzedSegment(speaker=speaker, original=text, english=text)
            ]
        return result

    async def transcribe_confirmation(
        self, wav: bytes, language: str
    ) -> ConfirmationTranscript:
        """See base class."""
        resp = await self._generate(
            [
                f"Customer's language: {language}. Voice note follows.",
                types.Part.from_bytes(data=wav, mime_type="audio/wav"),
            ],
            types.GenerateContentConfig(
                system_instruction=CONFIRMATION_SYSTEM,
                response_mime_type="application/json",
                response_schema=_ConfirmationSchema,
                temperature=0.0,
            ),
        )
        parsed = _parse(resp, _ConfirmationSchema)
        return ConfirmationTranscript(
            **parsed.model_dump(),
            usage=usage_from_metadata(
                resp.usage_metadata, "analysis", _audio_seconds(wav)
            ),
        )

    async def summarize_needs(
        self, wav: bytes, ctx: NeedsContext
    ) -> NeedsSummary:
        """See base class."""
        resp = await self._generate(
            [
                needs_context_block(
                    ctx.executive_name,
                    ctx.customer_name,
                    ctx.speech_style,
                    ctx.customer_language,
                    ctx.need_types,
                ),
                types.Part.from_bytes(data=wav, mime_type="audio/wav"),
            ],
            types.GenerateContentConfig(
                system_instruction=NEEDS_SYSTEM,
                response_mime_type="application/json",
                response_schema=_NeedsSchema,
                temperature=0.1,
            ),
        )
        parsed = _parse(resp, _NeedsSchema)
        return NeedsSummary(
            **parsed.model_dump(),
            usage=usage_from_metadata(
                resp.usage_metadata, "analysis", _audio_seconds(wav)
            ),
        )
