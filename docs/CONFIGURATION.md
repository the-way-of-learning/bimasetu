# Configuration

All settings live in `backend/app/config.py` (`Settings`, pydantic-settings).
Each field is read from the upper-case environment variable of the same name,
then from `backend/.env`, then its default. Start from
[`backend/.env.example`](../backend/.env.example). Never commit `.env`.

## Runtime

| Variable      | Default       | Description |
| ------------- | ------------- | ----------- |
| `ENVIRONMENT` | `development` | `development`, `staging` or `production`. In `production`, missing AI credentials or an unsupported provider **fail startup** instead of falling back to `mock`. The Docker image sets `production`. |
| `LOG_LEVEL`   | `INFO`        | `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `LOG_FORMAT`  | `text`        | `text` for terminals, `json` for log collectors (one object per line; `severity` for Google Cloud Logging). The Docker image sets `json`. See [OPERATIONS.md](OPERATIONS.md). |

## AI provider

| Variable      | Default  | Description |
| ------------- | -------- | ----------- |
| `AI_PROVIDER` | `gemini` | `gemini`, `mock` (deterministic, key-free; tests and offline demos) or `openai` (not implemented; rejected at startup). |

### Google Gemini

Use **either** an AI Studio key **or** Vertex AI.

| Variable                    | Default | Description |
| --------------------------- | ------- | ----------- |
| `GEMINI_API_KEY`            | —       | AI Studio API key. Secret. |
| `GOOGLE_GENAI_USE_VERTEXAI` | `false` | `true` to use Vertex AI with Application Default Credentials. |
| `GOOGLE_CLOUD_PROJECT`      | —       | Vertex AI project ID. |
| `GOOGLE_CLOUD_LOCATION`     | `us-central1` | Vertex AI region. |
| `GEMINI_ANALYSIS_MODEL`     | `gemini-2.5-flash` | Per-utterance transcription, translation and checks. |
| `GEMINI_LIVE_MODEL`         | `gemini-2.5-flash-native-audio-preview-09-2025` | Private voice assistant (Live API). |
| `GEMINI_INSIGHTS_MODEL`     | `gemini-2.5-flash` | Insights questions over past sales. |
| `GEMINI_LIVE_VOICE`         | `Puck`  | Voice of the private assistant. |

Model names change often. `uv run python -m app.ai.gemini.check` lists the
models your credentials can see.

### OpenAI (future)

| Variable         | Default | Description |
| ---------------- | ------- | ----------- |
| `OPENAI_API_KEY` | —       | Reserved for the OpenAI provider ([ADR 0003](adr/0003-swappable-ai-provider.md)). |

## Cost meter

Estimates shown in the console; they do not affect billing.

| Variable                           | Default | Description |
| ---------------------------------- | ------- | ----------- |
| `USD_TO_INR`                       | `85.0`  | Conversion rate for the INR display. |
| `PRICE_ANALYSIS_INPUT_PER_M`       | `0.30`  | USD per 1M text input tokens (analysis). |
| `PRICE_ANALYSIS_AUDIO_INPUT_PER_M` | `1.00`  | USD per 1M audio input tokens (analysis). |
| `PRICE_ANALYSIS_OUTPUT_PER_M`      | `2.50`  | USD per 1M output tokens (analysis). |
| `PRICE_LIVE_INPUT_PER_M`           | `3.00`  | USD per 1M input tokens (Live API). |
| `PRICE_LIVE_OUTPUT_PER_M`          | `12.00` | USD per 1M output tokens (Live API). |

## Voice activity detection

Tunes how the listening stream is cut into sentences (`app/core/vad.py`).

| Variable               | Default  | Description |
| ---------------------- | -------- | ----------- |
| `VAD_SAMPLE_RATE`      | `16000`  | PCM sample rate in Hz. Must match the frontend capture. |
| `VAD_END_SILENCE_MS`   | `700`    | Silence that closes an utterance. |
| `VAD_MAX_UTTERANCE_MS` | `12000`  | Force-cut long monologues so ticks stay live. |
| `VAD_MIN_UTTERANCE_MS` | `400`    | Ignore clicks and bumps shorter than this. |
| `VAD_MIN_RMS`          | `350.0`  | Absolute energy floor; an adaptive noise floor is tracked on top. Raise it for noisy shops. |

## Storage and web

| Variable         | Default | Description |
| ---------------- | ------- | ----------- |
| `DB_PATH`        | `backend/var/bimasetu.sqlite3` | SQLite file. Docker: `/data/db/bimasetu.sqlite3`. |
| `RECORDINGS_DIR` | `backend/app/data/recordings` | Per-sale audio. Docker: `/data/recordings`. Contains personal data. |
| `CORS_ORIGINS`   | `["http://localhost:5173","http://127.0.0.1:5173"]` | JSON list. Only needed when the frontend is on another origin; behind the bundled nginx everything is same-origin. |
| `PUBLIC_APP_URL` | `http://localhost:5173` | Public URL of the frontend, used in the customer's verification link. **Set it to your HTTPS domain in production.** |

## Docker Compose only

Read by `docker-compose.yml`, not by the app.

| Variable   | Default | Description |
| ---------- | ------- | ----------- |
| `WEB_PORT` | `8080`  | Host port for the web container. |

The frontend container reads `BACKEND_URL` (default `http://backend:8000`),
the upstream nginx proxies `/api` and `/ws` to.

## Frontend (build/dev time)

| Variable          | Description |
| ----------------- | ----------- |
| `VITE_WS_ORIGIN`  | Dev only: WebSocket origin (default: the backend on `:8000`). Not needed behind nginx. |
