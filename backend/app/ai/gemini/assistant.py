"""Gemini PrivateAssistant: native voice-to-voice over the Gemini Live API.

Speaks ONLY to the Executive: the audio goes back over the Executive's own
WebSocket and plays in their earphone. Barge-in: the Live API's automatic
activity detection notices the Executive talking over the answer and sends
`interrupted`; we forward it so the browser flushes its playback queue at once.

Grounding: two read-only function tools backed by the deterministic guard:
  get_checklist_status()  -> open points / alerts right now
  get_clause(clause_id)   -> approved wording of one clause
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx2
from google.genai import errors as genai_errors
from google.genai import types

from app.ai.base import (
    AssistantEvent,
    AssistantSession,
    AssistantTools,
    PrivateAssistant,
)
from app.ai.gemini.client import get_live_client, usage_from_metadata
from app.ai.prompts import ASSISTANT_SYSTEM
from app.config import get_settings
from app.errors import ProviderError

log = logging.getLogger(__name__)

_TOOLS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="get_checklist_status",
                description=(
                    "Live must-explain checklist: open points, wrong "
                    "promises to correct and form mismatches to fix, each "
                    "with its clause ID. Call this for 'Kya baaki hai?'."
                ),
            ),
            types.FunctionDeclaration(
                name="get_clause",
                description=(
                    "Approved policy wording for one clause ID, e.g. CL-4.2."
                ),
                parameters_json_schema={
                    "type": "object",
                    "properties": {"clause_id": {"type": "string"}},
                    "required": ["clause_id"],
                },
            ),
        ]
    )
]


class _GeminiLiveSession(AssistantSession):
    """One Gemini Live connection for one Executive's private assistant."""

    def __init__(self, tools: AssistantTools) -> None:
        self._tools = tools
        self._queue: asyncio.Queue[AssistantEvent | None] = asyncio.Queue()
        self._cm: Any = None
        self._session: Any = None
        self._reader: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Opens the Live connection and starts reading server messages.

        Raises:
            ProviderError: The Live API refused or could not be reached.
        """
        s = get_settings()
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=ASSISTANT_SYSTEM
            + "\n\nCURRENT CASE:\n"
            + self._tools.system_context(),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=s.gemini_live_voice
                    )
                )
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            tools=_TOOLS,
        )
        self._cm = get_live_client().aio.live.connect(
            model=s.gemini_live_model, config=config
        )
        try:
            self._session = await self._cm.__aenter__()
        except (genai_errors.APIError, httpx2.HTTPError, OSError) as e:
            log.warning(
                "Gemini Live connect failed (%s) for %s",
                type(e).__name__,
                s.gemini_live_model,
            )
            raise ProviderError("Private assistant is unavailable") from e
        self._reader = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        """Forwards Live server messages to the event queue until closed."""
        try:
            # receive() ends after each turn; keep listening for the next one
            while True:
                async for msg in self._session.receive():
                    await self._handle(msg)
        except asyncio.CancelledError:
            pass
        except Exception:
            # Any failure ends this assistant session only: it is logged with
            # its stack trace and surfaced to the Executive as a generic
            # message (internal details never reach the browser).
            log.exception("Gemini Live receive loop failed")
            await self._queue.put(
                AssistantEvent(
                    type="error", text="Assistant connection lost. Try again."
                )
            )
        finally:
            await self._queue.put(None)

    async def _handle(self, msg: types.LiveServerMessage) -> None:
        """Answers tool calls and turns one server message into events."""
        if msg.tool_call:
            responses = []
            for fc in msg.tool_call.function_calls or []:
                args = fc.args or {}
                if fc.name == "get_checklist_status":
                    result = self._tools.get_checklist_status()
                elif fc.name == "get_clause":
                    result = self._tools.get_clause(
                        str(args.get("clause_id", ""))
                    )
                else:
                    result = {"error": f"unknown tool {fc.name}"}
                await self._queue.put(
                    AssistantEvent(
                        type="tool", text=fc.name or "", meta={"args": args}
                    )
                )
                responses.append(
                    types.FunctionResponse(
                        id=fc.id, name=fc.name, response={"result": result}
                    )
                )
            await self._session.send_tool_response(function_responses=responses)

        sc = msg.server_content
        if sc:
            if sc.interrupted:
                await self._queue.put(AssistantEvent(type="interrupted"))
            if sc.input_transcription and sc.input_transcription.text:
                await self._queue.put(
                    AssistantEvent(
                        type="input_transcript",
                        text=sc.input_transcription.text,
                    )
                )
            if sc.model_turn:
                for part in sc.model_turn.parts or []:
                    if part.inline_data and part.inline_data.data:
                        await self._queue.put(
                            AssistantEvent(
                                type="audio", data=part.inline_data.data
                            )
                        )
            if sc.output_transcription and sc.output_transcription.text:
                await self._queue.put(
                    AssistantEvent(
                        type="text", text=sc.output_transcription.text
                    )
                )
            if sc.turn_complete:
                await self._queue.put(AssistantEvent(type="turn_complete"))
        if msg.usage_metadata:
            await self._queue.put(
                AssistantEvent(
                    type="usage",
                    usage=usage_from_metadata(msg.usage_metadata, "live"),
                )
            )

    async def send_audio(self, pcm16_16k: bytes) -> None:
        """See base class."""
        await self._session.send_realtime_input(
            audio=types.Blob(data=pcm16_16k, mime_type="audio/pcm;rate=16000")
        )

    async def end_audio_turn(self) -> None:
        """See base class."""
        # Push-to-talk released: flush the server-side VAD so the model answers
        # immediately.
        try:
            await self._session.send_realtime_input(audio_stream_end=True)
        except (genai_errors.APIError, OSError, RuntimeError):
            # Best effort: the session may already be closing.
            log.debug("audio_stream_end not delivered", exc_info=True)

    async def send_text(self, text: str) -> None:
        """See base class."""
        try:
            await self._session.send_realtime_input(text=text)
        except (genai_errors.APIError, TypeError, ValueError):
            # Some model / SDK versions only accept text as client content.
            log.debug("Realtime text refused; sending as client content")
            await self._session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=text)]),
                turn_complete=True,
            )

    async def events(self) -> AsyncIterator[AssistantEvent]:
        """See base class."""
        while True:
            ev = await self._queue.get()
            if ev is None:
                return
            yield ev

    async def close(self) -> None:
        """See base class."""
        if self._reader:
            self._reader.cancel()
        if self._cm:
            try:
                await self._cm.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001 - closing must never raise
                log.debug("Gemini Live close failed", exc_info=True)


class GeminiLiveAssistant(PrivateAssistant):
    """PrivateAssistant backed by the Gemini Live API (native audio)."""

    output_mode = "audio"

    async def open(self, tools: AssistantTools) -> AssistantSession:
        """See base class."""
        session = _GeminiLiveSession(tools)
        await session.start()
        return session
