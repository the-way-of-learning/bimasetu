# syntax=docker/dockerfile:1.7
# BimaSetu backend image: FastAPI + uvicorn, non-root, dependencies from
# uv.lock only. Build from backend/:  docker build -t bimasetu-backend .

# ---- 1. Resolve and install locked dependencies into a virtualenv ----------
FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /src
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ---- 2. Runtime: venv + application code only -------------------------------
FROM python:3.12-slim AS runtime
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data/db /data/recordings \
    && chown -R app:app /data
COPY --from=deps /opt/venv /opt/venv
WORKDIR /srv
COPY --chown=app:app app ./app

# Production defaults; override any of them at `docker run` / compose time.
# Audio and the database live on the /data volume, never in the image.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ENVIRONMENT=production \
    LOG_FORMAT=json \
    LOG_LEVEL=INFO \
    DB_PATH=/data/db/bimasetu.sqlite3 \
    RECORDINGS_DIR=/data/recordings

USER app
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/ready', timeout=2)"

# One worker on purpose: live sessions, the event bus and per-sale locks are
# in-process state (docs/adr/0004-single-process-state.md). Scale with more
# CPU per instance, or move that state to Redis before adding workers.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*", \
     "--no-access-log"]
