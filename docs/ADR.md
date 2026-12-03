# Architecture Decision Records

Why BimaSetu is built the way it is. Each record states the context, the
decision, its consequences and the alternatives we rejected. Format and process:
[ADR 0001](adr/0001-record-architecture-decisions.md). Start a new record from
[the template](adr/0000-template.md).

| #    | Decision                                                                                     | Status   |
| ---- | -------------------------------------------------------------------------------------------- | -------- |
| 0001 | [Record architecture decisions](adr/0001-record-architecture-decisions.md)                   | Accepted |
| 0002 | [Deterministic guard; model output is untrusted](adr/0002-deterministic-guard-untrusted-ai.md) | Accepted |
| 0003 | [Swappable AI provider behind interfaces](adr/0003-swappable-ai-provider.md)                 | Accepted |
| 0004 | [Single process, SQLite, in-memory event bus](adr/0004-single-process-state.md)              | Accepted |
| 0005 | [One multimodal model call per utterance](adr/0005-one-model-call-per-utterance.md)          | Accepted |
| 0006 | [Submission lock enforced on the server (423)](adr/0006-server-side-submission-lock.md)      | Accepted |
| 0007 | [Trust Record hash computed once, in code](adr/0007-trust-record-hash-in-code.md)            | Accepted |
| 0008 | [No AI voice ever reaches the customer](adr/0008-no-ai-voice-to-customer.md)                 | Accepted |
| 0009 | [Policies as Markdown with clause IDs](adr/0009-policies-as-markdown.md)                     | Accepted |
| 0010 | [Google Python Style Guide, enforced by ruff](adr/0010-google-python-style-with-ruff.md)     | Accepted |
| 0011 | [Structured logging and a domain error hierarchy](adr/0011-structured-logging-and-error-hierarchy.md) | Accepted |
| 0012 | [Two containers: nginx web + single-worker API](adr/0012-container-deployment.md)            | Accepted |
| 0013 | [Audio recordings on the filesystem, per sale](adr/0013-audio-recordings-on-filesystem.md)   | Accepted |

## When to write one

Write an ADR in the same PR when a change:

- touches one of the four product rules in [AGENTS.md](../AGENTS.md);
- moves a module boundary (what may import what);
- changes the deployment shape, a stored data format or the public API
  contract;
- introduces a cross-cutting convention (logging, errors, style).

Accepted ADRs are not edited except for typos and status. To change a decision,
add a new ADR and mark the old one "Superseded by ADR NNNN".
