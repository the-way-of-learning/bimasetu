# ADR 0007: The Trust Record hash is computed once, in code

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Product rule 4: the customer and the insurer hold the same record. If a model
produced or touched the sealed text, the two copies could differ, and nobody
could reproduce the seal.

## Decision

`app/core/trust.py` builds the Trust Record from stored data with a canonical
JSON serialisation (sorted keys, fixed separators) and seals it with SHA-256.
No model is involved in building or hashing it. The record is sealed once;
both the customer page and the underwriter view read the same stored record.

## Consequences

- Anyone can recompute the hash from the record and compare.
- Any change to the record schema changes hashes; old records keep their
  stored copy and hash.

## Alternatives considered

- **Digital signatures (KMS):** stronger proof of origin; a natural next step
  once there is an insurer key. SHA-256 is enough to show integrity for the MVP.
