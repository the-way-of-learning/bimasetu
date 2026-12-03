"""
Gemini PrivateAssistant — native voice-to-voice over the Gemini Live API.

Speaks ONLY to the Executive (the audio is sent back over the Executive's own WebSocket and
played in their earphone). Barge-in: Live API's automatic activity detection notices the
Executive talking over the answer and sends `interrupted`; we forward it so the browser flushes
its playback queue at once.

Grounding: two read-only function tools backed by the deterministic guard:
  get_checklist_status()  -> open points / alerts right now
  get_clause(clause_id)   -> approved wording of one clause
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from typing import Any

from google.genai import types

from app.ai.base import AssistantEvent, AssistantSession, AssistantTools, PrivateAssistant
from app.ai.gemini.client import get_live_client, usage_from_metadata
from app.ai.prompts import ASSISTANT_SYSTEM
from app.config import get_settings

log = logging.getLogger(__name__)

_TOOLS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="get_checklist_status",
                description="Live must-explain checklist: open points, wrong promises to correct and form "
                "mismatches to fix, each with its clause ID. Call this for 'Kya baaki hai?'.",
            ),
            types.FunctionDeclaration(
                name="get_clause",
                description="Approved policy wording for one clause ID, e.g. CL-4.2.",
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
    def __init__(self, tools: AssistantTools):
        self._tools = tools
        self._queue: asyncio.Queue[AssistantEvent | None] = asyncio.Queue()
        self._cm: Any = None
        self._session: Any = None
        self._reader: asyncio.Task[None] | None = None

    async def start(self) -> None:
        s = get_settings()
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=ASSISTANT_SYSTEM + "\n\nCURRENT CASE:\n" + self._tools.system_context(),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=s.gemini_live_voice)
                )
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            tools=_TOOLS,
        )
        self._cm = get_live_client().aio.live.connect(model=s.gemini_live_model, config=config)
        self._session = await self._cm.__aenter__()
        self._reader = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        try:
            while True:  # receive() ends after each turn; keep listening for the next one
                async for msg in self._session.receive():
                    await self._handle(msg)
        except asyncio.CancelledError:
            pass
        except Exception as e:  # surfaced to the UI, never crashes the server
            log.exception("Gemini Live receive loop failed")
            await self._queue.put(AssistantEvent(type="error", text=str(e)))
        finally:
            await self._queue.put(None)

    async def _handle(self, msg: types.LiveServerMessage) -> None:
        if msg.tool_call:
            responses = []
            for fc in msg.tool_call.function_calls or []:
                args = fc.args or {}
                if fc.name == "get_checklist_status":
                    result = self._tools.get_checklist_status()
                elif fc.name == "get_clause":
                    result = self._tools.get_clause(str(args.get("clause_id", "")))
                else:
                    result = {"error": f"unknown tool {fc.name}"}
                await self._queue.put(AssistantEvent(type="tool", text=fc.name or "", meta={"args": args}))
                responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response={"result": result}))
            await self._session.send_tool_response(function_responses=responses)

        sc = msg.server_content
        if sc:
            if sc.interrupted:
                await self._queue.put(AssistantEvent(type="interrupted"))
            if sc.input_transcription and sc.input_transcription.text:
                await self._queue.put(AssistantEvent(type="input_transcript", text=sc.input_transcription.text))
            if sc.model_turn:
                for part in sc.model_turn.parts or []:
                    if part.inline_data and part.inline_data.data:
                        await self._queue.put(AssistantEvent(type="audio", data=part.inline_data.data))
            if sc.output_transcription and sc.output_transcription.text:
                await self._queue.put(AssistantEvent(type="text", text=sc.output_transcription.text))
            if sc.turn_complete:
                await self._queue.put(AssistantEvent(type="turn_complete"))
        if msg.usage_metadata:
            await self._queue.put(AssistantEvent(type="usage", usage=usage_from_metadata(msg.usage_metadata, "live")))

    async def send_audio(self, pcm16_16k: bytes) -> None:
        await self._session.send_realtime_input(audio=types.Blob(data=pcm16_16k, mime_type="audio/pcm;rate=16000"))

    async def end_audio_turn(self) -> None:
        # Push-to-talk released: flush the server-side VAD so the model answers immediately.
        with contextlib.suppress(Exception):
            await self._session.send_realtime_input(audio_stream_end=True)

    async def send_text(self, text: str) -> None:
        try:
            await self._session.send_realtime_input(text=text)
        except Exception:
            await self._session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=text)]), turn_complete=True
            )

    async def events(self) -> AsyncIterator[AssistantEvent]:
        while True:
            ev = await self._queue.get()
            if ev is None:
                return
            yield ev

    async def close(self) -> None:
        if self._reader:
            self._reader.cancel()
        if self._cm:
            with contextlib.suppress(Exception):
                await self._cm.__aexit__(None, None, None)


class GeminiLiveAssistant(PrivateAssistant):
    output_mode = "audio"

    async def open(self, tools: AssistantTools) -> AssistantSession:
        session = _GeminiLiveSession(tools)
        await session.start()
        return session
