"""Shared Google Gen AI client + helpers for the Gemini provider.

Supports both Google AI Studio (GEMINI_API_KEY) and Vertex AI on Google Cloud
(GOOGLE_GENAI_USE_VERTEXAI=true + GOOGLE_CLOUD_PROJECT/LOCATION, Application
Default Credentials). Only files under app/ai/gemini/ may import google.genai.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from google import genai

from app.ai.base import Usage
from app.config import get_settings


def gemini_configured() -> bool:
    """Returns True if an AI Studio key or a Vertex AI project is set."""
    s = get_settings()
    return bool(s.gemini_api_key) or (
        s.google_genai_use_vertexai and bool(s.google_cloud_project)
    )


@lru_cache
def get_client() -> genai.Client:
    """Returns the shared Gen AI client for generate_content calls."""
    s = get_settings()
    if s.google_genai_use_vertexai:
        return genai.Client(
            vertexai=True,
            project=s.google_cloud_project,
            location=s.google_cloud_location,
        )
    return genai.Client(api_key=s.gemini_api_key)


@lru_cache
def get_live_client() -> genai.Client:
    """Client for the Live API.

    AI Studio serves Live models only on v1alpha (v1beta returns 404).
    """
    s = get_settings()
    if s.google_genai_use_vertexai:
        return get_client()
    return genai.Client(
        api_key=s.gemini_api_key, http_options={"api_version": "v1alpha"}
    )


def usage_from_metadata(
    meta: Any, kind: str = "analysis", audio_seconds: float = 0.0
) -> Usage:
    """Converts Gemini usage metadata into the provider-neutral `Usage`.

    Args:
        meta: `usage_metadata` from a generate_content or Live response.
        kind: Which cost bucket the call belongs to.
        audio_seconds: Seconds of audio sent with the call.

    Returns:
        Token counts for the cost meter (zeros if `meta` is None).
    """
    if meta is None:
        return Usage(kind=kind, audio_seconds=audio_seconds)  # type: ignore[arg-type]
    audio_in = 0
    for d in getattr(meta, "prompt_tokens_details", None) or []:
        if str(getattr(d, "modality", "")).upper().endswith("AUDIO"):
            audio_in += d.token_count or 0
    out = (
        getattr(meta, "candidates_token_count", None)
        or getattr(meta, "response_token_count", None)
        or 0
    )
    return Usage(
        kind=kind,  # type: ignore[arg-type]
        input_tokens=meta.prompt_token_count or 0,
        audio_input_tokens=audio_in,
        output_tokens=out + (getattr(meta, "thoughts_token_count", None) or 0),
        audio_seconds=audio_seconds,
    )
