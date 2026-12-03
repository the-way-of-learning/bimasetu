"""Energy-based voice-activity segmenter for the live listening stream.

The browser streams raw PCM16 mono 16 kHz. We cut it into utterances (speech
followed by ~700 ms of silence, or a hard cut at 12 s) so each utterance can be
analysed and ticked while the conversation continues.

Field resilience: a fixed threshold fails in a noisy kirana shop, so we track an
adaptive noise floor (slow EMA of quiet-frame energy) and require speech to be
clearly above it. Pure Python (array module) — no numpy dependency.
"""

from __future__ import annotations

import math
import time
from array import array
from dataclasses import dataclass, field

FRAME_MS = 20


@dataclass
class Utterance:
    """One stretch of speech cut from the stream."""

    # PCM16 mono.
    pcm: bytes
    # Offset from stream start.
    start_ms: int
    end_ms: int
    # time.perf_counter() when VAD closed the utterance (latency T0).
    ended_at: float


@dataclass
class VadSegmenter:
    """Cuts a PCM16 stream into utterances using an adaptive noise floor."""

    sample_rate: int = 16_000
    end_silence_ms: int = 700
    max_utterance_ms: int = 12_000
    min_utterance_ms: int = 400
    min_rms: float = 350.0
    noise_floor: float = 200.0
    # Last frame RMS, normalised 0..1 for the UI meter.
    level: float = 0.0

    _buf: bytearray = field(default_factory=bytearray)
    _speech: bytearray = field(default_factory=bytearray)
    _in_speech: bool = False
    _speech_frames: int = 0
    _silence_frames: int = 0
    _onset_frames: int = 0
    _pre_roll: list[bytes] = field(default_factory=list)
    _frames_seen: int = 0
    _speech_start_frame: int = 0

    @property
    def _frame_bytes(self) -> int:
        return self.sample_rate * FRAME_MS // 1000 * 2

    def feed(self, chunk: bytes) -> list[Utterance]:
        """Feeds raw PCM bytes.

        Args:
            chunk: Any number of PCM16 mono bytes.

        Returns:
            The utterances this chunk completed (often none).
        """
        self._buf.extend(chunk)
        out: list[Utterance] = []
        fb = self._frame_bytes
        while len(self._buf) >= fb:
            frame = bytes(self._buf[:fb])
            del self._buf[:fb]
            utt = self._process_frame(frame)
            if utt:
                out.append(utt)
        return out

    def flush(self) -> list[Utterance]:
        """Close any in-progress utterance (stream stopped)."""
        if self._in_speech:
            utt = self._close()
            return [utt] if utt else []
        return []

    # --------------------------------------------------------------------------
    def _process_frame(self, frame: bytes) -> Utterance | None:
        self._frames_seen += 1
        samples = array("h")
        samples.frombytes(frame)
        rms = math.sqrt(sum(s * s for s in samples) / max(len(samples), 1))
        self.level = min(rms / 6000.0, 1.0)

        threshold = max(self.min_rms, self.noise_floor * 2.5)
        is_speech = rms > threshold

        if not self._in_speech:
            # Track the noise floor only while nobody is talking.
            if not is_speech:
                self.noise_floor = 0.95 * self.noise_floor + 0.05 * rms
            self._pre_roll.append(frame)
            if (
                len(self._pre_roll) > 10
            ):  # 200 ms pre-roll so first syllable isn't clipped
                self._pre_roll.pop(0)
            self._onset_frames = self._onset_frames + 1 if is_speech else 0
            if self._onset_frames >= 3:
                self._in_speech = True
                self._speech = bytearray(b"".join(self._pre_roll))
                self._speech_start_frame = self._frames_seen - len(
                    self._pre_roll
                )
                self._pre_roll.clear()
                self._silence_frames = 0
            return None

        self._speech.extend(frame)
        self._silence_frames = 0 if is_speech else self._silence_frames + 1
        dur_ms = len(self._speech) // 2 * 1000 // self.sample_rate
        if (
            self._silence_frames * FRAME_MS >= self.end_silence_ms
            or dur_ms >= self.max_utterance_ms
        ):
            return self._close()
        return None

    def _close(self) -> Utterance | None:
        pcm = bytes(self._speech)
        start_ms = self._speech_start_frame * FRAME_MS
        self._in_speech = False
        self._speech = bytearray()
        self._onset_frames = 0
        dur_ms = len(pcm) // 2 * 1000 // self.sample_rate
        if dur_ms < self.min_utterance_ms:
            return None
        return Utterance(
            pcm=pcm,
            start_ms=start_ms,
            end_ms=start_ms + dur_ms,
            ended_at=time.perf_counter(),
        )
