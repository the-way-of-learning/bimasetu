# ADR 0002: Deterministic guard; model output is untrusted input

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The AI classifies what the Executive said against each must-explain point
(`EXPLAINED`, `SAID_WRONGLY`, `NOT_EXPLAINED`) and spots `FORM_MISMATCH`.
Models hallucinate IDs, mislabel speakers and drift between versions. A
mis-sale record must still be correct, explainable and reproducible.

## Decision

All state changes go through `app/core/guard.py`, a deterministic state
machine with no model calls. The guard:

- validates every point ID and clause ID against the parsed policy;
- accepts status changes only from `EXECUTIVE` speech;
- writes an audit entry for every applied or rejected change;
- computes the submission lock from the checklist alone.

The AI layer proposes; the guard decides.

## Consequences

- A broken or swapped model can produce wrong *suggestions* but cannot corrupt
  the record or unlock submission.
- The guard is unit-tested without any provider (`tests/test_core.py`).
- Every new AI-derived field needs explicit validation in the guard.

## Alternatives considered

- **Let the model maintain the checklist:** simpler, but unverifiable and
  non-deterministic.
