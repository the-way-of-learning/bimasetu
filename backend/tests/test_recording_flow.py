"""
Policy-first sale with live audio recording and a voice confirmation from the customer.

Covers the evaluation feedback: the Executive enters customer details + picks a policy, the
conversation audio is saved under recordings/<case>_<session>/ with a manifest and index entry,
and the customer's own voice confirmation is stored and sealed for the underwriter.
"""

import json
import math
import os
from array import array
from pathlib import Path

from app.core.policy_kb import load_scenarios

RECORDINGS = Path(os.environ["RECORDINGS_DIR"])


def _tone(ms: int, amp: int) -> bytes:
    return array(
        "h",
        (
            int(amp * math.sin(2 * math.pi * 220 * i / 16000))
            for i in range(16 * ms)
        ),
    ).tobytes()


def _record_needs(client) -> dict:
    r = client.post(
        "/api/needs?consent=true&customer=Meena%20Gupta&executive=Amit&speech_style=Hinglish&language=hi",
        content=_tone(3000, 6000),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _new_policy_first_sale(client) -> dict:
    needs = _record_needs(client)
    r = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_term_plan_v2_1",
            "consent": True,
            "needs_id": needs["id"],
            "selection_reason": "Wants cover for the family if something happens to him",
            "executive": {"name": "Amit Sharma"},
            "customer": {
                "name": "Meena Gupta",
                "phone": "+91 90000 11111",
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "language": "hi",
                "speech_style": "Hinglish",
            },
            "proposal_form": {"age": "29", "occupation": "Tailor"},
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_customer_details_required(client):
    r = client.post(
        "/api/sessions",
        json={"product_id": "demo_term_plan_v2_1", "consent": True},
    )
    assert r.status_code == 409


def test_policy_first_sale_records_audio_and_voice_confirmation(client):
    snap = _new_policy_first_sale(client)
    s = snap["session"]
    sid = s["id"]
    # Proposal form = product fields with defaults + what the Executive entered
    assert s["proposal_form"]["full_name"] == "Meena Gupta"
    assert (
        s["proposal_form"]["tobacco_use"] == "No"
        and s["proposal_form"]["age"] == "29"
    )
    folder = RECORDINGS / s["recording_folder"]
    # The needs talk moved from the pending drafts into this sale's folder
    clip = s["needs"]["clip_id"]
    assert clip and (folder / "discovery" / f"{clip}.wav").exists()
    assert client.get(f"/api/sessions/{sid}/clips/{clip}").status_code == 200
    assert not (
        RECORDINGS / "_pending_needs" / f"{s['needs']['id']}.wav"
    ).exists()
    index = json.loads((RECORDINGS / "index.json").read_text(encoding="utf-8"))
    assert any(
        e["session_id"] == sid and e["customer"] == "Meena Gupta" for e in index
    )

    # Live recording over the WebSocket, then the Executive presses Stop
    with client.websocket_connect(f"/ws/sessions/{sid}/live") as ws:
        ws.receive_json()
        audio = _tone(300, 40) + _tone(1500, 9000) + _tone(1000, 40)
        for i in range(0, len(audio), 3200):
            ws.send_bytes(audio[i : i + 3200])
        ws.send_json({"type": "recording_stopped"})
        while True:
            m = ws.receive_json()
            if (
                m["type"] == "snapshot"
                and m["session"]["transcript"]
                and m["recording"]["has_conversation"]
            ):
                break
    assert (folder / "conversation.wav").exists()
    assert list((folder / "utterances").glob("clip_*.wav"))
    manifest = json.loads(
        (folder / "manifest.json").read_text(encoding="utf-8")
    )
    assert (
        manifest["customer"]["name"] == "Meena Gupta"
        and manifest["utterances"][0]["file"]
    )
    assert (
        client.get(f"/api/sessions/{sid}/conversation.wav").status_code == 200
    )

    # Explain everything (scripted lines stand in for speech under the mock provider)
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

    # Customer page: overview in Hindi, then a voice confirmation
    v = client.get(f"/api/verify/{sid}").json()
    assert (
        v["overview"]
        and v["overview"][0].startswith("डेमो")
        and v["strings"]["record"]
    )
    assert (
        client.post(
            f"/api/verify/{sid}/confirm-voice", content=b"\x00\x01" * 100
        ).status_code
        == 422
    )
    r = client.post(
        f"/api/verify/{sid}/confirm-voice",
        content=_tone(1500, 6000),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200 and r.json()["status"] == "CONFIRMED"
    assert list((folder / "confirmation").glob("confirm_*.wav"))

    # Underwriter: English summary, checks, the customer's voice, sealed hashes
    rep = client.get(f"/api/sessions/{sid}/report").json()
    assert "own voice" in rep["english_summary"]
    assert rep["customer_voice"]["voice_sha256"] and rep["recording"]["sha256"]
    assert all(c["ok"] for c in rep["checks"]), rep["checks"]
    rec = client.get(f"/api/records/{sid}").json()
    assert (
        rec["valid"]
        and rec["record"]["payload"]["conversation_recording"]["sha256"]
        == rep["recording"]["sha256"]
    )

    # No illustrative rows left in the queue
    assert all(
        row.get("session_id")
        for row in client.get("/api/underwriter/queue").json()["rows"]
    )
