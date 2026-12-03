"""Gemini connectivity check, run as `uv run python -m app.ai.gemini.check`.

Lists the Gemini models your credentials can see (to pick GEMINI_*_MODEL
values) and runs a tiny call against GEMINI_ANALYSIS_MODEL. A command-line
tool: it prints to stdout on purpose.
"""

from __future__ import annotations

import asyncio

from app.ai.gemini.client import gemini_configured, get_client
from app.config import get_settings


async def main() -> None:
    """Prints visible models and one sample translation."""
    if not gemini_configured():
        print(
            "No Gemini credentials. Set GEMINI_API_KEY "
            "(or Vertex settings) in backend/.env"
        )
        return
    client = get_client()
    print("Models (filtered to flash / live / audio):")
    for m in client.models.list():
        name = m.name or ""
        if any(k in name for k in ("flash", "live", "audio")):
            print("  ", name, getattr(m, "supported_actions", ""))
    s = get_settings()
    resp = await client.aio.models.generate_content(
        model=s.gemini_analysis_model,
        contents="Translate to English: 'paisa wapas milega'. One line.",
    )
    print(f"\n{s.gemini_analysis_model} says:", (resp.text or "").strip())


if __name__ == "__main__":
    asyncio.run(main())
