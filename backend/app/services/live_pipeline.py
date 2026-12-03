"""
Live listening pipeline (one per connected Executive console).

    browser mic --PCM16 16kHz--> WebSocket --> VadSegmenter --> utterance queue
        --> worker: ConversationAnalyzer.analyze_audio (one model call)
        --> SessionService.apply_result (guard + latency + persist + broadcast)
    every accepted chunk is also appended to the full conversation recording
        (app/data/recordings/<case>_<session>/conversation.wav, rebuilt on stop)

Utterances are processed strictly in order by a single worker so the transcript and the
checklist never race. Audio is dropped (never analysed) while the session is paused or while
the Executive is privately talking to the assistant — that speech is not part of the sale.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.audio import pcm16_to_wav
from app.core.vad import Utterance, VadSegmenter
from app.domain.models import SessionStatus
from app.services.session_service import SessionService

log = logging.getLogger(__name__)


class LiveListener:
    def __init__(self, session_id: str, service: SessionService, notify: Callable[[dict[str, Any]], Awaitable[None]]):
        s = service.settings
        self.session_id = session_id
        self.service = service
        self.notify = notify  # sends a JSON message back to this console only
        self.vad = VadSegmenter(
            sample_rate=s.vad_sample_rate,
            end_silence_ms=s.vad_end_silence_ms,
            max_utterance_ms=s.vad_max_utterance_ms,
            min_utterance_ms=s.vad_min_utterance_ms,
            min_rms=s.vad_min_rms,
        )
        self._queue: asyncio.Queue[Utterance | None] = asyncio.Queue()
        self._worker = asyncio.create_task(self._run())
        self._chunks = 0

    def _accepting(self) -> bool:
        if self.session_id in self.service.assistant_active:
            return False
        try:
            return self.service.get(self.session_id).status == SessionStatus.LIVE
        except Exception:
            return False

    async def feed(self, chunk: bytes) -> None:
        if not self._accepting():
            return
        self.service.record_audio(self.session_id, chunk)  # full conversation, true record
        for utt in self.vad.feed(chunk):
            await self.notify({"type": "utterance_captured", "duration_ms": utt.end_ms - utt.start_ms})
            await self._queue.put(utt)
        self._chunks += 1
        if self._chunks % 5 == 0:  # ~2-5 Hz input meter for the UI
            await self.notify(
                {"type": "level", "level": round(self.vad.level, 3), "noise_floor": round(self.vad.noise_floor)}
            )

    async def _run(self) -> None:
        while True:
            utt = await self._queue.get()
            if utt is None:
                return
            try:
                session = self.service.get(self.session_id)
                wav = pcm16_to_wav(utt.pcm, self.vad.sample_rate)
                ctx = self.service.analysis_context(session)
                result = await self.service.provider.analyzer.analyze_audio(wav, ctx)
                await self.service.apply_result(
                    self.session_id,
                    result,
                    t0=utt.ended_at,
                    duration_ms=utt.end_ms - utt.start_ms,
                    clip_wav=wav,
                    source="audio",
                )
            except Exception as e:
                log.exception("Utterance analysis failed")
                await self.notify({"type": "error", "message": f"Analysis failed: {e}"})

    async def stop_recording(self) -> None:
        """Executive pressed Stop: analyse the last utterance and save conversation.wav."""
        for utt in self.vad.flush():
            await self.notify({"type": "utterance_captured", "duration_ms": utt.end_ms - utt.start_ms})
            await self._queue.put(utt)
        await self.service.finalize_recording(self.session_id)

    async def close(self) -> None:
        await self.stop_recording()
        await self._queue.put(None)
        try:
            await asyncio.wait_for(self._worker, timeout=20)
        except (TimeoutError, asyncio.CancelledError):
            self._worker.cancel()
