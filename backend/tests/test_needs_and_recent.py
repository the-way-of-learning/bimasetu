"""
New-sale redesign: the customer's needs are recorded before the policy is chosen, and the
recent-sales list is paged, grouped and lets the Executive delete unfinished drafts only.
Also the underwriter queue groups (to review / in sale / decided).
"""

import math
from array import array

from app.core.policy_kb import (
    NEED_TYPES,
    clean_need_types,
    get_product,
    load_scenarios,
    need_type,
)

CUSTOMER = {
    "name": "Ravi Kumar",
    "phone": "+91 90000 22222",
    "language": "ta",
    "speech_style": "Tanglish",
}


def _tone(ms: int) -> bytes:
    return array(
        "h",
        (
            int(6000 * math.sin(2 * math.pi * 220 * i / 16000))
            for i in range(16 * ms)
        ),
    ).tobytes()


def _needs(client, consent: bool = True):
    flag = "true" if consent else "false"
    return client.post(
        f"/api/needs?consent={flag}&customer=Ravi&speech_style=Tanglish&language=ta",
        content=_tone(2500),
        headers={"Content-Type": "application/octet-stream"},
    )


def _sale(client, **extra) -> str:
    body = {
        "product_id": "demo_term_plan_v2_1",
        "consent": True,
        "customer": CUSTOMER,
        **extra,
    }
    r = client.post("/api/sessions", json=body)
    assert r.status_code == 200, r.text
    return r.json()["session"]["id"]


def _explain_all_and_submit(client, sid: str) -> None:
    for line in load_scenarios()["kanpur_hinglish_term"]["script"]:
        client.post(
            f"/api/sessions/{sid}/utterances",
            json={"speaker": line["speaker"], "text": line["original"]},
        )
    client.patch(
        f"/api/sessions/{sid}/form",
        json={"field": "pre_existing_conditions", "value": "Hypertension"},
    )
    assert client.post(f"/api/sessions/{sid}/submit").status_code == 200


def test_need_types_are_deterministic():
    assert need_type(get_product("demo_term_plan_v2_1")) == "term_life"
    assert need_type(get_product("demo_family_health_v1_0")) == "health"
    # Model output is untrusted: unknown keys dropped, spelling normalised, no duplicates
    assert clean_need_types(["Health", "term-life", "car loan", "health"]) == [
        "health",
        "term_life",
    ]
    assert set(NEED_TYPES) >= {"health", "term_life"}


def test_needs_recording_requires_consent_and_audio(client):
    assert _needs(client, consent=False).status_code == 409
    assert (
        client.post(
            "/api/needs?consent=true", content=b"\x00\x01" * 100
        ).status_code
        == 422
    )


def test_needs_draft_playback_discard_and_unknown_id(client):
    n = _needs(client).json()
    assert n["id"] and n["clip_sha256"] and n["seconds"] == 2.5
    assert client.get(f"/api/needs/{n['id']}/audio").status_code == 200
    assert client.delete(f"/api/needs/{n['id']}").status_code == 204
    assert client.get(f"/api/needs/{n['id']}/audio").status_code == 404
    # A discarded (or made-up) needs id cannot be attached to a sale
    body = {
        "product_id": "demo_term_plan_v2_1",
        "consent": True,
        "customer": CUSTOMER,
        "needs_id": n["id"],
    }
    assert client.post("/api/sessions", json=body).status_code == 409


def test_needs_attached_to_report_and_sealed(client):
    n = _needs(client).json()
    sid = _sale(
        client, needs_id=n["id"], selection_reason="Asked for family protection"
    )
    s = client.get(f"/api/sessions/{sid}").json()["session"]
    assert s["needs"]["clip_sha256"] == n["clip_sha256"]
    assert s["selection_reason"] == "Asked for family protection"
    actions = {a["action"] for a in s["audit_log"]}
    assert {
        "customer_needs_recorded",
        "policy_selected_by_executive",
    } <= actions

    rep = client.get(f"/api/sessions/{sid}/report").json()
    assert rep["needs"]["product_need"] == "term_life"
    assert rep["checks"][0] == {
        "label": "Customer's needs recorded before the policy was chosen",
        "ok": True,
    }
    assert "Before a policy was chosen" in rep["english_summary"]

    _explain_all_and_submit(client, sid)
    assert client.post(f"/api/verify/{sid}/confirm").status_code == 200
    rec = client.get(f"/api/records/{sid}").json()
    assert (
        rec["valid"]
        and rec["record"]["payload"]["needs_discovery"]["clip_sha256"]
        == n["clip_sha256"]
    )


def test_recent_list_groups_pages_and_search(client):
    for _ in range(3):
        _sale(client)
    r = client.get("/api/sessions/recent?group=in_progress&limit=2").json()
    assert (
        len(r["items"]) == 2
        and r["total"] >= 3
        and r["counts"]["in_progress"] >= 3
    )
    assert r["items"][0]["deletable"] is True
    page2 = client.get(
        "/api/sessions/recent?group=in_progress&limit=2&offset=2"
    ).json()
    assert {i["session_id"] for i in page2["items"]}.isdisjoint(
        {i["session_id"] for i in r["items"]}
    )
    found = client.get("/api/sessions/recent?q=ravi&limit=50").json()
    assert found["total"] >= 3 and all(
        i["customer"] == "Ravi Kumar" for i in found["items"]
    )
    assert client.get("/api/sessions/recent?group=bogus").status_code == 422


def test_delete_only_unfinished_sales(client):
    sid = _sale(client)
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert all(
        i["session_id"] != sid
        for i in client.get("/api/sessions/recent?limit=50").json()["items"]
    )

    # Submitted sales are the customer's and the insurer's record: refused
    sid = _sale(client)
    _explain_all_and_submit(client, sid)
    assert client.delete(f"/api/sessions/{sid}").status_code == 409


def test_case_numbers_not_reused_after_delete(client):
    a, b = _sale(client), _sale(client)
    case_b = client.get(f"/api/sessions/{b}").json()["session"]["case_no"]
    client.delete(f"/api/sessions/{a}")
    c = _sale(client)
    case_c = client.get(f"/api/sessions/{c}").json()["session"]["case_no"]
    assert int(case_c[3:]) > int(case_b[3:])


def test_underwriter_queue_groups(client):
    _sale(client)
    rows = client.get("/api/underwriter/queue").json()["rows"]
    assert {r["group"] for r in rows} <= {"to_review", "in_sale", "decided"}
    assert any(r["group"] == "in_sale" for r in rows)
