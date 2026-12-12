import json
import shutil

from . import config, db, engine, services, triage


def _load(name: str):
    with open(config.DATA_DIR / name, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _flat_policy(policy: dict) -> dict:
    vehicle = policy.get("vehicle") or {}
    return {
        "policy_no": policy["policy_no"],
        "holder_first_name": policy["holder_first_name"],
        "city": policy["city"],
        "make_model": vehicle.get("make_model"),
        "reg_no": vehicle.get("reg_no"),
        "first_registration_date": vehicle.get("first_registration_date"),
        "idv_inr": int(policy["idv_inr"]),
        "start_date": policy["start_date"],
        "end_date": policy["end_date"],
        "zero_dep_addon": bool(policy.get("zero_dep_addon")),
        "ncb_percent": int(policy.get("ncb_percent") or 0),
        "base_od_premium_inr": int(policy.get("base_od_premium_inr") or 0),
    }


def reset_policies(conn):
    conn.execute("DELETE FROM garages")
    conn.execute("DELETE FROM policies")
    policies = _load("policies.json")["policies"]
    for policy in policies:
        vehicle = policy.get("vehicle") or {}
        conn.execute(
            """INSERT INTO policies (policy_no, holder_first_name, city, make_model, reg_no,
               first_registration_date, idv_inr, start_date, end_date, zero_dep_addon,
               ncb_percent, base_od_premium_inr)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                policy["policy_no"],
                policy["holder_first_name"],
                policy["city"],
                vehicle.get("make_model"),
                vehicle.get("reg_no"),
                vehicle.get("first_registration_date"),
                int(policy["idv_inr"]),
                policy["start_date"],
                policy["end_date"],
                1 if policy.get("zero_dep_addon") else 0,
                int(policy.get("ncb_percent") or 0),
                int(policy.get("base_od_premium_inr") or 0),
            ),
        )
    for garage in _load("garages.json")["garages"]:
        conn.execute(
            "INSERT INTO garages (garage_id, name, city, network) VALUES (?,?,?,?)",
            (garage["garage_id"], garage["name"], garage["city"], 1 if garage.get("network") else 0),
        )


def reset_claims(conn):
    for table in ("claim_messages", "renewal_reminders", "invalid_intakes", "notifications", "audit_events", "claim_estimates", "claim_documents", "claims"):
        conn.execute(f"DELETE FROM {table}")
    shutil.rmtree(config.UPLOAD_DIR, ignore_errors=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    policies = {p["policy_no"]: _flat_policy(p) for p in _load("policies.json")["policies"]}
    garages = {g["garage_id"]: g for g in _load("garages.json")["garages"]}
    seed_claims = sorted(
        _load("seed_claims.json")["claims"],
        key=lambda c: (c["incident_date"], c["claim_id"]),
    )

    for claim in seed_claims:
        policy = policies[claim["policy_no"]]
        garage = garages.get(claim.get("garage_id"))
        payload = {
            "claim_type": claim["claim_type"],
            "incident_date": claim["incident_date"],
            "declarations": claim.get("declarations") or {},
            "documents_submitted": claim.get("documents_submitted") or [],
            "estimate": claim.get("estimate") or [],
            "claim_id": claim["claim_id"],
        }
        evaluation = engine.evaluate(conn, policy, payload)
        payout = evaluation["payout"]
        got = evaluation["coverage"]
        if not got["active_on_incident"]:
            rule = "M-7"
        elif got["exclusions"]:
            rule = "M-6"
        elif evaluation["missing_documents"]:
            rule = "B1"
        else:
            rule = "IMPORTED"

        status = claim["status"]
        status_updated_at = claim.get("status_updated_at") or claim.get("reported_at")
        created_at = claim.get("reported_at") or status_updated_at
        missing = evaluation["missing_documents"]
        approved = claim.get("approved_amount_inr")

        conn.execute(
            """INSERT INTO claims (claim_id, policy_no, claim_type, incident_date, reported_at, garage_id,
                description, declarations_json, status, status_updated_at, created_at, last_customer_activity_at,
                reminders_sent, last_reminder_at, approved_amount_inr, estimated_payable_inr, gross_estimate_inr,
                depreciation_inr, zero_dep_applied, decision_rule, decision_reason, flags_json,
                missing_documents_json, payout_json, policy_snapshot_json, garage_snapshot_json, channel,
                engine_version)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                claim["claim_id"],
                claim["policy_no"],
                claim["claim_type"],
                claim["incident_date"],
                claim["reported_at"],
                claim.get("garage_id"),
                claim.get("description"),
                json.dumps(claim.get("declarations") or {}),
                status,
                status_updated_at,
                created_at,
                created_at,
                int(claim.get("reminders_sent") or 0),
                claim.get("last_reminder_at"),
                approved,
                payout["estimated_payable_inr"],
                payout["gross_estimate_inr"],
                payout["depreciation_inr"],
                1 if payout["zero_dep_applied"] else 0,
                rule,
                "Historical claim imported from seed data."
                if rule == "IMPORTED"
                else blue_reason(got, missing),
                json.dumps([]),
                json.dumps(missing),
                json.dumps(payout),
                json.dumps(services.policy_snapshot(policy)),
                json.dumps(services.garage_snapshot(garage)) if garage else None,
                "seed",
                config.ENGINE_VERSION,
            ),
        )
        for doc in claim.get("documents_submitted") or []:
            conn.execute(
                "INSERT INTO claim_documents (claim_id, doc_type, uploaded_at) VALUES (?,?,?)",
                (claim["claim_id"], str(doc).upper(), created_at),
            )
        for index, line in enumerate(claim.get("estimate") or []):
            conn.execute(
                "INSERT INTO claim_estimates (claim_id, item, part_type, amount_inr, sort_order)"
                " VALUES (?,?,?,?,?)",
                (claim["claim_id"], line.get("item"), line.get("part_type"), int(line["amount_inr"]), index),
            )
        conn.execute(
            "INSERT INTO audit_events (claim_id, actor, action, from_status, to_status, note, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (claim["claim_id"], "system", "CLAIM_IMPORTED", None, status, "Historical claim imported.", status_updated_at),
        )

    # Seeded claims keep their historical status, timestamps and zero
    # notifications. Flags are informational so the ops buckets are useful
    # immediately after a reset.
    for claim in seed_claims:
        policy = policies[claim["policy_no"]]
        garage = garages.get(claim.get("garage_id"))
        payload = {
            "claim_type": claim["claim_type"],
            "incident_date": claim["incident_date"],
            "declarations": claim.get("declarations") or {},
            "documents_submitted": claim.get("documents_submitted") or [],
            "estimate": claim.get("estimate") or [],
            "claim_id": claim["claim_id"],
        }
        evaluation = engine.evaluate(conn, policy, payload)
        ctx = triage.build_context(
            conn,
            policy,
            claim["claim_type"],
            claim["incident_date"],
            claim.get("reported_at"),
            evaluation,
            claim_id=claim["claim_id"],
            garage_network=bool(garage["network"]) if garage else None,
        )
        flags = set(triage.compute_flags(ctx))
        conn.execute(
            "UPDATE claims SET flags_json=? WHERE claim_id=?",
            (json.dumps(sorted(flags)), claim["claim_id"]),
        )


def blue_reason(coverage, missing):
    if not coverage["active_on_incident"]:
        return "Policy was not active on the incident date."
    if coverage["exclusions"]:
        return "; ".join(coverage["reasons"])
    if missing:
        return "Waiting for: " + ", ".join(missing)
    return "Documents complete."


def seed_all():
    with db.policy_conn() as conn:
        reset_policies(conn)
    with db.claims_conn() as conn:
        reset_claims(conn)


def ensure_seeded():
    with db.policy_conn() as conn:
        policies = conn.execute("SELECT COUNT(*) AS c FROM policies").fetchone()["c"]
    with db.claims_conn() as conn:
        claims = conn.execute("SELECT COUNT(*) AS c FROM claims").fetchone()["c"]
    if not policies or not claims:
        seed_all()
