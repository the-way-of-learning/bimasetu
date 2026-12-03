# ADR 0008: No AI voice ever reaches the customer

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Product rules 1 and 2: the Executive stays in charge. An AI that speaks to the
customer would become the seller, could mis-sell on its own and blurs
accountability.

## Decision

The Gemini Live assistant streams audio only on
`/ws/sessions/{id}/assistant`, which the Executive console plays to the
Executive's earphone. There is no endpoint, event or code path that sends
assistant audio to the customer page. The customer page plays only recordings
of the Executive's own voice. The assistant's system prompt also forbids
product recommendations and underwriting decisions.

## Consequences

- Reviewers must reject any change that routes assistant audio elsewhere.
- The customer hears humans only.

## Alternatives considered

- **AI explains the policy to the customer:** faster, but it breaks the
  product's premise and its regulatory story.
