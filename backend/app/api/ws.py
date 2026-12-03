"""
WebSockets.

/ws/sessions/{id}/live       Executive console + underwriter views.
    client -> server : binary PCM16 mono 16 kHz (listening stream), or JSON {"type":"ping"},
                       {"type":"recording_stopped"}, {"type":"focus","point_id": str | null}
    server -> client : {"type":"snapshot", ...}  full state after every change
                       {"type":"event", "kind": "alert"|"tick"|"corrected"|...}
                       {"type":"level"|"utterance_captured"|"error", ...}

/ws/sessions/{id}/assistant  PRIVATE Executive assistant ("Kya baaki hai?").
    client -> server : binary PCM16 16 kHz (push-to-talk mic), JSON {"type":"text","text":..},
                       {"type":"end_turn"}, {"type":"stop"}
    server -> client : binary PCM16 24 kHz (assistant voice, Executive earphone ONLY)
                       JSON {"type":"ready","mode":"audio"|"text"}, {"type":"text"|"input_transcript"|
                       "interrupted"|"turn_complete"|"tool"|"latency"|"error", ...}

There is deliberately no endpoint that plays assistant audio to the customer.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.ai.base import AssistantTools
from app.core.guard import InvalidTransition
from app.services.event_bus import QUEUE_TOPIC
from app.services.live_pipeline import LiveListener
from app.services.session_service import NotFound, SessionService

log = logging.getLogger(__name__)
router = APIRouter()


def _svc(ws: WebSocket) -> SessionService:
    return ws.app.state.service


@router.websocket("/ws/sessions/{session_id}/live")
async def live(ws: WebSocket, session_id: str) -> None:
    svc = _svc(ws)
    try:
        session = svc.get(session_id)
    except NotFound:
        await ws.close(code=4404)
        return
    await ws.accept()
    send_lock = asyncio.Lock()

    async def send(msg: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(msg, default=str))

    queue = svc.bus.subscribe(session_id)
    listener = LiveListener(session_id, svc, send)
    await send({"type": "snapshot", **svc.snapshot(session)})

    async def pump() -> None:  # bus -> this socket
        while True:
            await send(await queue.get())

    pump_task = asyncio.create_task(pump())
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes"):
                await listener.feed(msg["bytes"])
            elif msg.get("text"):
                data = json.loads(msg["text"])
                if data.get("type") == "ping":
                    await send({"type": "pong"})
                elif data.get("type") == "recording_stopped":
                    await listener.stop_recording()
                elif data.get("type") == "focus":
                    pid = data.get("point_id")
                    try:
                        await svc.set_focus(session_id, pid if isinstance(pid, str) else None)
                    except (KeyError, InvalidTransition) as e:
                        await send({"type": "error", "message": f"Cannot focus that point: {e}"})
    except WebSocketDisconnect:
        pass
    finally:
        pump_task.cancel()
        svc.bus.unsubscribe(session_id, queue)
        await listener.close()


@router.websocket("/ws/queue")
async def queue_ws(ws: WebSocket) -> None:
    """Underwriting queue: notifies when any case changes, client then refetches."""
    svc = _svc(ws)
    await ws.accept()
    q = svc.bus.subscribe(QUEUE_TOPIC)
    try:
        while True:
            await ws.send_text(json.dumps(await q.get()))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        svc.bus.unsubscribe(QUEUE_TOPIC, q)


@router.websocket("/ws/sessions/{session_id}/assistant")
async def assistant(ws: WebSocket, session_id: str) -> None:
    svc = _svc(ws)
    try:
        svc.get(session_id)
    except NotFound:
        await ws.close(code=4404)
        return
    await ws.accept()

    tools = AssistantTools(
        get_checklist_status=lambda: svc.checklist_status(session_id),
        get_clause=lambda cid: svc.clause_info(session_id, cid),
        system_context=lambda: svc.assistant_context(session_id),
    )
    try:
        conv = await svc.provider.assistant.open(tools)
    except Exception as e:
        log.exception("Could not open private assistant")
        await ws.send_text(json.dumps({"type": "error", "message": f"Assistant unavailable: {e}"}))
        await ws.close()
        return

    svc.assistant_active.add(session_id)
    send_lock = asyncio.Lock()
    asked_at: float | None = None  # perf_counter when the Executive finished asking
    muted = False  # Executive pressed Stop: drop the rest of this answer

    async def send_json(msg: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(msg, default=str))

    async def pump() -> None:
        nonlocal asked_at, muted
        async for ev in conv.events():
            if ev.type in ("audio", "text") and asked_at is not None:
                ms = int((time.perf_counter() - asked_at) * 1000)
                asked_at = None
                await send_json({"type": "latency", "ms": ms})
                await svc.record_assistant_metrics(session_id, latency_ms=ms)
            if ev.type == "usage" and ev.usage:
                await svc.record_assistant_metrics(session_id, usage=ev.usage)
                continue
            if ev.type == "turn_complete":
                muted = False
            if muted and ev.type in ("audio", "text"):
                continue
            if ev.type == "audio" and ev.data:
                async with send_lock:
                    await ws.send_bytes(ev.data)
            else:
                await send_json({"type": ev.type, "text": ev.text, **ev.meta})

    await send_json({"type": "ready", "mode": svc.provider.assistant.output_mode})
    pump_task = asyncio.create_task(pump())
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes"):
                muted = False
                await conv.send_audio(msg["bytes"])
            elif msg.get("text"):
                data = json.loads(msg["text"])
                kind = data.get("type")
                if kind == "text" and data.get("text"):
                    muted = False
                    asked_at = time.perf_counter()
                    await conv.send_text(str(data["text"])[:500])
                elif kind == "end_turn":
                    asked_at = time.perf_counter()
                    await conv.end_audio_turn()
                elif kind == "stop":  # manual barge-in from the Stop button
                    muted = True
                    await send_json({"type": "interrupted", "text": "stopped by Executive"})
    except WebSocketDisconnect:
        pass
    finally:
        svc.assistant_active.discard(session_id)
        pump_task.cancel()
        with contextlib.suppress(Exception):
            await conv.close()
