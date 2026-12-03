# Operations

How to read the logs, trace a request and handle the usual failures.

## Logs

All backend output goes to **stdout** through one logging configuration
(`app/logging_config.py`, [ADR 0011](adr/0011-structured-logging-and-error-hierarchy.md)),
including uvicorn's own lines.

`LOG_FORMAT=text` (development):

```
2026-12-03T10:15:02+0530 INFO    [3f9c1a2b7d4e5f60] bimasetu.access: POST /api/sessions -> 200 (8.4 ms)
```

`LOG_FORMAT=json` (Docker default), one object per line:

```json
{"time": "2026-12-03T04:46:15.540030+00:00", "severity": "INFO", "logger": "bimasetu.access",
 "message": "GET /api/sessions/nope -> 404 (1.6 ms)", "request_id": "47ebdf9793e3ac57f2603f0db25981ae",
 "http_method": "GET", "http_path": "/api/sessions/nope", "http_status": 404, "duration_ms": 1.6}
```

| Field        | Meaning |
| ------------ | ------- |
| `time`       | UTC, ISO 8601. |
| `severity`   | `DEBUG` … `CRITICAL`. Google Cloud Logging reads this field as the level. |
| `logger`     | Module that wrote the line. `bimasetu.access` = one line per HTTP request. |
| `message`    | Human-readable text. |
| `request_id` | Correlation ID (see below); `-` outside a request (startup, background work). |
| `http_*`, `duration_ms` | Access-log fields. |
| `exception`  | Stack trace, only on errors. |

Useful loggers:

| Logger                        | What it tells you |
| ----------------------------- | ----------------- |
| `bimasetu`                    | Startup line (version, environment, provider, models, products) and shutdown. |
| `bimasetu.access`             | Every HTTP request: method, path, status, duration. Health probes at `DEBUG`. |
| `app.services.session_service`| Sale lifecycle: created, submitted, decision, sealed, deleted, callback. |
| `app.api.ws`                  | WebSocket connect/disconnect per session. |
| `app.ai.factory`              | Which provider was chosen, and fallback warnings. |
| `app.ai.gemini.*`             | Provider errors (status code, model), never prompts or audio. |
| `app.api.errors`              | Every domain error returned to a client (`INFO` for 4xx, `ERROR` for 5xx). |

### What is never logged

API keys, customer names, phone numbers, health details, transcripts, audio,
query strings, headers or request bodies. Logs carry IDs (session, case,
request) and counts only. Reviewers reject changes that log more. If a
customer's data must be investigated, use the stored session through the
application, not logs.

## Request IDs

Every HTTP response carries `X-Request-ID`. The backend accepts the caller's
value if it is a safe token (`[A-Za-z0-9._-]`, at most 64 characters),
otherwise it generates one. The bundled nginx sets it to its own
`$request_id`, so nginx and backend logs share the ID. Error bodies repeat it:

```json
{"detail": "Not found: session abc", "code": "not_found", "request_id": "47ebdf97..."}
```

To investigate a user's report: ask for the request ID shown in the error, then
filter logs on it, for example
`docker compose logs backend | grep 47ebdf97` or, in Cloud Logging,
`jsonPayload.request_id="47ebdf97..."`.

## Error codes

Every error response has the shape `{"detail", "code", "request_id", ...}`.
`detail` is safe to show to the user; `code` is stable for programs.

| HTTP | `code`               | Raised when | Action |
| ---- | -------------------- | ----------- | ------ |
| 404  | `not_found`          | Unknown session, product, clip, callback, needs recording. | Check the ID; the sale may have been deleted. |
| 409  | `invalid_transition` | Action not allowed in the sale's current state (e.g. decision before submit, deleting a submitted sale). | Expected; the UI explains it. |
| 413  | `payload_too_large`  | Audio upload above its limit (e.g. voice note over 60 s). | Expected. |
| 422  | `invalid_input`      | Audio too short or malformed input. FastAPI validation errors also use 422 (with a list `detail`). | Expected. |
| 423  | `submission_locked`  | Submit while points are unexplained or flags unresolved. Body has `lock` with the reasons. | Expected; that is the product working ([ADR 0006](adr/0006-server-side-submission-lock.md)). |
| 500  | `internal_error`     | Unhandled exception. The stack trace is in the logs under the request ID; the client sees nothing more. | **Bug.** Find the trace by request ID. |
| 500  | `configuration_error`| Misconfiguration detected at runtime. | Fix the environment, restart. |
| 500  | `policy_parse_error` | A policy Markdown file is invalid (normally stops startup). | Fix the file under `app/data/policies/`. |
| 502  | `ai_provider_error`  | Gemini returned an error, invalid output or was unreachable. | Check Gemini status, quota and the key; see runbook. |

WebSockets report errors as `{"type": "error", "message": "..."}` messages;
an unknown session closes the socket with code `4404`.

## Runbook

**Backend does not become healthy / exits at startup.** Read the last lines of
`docker compose logs backend`.
- `ConfigurationError: ... GEMINI_API_KEY` — production without credentials.
  Set the key (or Vertex AI), or `AI_PROVIDER=mock` for a demo.
- `PolicyParseError` — a policy file is malformed; the message names the file.
- Permission denied on `/data` — the volume must be writable by uid 10001.

**`/api/ready` returns 503 for a long time.** Startup has not finished; look
for an exception after "Waiting for application startup".

**Many `ai_provider_error` (502).** Look at the `app.ai.gemini` warnings: the
status code tells you which. `429` — quota; raise it or slow down. `401/403` —
bad key or project. `404` — the model name is not available to your key; set
`GEMINI_*_MODEL` (list models with `uv run python -m app.ai.gemini.check`).
"unreachable" — network or DNS egress from the container.

**Transcript stays on "transcribing…".** One analysis per sentence failed; the
console shows "Analysis failed for one sentence." Check the 502 causes above.

**Assistant says "Assistant connection lost. Try again."** The Gemini Live
connection dropped. The Executive can press Ask again. Persistent failures:
check `GEMINI_LIVE_MODEL` and Live API quota.

**Microphone does not start in the browser.** The page is not on HTTPS (or
localhost), or the `Permissions-Policy` was changed. See
[DEPLOYMENT.md](DEPLOYMENT.md#2-tls-is-required-outside-localhost).

**WebSocket keeps reconnecting behind a proxy.** The proxy does not forward
`Upgrade` headers or has a short idle timeout. Allow upgrades on `/ws/` and set
a timeout of at least an hour.

**Disk filling up.** Recordings grow with every sale (16 kHz mono PCM ≈
1.9 MB per minute). Monitor the `/data` volume, archive old sales according to
your retention policy, and back up before deleting.

## Metrics in the product

The console shows sentence-to-tick latency (p50/p95) and a running cost
estimate per sale (`app/core/metrics.py`); `GET /api/telemetry` returns them
across sales. Prices are configured in [CONFIGURATION.md](CONFIGURATION.md#cost-meter).
