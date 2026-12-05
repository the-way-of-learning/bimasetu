# BimaSetu on Cloud Run: the whole app in ONE container, so it can scale to
# zero and come back on the next request without two services cold-starting
# one after the other.
#
#   nginx :8080 (static SPA, /api and /ws proxy)  ->  uvicorn 127.0.0.1:8000
#
# Same nginx config and backend code as the Compose images; only the process
# layout differs. Build from the repository root:
#   docker build -f deploy/cloudrun/Dockerfile -t bimasetu .
# Exactly one instance may run (max-instances=1): live sessions are in-process
# state (docs/adr/0004-single-process-state.md).

# ---- 1. Frontend bundle -----------------------------------------------------
FROM node:24-alpine AS web
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Backend dependencies ------------------------------------------------
FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# ---- 3. Runtime ---------------------------------------------------------------
FROM python:3.12-slim AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx \
    && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled /etc/nginx/conf.d \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data/db /data/recordings /etc/nginx/conf.d \
    && chown -R app:app /data

COPY --from=deps /opt/venv /opt/venv
WORKDIR /srv
COPY --chown=app:app backend/app ./app
COPY --from=web /src/dist /usr/share/nginx/html

# The Compose nginx config, pointed at the backend in this container.
COPY deploy/cloudrun/nginx.conf /etc/nginx/nginx.conf
COPY frontend/nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY frontend/nginx/default.conf.template /tmp/default.conf.template
RUN sed 's|${BACKEND_URL}|http://127.0.0.1:8000|' /tmp/default.conf.template \
      > /etc/nginx/conf.d/default.conf \
    && rm /tmp/default.conf.template
COPY deploy/cloudrun/entrypoint.sh deploy/cloudrun/dbsync.py /

# /data is a Cloud Storage volume on Cloud Run (see deploy.sh): recordings go
# straight there. SQLite cannot run on it, so the database is on local disk
# and dbsync.py snapshots it to /data/db; both survive scale-to-zero.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ENVIRONMENT=production \
    LOG_FORMAT=json \
    LOG_LEVEL=INFO \
    DB_PATH=/tmp/db/bimasetu.sqlite3 \
    RECORDINGS_DIR=/data/recordings

USER app
EXPOSE 8080
CMD ["bash", "/entrypoint.sh"]
