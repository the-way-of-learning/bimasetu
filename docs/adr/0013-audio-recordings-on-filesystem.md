# ADR 0013: Audio recordings stored on the filesystem, one folder per sale

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

Original audio is the true record (translations are aids). Each sale has a
full conversation, per-utterance clips, the needs-discovery clip and the
customer's voice confirmation. Blobs in SQLite would bloat the database and
backups.

## Decision

`app/store/recordings.py` writes WAV files under
`RECORDINGS_DIR/<case>_<session>/` with a `manifest.json` per sale and an
`index.json` across sales. SQLite holds only references.

## Consequences

- Recordings and the database must be backed up together (same volume in
  Docker).
- Moving to object storage (GCS/S3) means reimplementing `RecordingStore`
  only.
- Recordings contain personal data: access, retention and deletion are an
  operational responsibility (see `SECURITY.md`).

## Alternatives considered

- **Object storage now:** better for scale-out; not needed for one instance.
