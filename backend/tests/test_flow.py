"""End-to-end API flow with the mock provider: the full demo story from consent to Trust Record."""

from app.core.policy_kb import load_scenarios


def _play(client, sid, scenario_id, upto=None):
    for line in load_scenarios()[scenario_id]["script"][:upto]:
        r = client.post(
            f"/api/sessions/{sid}/utterances",
            json={"speaker": line["speaker"], "text": line["original"]},
        )
        assert r.status_code == 200, r.text
    return r.json()


def test_consent_required(client):
    r = client.post(
        "/api/sessions",
        json={"product_id": "demo_term_plan_v2_1", "consent": False},
    )
    assert r.status_code == 409


def test_full_kanpur_flow(client):
    r = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_term_plan_v2_1",
            "consent": True,
            "scenario_id": "kanpur_hinglish_term",
        },
    )
    sid = r.json()["session"]["id"]

    # First four lines include the wrong promise -> red alert
    snap = _play(client, sid, "kanpur_hinglish_term", upto=4)
    pts = {p["point_id"]: p["status"] for p in snap["session"]["points"]}
    assert pts["no_maturity_payout"] == "SAID_WRONGLY"
    assert snap["latency"]["last_ms"] is not None

    # Locked: server refuses with 423
    r = client.post(f"/api/sessions/{sid}/submit")
    assert r.status_code == 423 and r.json()["lock"]["locked"]

    # Play the rest: correction + all points + BP disclosure
    snap = _play(client, sid, "kanpur_hinglish_term")
    assert all(p["status"] == "EXPLAINED" for p in snap["session"]["points"])
    mismatch = [
        i for i in snap["lock"]["open_items"] if i["kind"] == "FORM_MISMATCH"
    ]
    assert len(mismatch) == 1 and snap["lock"]["locked"]

    # Executive updates the form -> lock releases
    r = client.patch(
        f"/api/sessions/{sid}/form",
        json={
            "field": "pre_existing_conditions",
            "value": "Hypertension (BP), daily medicine",
        },
    )
    assert r.json()["lock"]["locked"] is False

    r = client.post(f"/api/sessions/{sid}/submit")
    assert r.status_code == 200 and r.json()["customer_link"].endswith(
        f"/verify/{sid}"
    )

    # Customer page in Hindi: approved summary lines + declared disclosure
    v = client.get(f"/api/verify/{sid}").json()
    assert v["lang"] == "hi" and len(v["items"]) == 7

    # Customer asks a question -> callback case; cannot confirm until answered
    r = client.post(
        f"/api/verify/{sid}/question",
        json={"question": "15 saal ke baad kya hoga?"},
    )
    assert r.json()["status"] == "CALLBACK_OPEN"
    assert client.post(f"/api/verify/{sid}/confirm").status_code == 409
    cb = r.json()["callbacks"][0]["id"]
    client.post(
        f"/api/sessions/{sid}/callbacks/{cb}/resolve",
        json={"answer": "Cover continues till 25 years."},
    )

    r = client.post(f"/api/verify/{sid}/confirm")
    assert r.status_code == 200 and r.json()["trust_record"]["sha256"]

    rec = client.get(f"/api/records/{sid}").json()
    assert rec["valid"] is True and rec["report"]["fast_track"] is True

    assert (
        client.post(
            f"/api/sessions/{sid}/decision", json={"decision": "ACCEPTED"}
        ).status_code
        == 200
    )
    q = client.get("/api/underwriter/queue").json()
    assert any(row.get("session_id") == sid for row in q["rows"])


def test_tamil_flow_and_insights(client):
    r = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_family_health_v1_0",
            "consent": True,
            "scenario_id": "coimbatore_tanglish_health",
        },
    )
    sid = r.json()["session"]["id"]
    snap = _play(client, sid, "coimbatore_tanglish_health")
    assert all(p["status"] == "EXPLAINED" for p in snap["session"]["points"])
    ans = client.post(
        "/api/insights/query",
        json={
            "question": "Which points did Executives in Tamil Nadu miss most this month?"
        },
    ).json()
    assert "Tamil Nadu" in ans["answer"] and ans["chart"]


def test_private_assistant_mock_and_barge_in(client):
    r = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_term_plan_v2_1",
            "consent": True,
            "scenario_id": "kanpur_hinglish_term",
        },
    )
    sid = r.json()["session"]["id"]
    with client.websocket_connect(f"/ws/sessions/{sid}/assistant") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "text", "text": "Kya baaki hai?"})
        seen = []
        while True:
            m = ws.receive_json()
            seen.append(m["type"])
            if m["type"] == "text":
                ws.send_bytes(
                    b"\x10\x27" * 800
                )  # Executive speaks over the answer -> barge-in
            if m["type"] == "interrupted":
                break
        assert "latency" in seen and "tool" in seen


def test_point_focus_then_customer_understood(client):
    """Executive taps a point's mic (WS focus), explains it, customer says it is clear -> understood."""
    r = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_term_plan_v2_1",
            "consent": True,
            "customer": {"name": "Ramesh"},
        },
    )
    sid = r.json()["session"]["id"]
    assert r.json()["product"]["points"][0][
        "rule"
    ]  # approved wording shipped for the point card

    with client.websocket_connect(f"/ws/sessions/{sid}/live") as ws:
        ws.receive_json()  # initial snapshot
        ws.send_json({"type": "focus", "point_id": "sum_assured"})
        while (msg := ws.receive_json())["type"] != "snapshot":
            pass
        assert msg["session"]["focus_point_id"] == "sum_assured"

    url = f"/api/sessions/{sid}/utterances"
    client.post(
        url,
        json={"speaker": "EXECUTIVE", "text": "Aapka sum assured 50 lakh hai."},
    )
    snap = client.post(
        url, json={"speaker": "CUSTOMER", "text": "Haan, samajh gaya."}
    ).json()
    p = next(
        p for p in snap["session"]["points"] if p["point_id"] == "sum_assured"
    )
    assert p["status"] == "EXPLAINED" and p["understood"]
    assert p["understood_evidence"]["quote"] == "Haan, samajh gaya."
