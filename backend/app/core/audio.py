"""Small audio helpers (WAV wrapping, hashing). Deterministic, stdlib only."""

from __future__ import annotations

import hashlib
import io
import wave


def pcm16_to_wav(pcm: bytes, sample_rate: int = 16_000) -> bytes:
    """Wrap raw PCM16 mono in a WAV container (what we store and send to the analyzer)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pcm_seconds(pcm: bytes, sample_rate: int = 16_000) -> float:
    return len(pcm) / 2 / sample_rate
