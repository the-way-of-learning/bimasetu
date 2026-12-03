# AGENTS.md — BimaSetu MVP

Guide for any coding agent (or human) working in this repo. Read this before changing code.

## 1. What we are building

**BimaSetu — Bharosa, on record.** A silent AI witness that runs on an insurance Executive's phone during a sale.

- It **listens** to the Executive ↔ customer conversation in the customer's language
  (Hinglish, Tanglish, Hindi, Tamil, …), even in noisy shops.
- It **translates** live into English while keeping the original words + audio as the true record.
- It **checks** every must-explain point of the exact product version:
  `EXPLAINED` / `SAID_WRONGLY` / `NOT_EXPLAINED`, and catches health/habit details that
  contradict the proposal form (`FORM_MISMATCH`). Every flag cites a **clause ID**.
- It **nudges the Executive privately** (screen / earphone, Gemini Live voice).
  It **never speaks to the customer**.
- **Submission is locked on the server** until every point is explained and every flag resolved.
- It **proves**: an English summary + checks for the underwriter, a policy summary in the customer's
  language with the Executive's own voice clips, the customer's **voice** confirmation (or a callback
  question), and one **sealed Trust Record** (SHA-256), the same copy for both sides.
- It **records**: the full conversation, every utterance and the confirmation voice note are saved
  per sale in `backend/app/data/recordings/<case>_<session>/` (+ `manifest.json`, `index.json`), including
  `discovery/needs_*.wav`: the customer's needs, recorded before the policy is chosen.

Challenge: *Build with Google Gemini: Voice & Conversational AI — PS 03 Customer & Frontline Voice Agents*.
Source docs: `problem statement/readme.md`, `problem statement/Theme 3`, `MVP/v1.md`, `MVP/v2.md`,
`MVP/v3.md`, `MVP/mock screen.png` (wireframes A/B/C — follow them).

## 2. Four non-negotiable product rules

1. **No AI voice to the customer.** There is no code path that sends assistant audio anywhere except
   the Executive's private assistant channel. Do not add one.
2. **The Executive stays in charge; the underwriter decides.** The AI never recommends products and
   never makes underwriting decisions.
3. **The lock is enforced on the server** (`app/core/guard.py`). The frontend button is only a mirror.
4. **Same record for both sides.** The Trust Record hash is computed once, in code, never by a model.

## 3. Repo layout

```
backend/            FastAPI app (Python 3.12, managed with uv)
  app/
    main.py         App factory, CORS, routers, lifespan, /api/health + /api/ready
    config.py       All settings (env / .env). AI_PROVIDER switch lives here
    errors.py       Domain exception hierarchy (HTTP status + stable error code)
    logging_config.py  One logging setup: text/JSON, request IDs on every line
    domain/         Pydantic models + enums (the shared vocabulary)
    ai/             ⚡ Swappable AI layer
      base.py       Abstract interfaces: ConversationAnalyzer, PrivateAssistant, InsightsEngine
      factory.py    Picks gemini | mock | openai from config
      prompts.py    Provider-agnostic prompt builders
      gemini/       Google Gemini implementation (Flash for analysis, Live API for voice)
      mock/         Deterministic, key-free implementation (demo + tests)
      openai/       Stub — implement the same interfaces to add OpenAI
    core/           🔒 Deterministic code, NO model calls
      policy_kb.py  Parses data/policies/*.md (YAML frontmatter + [CL-x.y] clauses)
      guard.py      Checklist state machine + submission lock
      vad.py        Energy-based voice-activity segmenter for the PCM stream
      metrics.py    Sentence-to-tick latency (p50/p95) + live cost meter
      trust.py      Underwriter report, customer summary, Trust Record sealing
    services/       Orchestration (live pipeline, event fan-out, session lifecycle)
    store/          SQLite persistence (JSON documents) + audio clip files
    api/            REST routers + WebSockets; middleware.py (request ID, access log),
                    errors.py (domain error -> JSON response), deps.py
    data/           Policies (.md), demo scenarios, seeded history for insights
  tests/            pytest
  Dockerfile        Production image (non-root, single uvicorn worker, /data volume)
frontend/           React + TypeScript (Vite); Dockerfile + nginx/ for the production image
  src/
    api/            Typed REST + WebSocket clients
    audio/          Mic capture (AudioWorklet → 16 kHz PCM) and PCM playback
    components/     Reusable UI pieces
    pages/          Setup, ExecutiveConsole, Underwriter, CustomerVerify, TrustRecord, Insights
    theme/          Dark (default) / light theme
docs/               ARCHITECTURE.md, ADR.md + adr/, DEPLOYMENT, CONFIGURATION, OPERATIONS, API
docker-compose.yml  web (nginx) + backend + data volume
.github/workflows/  CI: ruff, pytest, frontend lint/build, Docker builds
```

## 4. How to run

```bash
# backend (from backend/)
uv sync
cp .env.example .env          # set GEMINI_API_KEY, or AI_PROVIDER=mock
uv run uvicorn app.main:app --reload --port 8000
uv run pytest
uv run ruff check . && uv run ruff format --check .

# frontend (from frontend/)
npm install
npm run dev                    # http://localhost:5173 (proxies /api and /ws to :8000)
npm run build                  # type-check + production build

# whole stack, production-like (from the repo root)
docker compose up --build -d   # http://localhost:8080
```

## 5. Conventions

- **Every module starts with a docstring** explaining *why it exists* and what it must never do.
  Comment intent and invariants, not the obvious. The code is meant to be audited.
- **AI provider isolation:** nothing outside `app/ai/<provider>/` may import a provider SDK
  (`google.genai`, `openai`). Everything else talks to `app/ai/base.py` interfaces.
- **Model output is untrusted input.** The guard validates point IDs, clause IDs and speakers
  before applying anything. Only `EXECUTIVE` speech can change a point's status.
- Domain enums/strings are shared with the frontend: keep `backend/app/domain/models.py` and
  `frontend/src/api/types.ts` in sync when you change a model.
- Keep secrets in `backend/.env` (git-ignored). Never log API keys or raw customer PII beyond the demo data.
- **Google Python Style Guide** (PEP 8), enforced by ruff: 80 columns, Google docstrings, imports at
  the top. `ruff check` and `ruff format --check` must pass (CI enforces them). See CONTRIBUTING.md.
- **Errors:** raise `app.errors` subclasses (`NotFoundError`, `InvalidTransitionError`,
  `InvalidInputError`, `SubmissionLockedError`, `ProviderError`, ...), never `HTTPException`. They map
  to `{"detail", "code", "request_id"}`. Provider SDK/network errors become `ProviderError`.
- **Logging:** `logging.getLogger(__name__)`, %-style args, IDs and counts only, never PII, transcripts,
  audio or keys. Request IDs are added automatically.
- Decisions that change a product rule, boundary, data format, API or deployment get an ADR in
  `docs/adr/`.
- Prefer small, typed functions; strict TypeScript.
- Dev WebSockets connect straight to the backend on :8000 (override with `VITE_WS_ORIGIN`); only `/api` goes through
  the Vite proxy (its ws proxy logs ECONNABORTED noise on every reload).
- Frontend: dark theme by default, toggle persisted in `localStorage` (`bimasetu_theme`),
  CSS variables in `src/theme/theme.css`, tap targets ≥ 44px, mobile-first Executive screen.

## 6. Adding a new AI provider (e.g. OpenAI)

1. Create `app/ai/openai/` implementing `ConversationAnalyzer`, `PrivateAssistant`, `InsightsEngine`
   from `app/ai/base.py` (OpenAI Realtime API for the assistant, a structured-output model for analysis).
2. Register it in `app/ai/factory.py`.
3. Set `AI_PROVIDER=openai` in `.env`. Nothing else should need to change.

## 7. Demo script (what the judges must see)

1. New sale → customer details → **record what the customer is looking for** (consent → mic → AI transcript +
   summary, "Looking for: Health insurance") → recommend a policy from the carousel (a different need type than
   asked needs a reason) → proposal form → consent → **Witness**. The needs clip + reason reach the underwriter
   ("Why this policy") and the Trust Record. Recent sales: paged, grouped; only unfinished drafts can be deleted.
2. Tap 🎙 on a must-explain point, explain it, ask "Yeh baat clear hai?". Each sentence shows "transcribing…" then
   original + English in the transcript; the point goes ✓ Explained, then ✓✓ Understood when the customer says it is clear.
3. Wrong promise ("25 saal baad paisa bhi wapas milega") → red *Said wrongly [CL-4.2]*.
4. Customer mentions BP medicine → amber *Form mismatch [CL-2.1]* → Executive taps *Update form*.
5. Hold **Ask** → "Kya baaki hai?" → Gemini Live answers privately → Executive interrupts → it stops.
6. All points ticked → lock releases → Submit → conversation.wav saved → customer link.
7. Customer page: policy overview in Hindi/Tamil, Executive's own voice clips, **voice confirmation** → sealed.
8. Underwriter: English summary, checks, customer voice note, full conversation → Accept.
9. Tamil customer asks a question → Executive callback case.
10. Latency p50/p95 + cost visible; Insights answers "Which points did Executives in Tamil Nadu miss most?"

UI rules from the product owner's review: brand line is "Bharosa, on record"; never show mock/provider
warnings in the UI; the console is voice-first (typed/scripted input only behind `?demo=1`).
