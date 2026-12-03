# BimaSetu architecture

> **Bharosa, on record.** A silent AI witness that runs on an insurance
> Executive's phone during a sale, checks every must-explain point against the
> approved policy wording, nudges the Executive privately, keeps submission
> locked on the server until everything is explained, and seals one Trust
> Record for both sides.

This document describes how the system is built and why. The decisions behind
it are recorded one by one in [ADR.md](ADR.md). Operational detail lives in
[DEPLOYMENT.md](DEPLOYMENT.md), [CONFIGURATION.md](CONFIGURATION.md) and
[OPERATIONS.md](OPERATIONS.md); the HTTP and WebSocket contract is in
[API.md](API.md).

---

## 1. Context

```mermaid
flowchart LR
    EX["Insurance Executive<br/>(phone, in the shop)"]
    CU["Customer<br/>(speaks Hinglish / Tanglish / Hindi / Tamil)"]
    UW["Underwriter"]
    MG["Compliance / training manager"]
    BS["BimaSetu"]
    GM["Google Gemini<br/>Flash + Live API"]

    EX -- "conversation audio, taps" --> BS
    CU -. "speaks in the shop<br/>(captured by the Executive's phone)" .-> BS
    BS -- "private nudges<br/>(screen / earphone only)" --> EX
    BS -- "summary link, own-voice clips" --> CU
    CU -- "voice confirmation or question" --> BS
    BS -- "English report, checks, audio" --> UW
    UW -- "accept / raise requirement" --> BS
    MG -- "plain-language questions" --> BS
    BS -- "audio + approved wording,<br/>structured output" --> GM
```

Four product rules shape everything below (from [AGENTS.md](../AGENTS.md)):

1. **No AI voice to the customer.** Assistant audio only ever goes to the
   Executive's private channel.
2. **The Executive stays in charge; the underwriter decides.** The AI never
   recommends a product and never makes an underwriting decision.
3. **The lock is enforced on the server.** The frontend button only mirrors it.
4. **Same record for both sides.** The Trust Record hash is computed once, in
   code, never by a model.

---

## 2. Containers

```mermaid
flowchart TB
    subgraph Browser
        SPA["React + TypeScript SPA<br/>Setup · Executive console · Underwriter ·<br/>Customer verify · Trust Record · Insights"]
        WL["AudioWorklet<br/>mic → PCM16 16 kHz"]
    end

    subgraph web["web container (nginx, :8080)"]
        NG["static files + reverse proxy<br/>/api → backend, /ws → backend"]
    end

    subgraph backend["backend container (uvicorn, 1 worker, :8000)"]
        API["FastAPI routers + WebSockets"]
        SVC["Services<br/>SessionService · LiveListener · EventBus · insights"]
        CORE["Core (deterministic)<br/>guard · policy_kb · vad · metrics · trust"]
        AI["AI layer<br/>base interfaces · gemini · mock · openai stub"]
        STORE["Store<br/>SQLite JSON documents · recordings on disk"]
    end

    VOL[("/data volume<br/>bimasetu.sqlite3<br/>recordings/&lt;case&gt;_&lt;session&gt;/")]
    GEM["Gemini API"]

    SPA -- "HTTPS /api, WSS /ws" --> NG
    WL --> SPA
    NG --> API
    API --> SVC --> CORE
    SVC --> AI --> GEM
    SVC --> STORE --> VOL
```

| Container | Technology | Responsibility |
|---|---|---|
| **web** | Vite build served by nginx (unprivileged) | Serves the SPA; proxies `/api` and `/ws` to the backend so the browser sees one origin (no CORS, one microphone prompt). Adds security headers and a request ID. |
| **backend** | Python 3.12, FastAPI, uvicorn | All business rules, AI calls, persistence and real-time fan-out. |
| **/data volume** | SQLite file + WAV files | The record: session documents, every utterance clip, the full conversation and the customer's voice note. |
| **Gemini** | Google Gen AI SDK | Transcription + translation + judgement (Flash), private voice assistant (Live API), insights phrasing. |

In development the Vite dev server replaces nginx (`npm run dev`, proxying
`/api`; WebSockets connect straight to `:8000`).

---

## 3. Backend components

```
backend/app/
  main.py            app factory: logging, middleware, handlers, routers, lifespan
  config.py          every setting, from env / .env
  errors.py          domain exception hierarchy (status code + error code each)
  logging_config.py  one log format, JSON option, request-ID filter
  domain/            Pydantic models: the shared vocabulary (mirrors frontend types)
  api/               HTTP routers, WebSockets, deps, error mapping, middleware
  services/          orchestration: lifecycle, live pipeline, event bus, insights
  core/   🔒         deterministic rules: guard, policy KB, VAD, metrics, trust
  ai/     ⚡         provider-agnostic interfaces + gemini / mock / openai
  store/             SQLite repository + recording store
  data/              approved policies (*.md), demo scenarios
```

Dependencies point inwards only:

```mermaid
flowchart LR
    api --> services --> core --> domain
    services --> ai --> domain
    services --> store --> domain
    core --> errors
    services --> errors
    api --> errors
```

| Layer | May import | Must never |
|---|---|---|
| `api/` | services, domain, errors | hold business rules; touch the AI SDK |
| `services/` | core, ai (interfaces), store, domain, errors | import a provider SDK |
| `core/` | domain, errors, `ai/base.py` DTOs | call a model, do I/O, import FastAPI |
| `ai/<provider>/` | its SDK, `ai/base.py`, prompts | change session state |
| `store/` | domain | decide anything |

### 3.1 The guard (`core/guard.py`)

The single place that changes checklist state. Model output reaches it as
untrusted input:

* unknown `point_id` / `clause_id` / form field → dropped and written to the
  audit log;
* only **EXECUTIVE** speech can mark a point `EXPLAINED` or `SAID_WRONGLY`;
* only **CUSTOMER** speech can mark an already-explained point *understood*;
* `SAID_WRONGLY` opens a wrong-promise alert; a later correct explanation
  resolves it as *Corrected*;
* a disclosure that contradicts the proposal form opens a form-mismatch alert,
  resolved only when the Executive updates the form.

**Lock rule:** unlocked ⇔ every mandatory point is `EXPLAINED` **and** no
wrong-promise or form-mismatch alert is open. `POST /submit` raises
`SubmissionLockedError` → **HTTP 423** with the open items.

### 3.2 The AI layer (`ai/`)

Three interfaces in `ai/base.py`; `ai/factory.py` picks the implementation
from `AI_PROVIDER`:

| Interface | Gemini implementation | Mock implementation |
|---|---|---|
| `ConversationAnalyzer` | Flash, one structured-output call per utterance (thinking off) | keyword rules + scenario hints; says it cannot transcribe |
| `PrivateAssistant` | Live API, native audio, barge-in, two grounded read-only tools | text mode, rule-based reply streamed word by word |
| `InsightsEngine` | Flash over aggregated stats only | keyword-routed answers |

Prompts live in `ai/prompts.py` so every provider gets the same instructions.
Provider failures surface as `ProviderError` (HTTP 502), never as raw SDK
exceptions.

### 3.3 Services

* **SessionService**: every state change of a sale, under a per-sale
  `asyncio.Lock`; persists, appends to the audit log, publishes a full
  snapshot.
* **LiveListener**: one per open console. Feeds PCM to the VAD, records the
  whole conversation, analyses utterances strictly in order on one worker.
* **EventBus**: in-process pub/sub; a slow subscriber drops its oldest
  messages instead of stalling the pipeline.
* **insights_service**: aggregates real sessions plus a labelled, seeded
  synthetic history; only aggregates are sent to the model.

---

## 4. Key flows

### 4.1 One utterance becomes a tick

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser (console)
    participant WS as /ws/sessions/{id}/live
    participant L as LiveListener + VAD
    participant A as ConversationAnalyzer (Gemini Flash)
    participant S as SessionService
    participant G as guard
    participant R as SQLite + recordings

    B->>WS: PCM16 16 kHz chunks (~100 ms)
    WS->>L: feed(chunk)
    L->>R: append conversation.pcm
    Note over L: 700 ms silence closes the utterance (T0)
    L-->>B: utterance_captured
    L->>A: analyze_audio(wav, approved wording + checklist + form)
    A-->>L: segments, point updates, disclosures (untrusted)
    L->>S: apply_result(result, t0)
    S->>R: save clip (SHA-256)
    S->>G: apply_analysis(...)
    G-->>S: validated events (tick / alert / corrected / understood)
    S->>R: save session document + manifest.json
    S-->>B: snapshot + events (T1, latency = T1 − T0)
```

### 4.2 Submit, confirm, seal

```mermaid
sequenceDiagram
    autonumber
    participant E as Executive
    participant API as REST API
    participant S as SessionService
    participant G as guard
    participant C as Customer page
    participant T as trust.seal

    E->>API: POST /api/sessions/{id}/submit
    API->>S: submit()
    S->>G: assert_can_submit()
    alt items still open
        G-->>API: SubmissionLockedError
        API-->>E: 423 + open items
    else lock released
        S->>S: finalise conversation.wav (SHA-256), status SUBMITTED
        API-->>E: snapshot + customer link
    end
    C->>API: POST /api/verify/{id}/confirm-voice (PCM16)
    API->>S: customer_confirm(voice)
    S->>S: transcribe + judge "clear yes?"
    alt clear yes
        S->>T: seal(session) → SHA-256 over canonical JSON
        API-->>C: CONFIRMED, Trust Record
    else unclear
        S->>S: open callback case (human hand-off)
        API-->>C: CALLBACK_OPEN
    end
```

### 4.3 Sale lifecycle

```mermaid
stateDiagram-v2
    [*] --> LIVE: create (consent required)
    LIVE --> PAUSED: pause
    PAUSED --> LIVE: resume
    LIVE --> SUBMITTED: submit (lock released)
    SUBMITTED --> CONFIRMED: customer confirms (Trust Record sealed)
    SUBMITTED --> CALLBACK_OPEN: question / unclear voice note
    CALLBACK_OPEN --> SUBMITTED: callback answered (customer re-confirms)
    CONFIRMED --> [*]
```

Only `LIVE` and `PAUSED` drafts can be deleted; anything submitted is part of
both sides' record.

---

## 5. Data

### 5.1 Session document

One Pydantic `Session` (`domain/models.py`) per sale, stored as JSON in
SQLite (`sessions(id, case_no, created_at, doc)`), cached in memory and written
through on every change. It holds the parties, proposal form, checklist
points with evidence, alerts, transcript, metrics, confirmations, callbacks,
the Trust Record and an append-only audit log.

### 5.2 Recordings

```
recordings/
  index.json                       which customer / session is in which folder
  UW-2210_ae653b080531/
    manifest.json                  case, consent, every utterance + SHA-256
    conversation.pcm / .wav        the full conversation
    discovery/needs_….wav          "what are you looking for?" (before the policy)
    utterances/clip_….wav          each utterance sent to the AI
    confirmation/confirm_….wav     the customer's own voice confirmation
  _pending_needs/                  needs talk not yet attached to a sale (24 h TTL)
```

Original-language audio is the true record. The Trust Record seals the
SHA-256 of the conversation, every clip and the confirmation.

### 5.3 Policy knowledge base

Approved wording is Markdown in `data/policies/*.md`: YAML frontmatter plus one
`## [CL-x.y] Title` section per clause. Parsed at startup; a malformed file
stops the server. Clause IDs parsed here are the only ones the guard accepts.

---

## 6. Cross-cutting concerns

| Concern | How it is handled | Where |
|---|---|---|
| **Errors** | One exception hierarchy (`BimaSetuError`) with a status and code per class; one handler maps them to a uniform JSON body; the middleware turns anything unexpected into a generic 500 with the request ID. | `errors.py`, `api/errors.py`, `api/middleware.py` |
| **Logging** | One configuration for app + uvicorn; text or JSON; every line carries the request ID; one access line per request; no PII or secrets in log calls. | `logging_config.py`, `api/middleware.py` |
| **Configuration** | Pydantic settings from env / `.env`; production fails fast on missing AI credentials. | `config.py` |
| **Security** | No auth in the MVP (see [SECURITY.md](../SECURITY.md)); streamed upload limits; ID sanitising for file paths; non-root containers; security headers in nginx. | `api/deps.py`, `store/recordings.py`, Dockerfiles |
| **Latency** | One model call per utterance; VAD cuts at 700 ms silence or 12 s; p50/p95 shown live. | `core/vad.py`, `core/metrics.py` |
| **Cost** | Provider-reported tokens × configured prices, in INR, labelled as an estimate. | `core/metrics.py` |
| **Auditability** | Append-only audit log per sale, sealed into the Trust Record; manifest per sale on disk. | `core/guard.py`, `core/trust.py` |

---

## 7. Deployment view

```mermaid
flowchart LR
    U["Users' browsers"] -- "HTTPS / WSS" --> LB["TLS terminator<br/>(load balancer / Caddy / Cloud LB)"]
    LB --> WEB["web: nginx :8080"]
    WEB -- "/api, /ws" --> BE["backend: uvicorn :8000<br/>(exactly 1 instance)"]
    BE --> V[("persistent volume /data")]
    BE --> GEM["Gemini API"]
```

* **Exactly one backend instance** per data volume: session locks, the event
  bus and live listeners are in-process ([ADR 0004](adr/0004-single-process-state.md)).
* **HTTPS is required** outside `localhost`: browsers only give the microphone
  to secure origins.
* Health probes: `GET /api/health` (liveness), `GET /api/ready` (readiness),
  `GET /healthz` on nginx.

Step-by-step instructions: [DEPLOYMENT.md](DEPLOYMENT.md).

---

## 8. Quality attributes and limits

| Attribute | Current approach | Known limit / next step |
|---|---|---|
| Latency | single structured call per utterance, thinking off | network-bound; regional Vertex endpoint would help |
| Availability | one instance, restart on failure, fail-fast startup | no hot standby; move state to Redis + Postgres to run several |
| Durability | SQLite write-through + WAV files on a volume | back up the volume ([DEPLOYMENT.md](DEPLOYMENT.md#5-backups)) |
| Security | no authentication in the MVP | add Executive / underwriter login and customer OTP before real use |
| Privacy | audio on a private volume; no PII in logs | encrypt the volume; retention policy for recordings |
| Portability | AI provider behind three interfaces | OpenAI provider is a documented stub |
