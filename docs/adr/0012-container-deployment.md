# ADR 0012: Two containers: nginx web + single-worker uvicorn API

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The app must be deployable by an insurer's IT team or a judge with only
Docker. The browser needs the frontend and the API on one origin (microphone
permission and cookies are origin-scoped, and WebSockets must be proxied).

## Decision

- `backend/Dockerfile`: multi-stage, uv-managed venv, non-root user (uid
  10001), data on a `/data` volume, `ENVIRONMENT=production`,
  `LOG_FORMAT=json`, health check on `/api/ready`, one uvicorn worker
  (ADR 0004).
- `frontend/Dockerfile`: Vite build, served by unprivileged nginx on 8080,
  proxying `/api` and `/ws` to the backend, with security headers and
  immutable caching for hashed assets.
- `docker-compose.yml` wires both, with a named volume.
- TLS is terminated in front (load balancer / reverse proxy); browsers allow
  the microphone only on HTTPS or localhost.

## Consequences

- Runs anywhere Docker runs: a VM, Cloud Run (with a single instance and a
  mounted volume), or Kubernetes with a PVC.
- The backend image does not serve the SPA; the two can be released
  separately.

## Alternatives considered

- **FastAPI serving the built SPA:** one container, but mixes static caching
  and API concerns and needs a Python rebuild for UI changes.
