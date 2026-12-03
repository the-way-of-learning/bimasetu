"""In-process pub/sub for WebSocket fan-out.

Each live console / underwriter view subscribes to a topic (a session id, or
"queue" for the underwriting queue). Publishing never blocks the pipeline: slow
subscribers drop old messages. For multi-instance deployments replace with Redis
pub/sub behind the same three methods.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections import defaultdict
from typing import Any

QUEUE_TOPIC = "queue"


class EventBus:
    """Topic-based fan-out to asyncio queues (one per subscriber)."""

    def __init__(self) -> None:
        """Creates an empty bus."""
        self._subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(
            set
        )

    def subscribe(self, topic: str) -> asyncio.Queue[dict[str, Any]]:
        """Returns a new bounded queue receiving messages for `topic`."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subs[topic].add(q)
        return q

    def unsubscribe(self, topic: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        """Stops delivering `topic` messages to `q`."""
        self._subs[topic].discard(q)

    def publish(self, topic: str, message: dict[str, Any]) -> None:
        """Delivers a message to every subscriber without blocking.

        A full queue drops its oldest message: a slow browser must never
        stall the listening pipeline.
        """
        for q in list(self._subs.get(topic, ())):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()
            q.put_nowait(message)


bus = EventBus()
