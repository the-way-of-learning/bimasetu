"""Gemini InsightsEngine: plain-language questions over compliance stats.

The model only sees aggregated statistics (never transcripts or customer
details) and answers in plain English with an optional bar chart.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx2
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from app.ai.base import InsightAnswer, InsightsEngine
from app.ai.gemini.client import get_client, usage_from_metadata
from app.ai.prompts import INSIGHTS_SYSTEM
from app.config import get_settings
from app.errors import ProviderError

log = logging.getLogger(__name__)


class _Bar(BaseModel):
    """One bar of the insights chart."""

    label: str
    value: float


class _InsightSchema(BaseModel):
    """Response schema handed to Gemini (structured output)."""

    answer: str
    highlights: list[str] = Field(default_factory=list)
    chart_title: str = ""
    chart: list[_Bar] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)


class GeminiInsights(InsightsEngine):
    """Answers insight questions with Gemini Flash and a JSON schema."""

    async def answer(
        self, question: str, stats: dict[str, Any]
    ) -> InsightAnswer:
        """See base class.

        Raises:
            ProviderError: The API call failed or returned unusable output.
        """
        model = get_settings().gemini_insights_model
        try:
            resp = await get_client().aio.models.generate_content(
                model=model,
                contents=[
                    "STATISTICS JSON:\n"
                    + json.dumps(stats, ensure_ascii=False),
                    f"QUESTION: {question}",
                ],
                config=types.GenerateContentConfig(
                    system_instruction=INSIGHTS_SYSTEM,
                    response_mime_type="application/json",
                    response_schema=_InsightSchema,
                    temperature=0.2,
                ),
            )
        except genai_errors.APIError as e:
            log.warning("Gemini API error %s on %s", e.code, model)
            raise ProviderError(f"AI request failed ({e.code})") from e
        except httpx2.TransportError as e:
            log.warning("Gemini unreachable: %s", type(e).__name__)
            raise ProviderError("AI service unreachable") from e
        try:
            parsed = (
                resp.parsed
                if isinstance(resp.parsed, _InsightSchema)
                else _InsightSchema.model_validate_json(resp.text or "{}")
            )
        except ValidationError as e:
            log.warning("Gemini insights output did not match the schema")
            raise ProviderError("The AI returned an unusable answer") from e
        return InsightAnswer(
            **parsed.model_dump(),
            usage=usage_from_metadata(resp.usage_metadata, "insights"),
        )
