"""Session persistence: SQLite holding each Session as one JSON document.

Why so simple: an MVP needs durability and auditability, not an ORM. Each
session is small; reading/writing the whole document keeps the state model in
one place (app/domain/models.py). A hot in-memory cache serves the live console;
every save writes through to SQLite. Audio lives in app/store/recordings.py
(files on disk, indexed per customer/session).

Swap for Postgres/Firestore later by re-implementing this class's public
methods.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from pathlib import Path

from app.domain.models import Session

log = logging.getLogger(__name__)


class SessionRepository:
    """SQLite-backed store of Session documents with a write-through cache.

    Thread-safe: one connection guarded by a lock. Run a single backend
    process per database file (see docs/adr/0004-single-process-state.md).
    """

    def __init__(self, db_path: Path) -> None:
        """Opens (and if needed creates) the database.

        Args:
            db_path: SQLite file; its folder is created if missing.
        """
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._cache: dict[str, Session] = {}
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS sessions ("
                " id TEXT PRIMARY KEY, case_no TEXT NOT NULL,"
                " created_at TEXT NOT NULL, doc TEXT NOT NULL)"
            )
            self._conn.commit()
        log.info("Session store ready at %s", db_path)

    def save(self, session: Session) -> None:
        """Inserts or replaces a session (write-through to SQLite)."""
        self._cache[session.id] = session
        with self._lock:
            self._conn.execute(
                "INSERT INTO sessions (id, case_no, created_at, doc)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET doc = excluded.doc",
                (
                    session.id,
                    session.case_no,
                    session.created_at.isoformat(),
                    session.model_dump_json(),
                ),
            )
            self._conn.commit()

    def get(self, session_id: str) -> Session | None:
        """Returns a session by ID, or None if it does not exist."""
        if session_id in self._cache:
            return self._cache[session_id]
        with self._lock:
            row = self._conn.execute(
                "SELECT doc FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if not row:
            return None
        s = Session.model_validate_json(row[0])
        self._cache[s.id] = s
        return s

    def list(self, limit: int = 100) -> list[Session]:
        """Returns up to `limit` sessions, newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id FROM sessions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [s for (sid,) in rows if (s := self.get(sid))]

    def delete(self, session_id: str) -> None:
        """Deletes a session document (audio is removed by RecordingStore)."""
        self._cache.pop(session_id, None)
        with self._lock:
            self._conn.execute(
                "DELETE FROM sessions WHERE id = ?", (session_id,)
            )
            self._conn.commit()

    def next_case_no(self) -> str:
        """Returns the next human case number, e.g. "UW-2207"."""
        # MAX, not COUNT: case numbers must never be reused after a draft is
        # deleted.
        with self._lock:
            rows = self._conn.execute("SELECT case_no FROM sessions").fetchall()
        nums = [
            int(c[3:])
            for (c,) in rows
            if c.startswith("UW-") and c[3:].isdigit()
        ]
        return f"UW-{max(nums, default=2206) + 1}"
