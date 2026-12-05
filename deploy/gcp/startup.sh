#!/bin/bash
# Compute Engine startup script for the public BimaSetu demo.
#
# Runs as root on every boot. Installs Docker once, checks out the repo in
# /opt/bimasetu, derives the HTTPS address from the VM's external IP
# (<ip>.sslip.io, a free wildcard DNS name) and starts the stack with Caddy in
# front for automatic TLS. Browsers only allow the microphone over HTTPS.
#
# It never writes the Gemini key: an operator runs set-key.sh once, and until
# then the stack is not started.
set -euo pipefail

REPO=https://github.com/the-way-of-learning/bimasetu.git
BRANCH=$(curl -fs -H 'Metadata-Flavor: Google' \
  http://metadata.google.internal/computeMetadata/v1/instance/attributes/bimasetu-branch || echo main)
DIR=/opt/bimasetu

if ! command -v docker >/dev/null; then
  apt-get update
  apt-get install -y ca-certificates curl git
  curl -fsSL https://get.docker.com | sh
fi

if [ ! -d "$DIR/.git" ]; then
  git clone --depth 1 --branch "$BRANCH" "$REPO" "$DIR"
else
  git -C "$DIR" fetch --depth 1 origin "$BRANCH"
  git -C "$DIR" reset --hard FETCH_HEAD
fi

IP=$(curl -fs -H 'Metadata-Flavor: Google' \
  http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip)
DOMAIN="${IP//./-}.sslip.io"
cat > "$DIR/.env" <<EOF
DOMAIN=$DOMAIN
PUBLIC_APP_URL=https://$DOMAIN
EOF

if [ ! -f "$DIR/backend/.env" ]; then
  echo "bimasetu: no backend/.env yet; run deploy/gcp/set-key.sh" | systemd-cat -t bimasetu
  exit 0
fi

cd "$DIR"
docker compose -f docker-compose.yml -f deploy/gcp/docker-compose.gcp.yml up --build -d
echo "bimasetu: up at https://$DOMAIN" | systemd-cat -t bimasetu
