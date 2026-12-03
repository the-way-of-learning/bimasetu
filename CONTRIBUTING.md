# Contributing

Read [AGENTS.md](AGENTS.md) first: it holds the four product rules that no
change may break. The architecture is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and the reasoning in
[docs/ADR.md](docs/ADR.md).

## Set up

```bash
cd backend && uv sync && cp .env.example .env      # AI_PROVIDER=mock works without a key
cd frontend && npm install
```

Run both with `uv run uvicorn app.main:app --reload --port 8000` and
`npm run dev`, or the whole stack with `docker compose up --build`.

## Before you open a pull request

```bash
cd backend
uv run ruff check .            # lint (Google style)
uv run ruff format .           # format
uv run pytest                  # all tests, offline

cd frontend
npm run lint
npm run build                  # strict type-check + build
```

CI runs the same commands and builds both Docker images. A red check blocks
the merge.

## Python style

We follow PEP 8 as interpreted by the
[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html),
enforced by ruff ([ADR 0010](docs/adr/0010-google-python-style-with-ruff.md)):

- 80-column lines; `ruff format` decides layout.
- Every module starts with a docstring saying **why it exists and what it must
  never do**. Every class and public function has a Google-style docstring
  (`Args:`, `Returns:`, `Raises:` where useful).
- Imports at the top, grouped stdlib / third-party / `app`. The only lazy
  imports are provider SDKs in `app/ai/factory.py` (marked `# noqa: PLC0415`).
- Type hints on every function. Prefer small, typed functions.
- Comment intent and invariants, not the obvious.
- A `# noqa` needs a reason in the same comment or the line above.

## Errors

- Raise a subclass of `app.errors.BimaSetuError`, never `HTTPException`, from
  core, services or routers. Pick the class by meaning: `NotFoundError`,
  `InvalidTransitionError`, `InvalidInputError`, `PayloadTooLargeError`,
  `SubmissionLockedError`, `ConfigurationError`, `ProviderError`.
- A new error kind is a new subclass with its own `status_code` and stable
  `code`; add it to the table in [docs/OPERATIONS.md](docs/OPERATIONS.md#error-codes).
- The `message` is shown to users: make it helpful and free of internals and
  personal data.
- Provider code converts SDK and network errors into `ProviderError`; nothing
  outside `app/ai/<provider>/` sees SDK exceptions.
- Catch broad `Exception` only at a boundary (a WebSocket loop, a background
  task, cleanup) and log it with `log.exception`; mark it `# noqa: BLE001` with
  the reason.

## Logging

- `log = logging.getLogger(__name__)` at module top. Never `print`.
- Use %-style arguments (`log.info("Sale %s submitted", case_no)`), not
  f-strings, so messages are cheap when filtered and group well in log tools.
- Log IDs and counts. **Never** log API keys, customer names, phone numbers,
  health details, transcripts, audio, request bodies or headers.
- Levels: `DEBUG` detail for developers; `INFO` lifecycle events (a sale was
  created, submitted, sealed); `WARNING` something degraded but handled (a
  provider fallback, a dropped model ID); `ERROR` a failed request or task;
  `log.exception` when the stack trace matters.
- The request ID is added automatically; do not add it to messages.

## Tests

- Tests run offline with the mock provider (`tests/conftest.py` gives each test
  a temporary database and recordings folder).
- Every bug fix comes with a test that fails without it. Rules in `app/core/`
  are tested directly; flows through the API with `TestClient`.

## Shared types

When you change a model in `backend/app/domain/models.py`, change
`frontend/src/api/types.ts` in the same PR.

## Architecture decisions

If a change touches a product rule, a module boundary, the deployment shape, a
stored data format, the API contract or a convention, add an ADR in
`docs/adr/` (copy `0000-template.md`) and list it in `docs/ADR.md`.

## Commits and pull requests

- Branch from `main`; keep PRs focused.
- Write commit messages in the imperative ("Add callback endpoint").
- Update [CHANGELOG.md](CHANGELOG.md) under *Unreleased* for user-visible
  changes, and the docs you affected.
- Never commit `.env`, recordings or databases.
