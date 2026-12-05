# Deployment

BimaSetu ships as two containers ([ADR 0012](adr/0012-container-deployment.md)):

```
browser ──HTTPS──▶ TLS proxy / load balancer ──▶ web (nginx :8080) ──/api, /ws──▶ backend (uvicorn :8000)
                                                   └─ static SPA                      └─ /data volume
                                                                                          ├─ db/bimasetu.sqlite3
                                                                                          └─ recordings/<case>_<session>/
```

| Image       | Built from          | Runs as                    | Port | Health check     |
| ----------- | ------------------- | -------------------------- | ---- | ---------------- |
| `backend`   | `backend/Dockerfile`  | uid 10001, one uvicorn worker | 8000 | `GET /api/ready` |
| `web`       | `frontend/Dockerfile` | nginx-unprivileged         | 8080 | `GET /healthz`   |

## 1. Run with Docker Compose

Requirements: Docker 24+ with Compose v2.

```bash
cp backend/.env.example backend/.env    # set GEMINI_API_KEY (or AI_PROVIDER=mock)
docker compose up --build -d
docker compose ps                        # both services "healthy"
open http://localhost:8080
```

Compose sets `ENVIRONMENT=production` and `LOG_FORMAT=json` on the backend by
default. Override from the shell, for example
`ENVIRONMENT=staging WEB_PORT=9000 docker compose up -d`. With
`ENVIRONMENT=production` the backend **refuses to start** without Gemini
credentials, so a misconfigured deployment never takes traffic; use
`AI_PROVIDER=mock` in `.env` for a key-free demo.

Useful commands:

```bash
docker compose logs -f backend           # JSON logs, one line per event
docker compose restart backend
docker compose down                      # keeps the data volume
docker compose down -v                   # DELETES all sessions and recordings
```

## 2. TLS is required outside localhost

Browsers allow microphone access only on `https://` origins (and
`http://localhost`). Put a TLS-terminating proxy in front of the `web`
container, for example a cloud load balancer, Caddy, Traefik or nginx with
Let's Encrypt. Then:

- set `PUBLIC_APP_URL=https://your-domain` so the customer's verification link
  is correct;
- make the proxy forward WebSocket upgrades on `/ws/` with a long idle timeout
  (the bundled nginx uses 3600 s);
- forward `X-Forwarded-For` / `X-Forwarded-Proto`. uvicorn runs with
  `--proxy-headers`.

## 3. Cloud options

The backend holds live state in memory and stores data on a local volume
([ADR 0004](adr/0004-single-process-state.md)), so **run exactly one backend
instance** with a persistent disk.

| Target | How |
| ------ | --- |
| **A VM** (Compute Engine, EC2, any VPS) — recommended | Install Docker, clone the repo, `docker compose up -d`, put Caddy or a load balancer in front for TLS. Back up the `bimasetu-data` volume. |
| **Cloud Run** | Deploy both images as services. Backend: `--max-instances=1 --min-instances=1`, session affinity on, request timeout 3600 s (WebSockets), and a mounted volume (Cloud Storage FUSE or NFS/Filestore) at `/data`. Set the web service's `BACKEND_URL` to the backend URL. Use Vertex AI with the service account instead of an API key. |
| **Kubernetes** | Backend as a `StatefulSet` with `replicas: 1` and a `PersistentVolumeClaim` on `/data`; liveness `/api/health`, readiness `/api/ready`. Web as a `Deployment` (it is stateless; scale freely). Ingress with WebSocket support and TLS. |

Secrets (`GEMINI_API_KEY`) belong in the platform's secret store (Secret
Manager, Kubernetes Secret), injected as environment variables, never baked
into an image. `backend/.dockerignore` keeps `.env` out of the build context.

### Public demo on Cloud Run, scaled to zero (recommended for the demo)

`deploy/cloudrun/` packs the whole app into **one container** (nginx serving
the SPA and proxying `/api` and `/ws` to uvicorn on `127.0.0.1:8000`), so a
cold start brings up one instance instead of two services in a row. From
Cloud Shell, in a project with billing enabled:

```bash
git clone https://github.com/the-way-of-learning/bimasetu.git && cd bimasetu
bash deploy/cloudrun/deploy.sh      # asks once for the Gemini key (hidden)
```

| Setting | Why |
| ------- | --- |
| `--min-instances=0` | No instance and no cost while nobody uses it. The first request after an idle spell waits a few seconds for a cold start. |
| `--max-instances=1` | Live sessions are in-process state ([ADR 0004](adr/0004-single-process-state.md)). |
| `/data` on a Cloud Storage volume | Recordings are written there. SQLite cannot run on it (`disk I/O error`), so the database is on local disk and `dbsync.py` restores it at start, snapshots it every 30 s and on shutdown. A crash loses at most 30 s. For real use, move to a managed database. |
| `GEMINI_API_KEY` from Secret Manager | Read only by the service's own service account. |
| `--no-cpu-throttling`, `--timeout=3600` | The pipeline keeps working between requests; a sale holds its WebSocket for up to an hour. |

Cloud Run serves HTTPS on its `*.run.app` URL, so the microphone works with no
extra proxy. Running it again rolls out a new revision. Anyone with the link
can use the demo and see every sale in it: use a Gemini key with a spend cap
and keep real customer data out.

### Public demo on one Google Cloud VM

`deploy/gcp/` runs the Compose stack on a Compute Engine VM with Caddy in
front for automatic HTTPS on `<ip>.sslip.io` (a free wildcard DNS name, so no
domain is needed). From Cloud Shell, in a project with billing enabled:

```bash
gcloud services enable compute.googleapis.com
gcloud compute addresses create bimasetu-ip --region=asia-south1
gcloud compute firewall-rules create bimasetu-web --allow=tcp:80,tcp:443 --target-tags=bimasetu
gcloud compute instances create bimasetu --zone=asia-south1-a --machine-type=e2-small \
  --image-family=debian-12 --image-project=debian-cloud --boot-disk-size=20GB \
  --tags=bimasetu --address=bimasetu-ip \
  --metadata=bimasetu-branch=main,startup-script-url=https://raw.githubusercontent.com/the-way-of-learning/bimasetu/main/deploy/gcp/startup.sh
# then, once, enter the Gemini key (hidden input) and start the stack:
gcloud compute ssh bimasetu --zone=asia-south1-a -- sudo bash /opt/bimasetu/deploy/gcp/set-key.sh
```

The startup script installs Docker, checks out the branch, and on every boot
pulls it again and restarts the stack. The key is only ever in
`/opt/bimasetu/backend/.env` on the VM. Anyone with the link can use the demo
and see every sale in it, so use a separate Gemini key with a spend cap, and
keep real customer data out of it.

## 4. Probes

| Endpoint           | Container | Meaning |
| ------------------ | --------- | ------- |
| `GET /api/health`  | backend   | Liveness: the process answers. No dependency checks. |
| `GET /api/ready`   | backend   | Readiness: startup finished (policies parsed, provider built) and the session store answers. `503 {"status":"starting"}` before that. |
| `GET /healthz`     | web       | nginx answers. |

Probe requests are logged at `DEBUG` only, so they do not flood the logs.

## 5. Backups

Everything stateful is under `/data` in the backend container (the
`bimasetu-data` volume): the SQLite database and every recording. Back them up
**together**, since the database refers to the recording files
([ADR 0013](adr/0013-audio-recordings-on-filesystem.md)).

```bash
# consistent snapshot: stop writes, archive, start again (seconds of downtime)
docker compose stop backend
docker run --rm -v bimasetu_bimasetu-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/bimasetu-$(date +%F).tgz -C /data .
docker compose start backend

# restore
docker compose stop backend
docker run --rm -v bimasetu_bimasetu-data:/data -v "$PWD":/backup alpine \
  sh -c 'rm -rf /data/* && tar xzf /backup/bimasetu-YYYY-MM-DD.tgz -C /data'
docker compose start backend
```

Backups contain customer voice recordings and health details: encrypt them,
restrict access and apply your retention policy (see
[SECURITY.md](../SECURITY.md)).

## 6. Upgrades

```bash
git pull
docker compose up --build -d     # rebuilds and replaces the containers
docker compose ps                # wait for "healthy"
```

The backend is a single instance, so an upgrade drops open WebSockets for a few
seconds; the console reconnects. Upgrade between sales. Take a backup first.
Sealed Trust Records keep their stored copy and hash, so schema changes never
alter an existing seal.

## 7. Scaling limits

- One backend process serves many concurrent sales. The work per sentence is a
  network call to Gemini, so the process is I/O bound.
- Scale **up** (CPU/RAM), not out. Running two backend workers or replicas
  splits WebSocket subscribers and races on SQLite.
- The path to horizontal scale is in [ADR 0004](adr/0004-single-process-state.md):
  managed database, Redis/Pub/Sub event bus, object storage for audio.

## 8. Building images without Compose

```bash
docker build -t bimasetu-backend ./backend
docker build -t bimasetu-frontend ./frontend
docker run -d --name api -v bimasetu-data:/data --env-file backend/.env bimasetu-backend
docker run -d -p 8080:8080 -e BACKEND_URL=http://api:8000 --link api bimasetu-frontend
```

CI ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) builds both
images on every push and pull request.
