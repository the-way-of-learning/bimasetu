# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Domain exception hierarchy (`app/errors.py`) with a uniform error body
  `{"detail", "code", "request_id"}` for every API error.
- Request-context middleware: `X-Request-ID` on every response, one access-log
  line per request, and a generic 500 for unhandled errors.
- Central logging setup (`app/logging_config.py`): text or JSON
  (`LOG_FORMAT`), level (`LOG_LEVEL`), request IDs on every line.
- `ENVIRONMENT` setting; in `production`, missing AI credentials fail startup.
- Readiness probe `GET /api/ready` next to the liveness probe `/api/health`.
- Docker images for the backend (non-root, single worker, `/data` volume) and
  the frontend (nginx proxying `/api` and `/ws`, security headers), plus
  `docker-compose.yml`.
- GitHub Actions CI: ruff, pytest, frontend lint and build, Docker builds.
- Documentation: architecture, 13 ADRs, deployment, configuration, operations,
  API, security and contributing guides.
- Tests for error responses, request IDs, upload limits, probes and logging
  (33 tests in total).

### Changed

- Python code follows the Google Python Style Guide, enforced by ruff
  (80 columns, Google docstrings, import order, bandit checks).
- Audio uploads are streamed with size limits (413) and minimum lengths (422).
- Gemini SDK and network errors are converted to `ai_provider_error` (502);
  the assistant no longer sends raw exception text to the browser.
- The guard records and skips an unknown clause instead of failing an
  assertion.

### Fixed

- Gemini network errors are caught through `httpx2`, the HTTP client
  `google-genai` actually uses.

## [0.1.0] - 2026-12-03

### Added

- First MVP: live listening and translation, must-explain checklist with
  clause citations, form-mismatch detection, server-side submission lock,
  private Gemini Live assistant for the Executive, underwriter report,
  customer verification with voice confirmation, sealed Trust Record,
  per-sale recordings, needs discovery and insights.
