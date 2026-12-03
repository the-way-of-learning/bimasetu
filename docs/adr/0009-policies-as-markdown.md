# ADR 0009: Policies are Markdown files with YAML frontmatter and clause IDs

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Every flag must cite a clause ID of the exact product version. Product teams,
not developers, own policy wording.

## Decision

Each product is `app/data/policies/<id>.md`: YAML frontmatter (id, version,
need type, must-explain points, form fields) and a body with `[CL-x.y]` clause
markers. `app/core/policy_kb.py` parses and validates them at startup; a
malformed file raises `PolicyParseError` and the process exits.

## Consequences

- Policy changes are reviewable diffs; versions are explicit.
- A broken policy file stops deployment instead of producing silent bad flags.

## Alternatives considered

- **Database tables / CMS:** heavier; no review trail for the MVP.
