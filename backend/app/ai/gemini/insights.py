"""Gemini InsightsEngine — plain-language questions over aggregated compliance statistics."""

from __future__ import annotations

import json
from typing import Any

from google.genai import types
from pydantic import BaseModel, Field

from app.ai.base import InsightAnswer, InsightsEngine
from app.ai.gemini.client import get_client, usage_from_metadata
from app.ai.prompts import INSIGHTS_SYSTEM
from app.config import get_settings


class _Bar(BaseModel):
    label: str
    value: float


class _InsightSchema(BaseModel):
    answer: str
    highlights: list[str] = Field(default_factory=list)
    chart_title: str = ""
    chart: list[_Bar] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)


class GeminiInsights(InsightsEngine):
    async def answer(self, question: str, stats: dict[str, Any]) -> InsightAnswer:
        resp = await get_client().aio.models.generate_content(
            model=get_settings().gemini_insights_model,
            contents=[f"STATISTICS JSON:\n{json.dumps(stats, ensure_ascii=False)}", f"QUESTION: {question}"],
            config=types.GenerateContentConfig(
                system_instruction=INSIGHTS_SYSTEM,
                response_mime_type="application/json",
                response_schema=_InsightSchema,
                temperature=0.2,
            ),
        )
        parsed = (
            resp.parsed
            if isinstance(resp.parsed, _InsightSchema)
            else _InsightSchema.model_validate_json(resp.text or "{}")
        )
        return InsightAnswer(**parsed.model_dump(), usage=usage_from_metadata(resp.usage_metadata, "insights"))
