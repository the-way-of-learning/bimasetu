"""FastAPI dependency helpers shared by the routers.

Pulls the singletons created in `main.lifespan` off `app.state`, and reads
raw audio uploads safely.
"""

from __future__ import annotations

from fastapi import Request

from app.errors import InvalidInputError, PayloadTooLargeError
from app.services.session_service import SessionService

#: PCM16 mono at 16 kHz: two bytes per sample.
PCM_BYTES_PER_SECOND = 16_000 * 2


def get_service(request: Request) -> SessionService:
    """Returns the process-wide SessionService."""
    return request.app.state.service


async def read_pcm_body(
    request: Request,
    *,
    min_seconds: float,
    max_seconds: float,
    too_short: str,
    too_long: str,
) -> bytes:
    """Reads a raw PCM16 upload, stopping as soon as it is too large.

    The body is streamed, so an oversized upload is rejected without being
    held in memory.

    Args:
        request: The incoming request (application/octet-stream body).
        min_seconds: Shortest accepted recording.
        max_seconds: Longest accepted recording.
        too_short: Message shown when the recording is too short.
        too_long: Message shown when the recording is too long.

    Returns:
        The PCM bytes, trimmed to a whole number of samples.

    Raises:
        InvalidInputError: Shorter than `min_seconds`.
        PayloadTooLargeError: Longer than `max_seconds`.
    """
    limit = int(max_seconds * PCM_BYTES_PER_SECOND)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise PayloadTooLargeError(too_long)
    if len(body) < min_seconds * PCM_BYTES_PER_SECOND:
        raise InvalidInputError(too_short)
    return bytes(body[: len(body) - len(body) % 2])
