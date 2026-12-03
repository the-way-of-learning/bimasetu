# ADR 0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

BimaSetu is meant to be audited: a regulator, an insurer's IT team or a new
contributor must be able to see *why* the system is shaped the way it is, not
only what the code does. Several choices (no AI voice to the customer, the
server-side lock, code-computed hashes) look like arbitrary restrictions unless
the reasoning is written down.

## Decision

We keep lightweight Architecture Decision Records (Michael Nygard's format) in
`docs/adr/NNNN-title.md`, indexed in [`docs/ADR.md`](../ADR.md). A new ADR is
written for any change that affects a product rule, a module boundary, the
deployment shape, a data format or a cross-cutting convention.
ADRs are immutable once accepted; a change of mind is a new ADR that
supersedes the old one.

## Consequences

- Reviewers can reject a PR that changes a recorded decision without a new ADR.
- Some decisions made before this ADR are recorded retroactively (0002–0013).

## Alternatives considered

- **Wiki pages:** drift from the code and are not reviewed with it.
- **Comments only:** module docstrings already explain local invariants, but
  they cannot hold cross-module trade-offs.
