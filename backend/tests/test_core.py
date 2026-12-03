"""Unit tests for the deterministic core: policy parsing, guard rules, VAD, metrics."""

import math
from array import array

import pytest

from app.ai.base import (
    Acknowledgement,
    AnalysisResult,
    Disclosure,
    PointUpdate,
)
from app.core import guard
from app.core.metrics import percentile
from app.core.policy_kb import (
    PolicyParseError,
    get_product,
    load_products,
    parse_policy_markdown,
)
from app.core.vad import VadSegmenter
from app.domain.models import Party, PointStatus, Segment, Session, Speaker
from app.errors import NotFoundError, SubmissionLockedError


def test_policies_parse():
    products = load_products()
    assert {"demo_term_plan_v2_1", "demo_family_health_v1_0"} <= set(products)
    term = products["demo_term_plan_v2_1"]
    assert len(term.checklist) == 6
    c = term.clause("CL-4.2")
    assert c and c.point_id == "no_maturity_payout" and c.mandatory
    assert "hi" in c.summaries and "ta" in c.summaries
    assert (
        term.clause("CL-8.1").mandatory is False
    )  # reference clause, not on the checklist


def test_parser_rejects_mandatory_without_point_id():
    bad = "---\nproduct_id: x\nproduct_name: X\nversion: 1\nproduct_type: t\n---\n## [CL-1] A\n- **Mandatory Checklist Item:** Yes\n"
    with pytest.raises(PolicyParseError):
        parse_policy_markdown(bad)


def _session():
    product = get_product("demo_term_plan_v2_1")
    return product, Session(
        id="s1",
        case_no="UW-1",
        product_id=product.product_id,
        executive=Party(name="Amit"),
        customer=Party(name="Sunita"),
        proposal_form={"pre_existing_conditions": "None", "tobacco_use": "No"},
        points=guard.initial_points(product),
        consent_at=guard.now_utc(),
    )


def _seg(speaker=Speaker.EXECUTIVE):
    return Segment(id="seg1", speaker=speaker, original="x", english="x")


def test_wrong_promise_then_correction_resolves_alert():
    product, s = _session()
    wrong = AnalysisResult(
        point_updates=[
            PointUpdate(
                point_id="no_maturity_payout",
                clause_id="CL-4.2",
                status="SAID_WRONGLY",
            )
        ]
    )
    guard.apply_analysis(s, product, wrong, [_seg()])
    assert s.point("no_maturity_payout").status == PointStatus.SAID_WRONGLY
    assert len([a for a in s.alerts if not a.resolved]) == 1

    ok = AnalysisResult(
        point_updates=[
            PointUpdate(
                point_id="no_maturity_payout",
                clause_id="CL-4.2",
                status="EXPLAINED",
            )
        ]
    )
    guard.apply_analysis(s, product, ok, [_seg()])
    p = s.point("no_maturity_payout")
    assert p.status == PointStatus.EXPLAINED and p.corrected
    assert all(a.resolved and a.resolution == "Corrected" for a in s.alerts)


def test_customer_speech_never_changes_points():
    product, s = _session()
    r = AnalysisResult(
        point_updates=[
            PointUpdate(
                point_id="sum_assured", clause_id="CL-1.1", status="EXPLAINED"
            )
        ]
    )
    guard.apply_analysis(s, product, r, [_seg(Speaker.CUSTOMER)])
    assert s.point("sum_assured").status == PointStatus.NOT_EXPLAINED


def test_unknown_point_from_model_is_ignored():
    product, s = _session()
    r = AnalysisResult(
        point_updates=[
            PointUpdate(
                point_id="made_up", clause_id="CL-9.9", status="EXPLAINED"
            )
        ]
    )
    guard.apply_analysis(s, product, r, [_seg()])
    assert any(e["action"] == "ignored_model_output" for e in s.audit_log)


def test_lock_requires_all_points_and_resolved_mismatch():
    product, s = _session()
    with pytest.raises(SubmissionLockedError):
        guard.assert_can_submit(s)
    all_ok = AnalysisResult(
        point_updates=[
            PointUpdate(
                point_id=p.point_id, clause_id=p.clause_id, status="EXPLAINED"
            )
            for p in s.points
        ]
    )
    guard.apply_analysis(s, product, all_ok, [_seg()])
    mismatch = AnalysisResult(
        disclosures=[
            Disclosure(
                field="pre_existing_conditions",
                spoken_value="BP",
                contradicts_form=True,
            )
        ]
    )
    guard.apply_analysis(s, product, mismatch, [_seg(Speaker.CUSTOMER)])
    with pytest.raises(SubmissionLockedError) as e:
        guard.assert_can_submit(s)
    assert e.value.lock.open_items[0].kind == "FORM_MISMATCH"
    guard.update_form(s, "pre_existing_conditions", "Hypertension (BP)")
    guard.assert_can_submit(s)  # unlocked


def _tone(ms: int, amp: int) -> bytes:
    n = 16 * ms
    return array(
        "h",
        (int(amp * math.sin(2 * math.pi * 220 * i / 16000)) for i in range(n)),
    ).tobytes()


def test_vad_segments_speech_between_silences():
    vad = VadSegmenter()
    out = vad.feed(_tone(500, 50) + _tone(1200, 8000) + _tone(1000, 50))
    assert len(out) == 1
    assert 1100 <= out[0].end_ms - out[0].start_ms <= 2200


def test_percentile():
    assert percentile([], 50) is None
    assert percentile([100, 200, 300, 400], 50) == 200
    assert percentile(list(range(1, 101)), 95) == 95


def test_customer_acknowledgement_marks_point_understood_only_after_explained():
    product, s = _session()
    ack = AnalysisResult(
        acknowledgements=[Acknowledgement(point_id="sum_assured")]
    )
    guard.apply_analysis(s, product, ack, [_seg(Speaker.CUSTOMER)])
    assert not s.point("sum_assured").understood  # nothing explained yet

    ok = AnalysisResult(
        point_updates=[
            PointUpdate(
                point_id="sum_assured", clause_id="CL-1.1", status="EXPLAINED"
            )
        ]
    )
    guard.apply_analysis(s, product, ok, [_seg()])
    guard.apply_analysis(s, product, ack, [_seg(Speaker.EXECUTIVE)])
    assert not s.point(
        "sum_assured"
    ).understood  # the Executive cannot acknowledge for the customer
    guard.apply_analysis(s, product, ack, [_seg(Speaker.CUSTOMER)])
    assert s.point("sum_assured").understood


def test_focus_validates_point():
    _, s = _session()
    guard.set_focus(s, "sum_assured")
    assert s.focus_point_id == "sum_assured"
    with pytest.raises(NotFoundError):
        guard.set_focus(s, "made_up")
    guard.set_focus(s, None)
    assert s.focus_point_id is None
