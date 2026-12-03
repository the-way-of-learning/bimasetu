"""Domain exceptions shared by every layer of the backend.

Why this module exists: services, the guard and the API all need to talk about
the same failures ("this sale does not exist", "this action is not allowed
now", "submission is locked"). Defining them once, outside FastAPI, keeps the
deterministic core free of any web framework and lets `app/api/errors.py` map
each one to exactly one HTTP status in a single place.

Rules:
  * Never put customer PII or secrets in an exception message: messages are
    returned to the client and written to the logs.
  * Raise the most specific subclass; handlers rely on `status_code` and
    `code`, never on parsing the message.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:
    from app.domain.models import LockState


class BimaSetuError(Exception):
    """Base class for every expected, client-visible failure.

    Attributes:
        status_code: HTTP status the API layer returns for this error.
        code: Stable, machine-readable error code sent to the client.
        message: Human-readable explanation, safe to show in the UI.
    """

    status_code: ClassVar[int] = 400
    code: ClassVar[str] = "bad_request"

    def __init__(self, message: str) -> None:
        """Creates the error.

        Args:
            message: Explanation safe to show to the user and to log.
        """
        super().__init__(message)
        self.message = message

    def payload(self) -> dict[str, Any]:
        """Returns extra JSON fields to add to the error response body."""
        return {}


class NotFoundError(BimaSetuError, KeyError):
    """A session, clip, product, form field or case does not exist.

    Also a `KeyError`, so lookups that historically raised `KeyError` keep
    working for existing callers.
    """

    status_code = 404
    code = "not_found"

    def __init__(self, what: str, message: str | None = None) -> None:
        """Creates the error.

        Args:
            what: Identifier of the missing thing, e.g. a session ID.
            message: User-facing text; defaults to "Not found: <what>".
        """
        super().__init__(message or f"Not found: {what}")
        self.what = what

    def __str__(self) -> str:
        """Returns the message (KeyError would otherwise add quotes)."""
        return self.message


class InvalidTransitionError(BimaSetuError):
    """An action is not allowed in the sale's current status."""

    status_code = 409
    code = "invalid_transition"


class SubmissionLockedError(BimaSetuError):
    """Submission was attempted while must-explain items are still open.

    The server-side lock is a product rule (AGENTS.md rule 3); the response
    carries the open items so the console can show what is missing.
    """

    status_code = 423
    code = "submission_locked"

    def __init__(self, lock: LockState) -> None:
        """Creates the error.

        Args:
            lock: The lock state that blocked submission.
        """
        super().__init__(
            f"Submission locked: {len(lock.open_items)} open item(s)"
        )
        self.lock = lock

    def payload(self) -> dict[str, Any]:
        """Adds the lock state to the response body."""
        return {"lock": self.lock.model_dump(mode="json")}


class InvalidInputError(BimaSetuError):
    """The request is well-formed but its content cannot be used."""

    status_code = 422
    code = "invalid_input"


class PayloadTooLargeError(BimaSetuError):
    """An uploaded recording is longer or larger than allowed."""

    status_code = 413
    code = "payload_too_large"


class PolicyParseError(BimaSetuError):
    """An approved policy file in `app/data/policies` is malformed.

    Raised at startup so a broken policy can never reach a live sale.
    """

    status_code = 500
    code = "policy_parse_error"


class ConfigurationError(BimaSetuError):
    """The server is misconfigured (e.g. missing AI credentials in prod).

    Raised at startup so a broken deployment fails fast and loudly.
    """

    status_code = 500
    code = "configuration_error"


class ProviderError(BimaSetuError):
    """The AI provider failed or returned unusable output."""

    status_code = 502
    code = "ai_provider_error"
