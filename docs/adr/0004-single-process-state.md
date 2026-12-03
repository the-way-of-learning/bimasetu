# ADR 0004: Single process, SQLite document store, in-memory event bus

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

An MVP for a challenge, deployed by a small team. Live state (VAD buffers, the
WebSocket fan-out, the Gemini Live session) is per-connection and lives in
memory. Sessions are JSON documents with no relational queries beyond
"list recent".

## Decision

- One uvicorn worker per deployment.
- Sessions are stored as JSON documents in SQLite (`app/store/repository.py`)
  on a persistent volume.
- Events fan out through an in-process bus (`app/services/event_bus.py`).

## Consequences

- Zero external infrastructure: one container plus a volume.
- **No horizontal scaling.** Two workers or replicas would split WebSocket
  subscribers and race on SQLite. Scale up, not out.
- To scale out later: move sessions to Postgres/Firestore, the bus to Redis or
  Pub/Sub, and recordings to object storage (GCS). The repository and bus
  interfaces were kept narrow so this is a swap, not a rewrite.

## Alternatives considered

- **Postgres + Redis from day one:** more moving parts than the MVP needs.
