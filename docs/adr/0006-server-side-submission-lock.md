# ADR 0006: Submission lock enforced on the server (HTTP 423)

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Product rule 3: a sale cannot be submitted until every point is explained and
every flag resolved. A disabled button can be bypassed by anyone with
developer tools or curl.

## Decision

`POST /api/sessions/{id}/submit` asks the guard for the lock state. If locked,
it raises `SubmissionLockedError`, answered as **423 Locked** with the lock
detail in the body (`{"code": "submission_locked", "lock": {...}}`). The
frontend button only mirrors that state.

## Consequences

- The rule holds for any client, including scripts.
- The frontend can show exactly what is still missing from the 423 body.

## Alternatives considered

- **409 Conflict / 400:** less precise; 423 states that the resource is locked.
