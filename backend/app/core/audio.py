"""Small audio helpers (WAV wrapping, hashing). Deterministic, stdlib only."""

from __future__ import annotations

import hashlib
import io
import wave


def pcm16_to_wav(pcm: bytes, sample_rate: int = 16_000) -> bytes:
    """Wraps raw PCM16 mono audio in a WAV container.

    WAV is what we store on disk and send to the analyzer.

    Args:
        pcm: Raw little-endian PCM16 mono samples.
        sample_rate: Samples per second.

    Returns:
        The complete WAV file as bytes.
    """
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def sha256_hex(data: bytes) -> str:
    """Returns the SHA-256 of `data` as lowercase hex."""
    return hashlib.sha256(data).hexdigest()


def pcm_seconds(pcm: bytes, sample_rate: int = 16_000) -> float:
    """Returns the duration of PCM16 mono audio in seconds."""
    return len(pcm) / 2 / sample_rate
