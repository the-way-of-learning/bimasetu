"""Maps domain exceptions to HTTP responses, in exactly one place.

Every `BimaSetuError` becomes a JSON body of the same shape:

    {"detail": "<message>", "code": "<machine code>", "request_id": "<id>",
     ...error-specific fields (e.g. "lock" for 423)}

`detail` is kept because the frontend (and FastAPI's own errors) use it.
Unexpected exceptions are handled by `RequestContextMiddleware`, which logs
the stack trace and returns a generic 500 so internals never reach a client.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.errors import BimaSetuError
from app.logging_config import request_id_var

log = logging.getLogger(__name__)


_SERVER_ERROR = 500


async def _domain_error(_: Request, exc: BimaSetuError) -> JSONResponse:
    """Turns a BimaSetuError into its JSON response."""
    if exc.status_code >= _SERVER_ERROR:
        log.error("%s: %s", exc.code, exc.message)
    else:
        log.info("%s (%d): %s", exc.code, exc.status_code, exc.message)
    return JSONResponse(
        {
            "detail": exc.message,
            "code": exc.code,
            "request_id": request_id_var.get(),
            **exc.payload(),
        },
        status_code=exc.status_code,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Registers the domain-error handler on an app.

    Args:
        app: The FastAPI application.
    """
    app.add_exception_handler(BimaSetuError, _domain_error)  # type: ignore[arg-type]
