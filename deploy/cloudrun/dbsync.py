"""Keeps the SQLite database across Cloud Run scale-to-zero.

SQLite cannot run on the Cloud Storage volume (no byte-range locking or
in-place sync: every query fails with "disk I/O error"), so the live database
sits on the instance's local disk and this script copies it to and from the
bucket:

  restore  before the backend starts: bucket snapshot -> local database
  loop     every 30 s while running: local database -> bucket, if it changed
  save     on shutdown (SIGTERM): one last copy

Copies use SQLite's online backup API, so a snapshot is always consistent
even while the backend writes. At worst a crash loses the last 30 s of
changes; recordings are written straight to the bucket and are not affected.
This is for the public demo only; real deployments use a managed database.
"""

import os
import shutil
import sqlite3
import sys
import time

LOCAL = os.environ["DB_PATH"]
REMOTE = os.environ.get("DB_SNAPSHOT", "/data/db/bimasetu-snapshot.sqlite3")
INTERVAL_S = 30


def _log(msg: str) -> None:
    print(f"dbsync: {msg}", file=sys.stderr, flush=True)


def _copy_db(src: str, dst: str) -> None:
    """Writes a consistent copy of database `src` to `dst` (atomic rename)."""
    tmp = f"{dst}.tmp"
    with sqlite3.connect(src) as source, sqlite3.connect(tmp) as target:
        source.backup(target)
    source.close()
    target.close()
    os.replace(tmp, dst)


def restore() -> None:
    """Copies the bucket snapshot to the local database, if it is sound."""
    os.makedirs(os.path.dirname(LOCAL), exist_ok=True)
    if not os.path.exists(REMOTE):
        _log("no snapshot yet; starting with an empty database")
        return
    # Read the snapshot from a local copy: the bucket volume cannot serve
    # SQLite reads either.
    staged = f"{LOCAL}.staged"
    shutil.copyfile(REMOTE, staged)
    with sqlite3.connect(staged) as conn:
        ok = conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conn.close()
    if ok:
        os.replace(staged, LOCAL)
        _log("restored the database from the bucket")
    else:
        os.remove(staged)
        _log("snapshot failed its integrity check; starting empty")


def save() -> None:
    """Copies a consistent snapshot of the local database to the bucket."""
    if not os.path.exists(LOCAL):
        return
    os.makedirs(os.path.dirname(REMOTE), exist_ok=True)
    staged = f"{LOCAL}.snapshot"
    _copy_db(LOCAL, staged)
    shutil.copyfile(staged, f"{REMOTE}.tmp")
    os.replace(f"{REMOTE}.tmp", REMOTE)
    os.remove(staged)


def loop() -> None:
    """Saves a snapshot every INTERVAL_S seconds while the database changes."""
    last = None
    while True:
        time.sleep(INTERVAL_S)
        try:
            stat = os.stat(LOCAL)
        except FileNotFoundError:
            continue
        mark = (stat.st_mtime_ns, stat.st_size)
        if mark == last:
            continue
        try:
            save()
            last = mark
        except (OSError, sqlite3.Error) as exc:  # keep trying
            _log(f"snapshot failed: {exc!r}")


if __name__ == "__main__":
    {"restore": restore, "save": save, "loop": loop}[sys.argv[1]]()
