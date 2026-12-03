"""Live telemetry: sentence-to-tick latency (p50/p95) and the cost meter.

Latency definition (shown on screen, per the POC requirements):
    T0 = moment the utterance ended (VAD close, or typed line received)
    T1 = moment the updated checklist was pushed to the Executive's screen

Cost: provider-reported token usage x configured per-token prices, in INR. It
is an estimate and is labelled as one in the UI.
"""

from __future__ import annotations

import math

from app.ai.base import Usage
from app.config import Settings
from app.domain.models import Metrics


def percentile(values: list[int], pct: float) -> int | None:
    """Nearest-rank percentile; None when there is no data yet."""
    if not values:
        return None
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, math.ceil(pct / 100 * len(ordered)) - 1))
    return ordered[k]


def latency_summary(m: Metrics) -> dict[str, int | None]:
    """Summarises sentence-to-tick and assistant latencies for the UI.

    Args:
        m: The sale's metrics.

    Returns:
        Last, p50 and p95 latency in ms, the sample count, and the
        assistant's last / p50 first-reply latency.
    """
    return {
        "last_ms": m.latencies_ms[-1] if m.latencies_ms else None,
        "p50_ms": percentile(m.latencies_ms, 50),
        "p95_ms": percentile(m.latencies_ms, 95),
        "count": len(m.latencies_ms),
        "assistant_last_ms": m.assistant_latencies_ms[-1]
        if m.assistant_latencies_ms
        else None,
        "assistant_p50_ms": percentile(m.assistant_latencies_ms, 50),
    }


def usage_cost_inr(u: Usage, s: Settings) -> float:
    """Estimates the INR cost of one provider call from its token usage.

    Args:
        u: Token usage reported by the provider.
        s: Settings holding per-million-token prices and the USD rate.

    Returns:
        The estimated cost in INR.
    """
    if u.kind == "live":
        usd = (
            u.input_tokens * s.price_live_input_per_m
            + u.output_tokens * s.price_live_output_per_m
        )
    else:
        text_in = max(u.input_tokens - u.audio_input_tokens, 0)
        usd = (
            text_in * s.price_analysis_input_per_m
            + u.audio_input_tokens * s.price_analysis_audio_input_per_m
            + u.output_tokens * s.price_analysis_output_per_m
        )
    return usd / 1_000_000 * s.usd_to_inr


def record_usage(m: Metrics, u: Usage, s: Settings) -> None:
    """Adds one call's tokens, audio seconds and cost to a sale's metrics."""
    m.input_tokens += u.input_tokens
    m.output_tokens += u.output_tokens
    m.audio_seconds += u.audio_seconds
    m.cost_inr = round(m.cost_inr + usage_cost_inr(u, s), 4)
