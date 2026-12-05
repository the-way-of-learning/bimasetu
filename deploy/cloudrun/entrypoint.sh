#!/bin/bash
# Starts the backend and nginx in one container and stops the container when
# either exits, so Cloud Run replaces a broken instance instead of serving
# half an app. The database lives on local disk and is copied to the bucket
# by dbsync.py (SQLite cannot run on the Cloud Storage volume).
set -euo pipefail

mkdir -p "$RECORDINGS_DIR"
python /dbsync.py restore

# One worker on purpose: see docs/adr/0004-single-process-state.md.
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips '*' --no-access-log &
API=$!

# Cloud Run sends traffic once :8080 listens; wait for the backend first so the
# first request after a cold start does not get a 502.
for _ in $(seq 1 120); do
  if python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=1)" 2>/dev/null; then
    break
  fi
  sleep 0.5
done

nginx -g 'daemon off;' &
WEB=$!
python /dbsync.py loop &
SYNC=$!

# Cloud Run sends SIGTERM before stopping an idle instance (10 s grace): let
# uvicorn close the database, then save the last snapshot to the bucket.
shutdown() {
  kill -TERM "$WEB" "$SYNC" 2>/dev/null || true
  kill -TERM "$API" 2>/dev/null || true
  wait "$API" 2>/dev/null || true
  python /dbsync.py save || true
  exit "${1:-0}"
}
trap 'shutdown 0' TERM INT

wait -n "$API" "$WEB" || true
shutdown 1
