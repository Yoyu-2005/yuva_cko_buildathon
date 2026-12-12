"""Phase 2 verification: triage boundaries, SLA boundaries, API shape/status codes.

Run against a live backend:
    backend/.venv/Scripts/python.exe backend/tests/phase2_api_matrix.py

The API section resets data, so do not run it against a database you want to keep.
"""

import json
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import engine, triage  # noqa: E402

BASE = "http://localhost:8000"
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
            raw = response.read().decode()
            return response.status, json.loads(raw or "{}")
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


def ops_get(path, key="ops-demo"):
    return call("GET", path, headers={"X-Ops-Key": key})


def reset():
    status, body = call("POST", "/api/admin/reset", {})
    return status, body


def policy_row(no):
    with sqlite3.connect(ROOT / "backend" / "var" / "valid_policies.db") as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM policies WHERE policy_no=?", (no,)).fetchone()
        return dict(row)


def db_execute(sql, params=()):
    with sqlite3.connect(DB) as conn:
        conn.execute(sql, params)
        conn.commit()


def db_value(sql, params=()):
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(sql, params).fetchone()
        return row[0] if row else None


def ctx(**kw):
    base = dict(
        claim_id="UNIT",
        policy={
            "policy_no": "U-1",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "idv_inr": 400000,
            "zero_dep_addon": False,
            "ncb_percent": 0,
            "base_od_premium_inr": 0,
        },
        claim_type="accident",
        incident_date="2026-06-01",
        reported_date="2026-06-01",
        policy_active=True,
        exclusions=[],
        missing=[],
        payout=6000,
        gross=6000,
        ncb_stake=0,
        garage_network=True,
        approved_count=0,
        zero_dep_exhausted=False,
        duplicate_of=None,
    )
    base.update(kw)
    return triage.ClaimContext(**base)


def unit_matrix():
    print("\n== Engine boundaries (A1–A7) ==")
    cases = [
        (6, "0.00"),
        (7, "0.05"),
        (12, "0.05"),
        (13, "0.10"),
        (24, "0.10"),
        (25, "0.15"),
        (36, "0.15"),
        (37, "0.25"),
        (48, "0.25"),
        (49, "0.35"),
        (60, "0.35"),
        (61, "0.40"),
    ]
    for months, expected in cases:
        check(
            f"A1 metal {months} months",
            str(engine.metal_depreciation(months)) == expected,
            str(engine.metal_depreciation(months)),
        )
    check("A2 day before anniversary uses previous month", engine.full_months("2026-01-15", "2026-02-14") == 0, engine.full_months("2026-01-15", "2026-02-14"))
    check("A2 day of anniversary counts month", engine.full_months("2026-01-15", "2026-02-15") == 1, engine.full_months("2026-01-15", "2026-02-15"))

    policy = dict(policy_row("MP-1006"))
    policy["base_od_premium_inr"] = 8000
    policy["ncb_percent"] = 50
    policy["zero_dep_addon"] = 1
    third = engine.compute_payout(policy, "accident", "2026-12-01", [{"item": "Metal", "part_type": "metal", "amount_inr": 10000}], 2)
    check("A3 zero-dep exhausted applies depreciation", third["zero_dep_applied"] is False and third["depreciation_inr"] > 0, str(third))
    check("A4 approved_count 0 keeps zero-dep available", engine.compute_payout(policy, "accident", "2026-12-01", [{"item": "Metal", "part_type": "metal", "amount_inr": 10000}], 0)["zero_dep_applied"] is True)
    tiny = engine.compute_payout(policy, "accident", "2026-12-01", [{"item": "Labour", "part_type": "labour", "amount_inr": 500}], 0)
    check("A5 estimate < 1000 never negative", tiny["estimated_payable_inr"] == 0, str(tiny))
    cap_policy = dict(policy)
    cap_policy["idv_inr"] = 5000
    capped = engine.compute_payout(cap_policy, "accident", "2026-12-01", [{"item": "Labour", "part_type": "labour", "amount_inr": 50000}], 0)
    check("A6 payout capped at IDV", capped["estimated_payable_inr"] == 5000, str(capped))
    check("A7 ROUND_HALF_UP", engine.round_inr(__import__("decimal").Decimal("10.5")) == 11)

    print("\n== Triage boundaries (B2–B3) ==")
    no_flag = ctx(**{"incident_date": "2026-01-16", "reported_date": "2026-01-16"})
    early = ctx(**{"incident_date": "2026-01-14", "reported_date": "2026-01-14"})
    check("B2a +14d early / +15d not", "EARLY_CLAIM" in triage.compute_flags(early) and "EARLY_CLAIM" not in triage.compute_flags(no_flag), str(triage.compute_flags(early)))
    check("B2b +7d no late / +8d late", "LATE_INTIMATION" not in triage.compute_flags(ctx(reported_date="2026-06-08")) and "LATE_INTIMATION" in triage.compute_flags(ctx(reported_date="2026-06-09")))
    check("B2c duplicate flag", "DUPLICATE_SUSPECTED" in triage.compute_flags(ctx(duplicate_of="CL-X")))
    check("B2d total loss at exactly 75% no flag", "TOTAL_LOSS_CANDIDATE" not in triage.compute_flags(ctx(gross=300000)))
    check("B2d total loss above 75% flags", "TOTAL_LOSS_CANDIDATE" in triage.compute_flags(ctx(gross=300001)))
    check("B2d theft never total loss", "TOTAL_LOSS_CANDIDATE" not in triage.compute_flags(ctx(claim_type="theft", gross=399000)))
    check("B2e high value strict", "HIGH_VALUE" not in triage.compute_flags(ctx(payout=100000)) and "HIGH_VALUE" in triage.compute_flags(ctx(payout=100001)))
    check("B2f zero-dep exhausted flag", "ZERO_DEP_EXHAUSTED" in triage.compute_flags(ctx(zero_dep_exhausted=True)))

    check("B3a R1 wins over missing/theft", triage.decide(ctx(policy_active=False, claim_type="theft", missing=["FIR"])).status == "REJECT_RECOMMENDED")
    check("B3b R2 wins over missing", triage.decide(ctx(exclusions=["MECHANICAL_WEAR"], missing=["FIR"])).status == "REJECT_RECOMMENDED")
    check("B3c R3 beats R4 for theft", triage.decide(ctx(claim_type="theft", missing=["FIR"], payout=399000, garage_network=None)).status == "DOCS_PENDING")
    check("B3d R4 beats R5", triage.decide(ctx(payout=150000, gross=400000)).status == "SENIOR_REVIEW")
    check("B3e NCB stake == payout falls through", triage.decide(ctx(payout=3825, ncb_stake=3825)).status == "FAST_TRACK_APPROVED")
    check("B3e NCB stake > payout is R6", triage.decide(ctx(payout=3824, ncb_stake=3825)).status == "CUSTOMER_CONFIRMATION_PENDING")
    check("B3f R7 at 25000 / R8 at 25001", triage.decide(ctx(payout=25000)).status == "FAST_TRACK_APPROVED" and triage.decide(ctx(payout=25001)).status == "MANUAL_REVIEW")
    check("B3g R7 needs network garage", triage.decide(ctx(payout=25000, garage_network=False)).status == "MANUAL_REVIEW")
    check("B3h payout 0 with NCB 0 is R7", triage.decide(ctx(payout=0, ncb_stake=0)).status == "FAST_TRACK_APPROVED")
    check("B3h payout 0 with NCB stake is R6", triage.decide(ctx(payout=0, ncb_stake=3825)).status == "CUSTOMER_CONFIRMATION_PENDING")
    check("Theft always R4 when docs complete", triage.decide(ctx(claim_type="theft", payout=399000, garage_network=None)).status == "SENIOR_REVIEW")


def live_matrix():
    print("\n== Reset fidelity ==")
    status, body = reset()
    check("reset 200", status == 200, str(body))
    status, summary = ops_get("/api/ops/summary")
    check("summary 13 seed claims", status == 200 and summary["counts"]["ALL"] == 13, str(summary))
    buckets = summary.get("buckets") or {}
    check("bucket counts sum to 13", sum(buckets.get(k, 0) for k in ("A", "B", "C", "DOCS", "CLOSED")) == 13, str(buckets))
    check("five closed seed claims", buckets.get("CLOSED") == 5, str(buckets))
    check("four docs seed claims", buckets.get("DOCS") == 4, str(buckets))
    notifications = db_value("SELECT COUNT(*) FROM notifications")
    check("seed claims have zero notifications", notifications == 0, str(notifications))
    seed_flags = db_value("SELECT COUNT(*) FROM claims WHERE flags_json NOT IN ('[]', '')")
    check("seed claims got computed flags", seed_flags and seed_flags > 0, str(seed_flags))
    seeded = db_value("SELECT status_updated_at FROM claims WHERE claim_id='CL-0115'")
    check("seed timestamps preserved", seeded == "2026-12-10T09:00:00", str(seeded))

    print("\n== Contract PC-1 and shape ==")
    pc1 = {
        "claim_id": "PC-1",
        "policy_no": "MP-1006",
        "claim_type": "accident",
        "incident_date": "2026-12-01",
        "reported_at": "2026-12-01T20:00:00",
        "garage_id": "G-01",
        "description": "test",
        "declarations": {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "collision"},
        "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "estimate": [
            {"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000},
            {"item": "Paint", "part_type": "paint", "amount_inr": 3000},
            {"item": "Labour", "part_type": "labour", "amount_inr": 2000},
        ],
    }
    status, got = call("POST", "/api/claims", pc1)
    check("PC-1 200 FAST_TRACK_APPROVED", status == 200 and got.get("status") == "FAST_TRACK_APPROVED", str(got))
    check("PC-1 payout 6750", got.get("estimated_payable_inr") == 6750, str(got))
    check("PC-1 flags empty", got.get("flags") == [], str(got))
    check("PC-1 notifications ACK then APPROVED", got.get("notifications") == ["ACK", "APPROVED"], str(got))
    check(
        "contract response has exactly six keys",
        set(got.keys()) == {"claim_id", "status", "flags", "estimated_payable_inr", "missing_documents", "notifications"},
        str(got.keys()),
    )

    print("\n== Contract boundary claims ==")
    base = {
        "claim_type": "accident",
        "incident_date": "2026-12-02",
        "reported_at": "2026-12-02T10:00:00",
        "garage_id": "G-01",
        "description": "test",
        "declarations": {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "collision"},
        "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
        "estimate": [{"item": "Labour", "part_type": "labour", "amount_inr": 26000}],
    }
    status, at_cap = call("POST", "/api/claims", {**base, "claim_id": "B-25000", "policy_no": "MP-1006", "incident_date": "2026-11-25", "reported_at": "2026-11-25T10:00:00"})
    check("R7 at exactly 25,000", status == 200 and at_cap.get("status") == "FAST_TRACK_APPROVED", str(at_cap))
    status, over_cap = call("POST", "/api/claims", {**base, "claim_id": "B-25001", "policy_no": "MP-1006", "incident_date": "2026-11-20", "reported_at": "2026-11-20T10:00:00", "estimate": [{"item": "Labour", "part_type": "labour", "amount_inr": 26001}]})
    check("R8 at 25,001", status == 200 and over_cap.get("status") == "MANUAL_REVIEW", str(over_cap))
    status, offline = call("POST", "/api/claims", {**base, "claim_id": "B-OFFLINE", "policy_no": "MP-1006", "incident_date": "2026-11-16", "reported_at": "2026-11-16T10:00:00", "garage_id": "G-02"})
    check("out-of-network cannot R7", status == 200 and offline.get("status") == "MANUAL_REVIEW", str(offline))

    theft = {
        "claim_id": "B-THEFT",
        "policy_no": "MP-1006",
        "claim_type": "theft",
        "incident_date": "2026-11-05",
        "reported_at": "2026-11-05T10:00:00",
        "garage_id": "G-01",
        "declarations": {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "theft"},
        "documents_submitted": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
    }
    status, theft_done = call("POST", "/api/claims", theft)
    check("theft complete goes senior review", status == 200 and theft_done.get("status") == "SENIOR_REVIEW" and theft_done.get("flags") == ["HIGH_VALUE"], str(theft_done))
    status, theft_docs = call("POST", "/api/claims", {**theft, "claim_id": "B-THEFT-DOCS", "documents_submitted": ["RC", "DRIVING_LICENCE", "BOTH_KEYS"]})
    check("theft missing FIR is docs pending", status == 200 and theft_docs.get("status") == "DOCS_PENDING" and theft_docs.get("missing_documents") == ["FIR"], str(theft_docs))
    check("theft docs notifications ACK then DOCS_MISSING", theft_docs.get("notifications") == ["ACK", "DOCS_MISSING"], str(theft_docs))

    inactive = {**base, "claim_id": "B-INACTIVE", "policy_no": "MP-1006", "incident_date": "2026-06-30", "reported_at": "2026-06-30T10:00:00"}
    status, r1 = call("POST", "/api/claims", inactive)
    check("R1 inactive reject", status == 200 and r1.get("status") == "REJECT_RECOMMENDED" and "POLICY_INACTIVE" in r1.get("flags", []), str(r1))
    check("R1 payout 0 and ACK only", r1.get("estimated_payable_inr") == 0 and r1.get("notifications") == ["ACK"], str(r1))

    excluded = {**base, "claim_id": "B-EXCLUDED", "policy_no": "MP-1006", "incident_date": "2026-10-28", "reported_at": "2026-10-28T10:00:00", "declarations": {**base["declarations"], "cause": "mechanical_breakdown"}}
    status, r2 = call("POST", "/api/claims", excluded)
    check("R2 exclusion reject", status == 200 and r2.get("status") == "REJECT_RECOMMENDED" and r2.get("flags") == ["EXCLUSION"], str(r2))
    check("R2 ACK only", r2.get("notifications") == ["ACK"], str(r2))

    early = {**base, "claim_id": "B-EARLY", "policy_no": "MP-1006", "incident_date": "2026-07-10", "reported_at": "2026-07-10T10:00:00", "estimate": [{"item": "Labour", "part_type": "labour", "amount_inr": 6000}]}
    status, r5 = call("POST", "/api/claims", early)
    check("R5 early claim review", status == 200 and r5.get("status") == "MANUAL_REVIEW" and "EARLY_CLAIM" in r5.get("flags", []), str(r5))

    late = {**base, "claim_id": "B-LATE", "policy_no": "MP-1006", "incident_date": "2026-11-08", "reported_at": "2026-11-16T10:00:00", "estimate": [{"item": "Labour", "part_type": "labour", "amount_inr": 6000}]}
    status, r5b = call("POST", "/api/claims", late)
    check("R5 late intimation review", status == 200 and r5b.get("status") == "MANUAL_REVIEW" and "LATE_INTIMATION" in r5b.get("flags", []), str(r5b))

    ncb = {
        "claim_id": "B-NCB",
        "policy_no": "MP-1011",
        "claim_type": "glass",
        "incident_date": "2026-11-20",
        "reported_at": "2026-11-20T10:00:00",
        "garage_id": "G-10",
        "declarations": {"driver_had_valid_licence": True, "alcohol_involved": False, "commercial_use": False, "cause": "collision"},
        "documents_submitted": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
        "estimate": [{"item": "Glass", "part_type": "glass", "amount_inr": 3500}, {"item": "Labour", "part_type": "labour", "amount_inr": 800}],
    }
    status, r6 = call("POST", "/api/claims", ncb)
    check("R6 NCB advisory", status == 200 and r6.get("status") == "CUSTOMER_CONFIRMATION_PENDING" and r6.get("flags") == ["NCB_ADVISORY"], str(r6))
    check("R6 notifications ACK then NCB_ADVISORY", r6.get("notifications") == ["ACK", "NCB_ADVISORY"], str(r6))

    zero = {**base, "claim_id": "B-ZERODEP", "policy_no": "MP-1008", "garage_id": "G-08", "estimate": [{"item": "Labour", "part_type": "labour", "amount_inr": 5000}]}
    status, zd = call("POST", "/api/claims", zero)
    check("zero-dep exhausted flag on R7", status == 200 and "ZERO_DEP_EXHAUSTED" in zd.get("flags", []), str(zd))

    status, lenient = call("POST", "/api/claims", {**base, "claim_id": "B-GARAGE", "policy_no": "MP-1006", "incident_date": "2026-10-05", "reported_at": "2026-10-05T10:00:00", "garage_id": "G-NOPE"})
    check("contract unknown garage is out-of-network", status == 200 and lenient.get("status") == "MANUAL_REVIEW", str(lenient))

    dupe_one = {**base, "claim_id": "B-DUPE-1", "policy_no": "MP-1006", "incident_date": "2026-12-05", "reported_at": "2026-12-05T10:00:00", "estimate": [{"item": "Labour", "part_type": "labour", "amount_inr": 5000}]}
    status, _ = call("POST", "/api/claims", dupe_one)
    dupe_two = {**dupe_one, "claim_id": "B-DUPE-2", "incident_date": "2026-12-08", "reported_at": "2026-12-08T10:00:00"}
    status, dupe = call("POST", "/api/claims", dupe_two)
    check("duplicate within 3 days flagged", status == 200 and "DUPLICATE_SUSPECTED" in dupe.get("flags", []) and dupe.get("status") == "MANUAL_REVIEW", str(dupe))

    print("\n== Validation and status codes ==")
    status, body = call("POST", "/api/claims", {**base, "claim_id": "E-404", "policy_no": "MP-NOPE"})
    check("unknown policy 404", status == 404, f"{status} {body}")
    status, body = call("POST", "/api/claims", {**base, "claim_id": "E-TYPE", "claim_type": "space"})
    check("invalid claim type 422", status == 422, f"{status} {body}")
    status, body = call("POST", "/api/claims", {**base, "claim_id": "E-ZERO", "estimate": [{"item": "X", "part_type": "labour", "amount_inr": 0}]})
    check("zero estimate amount 422", status == 422, f"{status} {body}")
    status, body = call("POST", "/api/claims", {**base, "claim_id": "X" * 41})
    check("claim_id too long 422", status == 422, f"{status} {body}")
    status, body = call("POST", "/api/claims", {**base, "claim_id": "E-FUTURE", "policy_no": "MP-1006", "incident_date": "2099-01-01", "reported_at": "2099-01-01T10:00:00"})
    check("future incident 4xx", 400 <= status < 500, f"{status} {body}")
    status, body = call("POST", "/api/claims", {**base, "claim_id": "E-EXTRA", "policy_no": "MP-1006", "future_field": True})
    check("extra keys ignored 200", status == 200, f"{status} {body}")

    print("\n== Ops buckets and actions ==")
    status, all_claims = ops_get("/api/ops/claims")
    check("ops claims list 200", status == 200 and "items" in all_claims, str(status))
    status, bucket_b = ops_get("/api/ops/claims?bucket=B")
    check("bucket B filter", status == 200 and all(item["bucket"] == "B" for item in bucket_b["items"]), str(status))
    status, bucket_closed = ops_get("/api/ops/claims?bucket=CLOSED")
    check("closed bucket includes all terminal statuses", status == 200 and all(item["status"] in ("REJECTED", "SETTLED", "AUTO_CLOSED", "WITHDRAWN") for item in bucket_closed["items"]), str(status))
    status, bad_key = ops_get("/api/ops/claims", key="wrong")
    check("ops wrong key 401", status == 401, str(status))

    status, nudge = call("POST", "/api/ops/claims/CL-0111/nudge", {}, headers={"X-Ops-Key": "ops-demo"})
    check("nudge docs claim 200", status == 200 and nudge.get("reminders_sent") == 2, f"{status} {nudge}")
    templates = [n["template"] for n in nudge.get("notifications", [])]
    check("nudge writes REMINDER notification", "REMINDER" in templates, str(templates))
    status, nudge_bad = call("POST", "/api/ops/claims/CL-0115/nudge", {}, headers={"X-Ops-Key": "ops-demo"})
    check("nudge non-docs 422", status == 422, str(status))
    status, nudge_missing = call("POST", "/api/ops/claims/CL-NOPE/nudge", {}, headers={"X-Ops-Key": "ops-demo"})
    check("nudge unknown claim 404", status == 404, str(status))

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM claims WHERE claim_id='CL-0113'").fetchone()
    status, closed = call("PATCH", "/api/ops/claims/B-INACTIVE", {"status": "REJECTED"}, headers={"X-Ops-Key": "ops-demo"})
    check("rejection without note 422", status == 422, str(status))
    status, rejected = call("PATCH", "/api/ops/claims/B-INACTIVE", {"status": "REJECTED", "note": "Policy was not active on the incident date."}, headers={"X-Ops-Key": "ops-demo"})
    check("rejection with note 200", status == 200 and rejected.get("status") == "REJECTED", str(status))

    status, bad_transition = call("PATCH", "/api/ops/claims/CL-0101", {"status": "MANUAL_REVIEW"}, headers={"X-Ops-Key": "ops-demo"})
    check("illegal transition 422", status == 422, str(status))

    print("\n== Customer visibility and artifacts ==")
    # Reset and file a clean PC-1 so no earlier matrix claim can look like a
    # duplicate sibling within the 3-day window during the re-file check.
    reset()
    status, got = call("POST", "/api/claims", pc1)
    check("clean PC-1 refiles fast-track", status == 200 and got.get("status") == "FAST_TRACK_APPROVED" and got.get("notifications") == ["ACK", "APPROVED"], str(got))
    status, session = call("POST", "/api/customer/session", {"policy_no": "MP-1006", "reg_no": "KA-03-LM-4321"})
    auth = {"Authorization": f"Bearer {session['token']}"} if status == 200 else {}
    status, detail = call("GET", "/api/customer/claims/PC-1", headers=auth)
    check("customer detail hides internal triage fields", status == 200 and "flags" not in detail and "bucket" not in detail and "duplicate_of" not in detail, str(detail.keys()))

    call("POST", "/api/customer/claims/PC-1/messages", {"body": "Any update?"}, headers=auth)
    call("POST", "/api/customer/claims/PC-1/renewal-reminder", {"opt_in": True}, headers=auth)
    status, refiled = call("POST", "/api/claims", pc1)
    check("chat/renewal never enter contract notifications", status == 200 and refiled.get("notifications") == ["ACK", "APPROVED"], str(refiled))
    check("refile does not duplicate notifications", db_value("SELECT COUNT(*) FROM notifications WHERE claim_id='PC-1'") == 2, str(db_value("SELECT COUNT(*) FROM notifications WHERE claim_id='PC-1'")))


def sla_matrix():
    print("\n== SLA boundaries (B5) ==")
    reset()
    db_execute("UPDATE claims SET last_reminder_at='2026-12-09T18:00:00', reminders_sent=1 WHERE claim_id='CL-0111'")
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("S1 exactly 72h sends", ("CL-0111", "REMINDER_SENT") in actions, str(actions))

    reset()
    db_execute("UPDATE claims SET last_reminder_at='2026-12-09T18:00:01', reminders_sent=1 WHERE claim_id='CL-0111'")
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("S1 71h59m skips", ("CL-0111", "REMINDER_SENT") not in actions, str(actions))

    reset()
    db_execute("UPDATE claims SET status_updated_at='2026-11-27T18:00:00', reminders_sent=3 WHERE claim_id='CL-0113'")
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("S2 exactly 15 days auto-closes", ("CL-0113", "AUTO_CLOSED") in actions, str(actions))
    check("S2 sets AUTO_CLOSED status", db_value("SELECT status FROM claims WHERE claim_id='CL-0113'") == "AUTO_CLOSED")

    reset()
    db_execute("UPDATE claims SET status_updated_at='2026-11-27T18:00:01', reminders_sent=3 WHERE claim_id='CL-0113'")
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("S2 14d23h59m skips", ("CL-0113", "AUTO_CLOSED") not in actions, str(actions))

    reset()
    db_execute("UPDATE claims SET status_updated_at='2026-12-10T18:00:00' WHERE claim_id='CL-0115'")
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("S3 exactly 48h skips", ("CL-0115", "SLA_BREACH") not in actions, str(actions))

    reset()
    db_execute("UPDATE claims SET status_updated_at='2026-12-10T17:59:59' WHERE claim_id='CL-0115'")
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("S3 48h+1s breaches", ("CL-0115", "SLA_BREACH") in actions, str(actions))

    reset()
    status, body = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in body.get("actions", [])}
    check("seed SLA run returns expected three actions", actions == {("CL-0111", "REMINDER_SENT"), ("CL-0113", "AUTO_CLOSED"), ("CL-0115", "SLA_BREACH")}, str(actions))
    status, again = call("POST", "/api/admin/run-sla", {"now": "2026-12-12T18:00:00"})
    actions = {(a["claim_id"], a["action"]) for a in again.get("actions", [])}
    check("S3 re-breaches and others become idempotent", actions == {("CL-0115", "SLA_BREACH")}, str(actions))
    status, malformed = call("POST", "/api/admin/run-sla", {"now": "not-a-date"})
    check("malformed now 422", status == 422, str(status))


def main():
    print("Phase 2 matrix")
    unit_matrix()
    live_matrix()
    sla_matrix()
    print(f"\nRESULT: {len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED:")
        for name in FAILED:
            print(" -", name)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
