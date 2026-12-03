"""Request context middleware: request IDs and one access-log line per call.

Why it exists: every log line written while handling a request should be
traceable to that request, and the client should be able to quote an ID when
reporting a problem. This middleware:

  * takes `X-Request-ID` from the caller (a load balancer or the frontend) if
    it is a short, safe token, or generates one;
  * stores it in `request_id_var` so every log record carries it;
  * echoes it back in the `X-Request-ID` response header;
  * logs method, path, status and duration once per HTTP request;
  * is the last line of defence: an unhandled exception is logged with its
    stack trace and answered with a generic 500 JSON body carrying the request
    ID, so internals never leak to the client.

It is plain ASGI (not BaseHTTPMiddleware) so WebSockets and streaming
responses pass through untouched. It never logs query strings, headers or
bodies: those may carry customer data.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.logging_config import request_id_var

log = logging.getLogger("bimasetu.access")

REQUEST_ID_HEADER = "x-request-id"
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
# Health checks run every few seconds in production; keep them out of INFO.
_QUIET_PATHS = frozenset({"/api/health", "/api/ready"})


def _incoming_request_id(scope: Scope) -> str | None:
    """Returns the caller's X-Request-ID if it is a safe token."""
    for name, value in scope.get("headers", []):
        if name == REQUEST_ID_HEADER.encode():
            candidate = value.decode("latin-1")
            return candidate if _SAFE_ID.match(candidate) else None
    return None


async def _send_internal_error(send: Send, request_id: str) -> None:
    """Sends a generic 500 JSON response that carries the request ID."""
    body = json.dumps(
        {
            "detail": "Internal server error",
            "code": "internal_error",
            "request_id": request_id,
        }
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 500,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (REQUEST_ID_HEADER.encode(), request_id.encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class RequestContextMiddleware:
    """Assigns a request ID and writes the access log."""

    def __init__(self, app: ASGIApp) -> None:
        """Wraps an ASGI app.

        Args:
            app: The application to wrap.
        """
        self.app = app

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        """Handles one ASGI connection."""
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid.uuid4().hex[:16]
        token = request_id_var.set(request_id)
        try:
            if scope["type"] == "websocket":
                await self.app(scope, receive, send)
                return
            await self._handle_http(scope, receive, send, request_id)
        finally:
            request_id_var.reset(token)

    async def _handle_http(
        self, scope: Scope, receive: Receive, send: Send, request_id: str
    ) -> None:
        """Runs an HTTP request, adds the header and logs the outcome."""
        start = time.perf_counter()
        status = 500
        started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                headers = list(message.get("headers", []))
                headers.append(
                    (REQUEST_ID_HEADER.encode(), request_id.encode())
                )
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            # Last line of defence; see the module docstring.
            log.exception("Unhandled error on %s", scope.get("path", ""))
            status = 500
            if not started:
                await _send_internal_error(send, request_id)
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            path = scope.get("path", "")
            level = (
                logging.DEBUG
                if path in _QUIET_PATHS and status < 400
                else logging.INFO
            )
            log.log(
                level,
                "%s %s -> %d (%.1f ms)",
                scope.get("method", "-"),
                path,
                status,
                duration_ms,
                extra={
                    "http_method": scope.get("method"),
                    "http_path": path,
                    "http_status": status,
                    "duration_ms": round(duration_ms, 1),
                },
            )
