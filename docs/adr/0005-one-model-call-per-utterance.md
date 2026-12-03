# ADR 0005: One multimodal model call per utterance

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Each sentence needs a transcript in the original language, an English
translation, the speaker and the checklist verdicts. Chaining
speech-to-text → translation → classification triples latency and cost and
compounds errors. The demo shows sentence-to-tick latency (p50/p95).

## Decision

The energy-based VAD (`app/core/vad.py`) cuts the PCM stream into utterances.
Each utterance's WAV, plus the policy grounding text and recent context, goes
to **one** structured-output call (`ConversationAnalyzer.analyze`) that returns
transcript, translation, speaker and verdicts together. Latency and token cost
are recorded per call (`app/core/metrics.py`).

## Consequences

- Lower latency and cost; one place to tune prompts.
- A single bad response affects one sentence only; the pipeline reports
  "Analysis failed for one sentence." and continues.

## Alternatives considered

- **Separate STT + MT + classifier:** more control, worse latency.
- **Streaming the whole conversation into Live API:** no structured output per
  sentence and no deterministic boundary for the guard.
