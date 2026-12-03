# BimaSetu — Bharosa, on record

> *Every policy explained honestly, in the customer's language — with proof for both sides.*

BimaSetu runs on an insurance Executive's phone during a sale. It **records** the conversation and
**listens** to it in
Hinglish, Tanglish, Hindi or Tamil, **translates** it live to English, **checks** every must-explain
point of the exact product against the approved policy wording, **nudges the Executive privately**,
and **keeps submission locked on the server** until everything is explained correctly. Then it
**proves** it: an English summary and checks for the underwriter, a summary of the policy in the
customer's language with the Executive's own voice, the customer's **spoken** confirmation, and one
sealed **Trust Record**. All audio is saved per customer in `backend/app/data/recordings/`.

It **never speaks to the customer**. The Executive stays the face of the sale, and the underwriter decides.

Built for **Build with Google Gemini: Voice & Conversational AI — PS 03 Customer & Frontline Voice Agents**.

---

## Contents

1. [What the demo shows](#1-what-the-demo-shows)
2. [Quick start](#2-quick-start)
3. [Architecture](#3-architecture)
4. [How one utterance becomes a tick](#4-how-one-utterance-becomes-a-tick)
5. [Swapping the AI provider (Gemini ↔ OpenAI)](#5-swapping-the-ai-provider)
6. [Policy knowledge base](#6-policy-knowledge-base)
7. [API reference](#7-api-reference)
8. [Project layout](#8-project-layout)
9. [Testing](#9-testing)
10. [Guardrails & audit notes](#10-guardrails--audit-notes)
11. [Limitations & next steps](#11-limitations--next-steps)
12. [Documentation](#12-documentation)

---

## 1. What the demo shows

| Challenge requirement | Where it shows up in BimaSetu |
|---|---|
| Live voice, turn-taking, **interruption** | Hold **Ask** → "Kya baaki hai?" → Gemini Live answers in the Executive's earphone → press Ask/Stop or start talking → it stops at once |
| Indian language / code-switching / noise | Kanpur kirana scene in **Hinglish**, Coimbatore textile store scene in **Tanglish**; adaptive-noise VAD; live English translation on screen |
| Grounded response | Every flag and every assistant answer cites a **clause ID** from the approved (fictional) policy wording |
| Real backend action | Points logged, wrong promise flagged → corrected, form mismatch → form updated, **submission locked → unlocked (server-enforced, HTTP 423)**, reports sent, confirmation recorded, callback case created, Trust Record sealed |
| Human oversight & hand-off | The Executive does all the talking, the underwriter Accepts / Raises requirement, and a customer question opens an **Executive callback case** |
| Visible latency | **Sentence-to-tick latency** per utterance, with **p50/p95**, assistant first-reply latency, and a live **₹ cost meter** |
| Bonus: insights | `/insights` answers "Which points did Executives in Tamil Nadu miss most this month?" |

The three screens follow the wireframes in `MVP/mock screen.png`:
**A** Executive app (`/session/:id`), **B** Underwriter Disclosure Report (`/underwriter/:id`),
**C** Customer confirmation (`/verify/:id`). Supporting screens: New sale (`/`),
Trust Record (`/record/:id`) and Insights (`/insights`).

### Demo script (about 4 minutes)

1. **New sale** → choose the policy (*Term life* or *Family health*) → enter the customer's name,
   mobile, language (e.g. Hinglish) and proposal form → tick consent → **● Witness**.
2. Tap the big **mic button** to start recording. The waveform, REC timer and "Speech detected"
   show it is listening; each sentence appears as *"2.3 s captured · transcribing…"* and then as
   original words + English.
3. Executive says *"Aur 25 saal baad paisa bhi wapas milega"*: a red **Said wrongly · Clause 4.2** card appears.
4. Customer says *"BP ki dawai leti hoon"*: an amber **Form mismatch · Clause 2.1** card appears.
5. Press **🔒 Submit locked**. The **server refuses with 423**.
6. Hold **🎧 Ask**: "Kya baaki hai?". The assistant lists the open points with clause IDs in the
   earphone. Press Ask again mid-answer: it stops at once.
7. The Executive corrects the statement and explains the rest. Tap **Update form** → the lock releases → **Submit**.
   The conversation is saved to `backend/app/data/recordings/<case>_<session>/`.
8. Open the customer link. They see **About your policy** in Hindi, the points with ▶ (the
   Executive's own voice), then **record their confirmation in their own voice** → Trust Record sealed.
9. **Underwriter**: English summary, checks, the customer's voice note (transcript + English), the full
   conversation, and clause-by-clause proof → **Accept**.
10. Tamil customer: "எனக்கு கேள்வி உள்ளது" opens a callback case, which is answered on the
    Underwriter page; the customer then re-confirms. **Insights** → ask about Tamil Nadu.

> Rehearsing without a mic? Open the console with `?demo=1` (e.g. `/session/<id>?demo=1`) to get a
> script panel that sends sample lines through the same pipeline. It is hidden by default.

---

## 2. Quick start

**Prerequisites:** Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 20+, and a Gemini API key
from Google AI Studio (or a Vertex AI project).

```bash
# ---- backend ----
cd backend
uv sync                         # creates .venv and installs dependencies
cp .env.example .env            # then set GEMINI_API_KEY=...
uv run python -m app.ai.gemini.check   # optional: verify the key and list models your key can use
uv run uvicorn app.main:app --reload --port 8000
# API docs: http://localhost:8000/docs

# ---- frontend (second terminal) ----
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` and `/ws` to the backend, so the
browser only talks to one origin. Mic access works on `localhost` without HTTPS.

> **No key?** The backend falls back to an offline **mock provider** (logged at startup, not shown in
> the UI). Recording, storage, rules, lock, reports, voice confirmation and Trust Record all work, but
> speech is **not transcribed**: the transcript says so. Use `?demo=1` scripted lines to rehearse.
> For the real voice experience set `GEMINI_API_KEY`.

Using `pip` instead of uv: `python -m venv .venv && .venv\Scripts\activate && pip install -e .`.

### Run with Docker (production-like)

```bash
cp backend/.env.example backend/.env    # set GEMINI_API_KEY (or AI_PROVIDER=mock)
docker compose up --build -d            # web on http://localhost:8080
```

Two containers: nginx serving the built frontend and proxying `/api` + `/ws`, and a single-worker
uvicorn backend with all state on the `bimasetu-data` volume. TLS, cloud targets, backups and
upgrades: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### Configuration (`backend/.env`)

Every variable is documented in [docs/CONFIGURATION.md](docs/CONFIGURATION.md). The most used:

| Variable | Default | Purpose |
|---|---|---|
| `AI_PROVIDER` | `gemini` | `gemini` \| `mock` \| `openai` (placeholder) |
| `GEMINI_API_KEY` | — | Google AI Studio key |
| `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | off | Use Vertex AI on Google Cloud instead (ADC credentials) |
| `GEMINI_ANALYSIS_MODEL` | `gemini-2.5-flash` | Transcribe + translate + judge, one call per utterance |
| `GEMINI_LIVE_MODEL` | `gemini-2.5-flash-native-audio-preview-09-2025` | Private voice assistant (Live API) |
| `GEMINI_INSIGHTS_MODEL` | `gemini-2.5-flash` | Insights answers |
| `GEMINI_LIVE_VOICE` | `Puck` | Assistant voice |
| `VAD_*` | see `config.py` | Utterance segmentation (silence 700 ms, max 12 s, …) |
| `PRICE_*`, `USD_TO_INR` | see `config.py` | Cost-meter estimate |
| `PUBLIC_APP_URL` | `http://localhost:5173` | Base URL of the customer WhatsApp/SMS link |
| `ENVIRONMENT` | `development` | `production` makes missing AI credentials fail startup instead of falling back to mock |
| `LOG_LEVEL`, `LOG_FORMAT` | `INFO`, `text` | `LOG_FORMAT=json` for log collectors (see [docs/OPERATIONS.md](docs/OPERATIONS.md)) |

Model names change often. Run `uv run python -m app.ai.gemini.check` and set the newest Flash and
Live models that your key can access.

---

## 3. Architecture

```
┌──────────────────────── React + TypeScript (Vite) ────────────────────────┐
│ Setup & consent │ Executive console (A) │ Underwriter (B) │ Customer (C)   │
│                 │  mic → AudioWorklet → PCM16 16 kHz                         │
│                 │  🎧 push-to-talk → private assistant (earphone only)       │
└───────┬───────────────────────┬──────────────────────────┬─────────────────┘
        │ REST /api/*           │ WS /ws/sessions/{id}/live │ WS …/assistant
┌───────▼───────────────────────▼──────────────────────────▼─────────────────┐
│ FastAPI                                                                    │
│  api/        routers + websockets (HTTP 423 when locked)                   │
│  services/   SessionService (lifecycle) · LiveListener (VAD → analyze)     │
│              EventBus (snapshot fan-out) · insights aggregation            │
│  core/  🔒   guard (state machine + LOCK) · policy_kb · vad · metrics ·    │
│              trust (reports, SHA-256 seal) — deterministic, NO model calls │
│  ai/    ⚡   base.py interfaces ← factory picks provider                    │
│              gemini/ (Flash + Live API) · mock/ (offline) · openai/ (stub) │
│  store/      SQLite (JSON docs) · recordings/ (audio + manifest per sale)  │
└────────────────────────────────────────────────────────────────────────────┘
```

**Design principles**

- **AI is advisory, code decides.** Models transcribe, translate and judge meaning. The deterministic
  guard validates every ID and alone changes state, enforces the lock, and seals the record.
- **One model call per utterance.** Transcription, translation, checklist judgement and disclosure
  extraction happen in a single structured-output Gemini call, which keeps sentence-to-tick latency low.
- **Provider isolation.** Only `app/ai/<provider>/` imports a provider SDK.
- **Full snapshots over WebSocket.** After every change the server pushes the complete state, so the
  UI is always consistent with the server.

---

## 4. How one utterance becomes a tick

1. The browser streams 100 ms PCM16 chunks to `/ws/sessions/{id}/live`.
2. `core/vad.py` tracks an adaptive noise floor and cuts an utterance after 700 ms of silence. The
   moment it closes is **T0**.
3. `ConversationAnalyzer.analyze_audio()` sends the WAV, the approved wording, the checklist state
   and the proposal form to Gemini Flash. It returns structured JSON: segments (speaker, original,
   English), point updates (`EXPLAINED` / `SAID_WRONGLY` + clause ID) and disclosures.
4. `core/guard.apply_analysis()` validates the result:
   - unknown point or clause IDs are dropped and logged;
   - only **Executive** speech can change a point;
   - `SAID_WRONGLY` opens a wrong-promise alert, and a later correct explanation resolves it as **Corrected**;
   - a disclosure that contradicts the form opens a **form mismatch**, which is resolved only when
     the Executive updates the form.
5. The clip is saved (SHA-256 recorded), the latency **T1 − T0** is stored, and the snapshot is
   pushed to every subscriber. The phone ticks the row.

**Lock rule** (`core/guard.py`): unlocked ⇔ every mandatory point is `EXPLAINED` **and** there are
no open wrong-promise or form-mismatch alerts. `POST /submit` returns **423 Locked** with the open
items otherwise.

**Session lifecycle**

```
LIVE ⇄ PAUSED
LIVE ──submit (lock open)──► SUBMITTED ──customer confirms──► CONFIRMED (Trust Record sealed)
                                 │  ▲
                 customer asks ──▼  │── insurer answers callback (customer re-confirms)
                             CALLBACK_OPEN
```

---

## 5. Swapping the AI provider

All AI access goes through three interfaces in `backend/app/ai/base.py`:

| Interface | Role | Gemini implementation |
|---|---|---|
| `ConversationAnalyzer` | audio/text → transcript + translation + point updates + disclosures | `gemini/analyzer.py` (Flash, structured output, thinking off) |
| `PrivateAssistant` | real-time voice to the Executive only, barge-in, grounded tools | `gemini/assistant.py` (Live API, `get_checklist_status` / `get_clause` tools) |
| `InsightsEngine` | NL questions over aggregated stats | `gemini/insights.py` |

To add OpenAI, implement those three classes in `app/ai/openai/`, register them in
`app/ai/factory.py`, and set `AI_PROVIDER=openai`. Prompts live in `app/ai/prompts.py`, so both
providers get the same instructions. `app/ai/openai/__init__.py` has implementation notes.

---

## 6. Policy knowledge base

Approved policy wordings are Markdown files in `backend/app/data/policies/`, with YAML frontmatter
and one `## [CL-x.y] Title` section per clause:

```markdown
## [CL-4.2] No Maturity Payout (Pure Term Protection)
- **Mandatory Checklist Item:** Yes (`point_id: no_maturity_payout`)
- **Short Label:** No maturity payout
- **Rule:** ... no maturity benefit or survival payout is payable ...
- **Wrong-Promise Trigger:** "paisa wapas milega" ...
- **Form Fields:** tobacco_use, pre_existing_conditions        (disclosure clauses only)
- **Customer Summary (hi):** 25 साल बाद पैसा वापस नहीं — यह सिर्फ़ सुरक्षा प्लान है
- **Customer Summary (ta):** ...
```

Two **fictional** products ship with the MVP:

- `demo_term_plan_v2_1.md`: term life, ₹50 lakh, 6 points
- `demo_family_health_v1_0.md`: family floater health, ₹5 lakh, 6 points

To add a product, drop a new `.md` file in the same format. It loads at startup, and malformed files
fail fast with a clear error. Customer summaries come from these **approved** lines, not from model
output.

Demo presets (customer, pre-filled proposal form, script lines) live in
`backend/app/data/scenarios.json`.

### Recordings (`backend/app/data/recordings/`)

Every sale gets its own folder, and `index.json` records which customer/session lives where:

```
recordings/
  index.json                       [{session_id, case_no, customer, phone, product, executive, folder}]
  UW-2210_ae653b080531/
    manifest.json                  case, customer, consent, every utterance (speaker, words, English, sha256)
    conversation.wav               the full conversation (rebuilt when recording stops / on submit)
    conversation.pcm               raw stream, appended live
    utterances/clip_….wav          each utterance sent to the AI for transcription
    confirmation/confirm_….wav     the customer's own voice confirmation
```

The SHA-256 of `conversation.wav`, every clip and the confirmation voice note are sealed into the
Trust Record. This folder holds customer voice data: it is git-ignored, so treat it as confidential.

---

## 7. API reference

Interactive docs: **http://localhost:8000/docs**. Full reference, including WebSocket messages and the
error format (`{"detail", "code", "request_id"}`): [docs/API.md](docs/API.md).

| Method & path | Purpose |
|---|---|
| `GET /api/meta` | Active provider and models |
| `GET /api/products`, `/api/products/{id}`, `/api/scenarios` | Catalog |
| `POST /api/sessions` | Start a sale (`consent: true` required) |
| `GET /api/sessions/{id}` | Snapshot (session + lock + latency) |
| `POST /api/sessions/{id}/utterances` | Typed or scripted line (same pipeline as audio) |
| `PATCH /api/sessions/{id}/form` | Executive corrects the proposal form |
| `POST /api/sessions/{id}/pause` / `resume` | Customer had to leave |
| `POST /api/sessions/{id}/submit` | **423 Locked** while anything is open |
| `GET /api/sessions/{id}/report` | Underwriter English Disclosure Report |
| `POST /api/sessions/{id}/decision` | `ACCEPTED` / `REQUIREMENT_RAISED` |
| `POST /api/sessions/{id}/callbacks/{cb}/resolve` | Answer the customer's question |
| `GET /api/sessions/{id}/clips/{clip}` | One utterance clip, or the customer's voice confirmation (WAV) |
| `GET /api/sessions/{id}/conversation.wav` | The full recorded conversation |
| `GET /api/verify/{id}?lang=hi\|ta\|en` | Customer summary page data |
| `POST /api/verify/{id}/confirm-voice` | Customer's **spoken** confirmation (raw PCM16 16 kHz body): saved, transcribed, sealed |
| `POST /api/verify/{id}/confirm` / `question` | Tap confirmation (fallback) or a question → callback case |
| `GET /api/records/{id}` | Trust Record + re-verified hash |
| `GET /api/underwriter/queue`, `GET /api/telemetry` | Queue, judges' strip |
| `POST /api/insights/query` | NL insights |
| `WS /ws/sessions/{id}/live` | ⇡ PCM16 16 kHz · ⇣ snapshots / events / level |
| `WS /ws/sessions/{id}/assistant` | ⇡ PCM / `{"type":"text"}` / `end_turn` / `stop` · ⇣ PCM16 24 kHz + events |
| `WS /ws/queue` | Queue change notifications |

---

## 8. Project layout

```
backend/
  Dockerfile              multi-stage, non-root, single uvicorn worker
  app/
    main.py               app factory, probes (/api/health, /api/ready)
    config.py             every setting (env / .env)
    errors.py             domain exception hierarchy (HTTP status + stable code)
    logging_config.py     text/JSON logging with request IDs
    domain/models.py      shared vocabulary (mirrored in frontend/src/api/types.ts)
    ai/  base.py · factory.py · prompts.py · gemini/ · mock/ · openai/
    core/ guard.py · policy_kb.py · vad.py · metrics.py · trust.py · audio.py
    services/ session_service.py · live_pipeline.py · event_bus.py · insights_service.py
    store/repository.py   SQLite sessions
    store/recordings.py   audio files + manifest.json + index.json per sale
    api/  catalog.py · needs.py · sessions.py · customer.py · underwriter.py · ws.py
          middleware.py (request ID + access log) · errors.py (error → HTTP) · deps.py
    data/ policies/*.md · scenarios.json
  tests/                  pytest (core rules + full API flow + assistant barge-in)
frontend/
  Dockerfile · nginx/     static build served by nginx, proxies /api and /ws
  public/pcm-recorder-worklet.js   mic → PCM16 16 kHz
  src/
    api/       types.ts · client.ts
    audio/     mic.ts · player.ts (gapless PCM, instant flush for barge-in)
    hooks/     useLiveSession.ts · useAssistant.ts
    components/ AppShell.tsx · ui.tsx
    pages/     SetupPage · ExecutiveConsole · UnderwriterPage · CustomerVerifyPage · TrustRecordPage · InsightsPage
    theme/     theme.css (dark default + light) · useTheme.ts
docs/                     architecture, ADRs, deployment, configuration, operations, API
docker-compose.yml        web + backend + data volume
.github/workflows/ci.yml  lint, tests, frontend build, Docker images
AGENTS.md                 rules for coding agents working on this repo
CONTRIBUTING.md · SECURITY.md · CHANGELOG.md
MVP/, problem statement/  source briefs and wireframes
```

---

## 9. Testing

```bash
cd backend
uv run pytest          # 33 tests, offline (mock provider, temp database + temp recordings)
uv run ruff check .    # Google Python Style Guide (80 columns, Google docstrings)
uv run ruff format --check .

cd frontend
npm run lint
npm run build          # strict TypeScript type-check + production build
```

CI runs all of these, plus both Docker builds, on every push and pull request.

The tests cover: policy parsing, wrong-promise → correction, "customer speech never changes a
point", ignored hallucinated IDs, the lock with form mismatch, VAD segmentation, percentiles, the
full Kanpur flow from consent to 423 to form fix, submit, question, callback, confirm and verified
Trust Record, the Tamil flow with insights, assistant barge-in over WebSocket, the uniform error body
and request IDs, upload limits, the readiness probe, JSON logging, and fail-fast production config.

---

## 10. Guardrails & audit notes

- **No AI voice to the customer.** The assistant's audio goes only to `/ws/.../assistant`, which is
  the Executive's socket. No endpoint plays AI audio to a customer.
- **Original-language audio is the true record.** Clips are stored with their SHA-256, and the hash
  is sealed into the Trust Record.
- **Never decides underwriting or recommends products.** This is stated in every prompt and enforced
  by design: decisions are human-only endpoints.
- **Model output is untrusted.** The guard validates IDs and speakers, and corrections are logged in
  `audit_log`.
- **Append-only audit log** per session, sealed into the record.
- **Trust Record** = SHA-256 over canonical JSON (sorted keys). `GET /api/records/{id}` re-computes it.
- **Consent** is required by the API before a session exists.
- Every source file starts with a docstring explaining its purpose and invariants.

---

## 11. Limitations & next steps

- WhatsApp/SMS delivery is **simulated**: the link is logged in the audit trail. Next step: plug in the WhatsApp Business API.
- Speaker labels come from the model on mixed audio. Next step: an on-device two-mic setup or enrollment of the Executive's voice.
- Single-process event bus and SQLite. Next step: Redis pub/sub and Postgres/Firestore behind the same interfaces.
- No authentication or roles in the MVP. Next step: Executive, underwriter and customer OTP login.
- Insights history is **synthetic**, clearly labelled, and blended with real demo sessions.
- Policy wordings are **fictional** demo products.

---

## 12. Documentation

| Document | What it covers |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Context, containers, components, key flows, data, cross-cutting concerns |
| [docs/ADR.md](docs/ADR.md) | Architecture Decision Records: why it is built this way |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Docker Compose, TLS, cloud targets, probes, backups, upgrades, scaling limits |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every environment variable |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Logs, request IDs, error codes, runbook |
| [docs/API.md](docs/API.md) | REST endpoints, WebSocket messages, error format |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Style, logging and error rules, tests, ADR process |
| [SECURITY.md](SECURITY.md) | Data handled, controls, MVP gaps, reporting a vulnerability |
| [CHANGELOG.md](CHANGELOG.md) | Release notes |
| [AGENTS.md](AGENTS.md) | Product rules and conventions for coding agents |
