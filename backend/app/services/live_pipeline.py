"""Live listening pipeline (one per connected Executive console).

    browser mic --PCM16 16kHz--> WebSocket --> VadSegmenter --> utterance queue
        --> worker: ConversationAnalyzer.analyze_audio (one model call)
        --> SessionService.apply_result (guard + latency + persist + fan-out)
    every accepted chunk is also appended to the full conversation recording
        (recordings/<case>_<session>/conversation.wav, rebuilt on stop)

Utterances are processed strictly in order by a single worker, so the
transcript and the checklist never race. Audio is dropped (never analysed)
while the session is paused or while the Executive is privately talking to the
assistant: that speech is not part of the sale.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.audio import pcm16_to_wav
from app.core.vad import Utterance, VadSegmenter
from app.domain.models import SessionStatus
from app.errors import BimaSetuError, NotFoundError
from app.services.session_service import SessionService

log = logging.getLogger(__name__)


class LiveListener:
    """Turns one console's PCM stream into analysed, applied utterances."""

    def __init__(
        self,
        session_id: str,
        service: SessionService,
        notify: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        """Creates the listener and starts its worker task.

        Args:
            session_id: The sale being recorded.
            service: The session service that applies results.
            notify: Sends a JSON message back to this console only.
        """
        s = service.settings
        self.session_id = session_id
        self.service = service
        self.notify = notify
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
        """Returns True if audio should be recorded and analysed right now."""
        if self.session_id in self.service.assistant_active:
            return False
        try:
            return (
                self.service.get(self.session_id).status == SessionStatus.LIVE
            )
        except NotFoundError:
            return False

    async def feed(self, chunk: bytes) -> None:
        """Records a PCM chunk and queues any utterances it completes."""
        if not self._accepting():
            return
        # Full conversation: the true record.
        self.service.record_audio(self.session_id, chunk)
        for utt in self.vad.feed(chunk):
            await self.notify(
                {
                    "type": "utterance_captured",
                    "duration_ms": utt.end_ms - utt.start_ms,
                }
            )
            await self._queue.put(utt)
        self._chunks += 1
        # ~2-5 Hz input meter for the UI.
        if self._chunks % 5 == 0:
            await self.notify(
                {
                    "type": "level",
                    "level": round(self.vad.level, 3),
                    "noise_floor": round(self.vad.noise_floor),
                }
            )

    async def _run(self) -> None:
        """Analyses queued utterances strictly in order, one at a time."""
        while True:
            utt = await self._queue.get()
            if utt is None:
                return
            try:
                session = self.service.get(self.session_id)
                wav = pcm16_to_wav(utt.pcm, self.vad.sample_rate)
                ctx = self.service.analysis_context(session)
                result = await self.service.provider.analyzer.analyze_audio(
                    wav, ctx
                )
                await self.service.apply_result(
                    self.session_id,
                    result,
                    t0=utt.ended_at,
                    duration_ms=utt.end_ms - utt.start_ms,
                    clip_wav=wav,
                    source="audio",
                )
            except BimaSetuError as e:
                # Expected failures (AI unavailable, sale no longer live): the
                # utterance is skipped but its audio stays in the recording.
                log.warning(
                    "Utterance skipped for session %s: %s",
                    self.session_id,
                    e.message,
                )
                await self.notify(
                    {
                        "type": "error",
                        "message": f"Analysis failed: {e.message}",
                    }
                )
            except Exception:
                # Worker boundary: one bad utterance must never stop the
                # listener. Logged with a stack trace; the browser only gets
                # a generic message.
                log.exception(
                    "Utterance analysis crashed for session %s",
                    self.session_id,
                )
                await self.notify(
                    {
                        "type": "error",
                        "message": "Analysis failed for one sentence.",
                    }
                )

    async def stop_recording(self) -> None:
        """Handles the Executive pressing Stop.

        Analyses the last utterance and saves conversation.wav.
        """
        for utt in self.vad.flush():
            await self.notify(
                {
                    "type": "utterance_captured",
                    "duration_ms": utt.end_ms - utt.start_ms,
                }
            )
            await self._queue.put(utt)
        await self.service.finalize_recording(self.session_id)

    async def close(self) -> None:
        """Stops recording and waits (up to 20 s) for queued analysis."""
        await self.stop_recording()
        await self._queue.put(None)
        try:
            await asyncio.wait_for(self._worker, timeout=20)
        except (TimeoutError, asyncio.CancelledError):
            self._worker.cancel()
