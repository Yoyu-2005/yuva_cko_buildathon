"""Phase 3: customer "Updates" box.

Verifies that customer claim responses expose only customer-audience
notifications, as plain sentences, newest first, and that ops-only alerts
(SLA_BREACH) never reach the customer app.
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import services  # noqa: E402

PASS = 0
FAIL = 0


def check(label, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"[PASS] {label}")
    else:
        FAIL += 1
        print(f"[FAIL] {label} {detail}")


def call(path, body=None, headers=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def session(policy_no, reg_no):
    status, body = call("/api/customer/session", {"policy_no": policy_no, "reg_no": reg_no})
    assert status == 200, body
    return {"Authorization": "Bearer " + body["token"]}


# ---------------------------------------------------------------- plain text
check("ACK reads as a sentence", services.notification_text("ACK") == "We've got your claim")
check(
    "DOCS_MISSING names documents",
    services.notification_text("DOCS_MISSING", {"missing_documents": ["REPAIR_ESTIMATE"]})
    == "We still need your repair estimate",
)
check(
    "APPROVED shows amount",
    services.notification_text("APPROVED", {"amount_inr": 6750}) == "Approved: ₹6,750",
)
check(
    "SETTLED shows amount",
    services.notification_text("SETTLED", {"amount_inr": 6750})
    == "Settled: ₹6,750 has been paid",
)
check(
    "REJECTED shows the reason",
    services.notification_text("REJECTED", {"note": "Policy had lapsed."})
    == "Not covered: Policy had lapsed.",
)
check(
    "NCB advisory is plain",
    "no-claim bonus"
    in services.notification_text("NCB_ADVISORY", {"amount_inr": 4000, "ncb_at_stake_inr": 6000}),
)
check(
    "no template codes leak",
    all(
        code not in services.notification_text(template, payload)
        for template, payload in [
            ("ACK", {}),
            ("DOCS_MISSING", {"missing_documents": ["REPAIR_ESTIMATE"]}),
            ("APPROVED", {"amount_inr": 1}),
            ("SLA_BREACH", {}),
        ]
        for code in ["ACK", "DOCS_MISSING", "APPROVED", "SLA_BREACH", "_"]
    ),
)

# ---------------------------------------------------------------- live flows
status, _ = call("/api/admin/reset", {})
check("reset", status == 200)

auth = session("MP-1006", "KA-03-LM-4321")
claim_body = {
    "claim_type": "accident",
    "incident_date": "2026-12-01",
    "reported_at": "2026-12-01T20:00:00",
    "garage_id": "G-01",
    "description": "Reversed into a pole; rear bumper cracked.",
    "declarations": {
        "driver_had_valid_licence": True,
        "alcohol_involved": False,
        "commercial_use": False,
        "cause": "collision",
    },
    "documents_submitted": ["RC", "DRIVING_LICENCE", "PHOTOS"],
}
status, filed = call("/api/customer/claims", claim_body, auth)
check("claim filed with a missing document", status == 200, filed)
claim_id = filed.get("claim", {}).get("claim_id") or filed.get("claim_id")

status, detail = call(f"/api/customer/claims/{claim_id}", headers=auth)
check("claim detail loads", status == 200, detail)
notes = detail.get("notifications") or []
check("updates exist after filing", len(notes) >= 2, notes)
check(
    "every update is customer-audience",
    all(note.get("audience") == "customer" for note in notes),
    [note.get("audience") for note in notes],
)
check(
    "every update has plain text",
    all(isinstance(note.get("text"), str) and note["text"] for note in notes),
    notes,
)
check(
    "no internal codes in text",
    all("_" not in note["text"] for note in notes),
    [note["text"] for note in notes],
)
check(
    "newest first",
    [note.get("id") for note in notes] == sorted((note.get("id") for note in notes), reverse=True),
    [note.get("id") for note in notes],
)
texts = [note["text"] for note in notes]
check("filing acknowledged in plain words", any("We've got your claim" in text for text in texts), texts)
check(
    "missing estimate requested in plain words",
    any(text.startswith("We still need your") for text in texts),
    texts,
)

# Ops-only alerts must stay out of the customer app.
status, sla = call("/api/admin/run-sla", {"now": "2030-01-01T00:00:00"})
check("SLA run", status == 200, sla)
auth2 = session("MP-1002", "MH-12-CD-5678")
status, ops_claim = call("/api/customer/claims/CL-0115", headers=auth2)
check("review claim loads for customer", status == 200, ops_claim)
customer_templates = [note.get("template") for note in ops_claim.get("notifications") or []]
check("SLA_BREACH filtered out", "SLA_BREACH" not in customer_templates, customer_templates)
check(
    "no ops wording leaks",
    all("SLA" not in (note.get("text") or "") for note in ops_claim.get("notifications") or []),
    ops_claim.get("notifications"),
)

import sqlite3  # noqa: E402

conn = sqlite3.connect(ROOT / "backend" / "var" / "current_claims.db")
ops_count = conn.execute(
    "SELECT COUNT(*) FROM notifications WHERE claim_id='CL-0115' AND audience='ops' AND template='SLA_BREACH'"
).fetchone()[0]
conn.close()
check("test really created an ops-only alert", ops_count >= 1, ops_count)

print()
print(f"{PASS} passed, {FAIL} failed")
sys.exit(0 if FAIL == 0 else 1)
