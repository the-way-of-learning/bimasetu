"""AI provider factory: the ONLY place that knows which provider is in use.

    AI_PROVIDER=gemini  -> GeminiAnalyzer + GeminiLiveAssistant + GeminiInsights
    AI_PROVIDER=mock    -> deterministic offline implementations
    AI_PROVIDER=openai  -> not implemented yet (see app/ai/openai/__init__.py)

Provider SDKs are imported lazily inside the branches, so a missing SDK never
breaks the other providers. That is the one deliberate exception to the
"imports at the top" rule in this codebase.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from app.ai.base import AIProvider
from app.config import get_settings
from app.errors import ConfigurationError

log = logging.getLogger(__name__)


def _mock(note: str = "") -> AIProvider:
    """Builds the deterministic, key-free provider."""
    from app.ai.mock.provider import (  # noqa: PLC0415 - lazy by design
        MockAnalyzer,
        MockAssistant,
        MockInsights,
    )

    return AIProvider(
        name="mock",
        analyzer=MockAnalyzer(),
        assistant=MockAssistant(),
        insights=MockInsights(),
        models={
            "analysis": "mock-rules",
            "live": "mock-text",
            "insights": "mock-rules",
        },
        note=note,
    )


def _gemini() -> AIProvider:
    """Builds the Google Gemini provider (Flash + Live API)."""
    # Lazy by design: only this branch needs the google-genai SDK.
    from app.ai.gemini.analyzer import GeminiAnalyzer  # noqa: PLC0415
    from app.ai.gemini.assistant import GeminiLiveAssistant  # noqa: PLC0415
    from app.ai.gemini.insights import GeminiInsights  # noqa: PLC0415

    s = get_settings()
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


@lru_cache
def get_provider() -> AIProvider:
    """Returns the configured AI provider (built once per process).

    Returns:
        The provider selected by `AI_PROVIDER`. Outside production, a Gemini
        selection without credentials falls back to the mock provider with a
        warning so a demo never crashes.

    Raises:
        ConfigurationError: Gemini credentials are missing in production, or
            an unimplemented provider was selected.
    """
    s = get_settings()

    if s.ai_provider == "gemini":
        from app.ai.gemini.client import (  # noqa: PLC0415 - lazy by design
            gemini_configured,
        )

        if gemini_configured():
            return _gemini()
        if s.environment == "production":
            raise ConfigurationError(
                "AI_PROVIDER=gemini but no Gemini credentials are configured"
            )
        note = "GEMINI_API_KEY not set — running the offline mock provider."
        log.warning("%s", note)
        return _mock(note)

    if s.ai_provider == "openai":
        raise ConfigurationError(
            "AI_PROVIDER=openai is a placeholder; see app/ai/openai/__init__.py"
        )

    return _mock()
