"""Recording store: every sale's audio, saved locally per sale.

    recordings/
      index.json              <- which customer / session is in which folder
      UW-2207_3f9a1c2b7d10/
        manifest.json         <- case, customer, product, consent, utterances,
                                 hashes
        conversation.pcm      <- raw PCM16 16 kHz, appended live
        conversation.wav      <- full conversation (rebuilt when a recording
                                 stops)
        discovery/needs_xxxx.wav
                              <- "what are you looking for?" talk, recorded
                                 before the policy was chosen
        utterances/clip_xxxx.wav
                              <- each VAD utterance sent to the AI
        confirmation/confirm_xxxx.wav
                              <- the customer's own voice confirmation
      _pending_needs/<id>.wav|.json
                              <- needs talk recorded on the New-sale screen,
                                 waiting for the sale to be created (moved
                                 into the sale folder then; abandoned drafts
                                 are removed after 24 h)

Original-language audio is the true record of the sale; the Trust Record seals
the SHA-256 of conversation.wav, every utterance clip and the confirmation
voice note.

Privacy: this folder holds customer voice data. It is git-ignored and must be
mounted on a private, encrypted volume in production.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from app.core.audio import pcm16_to_wav, sha256_hex
from app.domain.models import Session, now_utc

_SAFE = re.compile(r"[^A-Za-z0-9_-]")
_PENDING = "_pending_needs"
_PENDING_TTL_S = 24 * 3600


def _subdir(clip_id: str) -> str:
    """Returns the sub-folder for a clip, chosen by its ID prefix."""
    if clip_id.startswith("confirm_"):
        return "confirmation"
    if clip_id.startswith("needs_"):
        return "discovery"
    return "utterances"


def _safe(part: str) -> str:
    """Strips everything but [A-Za-z0-9_-] so IDs cannot escape the folder."""
    return _SAFE.sub("", part)


class RecordingStore:
    """Writes and reads every sale's audio files and manifest on disk."""

    def __init__(self, base_dir: Path, sample_rate: int = 16_000) -> None:
        """Creates the store.

        Args:
            base_dir: Root recordings folder; created if missing.
            sample_rate: Sample rate of the PCM16 audio being stored.
        """
        self.base = base_dir
        self.base.mkdir(parents=True, exist_ok=True)
        self.sample_rate = sample_rate
        self._lock = threading.Lock()

    # ---- folders -------------------------------------------------------------
    @staticmethod
    def folder_name(session: Session) -> str:
        """Returns the folder name for a sale: `<case_no>_<session_id>`."""
        return f"{_safe(session.case_no)}_{_safe(session.id)}"

    def folder(self, session: Session) -> Path:
        """Returns (and creates) the sale's recordings folder."""
        name = session.recording_folder or self.folder_name(session)
        path = self.base / _safe(name)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def register(self, session: Session, product_name: str) -> str:
        """Creates the folder for a new sale and adds it to index.json.

        Args:
            session: The new sale.
            product_name: Product name recorded in the index.

        Returns:
            The folder name.
        """
        name = self.folder_name(session)
        (self.base / name).mkdir(parents=True, exist_ok=True)
        with self._lock:
            index_path = self.base / "index.json"
            index: list[dict[str, Any]] = (
                json.loads(index_path.read_text(encoding="utf-8"))
                if index_path.exists()
                else []
            )
            index = [e for e in index if e.get("session_id") != session.id]
            index.append(
                {
                    "session_id": session.id,
                    "case_no": session.case_no,
                    "customer": session.customer.name,
                    "phone": session.customer.phone,
                    "product": product_name,
                    "executive": session.executive.name,
                    "created_at": session.created_at.isoformat(),
                    "folder": name,
                }
            )
            index_path.write_text(
                json.dumps(index, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return name

    # ---- full conversation ---------------------------------------------------
    def append_conversation(self, session: Session, pcm: bytes) -> None:
        """Appends live PCM to conversation.pcm."""
        with open(self.folder(session) / "conversation.pcm", "ab") as f:
            f.write(pcm)

    def finalize_conversation(self, session: Session) -> tuple[str | None, int]:
        """Rebuilds conversation.wav from the raw PCM.

        Returns:
            (sha256 of the WAV, duration in ms), or (None, 0) if nothing was
            recorded.
        """
        folder = self.folder(session)
        raw = folder / "conversation.pcm"
        if not raw.exists() or raw.stat().st_size == 0:
            return None, 0
        pcm = raw.read_bytes()
        wav = pcm16_to_wav(pcm, self.sample_rate)
        (folder / "conversation.wav").write_bytes(wav)
        return sha256_hex(wav), int(len(pcm) / 2 / self.sample_rate * 1000)

    def conversation_path(self, session: Session) -> Path:
        """Returns the path of the sale's conversation.wav."""
        return self.folder(session) / "conversation.wav"

    # ---- clips ---------------------------------------------------------------
    def save_clip(self, session: Session, clip_id: str, wav: bytes) -> str:
        """Saves one clip (`clip_…`, `confirm_…` or `needs_…`).

        Returns:
            The SHA-256 of the WAV bytes.
        """
        path = self.folder(session) / _subdir(clip_id) / f"{_safe(clip_id)}.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(wav)
        return sha256_hex(wav)

    def clip_path(self, session: Session, clip_id: str) -> Path:
        """Returns where a clip of this sale is (or will be) stored."""
        return self.folder(session) / _subdir(clip_id) / f"{_safe(clip_id)}.wav"

    # ---- needs discovery (recorded before the sale exists) -------------------
    def _pending_dir(self) -> Path:
        """Returns (and creates) the folder for needs talk not yet adopted."""
        path = self.base / _PENDING
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_pending_needs(
        self, needs_id: str, wav: bytes, doc: dict[str, Any]
    ) -> None:
        """Stores a needs recording made before its sale exists.

        Also removes abandoned drafts older than 24 hours.

        Args:
            needs_id: ID of the needs recording.
            wav: The recording.
            doc: Its JSON document (summary, transcript, consent).
        """
        pending = self._pending_dir()
        cutoff = time.time() - _PENDING_TTL_S
        # Abandoned New-sale drafts.
        for old in pending.iterdir():
            if old.stat().st_mtime < cutoff:
                old.unlink(missing_ok=True)
        (pending / f"{_safe(needs_id)}.wav").write_bytes(wav)
        (pending / f"{_safe(needs_id)}.json").write_text(
            json.dumps(doc, ensure_ascii=False, default=str), encoding="utf-8"
        )

    def load_pending_needs(self, needs_id: str) -> dict[str, Any] | None:
        """Returns a pending needs document, or None if there is none."""
        path = self._pending_dir() / f"{_safe(needs_id)}.json"
        return (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else None
        )

    def pending_needs_audio(self, needs_id: str) -> Path:
        """Returns the path of a pending needs recording."""
        return self._pending_dir() / f"{_safe(needs_id)}.wav"

    def discard_pending_needs(self, needs_id: str) -> None:
        """Deletes a pending needs recording and its document."""
        for ext in ("wav", "json"):
            (self._pending_dir() / f"{_safe(needs_id)}.{ext}").unlink(
                missing_ok=True
            )

    def adopt_pending_needs(
        self, session: Session, needs_id: str, clip_id: str
    ) -> None:
        """Moves the needs recording into the new sale's folder.

        It ends up at `discovery/<clip_id>.wav`.
        """
        src = self.pending_needs_audio(needs_id)
        dst = self.clip_path(session, clip_id)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            shutil.move(str(src), dst)
        self.discard_pending_needs(needs_id)

    # ---- delete --------------------------------------------------------------
    def delete(self, session: Session) -> None:
        """Removes the sale's folder and its index.json entry.

        Deletes all audio and the manifest; used only for unfinished drafts.
        """
        name = _safe(session.recording_folder or self.folder_name(session))
        if name and name != _PENDING:
            shutil.rmtree(self.base / name, ignore_errors=True)
        with self._lock:
            index_path = self.base / "index.json"
            if index_path.exists():
                index = json.loads(index_path.read_text(encoding="utf-8"))
                index = [e for e in index if e.get("session_id") != session.id]
                index_path.write_text(
                    json.dumps(index, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

    # ---- manifest ------------------------------------------------------------
    def write_manifest(self, session: Session, product_name: str) -> None:
        """Writes manifest.json: a readable index of the sale's folder.

        Rewritten on every change.
        """
        manifest = {
            "case_no": session.case_no,
            "session_id": session.id,
            "status": session.status.value,
            "product": {"id": session.product_id, "name": product_name},
            "customer": session.customer.model_dump(),
            "executive": session.executive.model_dump(),
            "consent_at": session.consent_at,
            "created_at": session.created_at,
            "submitted_at": session.submitted_at,
            "conversation": {
                "file": "conversation.wav",
                "duration_ms": session.recording_ms,
                "sha256": session.recording_sha256,
            },
            "needs_discovery": (
                {
                    "file": f"discovery/{session.needs.clip_id}.wav"
                    if session.needs.clip_id
                    else None,
                    "sha256": session.needs.clip_sha256,
                    "seconds": session.needs.seconds,
                    "looking_for": session.needs.looking_for,
                    "summary": session.needs.summary,
                    "transcript": [
                        t.model_dump() for t in session.needs.transcript
                    ],
                }
                if session.needs
                else None
            ),
            "selection_reason": session.selection_reason,
            "utterances": [
                {
                    "file": f"utterances/{s.clip_id}.wav"
                    if s.clip_id
                    else None,
                    "sha256": s.clip_sha256,
                    "speaker": s.speaker.value,
                    "offset_ms": s.offset_ms,
                    "original": s.original,
                    "english": s.english,
                }
                for s in session.transcript
            ],
            "confirmations": [
                {
                    "mode": c.mode,
                    "at": c.at,
                    "file": f"confirmation/{c.voice_clip_id}.wav"
                    if c.voice_clip_id
                    else None,
                    "sha256": c.voice_sha256,
                    "transcript": c.transcript,
                    "english": c.english,
                }
                for c in session.confirmations
            ],
            "trust_record_sha256": session.trust_record.sha256
            if session.trust_record
            else None,
            "updated_at": now_utc(),
        }
        (self.folder(session) / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
