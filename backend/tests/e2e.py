"""End-to-end Phase 1 checks against a running API on :8000.

Run: backend/.venv/Scripts/python.exe backend/tests/e2e.py
"""

import json
import time
import urllib.error
import urllib.request

BASE = "http://localhost:8000"
OPS = {"X-Ops-Key": "ops-demo"}


def call(path, body=None, headers=None, method=None, raw=False):
    data = None
    hdrs = dict(headers or {})
    if raw is not None and raw is not False:
        data = raw
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method or ("POST" if body is not None or raw else "GET"),
        headers=hdrs,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            text = response.read()
            return response.status, json.loads(text or b"{}")
    except urllib.error.HTTPError as exc:
        text = exc.read()
        try:
            return exc.code, json.loads(text or b"{}")
        except json.JSONDecodeError:
            return exc.code, {"raw": text.decode(errors="replace")}


def check(label, condition, extra=""):
    mark = "PASS" if condition else "FAIL"
    print(f"[{mark}] {label}" + (f" — {extra}" if extra else ""))
    if not condition:
        raise SystemExit(f"Stopped at failing check: {label}")


def wait_health():
    for _ in range(60):
        try:
            status, body = call("/api/health")
            if status == 200:
                return body
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    raise SystemExit("API did not become healthy")


def main():
    print("health:", wait_health())
    call("/api/admin/reset", {}, method="POST")

    # --- customer identity -------------------------------------------------
    status, body = call("/api/customer/policy?policy_no=MP-1006")
    check("policy lookup", status == 200 and body["summary"]["reg_no_masked"] != "")
    status, body = call(
        "/api/customer/session", {"policy_no": "MP-1006", "reg_no": "KA-03-LM-4321"}
    )
    check("session token", status == 200 and body.get("token"))
    auth = {"Authorization": "Bearer " + body["token"]}

    # --- file without an estimate -> DOCS_PENDING -------------------------
    base_claim = {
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
        "estimate": [],
    }
    status, body = call("/api/customer/claims", base_claim, auth)
    check("claim without estimate accepted", status == 200 and not body.get("blocked"), str(body)[:200])
    claim = body["claim"]
    claim_id = claim["claim_id"]
    check("status DOCS_PENDING", claim["status"] == "DOCS_PENDING", claim["status"])
    check(
        "missing REPAIR_ESTIMATE only",
        claim["missing_documents"] == ["REPAIR_ESTIMATE"],
        str(claim["missing_documents"]),
    )

    # --- add estimate -> auto-submit --------------------------------------
    status, body = call(
        f"/api/customer/claims/{claim_id}/estimate",
        {
            "lines": [
                {"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000},
                {"item": "Paint", "part_type": "paint", "amount_inr": 3000},
                {"item": "Labour", "part_type": "labour", "amount_inr": 2000},
            ]
        },
        auth,
    )
    check("estimate saved", status == 200, str(body)[:200])
    check("auto FAST_TRACK_APPROVED", body["status"] == "FAST_TRACK_APPROVED", body["status"])
    check("payout 6750", body["estimated_payable_inr"] == 6750, str(body["estimated_payable_inr"]))

    # --- multipart upload --------------------------------------------------
    boundary = "----claimdesktest"
    payload = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"doc_type\"\r\n\r\nPHOTOS\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"damage.png\"\r\n"
        "Content-Type: image/png\r\n\r\n"
    ).encode() + b"\x89PNG\r\n\x1a\n" + f"\r\n--{boundary}--\r\n".encode()
    status, body = call(
        f"/api/customer/claims/{claim_id}/documents/upload",
        headers={**auth, "Content-Type": f"multipart/form-data; boundary={boundary}"},
        raw=payload,
        method="POST",
    )
    check("photo upload", status == 200 and body.get("claim_id") == claim_id, str(body)[:200])

    # --- invalid intakes ---------------------------------------------------
    inactive = dict(base_claim, incident_date="2026-12-01")
    call("/api/customer/session", {"policy_no": "MP-1005", "reg_no": "DL-8C-JK-9090"})
    status, tok = call(
        "/api/customer/session", {"policy_no": "MP-1005", "reg_no": "DL-8C-JK-9090"}
    )
    inactive_auth = {"Authorization": "Bearer " + tok["token"]}
    status, body = call("/api/customer/intake", inactive, inactive_auth)
    check("inactive policy logged as intake", status == 200, str(body)[:200])
    check("intake reason POLICY_INACTIVE", body["intake"]["reason_code"] == "POLICY_INACTIVE")

    exclusion = dict(base_claim, incident_date="2026-12-02", reported_at="2026-12-02T10:00:00")
    exclusion["declarations"] = dict(base_claim["declarations"], cause="mechanical_breakdown")
    status, body = call("/api/customer/intake", exclusion, auth)
    check("exclusion logged as intake", status == 200 and body["intake"]["reason_code"] == "EXCLUSION")

    # --- ops queue sees the claim -----------------------------------------
    status, body = call("/api/ops/claims", headers=OPS)
    check("ops queue loads", status == 200 and body["counts"]["ALL"] >= 14, str(body.get("counts")))
    status, body = call(f"/api/ops/claims/{claim_id}", headers=OPS)
    check("ops sees new claim", status == 200 and body["status"] == "FAST_TRACK_APPROVED")
    check("auto approval amount", status == 200 and body["approved_amount_inr"] == 6750, str(body.get("approved_amount_inr")))
    check("policy snapshot stored", body["policy"]["policy_no"] == "MP-1006")
    check("documents on claim", any(d["doc_type"] == "PHOTOS" and d["has_file"] for d in body["documents"]))

    # --- Phase 2 fast-track lifecycle: customer visibility + settlement ---
    status, body = call(f"/api/customer/claims/{claim_id}", headers=auth)
    check("customer sees auto approval", status == 200 and body["status"] == "FAST_TRACK_APPROVED")
    check("approval notification", any(n["template"] == "APPROVED" for n in body["notifications"]))

    status, body = call(
        f"/api/ops/claims/{claim_id}",
        {"status": "SETTLED", "note": "Settled after fast-track approval."},
        OPS,
        method="PATCH",
    )
    check("ops settles fast-track claim", status == 200 and body["status"] == "SETTLED", str(body)[:200])
    status, body = call(f"/api/customer/claims/{claim_id}", headers=auth)
    check("customer sees settlement", status == 200 and body["status"] == "SETTLED")
    check("settlement notification", any(n["template"] == "SETTLED" for n in body["notifications"]))

    # --- manual review lifecycle: escalate then approve -------------------
    manual = dict(
        base_claim,
        claim_id="E2E-REVIEW",
        policy_no="MP-1006",
        incident_date="2026-11-20",
        reported_at="2026-11-28T10:00:00",
        documents_submitted=["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        estimate=[
            {"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000},
            {"item": "Paint", "part_type": "paint", "amount_inr": 3000},
            {"item": "Labour", "part_type": "labour", "amount_inr": 2000},
        ],
    )
    status, body = call("/api/claims", manual)
    check("late intimation lands in manual review", status == 200 and body["status"] == "MANUAL_REVIEW", str(body)[:200])
    status, body = call(
        "/api/ops/claims/E2E-REVIEW",
        {"status": "SENIOR_REVIEW", "note": "Escalating for a second look."},
        OPS,
        method="PATCH",
    )
    check("ops escalates to senior review", status == 200 and body["status"] == "SENIOR_REVIEW", str(body)[:200])
    status, body = call("/api/customer/claims/E2E-REVIEW", headers=auth)
    check("customer sees senior review", status == 200 and body["status"] == "SENIOR_REVIEW")
    check("customer notification added", any(n["template"] == "STATUS_UPDATED" for n in body["notifications"]))

    status, body = call(
        "/api/ops/claims/E2E-REVIEW",
        {"status": "APPROVED", "approved_amount_inr": 6000, "note": "Approved at 6,000."},
        OPS,
        method="PATCH",
    )
    check("ops approves", status == 200 and body["approved_amount_inr"] == 6000, str(body)[:200])
    status, body = call("/api/customer/claims/E2E-REVIEW", headers=auth)
    check("customer sees approval", body["status"] == "APPROVED" and body["approved_amount_inr"] == 6000)
    check("approval notification", any(n["template"] == "APPROVED" for n in body["notifications"]))

    # --- extra documents are ignored, not rejected -------------------------
    bad_docs = dict(base_claim, documents_submitted=["RC", "DRIVING_LICENCE", "PHOTOS", "FIR"])
    status, body = call("/api/customer/preview", bad_docs, auth)
    check(
        "extra document ignored",
        status == 200 and "FIR" not in (body.get("missing_documents") or []),
        f"{status} {str(body)[:160]}",
    )

    # --- contract endpoints stay 200 ---------------------------------------
    contract_valid = dict(
        base_claim,
        claim_id="PC-1",
        policy_no="MP-1006",
        incident_date="2026-09-15",
        reported_at="2026-09-15T10:00:00",
        documents_submitted=["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        estimate=[
            {"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000},
            {"item": "Paint", "part_type": "paint", "amount_inr": 3000},
            {"item": "Labour", "part_type": "labour", "amount_inr": 2000},
        ],
    )
    status, body = call("/api/claims", contract_valid)
    check("contract valid 200", status == 200 and body["status"] == "FAST_TRACK_APPROVED", str(body)[:200])
    check("contract payout 6750", body["estimated_payable_inr"] == 6750)

    contract_excluded = dict(
        contract_valid,
        claim_id="PC-6",
        policy_no="MP-1001",
        incident_date="2026-11-28",
        reported_at="2026-11-28T11:00:00",
        declarations=dict(base_claim["declarations"], cause="mechanical_breakdown"),
    )
    status, body = call("/api/claims", contract_excluded)
    check("contract exclusion 200", status == 200, str(body)[:200])
    check(
        "contract exclusion verdict",
        body["status"] == "REJECT_RECOMMENDED" and "EXCLUSION" in body["flags"],
        str(body)[:200],
    )

    status, body = call(
        "/api/claims", dict(contract_valid, claim_id="PC-UNKNOWN", policy_no="MP-9999")
    )
    check("contract unknown policy 404", status == 404, str(body)[:200])

    # --- reset restores seed exactly --------------------------------------
    status, body = call("/api/admin/reset", {}, method="POST")
    check("reset ok", status == 200)
    status, body = call("/api/ops/claims", headers=OPS)
    check("seed count 13", body["counts"]["ALL"] == 13, str(body["counts"]))
    status, body = call("/api/ops/claims/CL-0101", headers=OPS)
    check(
        "seed settled preserved",
        body["status"] == "SETTLED" and body["approved_amount_inr"] == 18000,
    )
    status, body = call("/api/ops/claims/CL-0111", headers=OPS)
    check("seed reminders preserved", body["reminders_sent"] == 1 and body["status"] == "DOCS_PENDING")
    status, body = call("/api/ops/intakes", headers=OPS)
    check("intakes cleared on reset", body["items"] == [])

    print("\nAll Phase 1 end-to-end checks passed.")


if __name__ == "__main__":
    main()
