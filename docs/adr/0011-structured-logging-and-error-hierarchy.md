# ADR 0011: Structured logging with request IDs and a domain error hierarchy

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Routers raised ad-hoc `HTTPException`s with varying bodies; logs had no common
format and no way to tie a line to a request; unexpected exceptions could leak
internals; a missing API key in production silently ran the mock provider.

## Decision

- `app/errors.py`: `BimaSetuError` subclasses carry an HTTP status and a stable
  machine `code`. Core and service code raise them; `app/api/errors.py` maps
  them to `{"detail", "code", "request_id", ...extras}`.
- `app/api/middleware.py` (pure ASGI): accepts or generates `X-Request-ID`,
  logs one line per request, and turns any unhandled exception into a generic
  500 with the request ID (stack trace logged, never returned).
- `app/logging_config.py`: one `dictConfig` for the app and uvicorn;
  `LOG_FORMAT=text|json`; JSON uses `severity` for Google Cloud Logging.
- `ENVIRONMENT=production` makes misconfiguration fatal at startup
  (`ConfigurationError`).
- Logs carry IDs and counts only, never keys, names, phone numbers,
  transcripts or audio.

## Consequences

- Clients get one error shape; the frontend's `detail` contract is unchanged.
- Support can find every log line of a failed request by its ID.

## Alternatives considered

- **structlog / loguru:** nice, but the standard library is enough and keeps
  uvicorn's loggers in one config.
