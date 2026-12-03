# ADR 0010: Google Python Style Guide, enforced by ruff

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The code is meant to be audited, and contributors arrive with different
habits. Style debates in review waste time.

## Decision

We follow PEP 8 as interpreted by the
[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html),
enforced mechanically by ruff (`backend/pyproject.toml`):

- 80-column lines, double quotes, `ruff format` as the formatter;
- Google-convention docstrings (`pydocstyle`), every module, class and public
  function documented;
- lint rules `E W F I N D B UP SIM C4 RET LOG G BLE S PLC0415`;
- documented exceptions: tests (asserts, no docstrings), localized strings in
  `trust.py` and prompt text in `prompts.py` may exceed 80 columns.

CI fails on `ruff check` or `ruff format --check`.

## Consequences

- No style comments in review; the linter is the authority.
- Imports at module top (PLC0415) except documented lazy provider imports.

## Alternatives considered

- **black + flake8 + isort + pydocstyle:** same result, four tools.
- **pylint with Google's pylintrc:** slower, noisier.
