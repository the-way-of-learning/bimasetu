# ADR 0003: Swappable AI provider behind abstract interfaces

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The challenge targets Google Gemini, but demos must run offline, tests must be
key-free and deterministic, and an insurer may mandate another vendor.

## Decision

`app/ai/base.py` defines three interfaces: `ConversationAnalyzer`,
`PrivateAssistant` and `InsightsEngine`. Each provider lives in
`app/ai/<provider>/` and is selected by `AI_PROVIDER` in `app/ai/factory.py`.
No module outside `app/ai/<provider>/` may import a provider SDK
(`google.genai`, `openai`). Prompt text is provider-agnostic
(`app/ai/prompts.py`).

Providers: `gemini` (Flash for analysis, Live API for the voice assistant),
`mock` (deterministic, scenario-driven), `openai` (stub).

## Consequences

- Tests run with `AI_PROVIDER=mock` and no network.
- In `development`, a missing Gemini key falls back to `mock` with a warning;
  in `production` it fails startup (see ADR 0011).
- Adding a provider touches only its folder and the factory.

## Alternatives considered

- **LangChain-style abstraction:** heavy, and hides the Live API's streaming
  model that the assistant depends on.
