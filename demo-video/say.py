"""Posts one scripted line to a live sale (same analysis pipeline as audio).

Usage: python say.py <session_id> <EXECUTIVE|CUSTOMER> <text>
"""

import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
sid, speaker, text = sys.argv[1], sys.argv[2], " ".join(sys.argv[3:])
req = urllib.request.Request(
    f"http://localhost:8000/api/sessions/{sid}/utterances",
    data=json.dumps({"speaker": speaker, "text": text}).encode(),
    headers={"content-type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310 - localhost only
    snap = json.loads(r.read())
s = snap.get("session", snap)
pts = {p["point_id"]: p["status"] + ("+U" if p.get("understood") else "") for p in s.get("points", [])}
alerts = [(a["kind"], a.get("clause_id"), a.get("resolved")) for a in s.get("alerts", [])]
print(speaker, "|", text[:50], "\n  points:", pts, "\n  alerts:", alerts)
