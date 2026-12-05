#!/bin/bash
# Writes backend/.env for the public demo and (re)starts the stack.
#
# Asks for the Gemini API key without echoing it, so the key never appears in
# shell history, the VM metadata or the repo. Run on the VM:
#   sudo bash /opt/bimasetu/deploy/gcp/set-key.sh
set -euo pipefail

DIR=/opt/bimasetu
read -rsp "Gemini API key (input hidden): " KEY
echo
if [ -z "$KEY" ]; then
  echo "No key entered; nothing changed." >&2
  exit 1
fi

umask 077
sed "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=$KEY|" "$DIR/backend/.env.example" \
  > "$DIR/backend/.env"
unset KEY
# The container runs as uid 10001 and reads the file through env_file, which
# Docker Compose loads as root; keep it private to root.
chmod 600 "$DIR/backend/.env"

bash "$DIR/deploy/gcp/startup.sh"
. "$DIR/.env"
echo "Starting. In a few minutes BimaSetu is at $PUBLIC_APP_URL"
