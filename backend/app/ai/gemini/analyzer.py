"""
Gemini ConversationAnalyzer — "Listener + translator + checklist agent" in one call.

One Gemini Flash request per VAD utterance: the WAV audio + approved policy wording + checklist
state + proposal form go in; structured JSON (segments, point updates, disclosures) comes out.
Merging transcription, translation and judgement into a single call is what keeps the
sentence-to-tick latency low. Thinking is disabled by default for the same reason.
"""

from __future__ import annotations

import logging
from typing import Any

from google.genai import types
from pydantic import BaseModel, Field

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

log = logging.getLogger(__name__)


class _AnalysisSchema(BaseModel):
    """Response schema handed to Gemini (structured output)."""

    segments: list[AnalyzedSegment] = Field(default_factory=list)
    point_updates: list[PointUpdate] = Field(default_factory=list)
    disclosures: list[Disclosure] = Field(default_factory=list)
    acknowledgements: list[Acknowledgement] = Field(default_factory=list)
    background: str = "unknown"


class _ConfirmationSchema(BaseModel):
    original: str
    english: str
    affirmative: bool


class _NeedsSchema(BaseModel):
    segments: list[AnalyzedSegment] = Field(default_factory=list)
    summary: str = ""
    summary_local: str = ""
    looking_for: list[str] = Field(default_factory=list)
    key_facts: list[str] = Field(default_factory=list)


class GeminiAnalyzer(ConversationAnalyzer):
    def __init__(self) -> None:
        self._model = get_settings().gemini_analysis_model
        self._use_thinking_cfg = True  # flipped off if the model rejects thinking_budget

    def _config(self) -> types.GenerateContentConfig:
        kwargs: dict[str, Any] = dict(
            system_instruction=ANALYZER_SYSTEM,
            response_mime_type="application/json",
            response_schema=_AnalysisSchema,
            temperature=0.1,
        )
        if self._use_thinking_cfg:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        return types.GenerateContentConfig(**kwargs)

    async def _call(self, contents: list[Any], audio_seconds: float = 0.0) -> AnalysisResult:
        client = get_client()
        try:
            resp = await client.aio.models.generate_content(model=self._model, contents=contents, config=self._config())
        except Exception as e:  # newer models may not accept thinking_budget=0 — retry once without it
            if self._use_thinking_cfg and "thinking" in str(e).lower():
                log.warning("Model rejected thinking config, retrying without it: %s", e)
                self._use_thinking_cfg = False
                resp = await client.aio.models.generate_content(
                    model=self._model, contents=contents, config=self._config()
                )
            else:
                raise
        parsed = (
            resp.parsed
            if isinstance(resp.parsed, _AnalysisSchema)
            else _AnalysisSchema.model_validate_json(resp.text or "{}")
        )
        return AnalysisResult(
            **parsed.model_dump(), usage=usage_from_metadata(resp.usage_metadata, "analysis", audio_seconds)
        )

    async def analyze_audio(self, wav: bytes, ctx: AnalysisContext) -> AnalysisResult:
        secs = max(len(wav) - 44, 0) / 32000
        contents = [
            analyzer_context_block(ctx),
            "NEW UTTERANCE (audio follows). Transcribe, translate and judge it:",
            types.Part.from_bytes(data=wav, mime_type="audio/wav"),
        ]
        return await self._call(contents, secs)

    async def analyze_text(self, speaker: Speaker, text: str, ctx: AnalysisContext) -> AnalysisResult:
        contents = [
            analyzer_context_block(ctx),
            f"NEW UTTERANCE (typed transcript, speaker is known: {speaker.value}). "
            f"Return exactly one segment with this speaker. Translate and judge it:\n{text}",
        ]
        result = await self._call(contents)
        # The speaker of typed input is known — never let the model relabel it.
        for seg in result.segments:
            seg.speaker = speaker
        if not result.segments:
            result.segments = [AnalyzedSegment(speaker=speaker, original=text, english=text)]
        return result

    async def transcribe_confirmation(self, wav: bytes, language: str) -> ConfirmationTranscript:
        secs = max(len(wav) - 44, 0) / 32000
        resp = await get_client().aio.models.generate_content(
            model=self._model,
            contents=[
                f"Customer's language: {language}. Voice note follows.",
                types.Part.from_bytes(data=wav, mime_type="audio/wav"),
            ],
            config=types.GenerateContentConfig(
                system_instruction=CONFIRMATION_SYSTEM,
                response_mime_type="application/json",
                response_schema=_ConfirmationSchema,
                temperature=0.0,
            ),
        )
        parsed = (
            resp.parsed
            if isinstance(resp.parsed, _ConfirmationSchema)
            else _ConfirmationSchema.model_validate_json(resp.text or "{}")
        )
        return ConfirmationTranscript(
            **parsed.model_dump(), usage=usage_from_metadata(resp.usage_metadata, "analysis", secs)
        )

    async def summarize_needs(self, wav: bytes, ctx: NeedsContext) -> NeedsSummary:
        secs = max(len(wav) - 44, 0) / 32000
        resp = await get_client().aio.models.generate_content(
            model=self._model,
            contents=[
                needs_context_block(
                    ctx.executive_name, ctx.customer_name, ctx.speech_style, ctx.customer_language, ctx.need_types
                ),
                types.Part.from_bytes(data=wav, mime_type="audio/wav"),
            ],
            config=types.GenerateContentConfig(
                system_instruction=NEEDS_SYSTEM,
                response_mime_type="application/json",
                response_schema=_NeedsSchema,
                temperature=0.1,
            ),
        )
        parsed = (
            resp.parsed
            if isinstance(resp.parsed, _NeedsSchema)
            else _NeedsSchema.model_validate_json(resp.text or "{}")
        )
        return NeedsSummary(**parsed.model_dump(), usage=usage_from_metadata(resp.usage_metadata, "analysis", secs))
