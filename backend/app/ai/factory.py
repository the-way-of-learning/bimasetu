"""
AI provider factory — the ONLY place that knows which concrete provider is in use.

    AI_PROVIDER=gemini  -> GeminiAnalyzer + GeminiLiveAssistant + GeminiInsights
    AI_PROVIDER=mock    -> deterministic offline implementations
    AI_PROVIDER=openai  -> not implemented yet (see app/ai/openai/__init__.py)

Provider SDKs are imported lazily inside the branches so a missing SDK never breaks the others.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from app.ai.base import AIProvider
from app.config import get_settings

log = logging.getLogger(__name__)


def _mock(note: str = "") -> AIProvider:
    from app.ai.mock.provider import MockAnalyzer, MockAssistant, MockInsights

    return AIProvider(
        name="mock",
        analyzer=MockAnalyzer(),
        assistant=MockAssistant(),
        insights=MockInsights(),
        models={"analysis": "mock-rules", "live": "mock-text", "insights": "mock-rules"},
        note=note,
    )


@lru_cache
def get_provider() -> AIProvider:
    s = get_settings()

    if s.ai_provider == "gemini":
        from app.ai.gemini.client import gemini_configured

        if not gemini_configured():
            note = "GEMINI_API_KEY not set — running the offline mock provider."
            log.warning("⚠️  %s", note)
            return _mock(note)
        from app.ai.gemini.analyzer import GeminiAnalyzer
        from app.ai.gemini.assistant import GeminiLiveAssistant
        from app.ai.gemini.insights import GeminiInsights

        return AIProvider(
            name="gemini",
            analyzer=GeminiAnalyzer(),
            assistant=GeminiLiveAssistant(),
            insights=GeminiInsights(),
            models={
                "analysis": s.gemini_analysis_model,
                "live": s.gemini_live_model,
                "insights": s.gemini_insights_model,
            },
        )

    if s.ai_provider == "openai":
        raise NotImplementedError("AI_PROVIDER=openai is a placeholder. See app/ai/openai/__init__.py.")

    return _mock()
