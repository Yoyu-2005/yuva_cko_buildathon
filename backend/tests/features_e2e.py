"""Phase 1.1 feature verification: chat, late docs, withdrawal, reminders,
custom garages, and reset fidelity.

Run against a live backend:  backend/.venv/Scripts/python.exe backend/tests/features_e2e.py
"""

import json
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, date
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "backend" / "var" / "current_claims.db"
PASSED = []
FAILED = []


def call(method, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw or "{}")
        except Exception:
            return exc.code, {"raw": raw}


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"[PASS] {name}")
    else:
        FAILED.append(name)
        print(f"[FAIL] {name} :: {detail}")


def now():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def main():
    status, body = call("POST", "/api/admin/reset", {})
    check("reset 200", status == 200, str(body))

    status, summary = call("GET", "/api/ops/summary", headers={"X-Ops-Key": "ops-demo"})
    check("seed has 13 claims", status == 200 and summary["counts"]["ALL"] == 13, str(summary))

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(claims)")}
    check("claim_messages table", "claim_messages" in tables)
    check("renewal_reminders table", "renewal_reminders" in tables)
    check("claims.last_customer_activity_at", "last_customer_activity_at" in columns)

    status, body = call("POST", "/api/customer/session", {"policy_no": "MP-1006", "reg_no": "KA-03-LM-4321"})
    check("session MP-1006", status == 200, str(body))
    token = body["token"]
    auth = {"Authorization": f"Bearer {token}"}

    base_claim = {
        "claim_type": "accident",
        "incident_date": "2026-12-01",
        "reported_at": now(),
        "description": "Reversed into a pole in the parking lot.",
        "declarations": {
            "cause": "collision",
            "driver_had_valid_licence": True,
            "alcohol_involved": False,
            "commercial_use": False,
        },
        "documents_submitted": ["RC", "DRIVING_LICENCE", "PHOTOS"],
        "estimate": [],
    }

    custom = {
        "name": "Sharma Auto Works",
        "address": "14 Market Road, Bengaluru",
        "phone": "+91 98765 43210",
    }
    status, body = call(
        "POST",
        "/api/customer/claims",
        {**base_claim, "garage_id": "G-01", "custom_garage": custom},
        auth,
    )
    check("custom garage files", status == 200 and not body.get("blocked"), str(body)[:200])
    claim = body.get("claim") or {}
    claim_id = claim.get("claim_id")
    check(
        "custom garage snapshot wins",
        claim.get("garage", {}).get("custom") is True
        and claim.get("garage", {}).get("name") == custom["name"]
        and claim.get("garage_id") is None,
        json.dumps(claim.get("garage")),
    )
    check(
        "claim filed without estimate is DOCS_PENDING",
        claim.get("status") == "DOCS_PENDING"
        and claim.get("missing_documents") == ["REPAIR_ESTIMATE"],
        str(claim.get("missing_documents")),
    )

    status, body = call(
        "POST",
        "/api/customer/claims",
        {**base_claim, "custom_garage": {"name": "   "}},
        auth,
    )
    check("empty custom garage name is 400", status == 400, f"{status} {body}")

    status, body = call("POST", f"/api/customer/claims/{claim_id}/messages", {"body": "Hello, any update?"}, auth)
    check("customer message", status == 200 and body.get("sender") == "customer", str(body))

    status, summary = call("GET", "/api/ops/summary", headers={"X-Ops-Key": "ops-demo"})
    check("ops summary unread badge", status == 200, str(status))
    status, queue = call("GET", "/api/ops/claims", headers={"X-Ops-Key": "ops-demo"})
    row = next((item for item in queue["items"] if item["claim_id"] == claim_id), None)
    check(
        "queue shows unread + new activity",
        row is not None and row["unread_messages"] == 1 and row["new_activity"] is True,
        json.dumps(row)[:250] if row else "missing",
    )

    status, filtered = call("GET", "/api/ops/claims?garage_id=G-01", headers={"X-Ops-Key": "ops-demo"})
    check("garage filter tolerates NULL garage", status == 200, f"{status} {str(filtered)[:120]}")

    status, body = call(
        "POST",
        "/api/customer/preview",
        {
            **base_claim,
            "claim_type": "theft",
            "garage_id": None,
            "documents_submitted": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
            "estimate": [],
        },
        auth,
    )
    check("theft never requires a garage", status == 200, f"{status} {str(body)[:120]}")

    status, body = call("GET", f"/api/ops/claims/{claim_id}/messages", headers={"X-Ops-Key": "ops-demo"})
    check("ops reads messages", status == 200 and len(body.get("items", [])) == 1, str(body))
    status, queue = call("GET", "/api/ops/claims", headers={"X-Ops-Key": "ops-demo"})
    row = next((item for item in queue["items"] if item["claim_id"] == claim_id), None)
    check("unread clears after ops reads", row is not None and row["unread_messages"] == 0, str(row))

    status, body = call(
        "POST",
        f"/api/ops/claims/{claim_id}/messages",
        {"body": "Thanks, we're reviewing it now."},
        {"X-Ops-Key": "ops-demo"},
    )
    check("ops reply", status == 200 and body.get("sender") == "ops", str(body))

    status, body = call("GET", f"/api/customer/claims/{claim_id}/messages", headers=auth)
    items = body.get("items", [])
    check(
        "customer sees both messages",
        status == 200 and len(items) == 2 and items[1]["sender"] == "ops",
        str(items),
    )

    status, body = call("POST", f"/api/customer/claims/{claim_id}/documents", {"doc_type": "REPAIR_ESTIMATE"}, auth)
    check(
        "late document re-triages out of DOCS_PENDING",
        status == 200
        and body.get("status") in (
            "MANUAL_REVIEW",
            "SENIOR_REVIEW",
            "CUSTOMER_CONFIRMATION_PENDING",
            "FAST_TRACK_APPROVED",
            "REJECT_RECOMMENDED",
        )
        and body.get("missing_documents") == [],
        str(body)[:250],
    )
    doc = next((d for d in body.get("documents", []) if d["doc_type"] == "REPAIR_ESTIMATE"), None)
    check(
        "late document tagged after filing",
        doc is not None and doc["uploaded_at"] > body["created_at"],
        json.dumps(doc),
    )
    check(
        "last customer activity advanced",
        body["last_customer_activity_at"] > body["created_at"],
        f"{body['last_customer_activity_at']} vs {body['created_at']}",
    )
    actions = {event["action"] for event in body.get("audit", [])}
    check(
        "message + doc audit events",
        {"MESSAGE_SENT", "DOCUMENT_ADDED"} <= actions,
        str(sorted(actions)),
    )

    status, body = call(
        "POST",
        "/api/customer/preview",
        {
            **base_claim,
            "documents_submitted": ["RC", "DRIVING_LICENCE", "PHOTOS", "REPAIR_ESTIMATE"],
            "garage_id": "G-01",
            "estimate": [
                {"item": "Bumper", "part_type": "metal", "amount_inr": 5000},
                {"item": "Paint", "part_type": "paint", "amount_inr": 2000},
            ],
        },
        auth,
    )
    payout = body.get("payout", {})
    check(
        "zero-dep line data non-addon policy",
        status == 200
        and payout.get("zero_dep_applied") is False
        and payout.get("zero_dep_available") is False
        and payout.get("depreciation_inr", 0) > 0,
        json.dumps(payout)[:300],
    )

    status, body = call("POST", "/api/customer/claims/CL-0104/withdraw", {}, auth)
    check("withdraw approved claim", status == 200 and body.get("status") == "WITHDRAWN", str(body)[:200])
    withdrawal = next((e for e in body.get("audit", []) if e["action"] == "CLAIM_WITHDRAWN"), None)
    check(
        "withdrawal audit money context",
        withdrawal is not None
        and "Payout forgone" in (withdrawal.get("note") or "")
        and "no-claim bonus" in (withdrawal.get("note") or ""),
        json.dumps(withdrawal),
    )
    status, body = call("POST", "/api/customer/claims/CL-0104/withdraw", {}, auth)
    check("double withdrawal rejected", status == 422, f"{status} {body}")

    status, body = call(
        "PATCH",
        "/api/ops/claims/CL-0115",
        {"status": "WITHDRAWN", "note": "ops attempt"},
        {"X-Ops-Key": "ops-demo"},
    )
    check("ops cannot set WITHDRAWN", status == 422, f"{status} {body}")

    status, body = call(
        "POST", f"/api/customer/claims/{claim_id}/renewal-reminder", {"opt_in": True}, auth
    )
    check(
        "renewal reminder opt-in",
        status == 200
        and body.get("opted_in") is True
        and body.get("reminder", {}).get("due_date") == "2027-06-30",
        str(body),
    )
    status, body = call("GET", f"/api/customer/claims/{claim_id}", headers=auth)
    check(
        "reminder visible on claim",
        status == 200 and body.get("renewal_reminder", {}).get("status") == "ACTIVE",
        str(body.get("renewal_reminder")),
    )
    status, body = call("GET", "/api/ops/renewal-reminders", headers={"X-Ops-Key": "ops-demo"})
    check(
        "ops renewal panel data",
        status == 200
        and any(item["policy_no"] == "MP-1006" for item in body.get("items", [])),
        str(body),
    )

    status, body = call(
        "POST", f"/api/customer/claims/{claim_id}/renewal-reminder", {"opt_in": False}, auth
    )
    check(
        "renewal reminder dismiss",
        status == 200 and body.get("opted_in") is False,
        str(body),
    )

    status, body = call("POST", "/api/admin/reset", {})
    check("reset again", status == 200, str(body))
    status, queue = call("GET", "/api/ops/claims", headers={"X-Ops-Key": "ops-demo"})
    check("reset restores 13 claims", len(queue.get("items", [])) == 13, str(len(queue.get("items", []))))
    restored = next((item for item in queue["items"] if item["claim_id"] == "CL-0104"), None)
    check(
        "reset restores approved claim",
        restored is not None and restored["status"] == "FAST_TRACK_APPROVED",
        str(restored),
    )
    with sqlite3.connect(DB) as conn:
        messages = conn.execute("SELECT COUNT(*) FROM claim_messages").fetchone()[0]
        reminders = conn.execute("SELECT COUNT(*) FROM renewal_reminders").fetchone()[0]
        intakes = conn.execute("SELECT COUNT(*) FROM invalid_intakes").fetchone()[0]
    check("reset clears chat + reminders + intakes", messages == 0 and reminders == 0 and intakes == 0,
          f"{messages}/{reminders}/{intakes}")

    status, body = call(
        "POST",
        "/api/claims",
        {
            "claim_id": "PC-1",
            "policy_no": "MP-1001",
            "claim_type": "accident",
            "incident_date": "2026-12-01",
            "reported_at": "2026-12-01T10:00:00",
            "garage_id": "G-01",
            "declarations": {"cause": "collision"},
            "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
            "estimate": [{"item": "Bumper", "part_type": "metal", "amount_inr": 5000}],
        },
    )
    check(
        "contract PC-1 shape honoured",
        status == 200
        and set(body) == {
            "claim_id",
            "status",
            "flags",
            "estimated_payable_inr",
            "missing_documents",
            "notifications",
        }
        and body["status"] == "FAST_TRACK_APPROVED"
        and body["estimated_payable_inr"] == 4000
        and body["notifications"] == ["ACK", "APPROVED"],
        str(body),
    )
    call("POST", "/api/admin/reset", {})

    print()
    print(f"{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("Failed:", ", ".join(FAILED))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
