import json
import re
import uuid
from datetime import date, datetime, timedelta
from urllib.parse import quote

from . import config, engine, triage

APPROVED_SQL = "(" + ",".join("?" for _ in config.APPROVED_STATUSES) + ")"


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def today_iso() -> str:
    return date.today().isoformat()


def norm(value) -> str:
    return "".join(str(value or "").split()).upper()


# ---------------------------------------------------------------- policies


def policy_row_to_dict(row) -> dict:
    data = dict(row)
    data["zero_dep_addon"] = bool(data.get("zero_dep_addon"))
    data["network"] = bool(data.get("network"))
    return data


def get_policy(conn, policy_no: str) -> dict | None:
    wanted = norm(policy_no)
    for row in conn.execute("SELECT * FROM policies"):
        if norm(row["policy_no"]) == wanted:
            return policy_row_to_dict(row)
    return None


def list_policies(conn) -> list[dict]:
    return [policy_row_to_dict(row) for row in conn.execute("SELECT * FROM policies ORDER BY policy_no")]


def get_garage(conn, garage_id: str | None) -> dict | None:
    if not garage_id:
        return None
    row = conn.execute("SELECT * FROM garages WHERE garage_id=?", (garage_id,)).fetchone()
    return dict(row) if row else None


def list_garages(conn) -> list[dict]:
    return [dict(row) for row in conn.execute("SELECT * FROM garages ORDER BY city, name")]


def policy_snapshot(policy: dict) -> dict:
    return {
        "policy_no": policy["policy_no"],
        "holder_first_name": policy["holder_first_name"],
        "city": policy["city"],
        "vehicle": {
            "make_model": policy["make_model"],
            "reg_no": policy["reg_no"],
            "first_registration_date": policy["first_registration_date"],
        },
        "first_registration_date": policy["first_registration_date"],
        "idv_inr": policy["idv_inr"],
        "start_date": policy["start_date"],
        "end_date": policy["end_date"],
        "zero_dep_addon": bool(policy["zero_dep_addon"]),
        "ncb_percent": policy["ncb_percent"],
        "base_od_premium_inr": policy["base_od_premium_inr"],
    }


def lookup_garage(garage_id: str | None) -> dict | None:
    if not garage_id:
        return None
    from .db import policy_conn

    with policy_conn() as conn:
        return get_garage(conn, garage_id)


def garage_snapshot(garage: dict | None) -> dict | None:
    if not garage:
        return None
    return {
        "garage_id": garage["garage_id"],
        "name": garage["name"],
        "city": garage["city"],
        "network": bool(garage["network"]),
    }


def cleaned_garage_snapshot(cleaned: dict) -> dict | None:
    """Snapshot a network garage or a customer-provided one for the claim."""
    custom = cleaned.get("custom_garage")
    if custom:
        return {
            "custom": True,
            "name": custom["name"],
            "address": custom.get("address"),
            "phone": custom.get("phone"),
            "network": False,
        }
    return garage_snapshot(lookup_garage(cleaned.get("garage_id")))


# ---------------------------------------------------------------- claims


def approved_claim_count(conn, policy_no: str, start: str, end: str, exclude_id: str | None = None) -> int:
    query = (
        "SELECT COUNT(*) AS c FROM claims WHERE policy_no=? AND status IN "
        + APPROVED_SQL
        + " AND incident_date>=? AND incident_date<=?"
    )
    params = [policy_no, *config.APPROVED_STATUSES, start, end]
    if exclude_id:
        query += " AND claim_id<>?"
        params.append(exclude_id)
    row = conn.execute(query, params).fetchone()
    return int(row["c"] or 0)


def next_claim_id(conn) -> str:
    row = conn.execute(
        "SELECT MAX(CAST(substr(claim_id, 4) AS INTEGER)) AS m FROM claims WHERE claim_id LIKE 'CL-%'"
    ).fetchone()
    return f"CL-{int(row['m'] or 0) + 1:04d}"


def _parse_json(value, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except Exception:
        return fallback


def claim_summary(row) -> dict:
    snap = _parse_json(row["policy_snapshot_json"], {})
    vehicle = snap.get("vehicle") or {}
    return {
        "claim_id": row["claim_id"],
        "policy_no": row["policy_no"],
        "claim_type": row["claim_type"],
        "incident_date": row["incident_date"],
        "reported_at": row["reported_at"],
        "garage_id": row["garage_id"],
        "description": row["description"],
        "status": row["status"],
        "status_updated_at": row["status_updated_at"],
        "created_at": row["created_at"],
        "last_customer_activity_at": row["last_customer_activity_at"],
        "new_activity": bool(
            row["last_customer_activity_at"]
            and row["last_customer_activity_at"] > row["created_at"]
        ),
        "unread_messages": 0,
        "estimated_payable_inr": row["estimated_payable_inr"],
        "approved_amount_inr": row["approved_amount_inr"],
        "gross_estimate_inr": row["gross_estimate_inr"],
        "missing_documents": _parse_json(row["missing_documents_json"], []),
        "holder_first_name": snap.get("holder_first_name"),
        "city": snap.get("city"),
        "reg_no": vehicle.get("reg_no"),
        "make_model": vehicle.get("make_model"),
        "channel": row["channel"],
        "zero_dep_applied": bool(row["zero_dep_applied"]),
        "garage": _parse_json(row["garage_snapshot_json"], None),
        "claim_type_label": config.CLAIM_TYPE_LABELS.get(row["claim_type"], row["claim_type"]),
    }


def _friendly_date(value) -> str:
    try:
        return datetime.fromisoformat(str(value)[:19]).strftime("%d %b")
    except (TypeError, ValueError):
        return ""


def _deadline(claim: dict, days: int) -> str:
    anchor = claim.get("status_updated_at") or claim.get("created_at")
    try:
        return (datetime.fromisoformat(str(anchor)[:19]) + timedelta(days=days)).strftime("%d %b")
    except (TypeError, ValueError):
        return ""


def next_step(claim: dict) -> str:
    status = claim["status"]
    payable = int(claim.get("estimated_payable_inr") or 0)
    garage = (claim.get("garage") or {}).get("name")
    if status == "DOCS_PENDING":
        missing = claim.get("missing_documents") or []
        labels = [config.DOC_LABELS.get(d, d) for d in missing]
        text = ("We still need: " + ", ".join(labels)) if labels else "We still need a few documents"
        when = _deadline(claim, 15)
        return text + (f". Add them by {when} to keep your claim moving." if when else ".")
    if status in ("SUBMITTED", "MANUAL_REVIEW", "SENIOR_REVIEW", "REJECT_RECOMMENDED"):
        when = _deadline(claim, 2)
        return "A claims specialist is checking your claim." + (
            f" We'll update you by {when}." if when else " We'll update you as soon as there's news."
        )
    if status == "CUSTOMER_CONFIRMATION_PENDING":
        return (
            "Your payout is lower than the no-claim bonus you'd give up. Choose whether to go ahead "
            "or keep your bonus — we'll hold your claim until you decide."
        )
    if status in ("FAST_TRACK_APPROVED", "APPROVED"):
        text = f"Approved for ₹{payable:,}."
        if claim.get("claim_type") != "theft" and garage:
            text += f" Get your car repaired at {garage}."
        return text + " We'll settle the payment within 2 working days after the repair invoice."
    if status == "SETTLED":
        amount = claim.get("approved_amount_inr") or payable
        return f"Settled. ₹{amount:,} has been processed."
    if status == "REJECTED":
        return "This claim isn't covered. We've explained why below, and our team can talk it through with you."
    if status == "AUTO_CLOSED":
        return "This claim was closed because the documents didn't arrive in time. Contact us and we can reopen the conversation."
    if status == "WITHDRAWN":
        return "You withdrew this claim. No payout was made and your no-claim bonus is unaffected."
    return "We're processing your claim."


def document_url(storage_path) -> str | None:
    if not storage_path:
        return None
    rel = str(storage_path).replace("\\", "/")
    return "/uploads/" + quote(rel, safe="/")


def _plain_doc_list(codes) -> str:
    labels = []
    for code in codes or []:
        label = config.DOC_LABELS.get(code, code)
        labels.append(label[0].lower() + label[1:] if label else label)
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def notification_text(template: str, payload: dict | None = None) -> str:
    """Turn a stored notification into a plain sentence the customer can read."""
    payload = payload or {}
    if template == "ACK":
        return "We've got your claim"
    if template == "DOCS_MISSING":
        docs = _plain_doc_list(payload.get("missing_documents"))
        return f"We still need your {docs}" if docs else "We still need a few documents"
    if template == "APPROVED":
        return f"Approved: ₹{int(payload.get('amount_inr') or 0):,}"
    if template == "SETTLED":
        return f"Settled: ₹{int(payload.get('amount_inr') or 0):,} has been paid"
    if template == "REJECTED":
        note = str(payload.get("note") or "").strip()
        return f"Not covered: {note}" if note else "This claim isn't covered — contact us and we'll explain"
    if template == "NCB_ADVISORY":
        amount = int(payload.get("amount_inr") or 0)
        stake = int(payload.get("ncb_at_stake_inr") or 0)
        return (
            f"Your payout of ₹{amount:,} is lower than your ₹{stake:,} no-claim bonus — "
            "choose whether to go ahead"
        )
    if template == "REMINDER":
        docs = _plain_doc_list(payload.get("missing_documents"))
        return f"Reminder: we still need your {docs}" if docs else "Reminder: we still need your documents"
    if template == "STATUS_UPDATED":
        label = config.STATUS_LABELS.get(payload.get("status"), "a new stage")
        return f"Your claim moved to {label.lower()}"
    if template == "AUTO_CLOSED":
        return "Closed because we didn't receive the documents in time"
    if template == "RENEWAL_REMINDER_SET":
        return "We'll remind you to add zero-dep cover before your renewal"
    return "Your claim was updated"


CUSTOMER_STATUS_MAP = {"REJECT_RECOMMENDED": "MANUAL_REVIEW"}

# Only system-written, customer-facing audit notes are exposed. Ops notes on
# other events stay private.
CUSTOMER_VISIBLE_AUDIT_NOTES = {"CLAIM_WITHDRAWN"}

CUSTOMER_AUDIT_ACTIONS = {
    "CLAIM_FILED",
    "STATUS_CHANGED",
    "DOCUMENT_ADDED",
    "ESTIMATE_UPDATED",
    "MESSAGE_SENT",
    "CLAIM_WITHDRAWN",
    "REMINDER_SENT",
    "RENEWAL_REMINDER_SET",
    "RENEWAL_REMINDER_DISMISSED",
}

CUSTOMER_HIDDEN_FIELDS = (
    "flags",
    "bucket",
    "duplicate_of",
    "decision_rule",
    "decision_reason",
    "engine_version",
    "channel",
    "allowed_transitions",
    "queue_reason",
    "overdue",
    "open",
)


def customer_summary_view(item: dict) -> dict:
    data = dict(item)
    data["status"] = CUSTOMER_STATUS_MAP.get(data.get("status"), data.get("status"))
    for key in ("channel", "unread_messages", "new_activity", *CUSTOMER_HIDDEN_FIELDS):
        data.pop(key, None)
    return data


def customer_claim_view(claim: dict) -> dict:
    """Strip every ops-only field and note before a customer sees a claim."""
    original_status = claim.get("status")
    data = dict(claim)
    data["status"] = CUSTOMER_STATUS_MAP.get(original_status, original_status)
    for key in CUSTOMER_HIDDEN_FIELDS:
        data.pop(key, None)

    if data["status"] != original_status:
        data["next_step"] = next_step({**claim, "status": data["status"]})

    ncb = data.get("ncb")
    payout = data.get("payout") or {}
    if ncb:
        data["ncb"] = {
            **ncb,
            "advisory": bool(ncb.get("advisory")) and int(payout.get("gross_estimate_inr") or 0) > 0,
        }

    customer_notifications = [
        item for item in claim.get("notifications", []) if item.get("audience") == "customer"
    ]
    customer_notifications.sort(
        key=lambda item: (str(item.get("created_at") or ""), int(item.get("id") or 0)),
        reverse=True,
    )
    data["notifications"] = customer_notifications

    timeline = []
    for event in claim.get("audit", []):
        action = event.get("action")
        if action not in CUSTOMER_AUDIT_ACTIONS:
            continue
        to_status = event.get("to_status")
        from_status = event.get("from_status")
        timeline.append(
            {
                "id": event.get("id"),
                "action": action,
                "from_status": CUSTOMER_STATUS_MAP.get(from_status, from_status),
                "to_status": CUSTOMER_STATUS_MAP.get(to_status, to_status),
                "note": event.get("note") if action in CUSTOMER_VISIBLE_AUDIT_NOTES else None,
                "created_at": event.get("created_at"),
            }
        )
    data["audit"] = timeline

    rejection_reason = None
    if original_status == "REJECTED":
        for item in reversed(claim.get("notifications", [])):
            if item.get("template") == "REJECTED":
                rejection_reason = (item.get("payload") or {}).get("note") or None
                break
    data["rejection_reason"] = rejection_reason
    return data


def claim_detail(conn, claim_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    data = claim_summary(row)
    data["policy"] = _parse_json(row["policy_snapshot_json"], {})
    data["garage"] = _parse_json(row["garage_snapshot_json"], None)
    data["declarations"] = _parse_json(row["declarations_json"], {})
    data["payout"] = _parse_json(row["payout_json"], None)
    data["ncb"] = (
        engine.ncb_summary(data["policy"], data["payout"].get("estimated_payable_inr") or 0)
        if data["payout"]
        else None
    )
    data["missing_documents"] = _parse_json(row["missing_documents_json"], [])
    data["reminders_sent"] = row["reminders_sent"]
    data["last_reminder_at"] = row["last_reminder_at"]
    data["decision_rule"] = row["decision_rule"]
    data["decision_reason"] = row["decision_reason"]
    data["flags"] = _parse_json(row["flags_json"], [])
    data["bucket"] = triage.bucket_for(data)
    data["duplicate_of"] = triage.duplicate_claim_id(
        conn, row["policy_no"], row["incident_date"], claim_id
    )
    data["engine_version"] = row["engine_version"]
    data["documents"] = [
        {
            "doc_type": doc["doc_type"],
            "file_name": doc["file_name"],
            "mime": doc["mime"],
            "size": doc["size"],
            "uploaded_at": doc["uploaded_at"],
            "has_file": bool(doc["file_name"]),
            "url": document_url(doc["storage_path"]),
        }
        for doc in conn.execute(
            "SELECT * FROM claim_documents WHERE claim_id=? ORDER BY doc_type", (claim_id,)
        )
    ]
    data["estimates"] = [
        dict(est)
        for est in conn.execute(
            "SELECT item, part_type, amount_inr FROM claim_estimates WHERE claim_id=? ORDER BY sort_order, id",
            (claim_id,),
        )
    ]
    data["audit"] = [
        {
            "id": ev["id"],
            "actor": ev["actor"],
            "action": ev["action"],
            "from_status": ev["from_status"],
            "to_status": ev["to_status"],
            "note": ev["note"],
            "created_at": ev["created_at"],
        }
        for ev in conn.execute(
            "SELECT * FROM audit_events WHERE claim_id=? ORDER BY id", (claim_id,)
        )
    ]
    data["notifications"] = [
        {
            "id": n["id"],
            "template": n["template"],
            "audience": n["audience"],
            "payload": _parse_json(n["payload_json"], {}),
            "text": notification_text(n["template"], _parse_json(n["payload_json"], {})),
            "created_at": n["created_at"],
        }
        for n in conn.execute(
            "SELECT * FROM notifications WHERE claim_id=? ORDER BY id", (claim_id,)
        )
    ]
    data["next_step"] = next_step(data)
    data["allowed_transitions"] = [
        status
        for status in config.ALLOWED_TRANSITIONS.get(data["status"], [])
        if status != "WITHDRAWN"
    ]
    data["withdrawable"] = data["status"] in config.WITHDRAWABLE_STATUSES
    reminder = conn.execute(
        "SELECT * FROM renewal_reminders WHERE policy_no=? AND kind='ZERO_DEP'",
        (row["policy_no"],),
    ).fetchone()
    data["renewal_reminder"] = dict(reminder) if reminder else None
    data["customer_choice"] = row["customer_choice"]
    data["claim_type_label"] = config.CLAIM_TYPE_LABELS.get(data["claim_type"], data["claim_type"])
    return data


def add_audit(conn, claim_id, actor, action, from_status=None, to_status=None, note=None, created_at=None):
    conn.execute(
        "INSERT INTO audit_events (claim_id, actor, action, from_status, to_status, note, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (claim_id, actor, action, from_status, to_status, note, created_at or now_iso()),
    )


def add_notification(conn, claim_id, audience, template, payload=None, created_at=None):
    conn.execute(
        "INSERT INTO notifications (claim_id, audience, template, payload_json, created_at) VALUES (?,?,?,?,?)",
        (claim_id, audience, template, json.dumps(payload or {}), created_at or now_iso()),
    )


def validate_payload(payload: dict, require_garage: bool = True) -> dict:
    claim_type = str(payload.get("claim_type") or "").lower().strip()
    if claim_type not in config.CLAIM_TYPES:
        raise ValueError("Choose a valid claim type: accident, theft, flood or glass.")

    incident_date = str(payload.get("incident_date") or "")[:10]
    try:
        date.fromisoformat(incident_date)
    except ValueError as exc:
        raise ValueError("Incident date must be a real date (YYYY-MM-DD).") from exc

    reported_at = str(payload.get("reported_at") or now_iso())
    if reported_at[:10] < incident_date:
        raise ValueError("The report date cannot be before the incident date.")
    if incident_date > today_iso():
        raise ValueError("The incident date cannot be in the future.")

    declarations = dict(payload.get("declarations") or {})
    cause = str(declarations.get("cause") or "collision")
    if cause not in config.CAUSE_OPTIONS:
        raise ValueError("Choose a valid cause for the incident.")
    declarations["cause"] = cause
    for key in ("driver_had_valid_licence", "alcohol_involved", "commercial_use"):
        declarations[key] = bool(declarations.get(key, key == "driver_had_valid_licence"))

    required = engine.required_documents(claim_type)
    submitted_all = engine.normalise_documents(payload.get("documents_submitted") or [])
    # Ingress ignores documents that are not required for this claim type,
    # rather than rejecting the whole claim.
    submitted = [doc for doc in submitted_all if doc in required]

    estimate = normalise_estimate(payload.get("estimate") or [], claim_type)

    garage_id = payload.get("garage_id") or None
    custom_raw = payload.get("custom_garage")
    custom_garage = None
    if custom_raw:
        # A customer-provided garage wins over any network garage selection.
        garage_id = None
        name = str(custom_raw.get("name") or "").strip()
        if not name:
            raise ValueError("Enter the name of the garage repairing your car.")
        if len(name) > 120:
            raise ValueError("Garage name must be 120 characters or fewer.")
        phone = str(custom_raw.get("phone") or "").strip()
        if phone and (len(phone) > 20 or not re.fullmatch(r"[0-9+\s]+", phone)):
            raise ValueError("Enter a valid garage phone number (digits, spaces and + only).")
        address = str(custom_raw.get("address") or "").strip()
        if len(address) > 300:
            raise ValueError("Garage address must be 300 characters or fewer.")
        custom_garage = {"name": name, "address": address or None, "phone": phone or None}
    elif garage_id and not lookup_garage(garage_id):
        if require_garage:
            raise ValueError("That garage could not be found.")
        # Contract ingress is lenient: unknown garages are out-of-network, so
        # the claim still triages but R7 can never fast-track it.
        garage_id = None

    if require_garage and claim_type != "theft" and not garage_id and not custom_garage:
        raise ValueError("Choose a garage, or tell us where you plan to repair the car.")

    return {
        "claim_type": claim_type,
        "incident_date": incident_date,
        "reported_at": reported_at,
        "garage_id": garage_id,
        "custom_garage": custom_garage,
        "description": str(payload.get("description") or "").strip()[:2000],
        "declarations": declarations,
        "documents_submitted": submitted,
        "estimate": estimate,
    }


def normalise_estimate(lines, claim_type: str) -> list[dict]:
    out = []
    for line in lines or []:
        part_type = str(line.get("part_type") or "").lower().strip()
        if part_type not in config.PART_TYPES:
            raise ValueError(f"Unknown part type: {part_type or '(blank)'}.")
        if part_type == "total" and claim_type != "theft":
            raise ValueError("The 'total' part type is only used for theft claims.")
        if claim_type == "theft" and part_type != "total":
            raise ValueError("For theft claims, the estimate line must use the 'total' part type.")
        try:
            amount = int(line.get("amount_inr"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Every estimate line needs a whole-rupee amount.") from exc
        if amount <= 0:
            raise ValueError("Estimate amounts must be greater than zero.")
        item = str(line.get("item") or "").strip()[:120] or part_type.title()
        out.append({"item": item, "part_type": part_type, "amount_inr": amount})
    if len(out) > 40:
        raise ValueError("Keep the estimate to 40 lines or fewer.")
    return out


def evaluate_payload(conn, policy: dict, payload: dict, claim_id: str | None = None, require_garage: bool = True) -> dict:
    cleaned = validate_payload(payload, require_garage=require_garage)
    ev = engine.evaluate(conn, policy, {**cleaned, "claim_id": claim_id})
    return {"payload": cleaned, "evaluation": ev}


def status_for(evaluation: dict) -> str:
    if evaluation["invalid"]:
        return "REJECT_RECOMMENDED"
    if evaluation["missing_documents"]:
        return "DOCS_PENDING"
    return "SUBMITTED"


def persist_claim(conn, policy: dict, cleaned: dict, evaluation: dict, claim_id: str | None = None, channel: str = "customer") -> dict:
    claim_id = (claim_id or "").strip() or next_claim_id(conn)
    if len(claim_id) > 40:
        raise ValueError("Claim reference is too long.")
    claim_id = claim_id.upper()
    for table in ("notifications", "audit_events", "claim_documents", "claim_estimates"):
        conn.execute(f"DELETE FROM {table} WHERE claim_id=?", (claim_id,))
    conn.execute("DELETE FROM claims WHERE claim_id=?", (claim_id,))

    garage_snap = cleaned_garage_snapshot(cleaned)
    garage_network = bool(garage_snap.get("network")) if garage_snap else None
    ctx = triage.build_context(
        conn,
        policy,
        cleaned["claim_type"],
        cleaned["incident_date"],
        cleaned.get("reported_at"),
        evaluation,
        claim_id=claim_id,
        garage_network=garage_network,
    )
    decision = triage.decide(ctx)
    status = decision.status
    created = now_iso()
    payout = dict(evaluation["payout"])
    payout["estimated_payable_inr"] = decision.payout
    approved_amount = decision.payout if status == "FAST_TRACK_APPROVED" else None

    conn.execute(
        """INSERT INTO claims (claim_id, policy_no, claim_type, incident_date, reported_at, garage_id,
            description, declarations_json, status, status_updated_at, created_at, last_customer_activity_at,
            reminders_sent, last_reminder_at, approved_amount_inr, estimated_payable_inr, gross_estimate_inr,
            depreciation_inr, zero_dep_applied, decision_rule, decision_reason, flags_json,
            missing_documents_json, payout_json, policy_snapshot_json, garage_snapshot_json, channel, engine_version)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            claim_id,
            policy["policy_no"],
            cleaned["claim_type"],
            cleaned["incident_date"],
            cleaned["reported_at"],
            cleaned.get("garage_id"),
            cleaned.get("description"),
            json.dumps(cleaned["declarations"]),
            status,
            created,
            created,
            created,
            0,
            None,
            approved_amount,
            payout["estimated_payable_inr"],
            payout["gross_estimate_inr"],
            payout["depreciation_inr"],
            1 if payout["zero_dep_applied"] else 0,
            decision.rule,
            decision.reason,
            json.dumps(decision.flags),
            json.dumps(ctx.missing),
            json.dumps(payout),
            json.dumps(policy_snapshot(policy)),
            json.dumps(garage_snap) if garage_snap else None,
            channel,
            config.ENGINE_VERSION,
        ),
    )

    for doc in cleaned["documents_submitted"]:
        conn.execute(
            "INSERT INTO claim_documents (claim_id, doc_type, uploaded_at) VALUES (?,?,?)",
            (claim_id, doc, created),
        )
    for index, line in enumerate(cleaned["estimate"]):
        conn.execute(
            "INSERT INTO claim_estimates (claim_id, item, part_type, amount_inr, sort_order)"
            " VALUES (?,?,?,?,?)",
            (claim_id, line["item"], line["part_type"], line["amount_inr"], index),
        )

    add_notification(conn, claim_id, "customer", "ACK")
    if status == "DOCS_PENDING":
        add_notification(
            conn,
            claim_id,
            "customer",
            "DOCS_MISSING",
            {"missing_documents": ctx.missing},
        )
    elif status == "FAST_TRACK_APPROVED":
        add_notification(
            conn,
            claim_id,
            "customer",
            "APPROVED",
            {"amount_inr": decision.payout},
        )
    elif status == "CUSTOMER_CONFIRMATION_PENDING":
        add_notification(
            conn,
            claim_id,
            "customer",
            "NCB_ADVISORY",
            {
                "amount_inr": decision.payout,
                "ncb_at_stake_inr": evaluation["ncb"]["at_stake_inr"],
            },
        )

    add_audit(
        conn,
        claim_id,
        "customer" if channel == "customer" else "api",
        "CLAIM_FILED",
        None,
        status,
        decision.reason,
    )
    return claim_detail(conn, claim_id)


def recompute_claim(conn, claim_id: str, actor: str = "system", force: bool = False) -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    if row["status"] in config.TERMINAL_STATUSES:
        return claim_detail(conn, claim_id)

    policy = _parse_json(row["policy_snapshot_json"], {})
    estimates = [
        dict(est)
        for est in conn.execute(
            "SELECT item, part_type, amount_inr FROM claim_estimates WHERE claim_id=? ORDER BY sort_order, id",
            (claim_id,),
        )
    ]
    docs = [
        doc["doc_type"]
        for doc in conn.execute("SELECT doc_type FROM claim_documents WHERE claim_id=?", (claim_id,))
    ]
    evaluation = engine.evaluate(
        conn,
        policy,
        {
            "claim_type": row["claim_type"],
            "incident_date": row["incident_date"],
            "declarations": _parse_json(row["declarations_json"], {}),
            "documents_submitted": docs,
            "estimate": estimates,
            "claim_id": claim_id,
        },
    )

    garage = _parse_json(row["garage_snapshot_json"], None)
    garage_network = bool(garage.get("network")) if garage else None
    ctx = triage.build_context(
        conn,
        policy,
        row["claim_type"],
        row["incident_date"],
        row["reported_at"],
        evaluation,
        claim_id=claim_id,
        garage_network=garage_network,
    )
    decision = triage.decide(ctx, bypass_ncb=(row["customer_choice"] == "PROCEED"))

    old_status = row["status"]
    auto_triage = force or old_status in ("SUBMITTED", "DOCS_PENDING")
    new_status = decision.status if auto_triage else old_status
    new_rule = decision.rule if auto_triage else row["decision_rule"]
    new_reason = decision.reason if auto_triage else row["decision_reason"]

    payout = dict(evaluation["payout"])
    payout["estimated_payable_inr"] = decision.payout
    updated = now_iso()
    approved_amount = (
        decision.payout
        if new_status == "FAST_TRACK_APPROVED" and old_status != "FAST_TRACK_APPROVED"
        else None
    )
    conn.execute(
        """UPDATE claims SET status=?, status_updated_at=?, approved_amount_inr=COALESCE(?, approved_amount_inr),
           estimated_payable_inr=?, gross_estimate_inr=?, depreciation_inr=?, zero_dep_applied=?,
           missing_documents_json=?, payout_json=?, flags_json=?, decision_rule=?, decision_reason=?
           WHERE claim_id=?""",
        (
            new_status,
            updated if new_status != old_status else row["status_updated_at"],
            approved_amount,
            payout["estimated_payable_inr"],
            payout["gross_estimate_inr"],
            payout["depreciation_inr"],
            1 if payout["zero_dep_applied"] else 0,
            json.dumps(ctx.missing),
            json.dumps(payout),
            json.dumps(decision.flags),
            new_rule,
            new_reason,
            claim_id,
        ),
    )
    if new_status != old_status:
        if old_status == "DOCS_PENDING" and new_status != "DOCS_PENDING":
            note = f"R3 cleared → re-triaged → {decision.rule}"
        elif force:
            note = f"Customer chose to go ahead → re-triaged → {decision.rule}"
        else:
            note = f"Re-triaged → {decision.rule}"
        add_audit(conn, claim_id, actor, "STATUS_CHANGED", old_status, new_status, note)
        if new_status == "FAST_TRACK_APPROVED":
            add_notification(conn, claim_id, "customer", "APPROVED", {"amount_inr": decision.payout})
        elif new_status == "CUSTOMER_CONFIRMATION_PENDING":
            add_notification(
                conn,
                claim_id,
                "customer",
                "NCB_ADVISORY",
                {
                    "amount_inr": decision.payout,
                    "ncb_at_stake_inr": evaluation["ncb"]["at_stake_inr"],
                },
            )
        elif new_status == "DOCS_PENDING":
            add_notification(
                conn,
                claim_id,
                "customer",
                "DOCS_MISSING",
                {"missing_documents": ctx.missing},
            )
    return claim_detail(conn, claim_id)


def declare_document(conn, claim_id: str, doc_type: str, actor: str = "customer", file_meta: dict | None = None) -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    if row["status"] in config.TERMINAL_STATUSES:
        raise ValueError("This claim is closed; documents can no longer be added.")
    doc_type = str(doc_type or "").strip().upper()
    if doc_type not in engine.required_documents(row["claim_type"]):
        raise ValueError("That document is not required for this claim type.")

    meta = file_meta or {}
    conn.execute(
        """INSERT INTO claim_documents (claim_id, doc_type, file_name, mime, size, storage_path, uploaded_at)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(claim_id, doc_type) DO UPDATE SET
             file_name=COALESCE(excluded.file_name, claim_documents.file_name),
             mime=COALESCE(excluded.mime, claim_documents.mime),
             size=COALESCE(NULLIF(excluded.size,0), claim_documents.size),
             storage_path=COALESCE(excluded.storage_path, claim_documents.storage_path),
             uploaded_at=excluded.uploaded_at""",
        (
            claim_id,
            doc_type,
            meta.get("file_name"),
            meta.get("mime"),
            int(meta.get("size") or 0),
            meta.get("storage_path"),
            now_iso(),
        ),
    )
    add_audit(
        conn,
        claim_id,
        actor,
        "DOCUMENT_ADDED",
        row["status"],
        row["status"],
        f"{doc_type} added" + (f" ({meta.get('file_name')})" if meta.get("file_name") else ""),
    )
    conn.execute(
        "UPDATE claims SET last_customer_activity_at=? WHERE claim_id=?",
        (now_iso(), claim_id),
    )
    return recompute_claim(conn, claim_id, actor)


def set_estimate(conn, claim_id: str, lines, actor: str = "customer") -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    if row["status"] in config.TERMINAL_STATUSES:
        raise ValueError("This claim is closed; the estimate can no longer change.")
    if actor == "customer" and row["status"] in config.APPROVED_STATUSES:
        raise ValueError("This claim has already been approved, so the estimate can't change now.")
    cleaned = normalise_estimate(lines, row["claim_type"])
    conn.execute("DELETE FROM claim_estimates WHERE claim_id=?", (claim_id,))
    for index, line in enumerate(cleaned):
        conn.execute(
            "INSERT INTO claim_estimates (claim_id, item, part_type, amount_inr, sort_order)"
            " VALUES (?,?,?,?,?)",
            (claim_id, line["item"], line["part_type"], line["amount_inr"], index),
        )
    if cleaned and row["claim_type"] != "theft":
        conn.execute(
            """INSERT INTO claim_documents (claim_id, doc_type, file_name, mime, size, uploaded_at)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(claim_id, doc_type) DO UPDATE SET uploaded_at=excluded.uploaded_at""",
            (claim_id, "REPAIR_ESTIMATE", "Repair estimate (line items)", None, 0, now_iso()),
        )
    add_audit(
        conn,
        claim_id,
        actor,
        "ESTIMATE_UPDATED",
        row["status"],
        row["status"],
        f"{len(cleaned)} line(s), ₹{sum(l['amount_inr'] for l in cleaned):,}",
    )
    if actor == "customer":
        conn.execute(
            "UPDATE claims SET last_customer_activity_at=? WHERE claim_id=?",
            (now_iso(), claim_id),
        )
    return recompute_claim(conn, claim_id, actor)


def update_status(conn, claim_id: str, new_status: str, note: str | None = None, approved_amount_inr: int | None = None, actor: str = "ops") -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    new_status = str(new_status or "").upper()
    if new_status not in config.STATUSES:
        raise ValueError("Unknown claim status.")
    if new_status == "WITHDRAWN":
        raise ValueError("Withdrawal is customer-initiated and cannot be set by ops.")
    allowed = config.ALLOWED_TRANSITIONS.get(row["status"], [])
    if new_status not in allowed:
        raise ValueError(
            f"Cannot move a claim from {config.STATUS_LABELS.get(row['status'], row['status'])} "
            f"to {config.STATUS_LABELS.get(new_status, new_status)}."
        )
    note_text = str(note or "").strip()
    if new_status == "REJECTED" and not note_text:
        raise ValueError("Add a reason for the rejection; the customer will see it.")
    updated = now_iso()
    estimated = int(row["estimated_payable_inr"] or 0)
    amount = approved_amount_inr
    if new_status in ("APPROVED", "FAST_TRACK_APPROVED", "SETTLED"):
        if amount is None:
            if new_status == "SETTLED":
                amount = row["approved_amount_inr"] if row["approved_amount_inr"] is not None else estimated
            else:
                amount = estimated
        amount = int(amount)
        if amount < 0:
            raise ValueError("The amount can't be negative.")
        if amount > estimated:
            raise ValueError(
                f"The amount can't be more than the estimated payout of ₹{estimated:,}."
            )
    conn.execute(
        "UPDATE claims SET status=?, status_updated_at=?, approved_amount_inr=? WHERE claim_id=?",
        (new_status, updated, amount, claim_id),
    )
    add_audit(conn, claim_id, actor, "STATUS_CHANGED", row["status"], new_status, note)

    if new_status in ("APPROVED", "FAST_TRACK_APPROVED"):
        add_notification(conn, claim_id, "customer", "APPROVED", {"amount_inr": amount})
    elif new_status == "REJECTED":
        add_notification(conn, claim_id, "customer", "REJECTED", {"note": note or ""})
    elif new_status == "SETTLED":
        add_notification(conn, claim_id, "customer", "SETTLED", {"amount_inr": amount or row["estimated_payable_inr"]})
    elif new_status == "AUTO_CLOSED":
        add_notification(conn, claim_id, "customer", "AUTO_CLOSED", {})
    elif new_status not in ("REJECT_RECOMMENDED",):
        add_notification(conn, claim_id, "customer", "STATUS_UPDATED", {"status": new_status})
    return claim_detail(conn, claim_id)


def nudge_customer(conn, claim_id: str, actor: str = "ops") -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    if row["status"] != "DOCS_PENDING":
        raise ValueError("Reminders are only available while documents are pending.")
    sent = int(row["reminders_sent"] or 0) + 1
    if sent > 3:
        raise ValueError("Three reminders have already been sent; auto-close is next.")
    created = now_iso()
    conn.execute(
        "UPDATE claims SET reminders_sent=?, last_reminder_at=? WHERE claim_id=?",
        (sent, created, claim_id),
    )
    add_notification(
        conn,
        claim_id,
        "customer",
        "REMINDER",
        {
            "reminders_sent": sent,
            "missing_documents": _parse_json(row["missing_documents_json"], []),
        },
        created_at=created,
    )
    add_audit(
        conn,
        claim_id,
        actor,
        "REMINDER_SENT",
        row["status"],
        row["status"],
        f"Ops nudged the customer for missing documents (reminder {sent}).",
        created_at=created,
    )
    return claim_detail(conn, claim_id)


def withdraw_claim(conn, claim_id: str, actor: str = "customer") -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    if row["status"] not in config.WITHDRAWABLE_STATUSES:
        raise ValueError("This claim can no longer be withdrawn.")
    policy = _parse_json(row["policy_snapshot_json"], {})
    payable = int(row["estimated_payable_inr"] or 0)
    ncb = engine.ncb_summary(policy, payable)
    updated = now_iso()
    conn.execute(
        "UPDATE claims SET status=?, status_updated_at=?, last_customer_activity_at=? WHERE claim_id=?",
        ("WITHDRAWN", updated, updated, claim_id),
    )
    note = (
        f"Customer withdrew the claim. Payout forgone ₹{payable:,}; "
        f"no-claim bonus preserved ₹{ncb['at_stake_inr']:,}."
    )
    add_audit(conn, claim_id, actor, "CLAIM_WITHDRAWN", row["status"], "WITHDRAWN", note)
    return claim_detail(conn, claim_id)


def customer_decision(conn, claim_id: str, choice: str, actor: str = "customer") -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    if row["status"] != "CUSTOMER_CONFIRMATION_PENDING":
        raise ValueError("This claim isn't waiting on a decision.")
    choice = str(choice or "").upper()
    if choice not in ("PROCEED", "KEEP_BONUS"):
        raise ValueError("Choose whether to go ahead or keep your no-claim bonus.")
    updated = now_iso()

    if choice == "KEEP_BONUS":
        policy = _parse_json(row["policy_snapshot_json"], {})
        payable = int(row["estimated_payable_inr"] or 0)
        ncb = engine.ncb_summary(policy, payable)
        conn.execute(
            "UPDATE claims SET status=?, status_updated_at=?, last_customer_activity_at=? WHERE claim_id=?",
            ("WITHDRAWN", updated, updated, claim_id),
        )
        add_audit(
            conn,
            claim_id,
            actor,
            "CLAIM_WITHDRAWN",
            row["status"],
            "WITHDRAWN",
            f"Customer kept the no-claim bonus of ₹{ncb['at_stake_inr']:,} and withdrew the claim.",
            created_at=updated,
        )
        return claim_detail(conn, claim_id)

    conn.execute(
        "UPDATE claims SET customer_choice=?, last_customer_activity_at=? WHERE claim_id=?",
        ("PROCEED", updated, claim_id),
    )
    return recompute_claim(conn, claim_id, actor=actor, force=True)


def list_messages(conn, claim_id: str, side: str) -> list[dict]:
    column = "read_by_ops_at" if side == "ops" else "read_by_customer_at"
    other = "customer" if side == "ops" else "ops"
    conn.execute(
        f"UPDATE claim_messages SET {column}=? WHERE claim_id=? AND sender=? AND {column} IS NULL",
        (now_iso(), claim_id, other),
    )
    rows = conn.execute(
        "SELECT * FROM claim_messages WHERE claim_id=? ORDER BY id", (claim_id,)
    ).fetchall()
    return [
        {
            "id": row["id"],
            "claim_id": row["claim_id"],
            "sender": row["sender"],
            "body": row["body"],
            "created_at": row["created_at"],
            "read_by_ops_at": row["read_by_ops_at"],
            "read_by_customer_at": row["read_by_customer_at"],
        }
        for row in rows
    ]


def add_message(conn, claim_id: str, sender: str, body: str) -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    text = str(body or "").strip()
    if not text:
        raise ValueError("Write a message before sending.")
    if len(text) > 2000:
        raise ValueError("Keep messages to 2,000 characters or fewer.")
    created = now_iso()
    cursor = conn.execute(
        "INSERT INTO claim_messages (claim_id, sender, body, created_at) VALUES (?,?,?,?)",
        (claim_id, sender, text, created),
    )
    if sender == "customer":
        conn.execute(
            "UPDATE claims SET last_customer_activity_at=? WHERE claim_id=?",
            (created, claim_id),
        )
    add_audit(conn, claim_id, sender, "MESSAGE_SENT", row["status"], row["status"], text[:500])
    return {
        "id": cursor.lastrowid,
        "claim_id": claim_id,
        "sender": sender,
        "body": text,
        "created_at": created,
        "read_by_ops_at": None,
        "read_by_customer_at": None,
    }


def set_renewal_reminder(conn, claim_id: str, opt_in: bool, actor: str = "customer") -> dict | None:
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        return None
    policy = _parse_json(row["policy_snapshot_json"], {})
    due_date = policy.get("end_date")
    existing = conn.execute(
        "SELECT * FROM renewal_reminders WHERE policy_no=? AND kind='ZERO_DEP'",
        (row["policy_no"],),
    ).fetchone()
    created = now_iso()

    if opt_in:
        was_active = bool(existing and existing["status"] == "ACTIVE")
        if existing:
            conn.execute(
                "UPDATE renewal_reminders SET status='ACTIVE', source_claim_id=?, due_date=?, created_at=?"
                " WHERE id=?",
                (claim_id, due_date, created, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO renewal_reminders (policy_no, kind, source_claim_id, due_date, status, created_at)"
                " VALUES (?,?,?,?,?,?)",
                (row["policy_no"], "ZERO_DEP", claim_id, due_date, "ACTIVE", created),
            )
        if not was_active:
            add_notification(
                conn,
                claim_id,
                "customer",
                "RENEWAL_REMINDER_SET",
                {"due_date": due_date, "kind": "ZERO_DEP"},
            )
            add_audit(
                conn,
                claim_id,
                actor,
                "RENEWAL_REMINDER_SET",
                row["status"],
                row["status"],
                f"Zero-dep renewal reminder set for the policy ending {due_date}.",
            )
    elif existing and existing["status"] == "ACTIVE":
        conn.execute(
            "UPDATE renewal_reminders SET status='DISMISSED' WHERE id=?", (existing["id"],)
        )
        add_audit(
            conn,
            claim_id,
            actor,
            "RENEWAL_REMINDER_DISMISSED",
            row["status"],
            row["status"],
            "Zero-dep renewal reminder dismissed.",
        )

    updated = conn.execute(
        "SELECT * FROM renewal_reminders WHERE policy_no=? AND kind='ZERO_DEP'",
        (row["policy_no"],),
    ).fetchone()
    return {
        "opted_in": bool(updated and updated["status"] == "ACTIVE"),
        "reminder": dict(updated) if updated else None,
    }


def list_renewal_reminders(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM renewal_reminders WHERE status='ACTIVE' ORDER BY due_date, policy_no"
    ).fetchall()
    out = []
    for row in rows:
        snap_row = conn.execute(
            "SELECT policy_snapshot_json FROM claims WHERE policy_no=?"
            " ORDER BY created_at DESC LIMIT 1",
            (row["policy_no"],),
        ).fetchone()
        snap = _parse_json(snap_row["policy_snapshot_json"], {}) if snap_row else {}
        out.append(
            {
                "id": row["id"],
                "policy_no": row["policy_no"],
                "kind": row["kind"],
                "source_claim_id": row["source_claim_id"],
                "due_date": row["due_date"],
                "status": row["status"],
                "created_at": row["created_at"],
                "holder_first_name": snap.get("holder_first_name"),
                "make_model": (snap.get("vehicle") or {}).get("make_model"),
            }
        )
    return out


def list_customer_claims(conn, policy_no: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM claims WHERE policy_no=? ORDER BY created_at DESC", (policy_no,)
    ).fetchall()
    return [customer_summary_view(claim_summary(row)) for row in rows]


def _days_late(item: dict) -> int:
    try:
        incident = date.fromisoformat(str(item["incident_date"])[:10])
        reported = date.fromisoformat(str(item["reported_at"])[:10])
    except (TypeError, ValueError):
        return 0
    return max(0, (reported - incident).days)


def _hours_since(value) -> float | None:
    try:
        anchor = datetime.fromisoformat(str(value)[:19])
    except (TypeError, ValueError):
        return None
    return max(0.0, (datetime.now() - anchor).total_seconds() / 3600)


def queue_reason(item: dict) -> str:
    status = item["status"]
    if status in config.TERMINAL_STATUSES:
        return ""
    if status == "DOCS_PENDING":
        count = len(item.get("missing_documents") or [])
        return f"Waiting on {count} document" + ("" if count == 1 else "s")
    if status == "CUSTOMER_CONFIRMATION_PENDING":
        return "Waiting on the customer's decision"
    if status in ("FAST_TRACK_APPROVED", "APPROVED"):
        return "Approved — ready to settle"
    if status == "REJECT_RECOMMENDED":
        return "Coverage concern — confirm the decision"
    flags = set(item.get("flags") or [])
    days = _days_late(item)
    if "LATE_INTIMATION" in flags and days > 0:
        return f"Reported {days} days late"
    if "DUPLICATE_SUSPECTED" in flags:
        return "Possible duplicate claim"
    if "TOTAL_LOSS_CANDIDATE" in flags:
        return "Possible total loss"
    if "HIGH_VALUE" in flags:
        return "High-value payout needs sign-off"
    if "EARLY_CLAIM" in flags:
        return "Claim came soon after cover started"
    return "Ready for a decision"


def is_overdue(item: dict) -> bool:
    status = item["status"]
    if status == "DOCS_PENDING":
        hours = _hours_since(item.get("last_reminder_at") or item.get("status_updated_at"))
        return hours is not None and hours >= 72
    if status in ("MANUAL_REVIEW", "SENIOR_REVIEW", "SUBMITTED"):
        hours = _hours_since(item.get("status_updated_at"))
        return hours is not None and hours >= 48
    if status == "CUSTOMER_CONFIRMATION_PENDING":
        hours = _hours_since(item.get("status_updated_at"))
        return hours is not None and hours >= 24 * 7
    return False


def ops_summaries(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM claims ORDER BY created_at DESC").fetchall()
    unread = {
        row["claim_id"]: int(row["c"])
        for row in conn.execute(
            "SELECT claim_id, COUNT(*) AS c FROM claim_messages"
            " WHERE sender='customer' AND read_by_ops_at IS NULL GROUP BY claim_id"
        )
    }
    items = []
    for row in rows:
        item = claim_summary(row)
        item["flags"] = _parse_json(row["flags_json"], [])
        item["bucket"] = triage.bucket_for(item)
        item["duplicate_of"] = triage.duplicate_claim_id(
            conn, row["policy_no"], row["incident_date"], row["claim_id"]
        )
        item["unread_messages"] = unread.get(item["claim_id"], 0)
        item["open"] = item["status"] not in config.TERMINAL_STATUSES
        item["queue_reason"] = queue_reason(item)
        item["overdue"] = is_overdue(item)
        items.append(item)
    return items


def ops_bucket_counts(summaries: list[dict]) -> dict:
    counts = triage.bucket_counts(summaries)
    counts["OPEN"] = sum(1 for item in summaries if item.get("open"))
    counts["OVERDUE"] = sum(1 for item in summaries if item.get("overdue"))
    return counts


def filter_claims(summaries: list[dict], *, bucket=None, status=None, claim_type=None, city=None, garage_id=None, q=None, sort="newest") -> list[dict]:
    items = summaries
    if bucket == "OPEN":
        items = [c for c in items if c.get("open")]
    elif bucket and bucket != "ALL":
        items = [c for c in items if c.get("bucket") == bucket]
    if status and status != "ALL":
        items = [c for c in items if c["status"] == status]
    if claim_type and claim_type != "ALL":
        items = [c for c in items if c["claim_type"] == claim_type]
    if city and city != "ALL":
        items = [c for c in items if (c.get("city") or "").lower() == city.lower()]
    if garage_id and garage_id != "ALL":
        items = [c for c in items if c.get("garage_id") == garage_id]
    if q:
        needle = str(q).lower().strip()
        items = [
            c
            for c in items
            if needle in " ".join(
                str(c.get(k) or "")
                for k in ("claim_id", "policy_no", "reg_no", "holder_first_name", "make_model", "description")
            ).lower()
        ]
    if sort == "oldest":
        items = sorted(items, key=lambda c: c["created_at"])
    elif sort == "overdue":
        items = sorted(
            items,
            key=lambda c: (0 if c.get("overdue") else 1, c["status_updated_at"]),
        )
    elif sort == "payout_desc":
        items = sorted(items, key=lambda c: c.get("estimated_payable_inr") or 0, reverse=True)
    elif sort == "payout_asc":
        items = sorted(items, key=lambda c: c.get("estimated_payable_inr") or 0)
    elif sort == "sla":
        items = sorted(items, key=lambda c: c["status_updated_at"])
    elif sort == "activity":
        items = sorted(
            items,
            key=lambda c: c.get("last_customer_activity_at") or c["created_at"],
            reverse=True,
        )
    else:
        items = sorted(items, key=lambda c: c["created_at"], reverse=True)
    return items


def ops_counts(summaries: list[dict]) -> dict:
    counts = {"ALL": len(summaries)}
    for status in config.STATUSES:
        counts[status] = sum(1 for c in summaries if c["status"] == status)
    return counts


# ---------------------------------------------------------------- invalid intakes


def create_invalid_intake(conn, policy: dict, cleaned: dict, evaluation: dict) -> dict:
    reasons = evaluation["coverage"]["reasons"] or ["The policy does not cover this claim."]
    if not evaluation["coverage"]["active_on_incident"]:
        code = "POLICY_INACTIVE"
    elif evaluation["coverage"]["exclusions"]:
        code = "EXCLUSION"
    else:
        code = "NOT_ELIGIBLE"
    reason_text = " ".join(reasons)
    cutoff = (datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    existing = conn.execute(
        """SELECT * FROM invalid_intakes
           WHERE policy_no=? AND incident_date=? AND reason_code=? AND created_at>=?
           ORDER BY created_at DESC LIMIT 1""",
        (policy["policy_no"], cleaned["incident_date"], code, cutoff),
    ).fetchone()
    if existing:
        return intake_detail(conn, existing["intake_id"])

    intake_id = "IN-" + uuid.uuid4().hex[:6].upper()
    payload = {
        "claim_type": cleaned["claim_type"],
        "incident_date": cleaned["incident_date"],
        "description": cleaned["description"],
        "declarations": cleaned["declarations"],
        "documents_submitted": cleaned["documents_submitted"],
        "estimate": cleaned["estimate"],
        "garage_id": cleaned.get("garage_id"),
        "custom_garage": cleaned.get("custom_garage"),
        "policy": policy_snapshot(policy),
        "garage": cleaned_garage_snapshot(cleaned),
    }
    conn.execute(
        """INSERT INTO invalid_intakes (intake_id, policy_no, reg_no, claim_type, incident_date, reported_at,
            declarations_json, garage_id, description, reason_code, reason_text, payload_json, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            intake_id,
            policy["policy_no"],
            policy["reg_no"],
            cleaned["claim_type"],
            cleaned["incident_date"],
            cleaned["reported_at"],
            json.dumps(cleaned["declarations"]),
            cleaned.get("garage_id"),
            cleaned["description"],
            code,
            reason_text,
            json.dumps(payload),
            now_iso(),
        ),
    )
    return intake_detail(conn, intake_id)


def intake_detail(conn, intake_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM invalid_intakes WHERE intake_id=?", (intake_id,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["declarations"] = _parse_json(row["declarations_json"], {})
    data["payload"] = _parse_json(row["payload_json"], {})
    data["claim_type_label"] = config.CLAIM_TYPE_LABELS.get(row["claim_type"], row["claim_type"])
    return data


def list_intakes(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM invalid_intakes ORDER BY created_at DESC").fetchall()
    return [intake_detail(conn, row["intake_id"]) for row in rows]


def update_intake(conn, intake_id: str, ops_state: str, ops_note: str | None) -> dict | None:
    if ops_state not in ("NEW", "REVIEWED", "CLOSED_FOR_RECORD"):
        raise ValueError("Unknown intake state.")
    conn.execute(
        "UPDATE invalid_intakes SET ops_state=?, ops_note=? WHERE intake_id=?",
        (ops_state, ops_note, intake_id),
    )
    return intake_detail(conn, intake_id)
