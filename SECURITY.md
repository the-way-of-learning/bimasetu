# Security

BimaSetu records insurance sales: customer voices, health and habit
disclosures, phone numbers. Treat every deployment as handling sensitive
personal data.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private vulnerability
reporting on this repository (Security → Report a vulnerability). Include the
affected version or commit, steps to reproduce and the impact. We aim to
acknowledge within 3 working days.

## Data the system handles

| Data | Where | Notes |
| ---- | ----- | ----- |
| Customer name, mobile, language, proposal form (incl. health/habits) | SQLite (`DB_PATH`) | Entered by the Executive after consent. |
| Conversation audio, per-utterance clips, needs recording, voice confirmation | `RECORDINGS_DIR/<case>_<session>/` | The original-language record. Hashed into the Trust Record. |
| Transcripts and translations | SQLite | Produced by the AI provider. |
| Audio and text sent to the AI provider | Google Gemini (or the configured provider) | Subject to the provider's data terms; choose Vertex AI for regional and enterprise controls. |

## Controls in place

- **Consent first.** The API refuses to create a sale or a needs recording
  without the customer's consent flag.
- **No AI voice to the customer**, and no AI underwriting decisions
  ([ADR 0008](docs/adr/0008-no-ai-voice-to-customer.md)).
- **Model output is untrusted input**: IDs, clauses and speakers are validated
  by the deterministic guard ([ADR 0002](docs/adr/0002-deterministic-guard-untrusted-ai.md)).
- **Server-side lock** on submission ([ADR 0006](docs/adr/0006-server-side-submission-lock.md)).
- **Tamper evidence**: SHA-256 over the canonical Trust Record and every audio
  file, recomputed on read ([ADR 0007](docs/adr/0007-trust-record-hash-in-code.md)).
- **No internals in errors**: unhandled exceptions return a generic 500 with a
  request ID; the stack trace stays in the logs.
- **No PII or secrets in logs**: IDs and counts only (see
  [docs/OPERATIONS.md](docs/OPERATIONS.md#what-is-never-logged)).
- **Upload limits**: audio bodies are streamed with size caps (413) and
  minimum lengths (422); nginx caps bodies at 12 MB.
- **Untrusted request IDs** are accepted only if they match a safe pattern.
- **Containers** run as non-root users; secrets come from the environment and
  are excluded from images by `.dockerignore`.
- **Browser headers** from nginx: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy`, and a `Permissions-Policy` that
  allows the microphone only for the app's own origin.
- **Fail fast in production**: missing AI credentials stop startup rather than
  silently running the mock provider.
- **Static analysis**: ruff's bandit rules (`S`) run in CI.

## Known gaps (MVP)

These must be closed before handling real customers:

1. **No authentication or authorisation.** Anyone who can reach the API can
   read any sale. The customer link relies on an unguessable session ID only.
   Next: Executive and underwriter login (SSO/OIDC), role checks per endpoint,
   signed, expiring customer links with OTP.
2. **No encryption at rest** in the app. Use an encrypted disk/volume and
   encrypted backups.
3. **No retention or deletion policy** for recordings. Define one with your
   compliance team (e.g. IRDAI and DPDP Act obligations) and automate it.
4. **No rate limiting.** Add it at the proxy or load balancer.
5. **TLS is not terminated by the containers.** It must be provided in front
   ([docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#2-tls-is-required-outside-localhost)).
6. **Content-Security-Policy** is not set yet; add one once the asset origins
   are final.

## Secrets

- `GEMINI_API_KEY` and other keys go in `backend/.env` locally (git-ignored)
  and in a secret manager in production. Never commit them, log them or bake
  them into images.
- If a key is exposed, revoke it in Google AI Studio / Cloud Console first,
  then rotate it in the deployment.
