"""Mock AI provider — deterministic, offline, key-free.

Used for: unit tests, UI development, and a safety net on stage if the network
fails. It is honest about what it is: it cannot transcribe real audio (it says
so in the transcript), and it judges typed lines with simple keyword rules or
with the scenario script's hints.

Implements the same interfaces as the Gemini provider (app/ai/base.py).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from typing import Any

from app.ai.base import (
    Acknowledgement,
    AnalysisContext,
    AnalysisResult,
    AnalyzedSegment,
    AssistantEvent,
    AssistantSession,
    AssistantTools,
    ConfirmationTranscript,
    ConversationAnalyzer,
    Disclosure,
    InsightAnswer,
    InsightsEngine,
    NeedsContext,
    NeedsSummary,
    PointUpdate,
    PrivateAssistant,
    Usage,
)
from app.domain.models import Speaker

_NEG = r"(nahi|nahin|not|no |illa|aagadhu|aagathu|never)"

# point_id -> (explained regex, wrong regex or None). Applied to romanised
# original + English.
_RULES: dict[str, tuple[str, str | None]] = {
    "sum_assured": (r"50 ?lakh|sum assured", None),
    "premium_term": (r"premium.*(15|saal|year)|9,?800", None),
    "no_maturity_payout": (
        r"(wapas|back|return).*" + _NEG + "|" + _NEG + ".*(wapas|money back)",
        r"(paisa|money|amount).{0,25}(wapas|back|return)",
    ),
    "suicide_exclusion": (r"suicide|aatmahatya|atmahatya", None),
    "free_look_30_days": (r"free.?look|30 din.*cancel|30 days.*cancel", None),
    "health_disclosure": (
        r"sach batana|truth|disclos"
        r"|form.?(mein|la) (likh|correct)|form-la correct",
        None,
    ),
    "family_cover": (
        r"5 lakh.*(family|serthu|parivaar)|floater"
        r"|not per person|per person illa",
        None,
    ),
    "ped_waiting": (
        r"(3|three|moonu|teen) (saal|year|varusham)|pre.?existing",
        r"(sugar|diabetes|bp).*(first day|day one|pehle din|udane) cover",
    ),
    "room_rent_copay": (r"room rent|co.?pay", None),
    "opd_not_covered": (
        r"(opd|medicine|marundhu).*" + _NEG,
        r"(opd|medicine|marundhu).*(cover aagum|covered|cover hoga|milega)",
    ),
    "initial_waiting": (
        r"(first|pehle) 30 (days|din).*(accident|durghatna)",
        None,
    ),
}

_DISCLOSURES: list[tuple[str, str, str]] = [
    (
        r"\bbp\b|blood pressure|hypertension",
        "pre_existing_conditions",
        "Hypertension (BP)",
    ),
    (r"sugar|diabetes|metformin", "pre_existing_conditions", "Diabetes"),
    (r"smok|cigarette|gutka|beedi|bidi|tobacco|khaini", "tobacco_use", "Yes"),
]

# Customer saying "understood" (Hinglish / Tanglish / English).
_ACK = (
    r"samajh (gaya|gayi|aa ?gaya|aaya)|clear (hai|ho gaya|aagudhu|aayiduchu)"
    r"|puriyudhu|purinjiduchu|got it|understood"
)

_EMPTY_FORM_VALUES = {"", "none", "no", "nil", "na", "n/a"}


def _norm(s: str) -> str:
    """Lower-cases and collapses whitespace for script-line matching."""
    return re.sub(r"\s+", " ", s.strip().lower())


class MockAnalyzer(ConversationAnalyzer):
    """Keyword-rule analyzer; cannot transcribe audio and says so."""

    async def analyze_audio(
        self, wav: bytes, ctx: AnalysisContext
    ) -> AnalysisResult:
        """See base class."""
        # Pretend network time so latency numbers are realistic-ish.
        await asyncio.sleep(0.15)
        secs = max(len(wav) - 44, 0) / 32000
        return AnalysisResult(
            segments=[
                AnalyzedSegment(
                    speaker=Speaker.UNKNOWN,
                    original=f"(mock) {secs:.1f}s of speech captured",
                    english=(
                        "Mock provider cannot transcribe audio. "
                        "Set AI_PROVIDER=gemini for live transcription."
                    ),
                    language="mock",
                )
            ],
            usage=Usage(kind="analysis", audio_seconds=secs),
        )

    async def analyze_text(
        self, speaker: Speaker, text: str, ctx: AnalysisContext
    ) -> AnalysisResult:
        """See base class."""
        await asyncio.sleep(0.12)
        script_line = next(
            (
                ln
                for ln in ctx.scenario_hints.get("script", [])
                if _norm(ln["original"]) == _norm(text)
            ),
            None,
        )
        valid_points = {p.point_id: p.clause_id for p in ctx.points}

        if script_line:
            english = script_line["english"]
            hints: dict[str, Any] = script_line.get("mock", {})
            updates = [
                PointUpdate(
                    point_id=pid,
                    clause_id=valid_points.get(pid, ""),
                    status=st,
                    reason="script hint",
                )
                for pid, st in hints.get("points", {}).items()
                if pid in valid_points
            ]
            disclosures = [
                Disclosure(**d) for d in hints.get("disclosures", [])
            ]
            acks = [
                Acknowledgement(point_id=pid)
                for pid in hints.get("acknowledges", [])
                if pid in valid_points
            ]
        else:
            english = text  # no translation offline; shown as-is
            hay = _norm(text)
            updates = []
            if speaker == Speaker.EXECUTIVE:
                for pid, (ok_re, wrong_re) in _RULES.items():
                    if pid not in valid_points:
                        continue
                    if re.search(ok_re, hay):
                        updates.append(
                            PointUpdate(
                                point_id=pid,
                                clause_id=valid_points[pid],
                                status="EXPLAINED",
                            )
                        )
                    elif wrong_re and re.search(wrong_re, hay):
                        updates.append(
                            PointUpdate(
                                point_id=pid,
                                clause_id=valid_points[pid],
                                status="SAID_WRONGLY",
                            )
                        )
            disclosures = []
            acks = []
            if (
                speaker == Speaker.CUSTOMER
                and re.search(_ACK, hay)
                and "?" not in text
            ):
                # The point being discussed: the tapped one, else the last
                # explained one.
                target = next(
                    (p for p in ctx.points if p.point_id == ctx.focus_point_id),
                    None,
                ) or next(
                    (
                        p
                        for p in reversed(ctx.points)
                        if p.status.value == "EXPLAINED" and not p.understood
                    ),
                    None,
                )
                if target:
                    acks.append(Acknowledgement(point_id=target.point_id))
            for rx, field, value in _DISCLOSURES:
                if re.search(rx, hay) and field in ctx.proposal_form:
                    contradicts = (
                        _norm(ctx.proposal_form[field]) in _EMPTY_FORM_VALUES
                    )
                    disclosures.append(
                        Disclosure(
                            field=field,
                            spoken_value=value,
                            contradicts_form=contradicts,
                        )
                    )
                    break

        return AnalysisResult(
            segments=[
                AnalyzedSegment(
                    speaker=speaker,
                    original=text,
                    english=english,
                    language=ctx.speech_style,
                )
            ],
            point_updates=updates,
            disclosures=disclosures,
            acknowledgements=acks,
            background=ctx.scenario_hints.get("background", "unknown"),
            usage=Usage(
                kind="analysis", input_tokens=900 + len(text), output_tokens=120
            ),
        )

    async def transcribe_confirmation(
        self, wav: bytes, language: str
    ) -> ConfirmationTranscript:
        """See base class."""
        secs = max(len(wav) - 44, 0) / 32000
        return ConfirmationTranscript(
            original=f"(mock) {secs:.1f}s voice confirmation recorded",
            english=(
                "Mock provider cannot transcribe audio; "
                "voice note stored as recorded."
            ),
            affirmative=True,
            usage=Usage(kind="analysis", audio_seconds=secs),
        )

    async def summarize_needs(
        self, wav: bytes, ctx: NeedsContext
    ) -> NeedsSummary:
        """See base class."""
        # Offline: the recording is kept as the record; there is nothing to
        # transcribe it with.
        secs = max(len(wav) - 44, 0) / 32000
        return NeedsSummary(
            segments=[],
            summary=(
                f"Conversation with {ctx.customer_name} recorded "
                f"({secs:.0f} s)."
            ),
            summary_local="",
            looking_for=[],
            key_facts=[],
            usage=Usage(kind="analysis", audio_seconds=secs),
        )


# ------------------------------------------------------------------------------
# Private assistant (text mode: the browser speaks the reply into the
# Executive's earphone)
# ------------------------------------------------------------------------------
def answer_from_status(status: dict[str, Any]) -> str:
    """Builds a deterministic Hinglish answer to "Kya baaki hai?".

    Args:
        status: Guard state from `get_checklist_status`.

    Returns:
        A short spoken-style answer naming up to three open items.
    """
    items = status.get("open_items", [])
    if not items:
        return (
            "Sab points ho gaye, koi galti open nahi hai. "
            "Lock khul gaya hai, aap submit kar sakte hain."
        )
    parts = []
    for it in items[:3]:
        cl = it["clause_id"].replace("CL-", "Clause ")
        if it["kind"] == "WRONG_PROMISE":
            parts.append(f"pehle galat baat theek kijiye: {it['label']}, {cl}")
        elif it["kind"] == "FORM_MISMATCH":
            parts.append(f"form update kijiye, {cl}")
        else:
            parts.append(f"{it['label']}, {cl}")
    more = f" Aur {len(items) - 3} aur." if len(items) > 3 else ""
    return f"Abhi {len(items)} baaki hain. " + ". ".join(parts) + "." + more


class _MockAssistantSession(AssistantSession):
    """Text-mode assistant session that streams a rule-based reply."""

    def __init__(self, tools: AssistantTools) -> None:
        self._tools = tools
        self._queue: asyncio.Queue[AssistantEvent | None] = asyncio.Queue()
        self._speaking: asyncio.Task[None] | None = None
        self._audio_bytes = 0

    async def _speak(self, question: str) -> None:
        """Streams the answer word by word, then usage and turn_complete."""
        status = self._tools.get_checklist_status()
        await self._queue.put(
            AssistantEvent(
                type="tool",
                text="get_checklist_status",
                meta={"open": len(status["open_items"])},
            )
        )
        reply = answer_from_status(status)
        # Stream word by word so barge-in is visible.
        for word in reply.split(" "):
            await self._queue.put(AssistantEvent(type="text", text=word + " "))
            await asyncio.sleep(0.09)
        await self._queue.put(
            AssistantEvent(
                type="usage",
                usage=Usage(kind="live", input_tokens=400, output_tokens=60),
            )
        )
        await self._queue.put(AssistantEvent(type="turn_complete"))

    async def _start(self, question: str) -> None:
        """Starts answering a question, interrupting any current answer."""
        await self._interrupt_if_speaking()
        await self._queue.put(
            AssistantEvent(type="input_transcript", text=question)
        )
        self._speaking = asyncio.create_task(self._speak(question))

    async def _interrupt_if_speaking(self) -> None:
        """Cancels the current answer and emits `interrupted`."""
        if self._speaking and not self._speaking.done():
            self._speaking.cancel()
            await self._queue.put(AssistantEvent(type="interrupted"))

    async def send_audio(self, pcm16_16k: bytes) -> None:
        """See base class."""
        # Executive talking while the assistant speaks = barge-in.
        self._audio_bytes += len(pcm16_16k)
        await self._interrupt_if_speaking()

    async def end_audio_turn(self) -> None:
        """See base class."""
        if self._audio_bytes:
            self._audio_bytes = 0
            await self._start("Kya baaki hai? (mock: audio not transcribed)")

    async def send_text(self, text: str) -> None:
        """See base class."""
        await self._start(text)

    async def events(self) -> AsyncIterator[AssistantEvent]:
        """See base class."""
        while True:
            ev = await self._queue.get()
            if ev is None:
                return
            yield ev

    async def close(self) -> None:
        """See base class."""
        await self._interrupt_if_speaking()
        await self._queue.put(None)


class MockAssistant(PrivateAssistant):
    """Text-mode private assistant; the browser speaks its replies."""

    output_mode = "text"

    async def open(self, tools: AssistantTools) -> AssistantSession:
        """See base class."""
        return _MockAssistantSession(tools)


# ------------------------------------------------------------------------------
# Insights
# ------------------------------------------------------------------------------
class MockInsights(InsightsEngine):
    """Keyword-routed insights answers over the same statistics."""

    async def answer(
        self, question: str, stats: dict[str, Any]
    ) -> InsightAnswer:
        """See base class."""
        q = question.lower()
        state = next(
            (s for s in stats.get("by_state_point", {}) if s.lower() in q), None
        )
        if state is None and "tamil" in q:
            state = "Tamil Nadu"
        if state and state in stats.get("by_state_point", {}):
            rows = sorted(
                stats["by_state_point"][state].items(), key=lambda kv: -kv[1]
            )[:6]
            top = rows[0] if rows else ("-", 0)
            return InsightAnswer(
                answer=(
                    f"In {state}, the most-missed point this period was "
                    f"'{top[0]}' ({top[1]} sales needed a reminder or "
                    "correction). Focus training on the top two items below."
                ),
                highlights=[f"{label}: {n}" for label, n in rows[:4]],
                chart_title=f"Missed or mis-explained points — {state}",
                chart=[{"label": k, "value": v} for k, v in rows],
            )
        if "wrong" in q or "promise" in q or "mis-sell" in q or "missell" in q:
            rows = sorted(
                stats.get("by_point", []), key=lambda r: -r["said_wrongly"]
            )[:6]
            return InsightAnswer(
                answer=(
                    "Wrong promises cluster on benefit-type clauses: maturity "
                    "money-back on term plans and OPD coverage on health "
                    "plans."
                ),
                highlights=[
                    f"{r['label']} [{r['clause_id']}]: "
                    f"{r['said_wrongly']} wrong promises"
                    for r in rows[:4]
                ],
                chart_title="Wrong promises by point",
                chart=[
                    {"label": r["label"], "value": r["said_wrongly"]}
                    for r in rows
                ],
                clause_ids=[r["clause_id"] for r in rows[:4]],
            )
        rows = sorted(stats.get("by_point", []), key=lambda r: -r["missed"])[:6]
        return InsightAnswer(
            answer=(
                "Across all regions, these points most often needed a "
                "BimaSetu reminder before the lock released."
            ),
            highlights=[
                f"{r['label']} [{r['clause_id']}]: "
                f"missed in {r['missed']} sales"
                for r in rows[:4]
            ],
            chart_title="Most-missed points (all regions)",
            chart=[{"label": r["label"], "value": r["missed"]} for r in rows],
            clause_ids=[r["clause_id"] for r in rows[:4]],
        )
