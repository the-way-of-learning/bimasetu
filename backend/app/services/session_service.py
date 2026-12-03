"""
Session service — orchestrates the sale lifecycle.

    needs talk (optional, before a policy is chosen) -> pending recording
    create (consent required; adopts the needs recording)
    -> LIVE -> [pause/resume] -> submit (server lock!) -> SUBMITTED
    -> customer confirms -> CONFIRMED + Trust Record sealed
    -> or customer asks a question -> CALLBACK_OPEN -> insurer answers -> SUBMITTED (re-confirm)

Every mutation runs under a per-session asyncio lock, is persisted, appended to the audit log
and broadcast to subscribers as a full snapshot (simple + consistent for the UI).

The "real backend actions" required by the challenge all happen here: points logged, form
updated, submission locked/unlocked, reports sent, confirmation recorded, callback case created,
Trust Record sealed.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict
from typing import Any

from app.ai.base import AIProvider, AnalysisContext, AnalysisResult, NeedsContext, Usage
from app.config import Settings
from app.core import guard, trust
from app.core.audio import pcm16_to_wav, sha256_hex
from app.core.metrics import latency_summary, record_usage
from app.core.policy_kb import NEED_TYPES, clean_need_types, get_product, load_scenarios, need_type
from app.domain.models import (
    CallbackCase,
    Confirmation,
    NeedsDiscovery,
    NeedsLine,
    Party,
    Segment,
    Session,
    SessionStatus,
    Speaker,
    UnderwriterDecision,
    now_utc,
)
from app.services.event_bus import QUEUE_TOPIC, EventBus
from app.store.recordings import RecordingStore
from app.store.repository import SessionRepository


class NotFound(Exception):
    pass


class SessionService:
    def __init__(
        self,
        repo: SessionRepository,
        recordings: RecordingStore,
        provider: AIProvider,
        settings: Settings,
        bus: EventBus,
    ):
        self.repo = repo
        self.recordings = recordings
        self.provider = provider
        self.settings = settings
        self.bus = bus
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        # Sessions whose Executive is currently talking to the private assistant. Listening
        # audio is dropped meanwhile: that speech is not part of the sale.
        self.assistant_active: set[str] = set()

    # ---------------------------------------------------------------- helpers
    def get(self, session_id: str) -> Session:
        s = self.repo.get(session_id)
        if not s:
            raise NotFound(session_id)
        return s

    def lock_for(self, session_id: str) -> asyncio.Lock:
        return self._locks[session_id]

    def customer_link(self, session: Session) -> str:
        return f"{self.settings.public_app_url.rstrip('/')}/verify/{session.id}"

    def snapshot(self, session: Session) -> dict[str, Any]:
        """What the live console renders. Lock + latency are computed, never stored."""
        product = get_product(session.product_id)
        return {
            "session": session.model_dump(mode="json"),
            "lock": guard.compute_lock(session).model_dump(),
            "latency": latency_summary(session.metrics),
            "product": {
                "id": product.product_id,
                "name": product.product_name,
                "version": product.version,
                "headline": product.headline,
                "insurer": product.insurer_name,
                # Approved wording per must-explain point, shown on the Executive's point card.
                "points": [
                    {"point_id": c.point_id, "clause_id": c.clause_id, "title": c.title, "rule": c.rule}
                    for c in product.checklist
                ],
            },
            "customer_link": self.customer_link(session) if session.submitted_at else None,
            "recording": {
                "folder": f"app/data/recordings/{session.recording_folder}" if session.recording_folder else None,
                "duration_ms": session.recording_ms,
                "has_conversation": self.recordings.conversation_path(session).exists(),
            },
            "provider": {"name": self.provider.name, "assistant_mode": self.provider.assistant.output_mode},
        }

    def _commit(self, session: Session, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Persist + broadcast. Call while holding the session lock."""
        self.repo.save(session)
        self.recordings.write_manifest(session, get_product(session.product_id).product_name)
        snap = self.snapshot(session)
        self.bus.publish(session.id, {"type": "snapshot", **snap})
        for ev in events or []:
            self.bus.publish(session.id, {"type": "event", **ev})
        self.bus.publish(QUEUE_TOPIC, {"type": "queue_changed", "session_id": session.id})
        return snap

    # ---------------------------------------------------------------- needs discovery
    async def record_needs(
        self,
        pcm: bytes,
        *,
        consent: bool,
        customer_name: str,
        executive_name: str,
        speech_style: str,
        language: str,
    ) -> NeedsDiscovery:
        """
        "What are you looking for?" - recorded on the New-sale screen before any policy is chosen.
        Saved as a pending recording, transcribed + summarised, then adopted by `create`.
        """
        if not consent:
            raise guard.InvalidTransition("Ask the customer for consent before recording")
        wav = pcm16_to_wav(pcm, self.settings.vad_sample_rate)
        summary = await self.provider.analyzer.summarize_needs(
            wav,
            NeedsContext(
                speech_style=speech_style,
                customer_language=language,
                executive_name=executive_name,
                customer_name=customer_name,
                need_types=NEED_TYPES,
            ),
        )
        needs_id = uuid.uuid4().hex[:10]
        needs = NeedsDiscovery(
            id=needs_id,
            consent_at=now_utc(),
            clip_sha256=sha256_hex(wav),
            seconds=round(len(pcm) / 2 / self.settings.vad_sample_rate, 1),
            speech_style=speech_style,
            transcript=[
                NeedsLine(speaker=seg.speaker, original=seg.original, english=seg.english)
                for seg in summary.segments
                if seg.original.strip()
            ],
            summary=summary.summary.strip()[:1200],
            summary_local=summary.summary_local.strip()[:1200],
            looking_for=clean_need_types(summary.looking_for),
            key_facts=[f.strip()[:200] for f in summary.key_facts if f.strip()][:6],
        )
        # The call happens before the sale exists; its cost is added to the sale when it is created.
        doc = {"needs": needs.model_dump(mode="json"), "usage": summary.usage.model_dump()}
        self.recordings.save_pending_needs(needs_id, wav, doc)
        return needs

    def discard_needs(self, needs_id: str) -> None:
        self.recordings.discard_pending_needs(needs_id)

    # ---------------------------------------------------------------- lifecycle
    async def create(
        self,
        *,
        product_id: str,
        consent: bool,
        scenario_id: str | None = None,
        executive: Party | None = None,
        customer: Party | None = None,
        proposal_form: dict[str, str] | None = None,
        needs_id: str | None = None,
        selection_reason: str | None = None,
    ) -> Session:
        if not consent:
            raise guard.InvalidTransition("Customer consent to record is required before listening starts")
        product = get_product(product_id)
        scenario = load_scenarios().get(scenario_id or "", {})
        customer = customer or (Party(**scenario["customer"]) if scenario else None)
        if customer is None or not customer.name.strip():
            raise guard.InvalidTransition("Customer details are required")
        # Proposal form = the product's declared fields (defaults) + what the Executive entered.
        form = {f.key: f.default for f in product.proposal_fields}
        form.update(scenario.get("proposal_form", {}))
        form.update(proposal_form or {})
        form = {"full_name": customer.name, **{k: v for k, v in form.items() if k != "full_name"}}
        pending = self.recordings.load_pending_needs(needs_id) if needs_id else None
        if needs_id and pending is None:
            raise guard.InvalidTransition("The customer-needs recording was not found; please record it again")
        session = Session(
            id=uuid.uuid4().hex[:12],
            case_no=self.repo.next_case_no(),
            product_id=product.product_id,
            scenario_id=scenario_id,
            executive=executive or Party(**scenario.get("executive", {"name": "Executive"})),
            customer=customer,
            proposal_form=form,
            consent_at=now_utc(),
            points=guard.initial_points(product),
            selection_reason=(selection_reason or "").strip()[:500],
        )
        session.recording_folder = self.recordings.register(session, product.product_name)
        guard.audit(session, "session_created", product=product.product_id, version=product.version)
        if pending is not None and needs_id:
            needs = NeedsDiscovery.model_validate(pending["needs"])
            needs.clip_id = f"needs_{needs.id}"
            self.recordings.adopt_pending_needs(session, needs_id, needs.clip_id)
            session.needs = needs
            record_usage(session.metrics, Usage.model_validate(pending.get("usage") or {}), self.settings)
            guard.audit(
                session,
                "customer_needs_recorded",
                at=needs.recorded_at.isoformat(),
                consent_at=needs.consent_at.isoformat(),
                sha256=needs.clip_sha256,
                looking_for=needs.looking_for,
            )
        guard.audit(
            session,
            "policy_selected_by_executive",
            product=product.product_id,
            need_type=need_type(product),
            matches_customer_need=need_type(product) in session.needs.looking_for if session.needs else None,
            reason=session.selection_reason or None,
        )
        guard.audit(session, "consent_recorded", at=session.consent_at.isoformat())
        async with self.lock_for(session.id):
            self._commit(session)
        return session

    def analysis_context(self, session: Session) -> AnalysisContext:
        scenarios = load_scenarios()
        scenario = scenarios.get(session.scenario_id or "", {})
        # Mock provider only: deterministic answers for the rehearsal script lines.
        script = scenario.get("script") or [ln for s in scenarios.values() for ln in s.get("script", [])]
        return AnalysisContext(
            product=get_product(session.product_id),
            points=[p.model_copy() for p in session.points],
            proposal_form=dict(session.proposal_form),
            recent=session.transcript[-6:],
            speech_style=session.customer.speech_style,
            executive_name=session.executive.name,
            customer_name=session.customer.name,
            focus_point_id=session.focus_point_id,
            scenario_hints={"script": script, "background": scenario.get("background", "unknown")},
        )

    async def apply_result(
        self,
        session_id: str,
        result: AnalysisResult,
        *,
        t0: float,
        duration_ms: int,
        clip_wav: bytes | None = None,
        source: str = "audio",
    ) -> dict[str, Any]:
        """Turn an analysis into transcript segments + guard updates; measure sentence-to-tick latency."""
        async with self.lock_for(session_id):
            session = self.get(session_id)
            product = get_product(session.product_id)
            offset = max(int((now_utc() - session.created_at).total_seconds() * 1000) - duration_ms, 0)

            clip_id = clip_sha = None
            if clip_wav:
                clip_id = f"clip_{uuid.uuid4().hex[:10]}"
                clip_sha = self.recordings.save_clip(session, clip_id, clip_wav)

            segments = [
                Segment(
                    id=f"seg_{uuid.uuid4().hex[:8]}",
                    speaker=s.speaker,
                    original=s.original,
                    english=s.english,
                    language=s.language,
                    offset_ms=offset,
                    clip_id=clip_id,
                    clip_sha256=clip_sha,
                    source=source,
                )
                for s in result.segments
                if s.original.strip()
            ]
            session.transcript.extend(segments)
            events = guard.apply_analysis(session, product, result, segments)
            record_usage(session.metrics, result.usage, self.settings)

            latency = int((time.perf_counter() - t0) * 1000)  # T1: state ready to push
            if segments:
                for seg in segments:
                    seg.latency_ms = latency
                session.metrics.latencies_ms.append(latency)
            return self._commit(session, events)

    async def analyze_text(self, session_id: str, speaker: Speaker, text: str) -> dict[str, Any]:
        """Typed / scripted utterance (demo control). Same pipeline as audio, minus the clip."""
        t0 = time.perf_counter()
        session = self.get(session_id)
        if session.status != SessionStatus.LIVE:
            raise guard.InvalidTransition(f"Session is {session.status}; resume it first")
        result = await self.provider.analyzer.analyze_text(speaker, text, self.analysis_context(session))
        return await self.apply_result(session_id, result, t0=t0, duration_ms=0, source="text")

    async def update_form(self, session_id: str, field: str, value: str) -> dict[str, Any]:
        async with self.lock_for(session_id):
            session = self.get(session_id)
            resolved = guard.update_form(session, field, value)
            return self._commit(session, [{"kind": "form_updated", "field": field, "resolved": len(resolved)}])

    async def set_focus(self, session_id: str, point_id: str | None) -> dict[str, Any]:
        """Executive tapped a point's mic: "I am explaining this one now" (None = free talk)."""
        async with self.lock_for(session_id):
            session = self.get(session_id)
            guard.set_focus(session, point_id)
            return self._commit(session)

    async def pause(self, session_id: str) -> dict[str, Any]:
        async with self.lock_for(session_id):
            session = self.get(session_id)
            guard.pause(session)
            return self._commit(session)

    async def resume(self, session_id: str) -> dict[str, Any]:
        async with self.lock_for(session_id):
            session = self.get(session_id)
            guard.resume(session)
            return self._commit(session)

    # ---------------------------------------------------------------- live recording
    def record_audio(self, session_id: str, pcm: bytes) -> None:
        """Append live conversation audio to this sale's recording (called per ~100 ms chunk)."""
        session = self.get(session_id)
        self.recordings.append_conversation(session, pcm)
        session.recording_ms += int(len(pcm) / 2 / self.settings.vad_sample_rate * 1000)

    async def finalize_recording(self, session_id: str) -> None:
        """Rebuild conversation.wav (on stop recording / submit) and fingerprint it."""
        async with self.lock_for(session_id):
            session = self.get(session_id)
            self._finalize_locked(session)
            self._commit(session)

    def _finalize_locked(self, session: Session) -> None:
        sha, ms = self.recordings.finalize_conversation(session)
        if sha:
            session.recording_sha256, session.recording_ms = sha, ms
            guard.audit(session, "conversation_recording_saved", sha256=sha, duration_ms=ms)

    async def submit(self, session_id: str) -> dict[str, Any]:
        """🔒 Server-enforced lock. Raises guard.LockedError while anything is open."""
        async with self.lock_for(session_id):
            session = self.get(session_id)
            guard.assert_can_submit(session)
            self._finalize_locked(session)
            session.status = SessionStatus.SUBMITTED
            session.submitted_at = now_utc()
            guard.audit(session, "submitted_to_underwriting", case_no=session.case_no)
            # Mocked channel action: the confirmation link is "sent" to the customer.
            guard.audit(
                session,
                "customer_report_sent",
                channel="WhatsApp (simulated)",
                to=session.customer.phone,
                link=self.customer_link(session),
            )
            return self._commit(session, [{"kind": "submitted"}])

    # ---------------------------------------------------------------- recent list / delete
    async def delete(self, session_id: str) -> None:
        """
        Delete an unfinished sale and every file that belongs to it.

        Only LIVE / PAUSED drafts can go. Once submitted, the customer holds a link to the record
        and the underwriter has the case: deleting it on one side would break "same record for
        both sides", so the server refuses (409).
        """
        async with self.lock_for(session_id):
            session = self.get(session_id)
            if session.status not in (SessionStatus.LIVE, SessionStatus.PAUSED):
                raise guard.InvalidTransition(
                    "Submitted sales are part of the customer's and the insurer's record and cannot be deleted"
                )
            self.repo.delete(session_id)
            self.recordings.delete(session)
            self.bus.publish(session_id, {"type": "deleted"})
            self.bus.publish(QUEUE_TOPIC, {"type": "queue_changed", "session_id": session_id})
        self._locks.pop(session_id, None)

    # ---------------------------------------------------------------- customer side
    async def customer_confirm(self, session_id: str, voice_pcm: bytes | None = None) -> dict[str, Any]:
        """
        Customer acknowledges the summary, preferably in their own voice. The voice note is
        saved, transcribed by the AI, and sealed with the Trust Record for the underwriter and
        insurer. A voice note that is not a clear "yes" becomes a callback question instead.
        """
        session = self.get(session_id)
        if session.status != SessionStatus.SUBMITTED:
            raise guard.InvalidTransition(
                "Open questions must be answered before confirming"
                if session.status == SessionStatus.CALLBACK_OPEN
                else f"Nothing to confirm in status {session.status}"
            )
        conf = Confirmation(confirmed=True, mode="tap")
        transcript = None
        if voice_pcm:
            wav = pcm16_to_wav(voice_pcm, self.settings.vad_sample_rate)
            # Model call outside the lock; nothing else mutates a SUBMITTED case meanwhile.
            transcript = await self.provider.analyzer.transcribe_confirmation(wav, session.customer.speech_style)
            clip_id = f"confirm_{uuid.uuid4().hex[:8]}"
            conf = Confirmation(
                confirmed=transcript.affirmative,
                mode="voice",
                voice_clip_id=clip_id,
                voice_sha256=self.recordings.save_clip(session, clip_id, wav),
                voice_seconds=round(len(voice_pcm) / 2 / self.settings.vad_sample_rate, 1),
                transcript=transcript.original,
                english=transcript.english,
            )

        async with self.lock_for(session_id):
            session = self.get(session_id)
            if transcript is not None:
                record_usage(session.metrics, transcript.usage, self.settings)
            session.confirmations.append(conf)
            if not conf.confirmed:
                # Not a clear yes -> human hand-off, never a silent pass.
                cb = CallbackCase(
                    id=f"cb_{uuid.uuid4().hex[:6]}",
                    question=f'Voice note was not a clear confirmation: "{conf.transcript}" ({conf.english})',
                )
                session.callbacks.append(cb)
                session.status = SessionStatus.CALLBACK_OPEN
                guard.audit(session, "voice_confirmation_unclear", callback_id=cb.id)
                return self._commit(session, [{"kind": "callback", "callback_id": cb.id}])
            for p in session.points:
                p.acknowledged = True
            session.status = SessionStatus.CONFIRMED
            guard.audit(
                session, "customer_confirmed", channel="WhatsApp", mode=conf.mode, voice_sha256=conf.voice_sha256
            )
            session.trust_record = trust.seal(session, get_product(session.product_id))
            guard.audit(session, "trust_record_sealed", sha256=session.trust_record.sha256)
            return self._commit(session, [{"kind": "sealed"}])

    async def customer_question(self, session_id: str, question: str) -> dict[str, Any]:
        async with self.lock_for(session_id):
            session = self.get(session_id)
            if session.status not in (SessionStatus.SUBMITTED, SessionStatus.CALLBACK_OPEN):
                raise guard.InvalidTransition(f"Cannot raise a question in status {session.status}")
            cb = CallbackCase(id=f"cb_{uuid.uuid4().hex[:6]}", question=question.strip()[:1000])
            session.callbacks.append(cb)
            session.status = SessionStatus.CALLBACK_OPEN
            guard.audit(session, "callback_case_created", callback_id=cb.id)
            return self._commit(session, [{"kind": "callback", "callback_id": cb.id}])

    async def resolve_callback(self, session_id: str, callback_id: str, answer: str) -> dict[str, Any]:
        """Executive / insurer answered the customer's question (human hand-off)."""
        async with self.lock_for(session_id):
            session = self.get(session_id)
            cb = next((c for c in session.callbacks if c.id == callback_id), None)
            if not cb:
                raise NotFound(callback_id)
            cb.answer, cb.resolved_at = answer.strip()[:2000], now_utc()
            guard.audit(session, "callback_resolved", callback_id=cb.id)
            if all(c.resolved_at for c in session.callbacks) and session.status == SessionStatus.CALLBACK_OPEN:
                session.status = SessionStatus.SUBMITTED  # customer re-confirms
                guard.audit(session, "customer_report_resent", channel="WhatsApp (simulated)")
            return self._commit(session)

    # ---------------------------------------------------------------- underwriter
    async def decide(self, session_id: str, decision: UnderwriterDecision, note: str | None) -> dict[str, Any]:
        async with self.lock_for(session_id):
            session = self.get(session_id)
            if session.status in (SessionStatus.LIVE, SessionStatus.PAUSED):
                raise guard.InvalidTransition("Case has not been submitted yet")
            if decision == UnderwriterDecision.ACCEPTED and session.status != SessionStatus.CONFIRMED:
                raise guard.InvalidTransition("Customer has not confirmed yet; accept is not allowed")
            session.decision, session.decision_note = decision, note
            guard.audit(session, "underwriter_decision", decision=decision.value, note=note)
            return self._commit(session)

    # ---------------------------------------------------------------- assistant support
    def checklist_status(self, session_id: str) -> dict[str, Any]:
        """Grounded data for the private assistant's get_checklist_status tool."""
        session = self.get(session_id)
        lock = guard.compute_lock(session)
        order = {"WRONG_PROMISE": 0, "FORM_MISMATCH": 1, "POINT": 2}
        items = sorted(lock.open_items, key=lambda i: order.get(i.kind, 9))
        # A point that is SAID_WRONGLY already has a WRONG_PROMISE item; skip the duplicate.
        wrong_points = {a.point_id for a in session.alerts if not a.resolved}
        open_items = [
            {"kind": i.kind, "clause_id": i.clause_id, "label": i.label}
            for i in items
            if not (i.kind == "POINT" and i.ref in wrong_points)
        ]
        return {"locked": lock.locked, "done": lock.done, "total": lock.total, "open_items": open_items}

    def clause_info(self, session_id: str, clause_id: str) -> dict[str, Any]:
        product = get_product(self.get(session_id).product_id)
        c = product.clause(clause_id.strip().upper().replace("CLAUSE ", "CL-"))
        return {"clause_id": c.clause_id, "title": c.title, "rule": c.rule} if c else {"error": "unknown clause"}

    def assistant_context(self, session_id: str) -> str:
        from app.core.policy_kb import policy_as_grounding_text

        session = self.get(session_id)
        product = get_product(session.product_id)
        st = self.checklist_status(session_id)
        return (
            f"Executive: {session.executive.name}. Customer: {session.customer.name} "
            f"({session.customer.city}, speaks {session.customer.speech_style}).\n"
            f"Checklist: {st['done']}/{st['total']} done. Open: {st['open_items']}\n\n"
            + policy_as_grounding_text(product)
        )

    async def record_assistant_metrics(
        self, session_id: str, *, latency_ms: int | None = None, usage: Any = None
    ) -> None:
        """Private-assistant first-response latency and Live API cost go on the same meters."""
        async with self.lock_for(session_id):
            session = self.get(session_id)
            if latency_ms is not None:
                session.metrics.assistant_latencies_ms.append(latency_ms)
            if usage is not None:
                record_usage(session.metrics, usage, self.settings)
            self._commit(session)
