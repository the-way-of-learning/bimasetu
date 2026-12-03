"""Insights: aggregated compliance statistics for underwriting and training.

Stats = real sessions in the database + a deterministic, clearly-labelled
SYNTHETIC history (seeded RNG) so the bonus "missed-points insights" demo has a
month of data to talk about. Aggregation is plain code; the model only phrases
the answer and picks the chart.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from typing import Any

from app.core.policy_kb import load_products
from app.domain.models import AlertKind, Session

# (state, language, weight) of the synthetic field force
_REGIONS = [
    ("Uttar Pradesh", "Hinglish", 0.32),
    ("Tamil Nadu", "Tanglish", 0.26),
    ("West Bengal", "Bengali", 0.16),
    ("Maharashtra", "Marathi-Hindi", 0.14),
    ("Karnataka", "Kannada-English", 0.12),
]
# Base probability that a point needed a reminder (missed) / was said wrongly,
# per point_id.
_MISS_P = {
    "sum_assured": 0.05,
    "premium_term": 0.12,
    "no_maturity_payout": 0.22,
    "suicide_exclusion": 0.41,
    "free_look_30_days": 0.36,
    "health_disclosure": 0.18,
    "family_cover": 0.15,
    "ped_waiting": 0.38,
    "room_rent_copay": 0.44,
    "opd_not_covered": 0.27,
    "initial_waiting": 0.31,
}
_WRONG_P = {
    "no_maturity_payout": 0.11,
    "opd_not_covered": 0.14,
    "family_cover": 0.06,
    "ped_waiting": 0.07,
}
# Regional skews make the demo questions interesting (e.g. Tamil Nadu misses
# room-rent/PED most).
_REGION_SKEW = {
    "Tamil Nadu": {
        "room_rent_copay": 1.5,
        "ped_waiting": 1.4,
        "opd_not_covered": 1.3,
    },
    "Uttar Pradesh": {"no_maturity_payout": 1.5, "suicide_exclusion": 1.2},
}


def synthetic_history(n: int = 260, seed: int = 2026) -> list[dict[str, Any]]:
    """Generates a deterministic, clearly-labelled synthetic sales history.

    Args:
        n: Number of synthetic sales.
        seed: RNG seed; the same seed always gives the same history.

    Returns:
        One row per sale in the same shape as `_row_from_session`.
    """
    # Not security-sensitive: a seeded RNG for reproducible demo data.
    rng = random.Random(seed)  # noqa: S311
    products = list(load_products().values())
    rows = []
    for i in range(n):
        state, lang, _ = rng.choices(
            _REGIONS, weights=[r[2] for r in _REGIONS]
        )[0]
        product = products[i % len(products)]
        missed, wrong = [], []
        for c in product.checklist:
            skew = _REGION_SKEW.get(state, {}).get(c.point_id, 1.0)
            if rng.random() < _MISS_P.get(c.point_id, 0.2) * skew:
                missed.append(c.point_id)
            if rng.random() < _WRONG_P.get(c.point_id, 0.0) * skew:
                wrong.append(c.point_id)
        rows.append(
            {
                "state": state,
                "language": lang,
                "product_id": product.product_id,
                "missed": missed,
                "said_wrongly": wrong,
                "mismatch_fields": ["pre_existing_conditions"]
                if rng.random() < 0.17
                else [],
                "confirmed": rng.random() < 0.88,
                "callback": rng.random() < 0.07,
                "latency_p50_ms": int(rng.gauss(430, 60)),
            }
        )
    return rows


def _row_from_session(s: Session) -> dict[str, Any]:
    """Converts a real session into a stats row.

    Counted the same way as the synthetic rows: a point is "missed" if it was
    not explained correctly on the first pass.
    """
    wrong = {a.point_id for a in s.alerts if a.kind == AlertKind.WRONG_PROMISE}
    lat = sorted(s.metrics.latencies_ms)
    return {
        "state": s.customer.state or "Unknown",
        "language": s.customer.speech_style,
        "product_id": s.product_id,
        "missed": [
            p.point_id
            for p in s.points
            if p.status.value != "EXPLAINED" or p.corrected
        ],
        "said_wrongly": list(wrong),
        "mismatch_fields": [
            a.field for a in s.alerts if a.kind == AlertKind.FORM_MISMATCH
        ],
        "confirmed": bool(s.confirmations),
        "callback": bool(s.callbacks),
        "latency_p50_ms": lat[len(lat) // 2] if lat else None,
    }


def build_stats(sessions: list[Session]) -> dict[str, Any]:
    """Aggregates synthetic history and real sessions for the insights model.

    Args:
        sessions: Real sessions from the database.

    Returns:
        Counts by point, state and language. No transcripts and no customer
        details: only aggregates leave this function.
    """
    rows = synthetic_history() + [_row_from_session(s) for s in sessions]
    products = load_products()
    label = {
        c.point_id: (c.short_label, c.clause_id, p.product_name)
        for p in products.values()
        for c in p.checklist
    }

    missed, wrong, totals = Counter(), Counter(), Counter()
    by_state: dict[str, Counter] = defaultdict(Counter)
    by_state_point: dict[str, Counter] = defaultdict(Counter)
    by_lang: dict[str, Counter] = defaultdict(Counter)
    mismatch = Counter()
    for r in rows:
        for c in products[r["product_id"]].checklist:
            totals[c.point_id] += 1
        missed.update(r["missed"])
        wrong.update(r["said_wrongly"])
        mismatch.update(r["mismatch_fields"])
        st = by_state[r["state"]]
        st["sales"] += 1
        st["missed_points"] += len(r["missed"])
        st["wrong_promises"] += len(r["said_wrongly"])
        st["callbacks"] += int(r["callback"])
        for pid in set(r["missed"]) | set(r["said_wrongly"]):
            by_state_point[r["state"]][label[pid][0]] += 1
        lg = by_lang[r["language"]]
        lg["sales"] += 1
        lg["missed_points"] += len(r["missed"])

    lat = sorted(x["latency_p50_ms"] for x in rows if x["latency_p50_ms"])
    return {
        "period": "November 2026 (synthetic history + live demo sessions)",
        "total_sales": len(rows),
        "live_sessions_included": len(sessions),
        "confirmed_rate": round(
            sum(r["confirmed"] for r in rows) / len(rows), 3
        ),
        "callback_rate": round(sum(r["callback"] for r in rows) / len(rows), 3),
        "median_sentence_to_tick_ms": lat[len(lat) // 2] if lat else None,
        "by_point": [
            {
                "point_id": pid,
                "label": label[pid][0],
                "clause_id": label[pid][1],
                "product": label[pid][2],
                "sales": totals[pid],
                "missed": missed[pid],
                "said_wrongly": wrong[pid],
            }
            for pid in totals
        ],
        "by_state": {k: dict(v) for k, v in by_state.items()},
        "by_state_point": {
            k: dict(v.most_common()) for k, v in by_state_point.items()
        },
        "by_language": {k: dict(v) for k, v in by_lang.items()},
        "form_mismatch_by_field": dict(mismatch),
    }
