#!/bin/bash
# Starts the backend and nginx in one container and stops the container when
# either exits, so Cloud Run replaces a broken instance instead of serving
# half an app.
set -euo pipefail

mkdir -p "$(dirname "$DB_PATH")" "$RECORDINGS_DIR"

# One worker on purpose: see docs/adr/0004-single-process-state.md.
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips '*' --no-access-log &

# Cloud Run sends traffic once :8080 listens; wait for the backend first so the
# first request after a cold start does not get a 502.
for _ in $(seq 1 120); do
  if python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=1)" 2>/dev/null; then
    break
  fi
  sleep 0.5
done

nginx -g 'daemon off;' &

# Cloud Run sends SIGTERM before stopping an idle instance: let uvicorn finish
# open requests and close the database cleanly.
trap 'kill -TERM $(jobs -p) 2>/dev/null; wait' TERM INT
wait -n
exit 1
