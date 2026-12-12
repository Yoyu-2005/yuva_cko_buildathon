"""Phase 2 SLA job: S1 reminders, S2 auto-close, S3 breach alerts.

The job never reads the wall clock for its comparisons; it uses the `now`
provided to the endpoint. A missing `now` falls back to server time.
"""

from datetime import datetime, timedelta

from . import services


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1]
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.replace(tzinfo=None)
    return parsed


def parse_now(value) -> datetime:
    if value in (None, ""):
        return datetime.now().replace(microsecond=0)
    if isinstance(value, datetime):
        return value.replace(tzinfo=None, microsecond=0)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1]
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("Use an ISO timestamp like 2026-12-12T18:00:00.") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.replace(tzinfo=None)
    return parsed.replace(microsecond=0)


def run_sla(conn, now_value=None) -> dict:
    now = parse_now(now_value)
    now_text = now.strftime("%Y-%m-%dT%H:%M:%S")
    actions = []

    rows = conn.execute("SELECT * FROM claims ORDER BY claim_id").fetchall()
    for row in rows:
        status = row["status"]

        if status == "DOCS_PENDING":
            reminders = int(row["reminders_sent"] or 0)
            anchor = _parse_dt(row["last_reminder_at"] or row["status_updated_at"] or row["created_at"])
            if anchor and reminders < 3 and now - anchor >= timedelta(hours=72):
                sent = reminders + 1
                services.add_notification(
                    conn,
                    row["claim_id"],
                    "customer",
                    "REMINDER",
                    {"reminders_sent": sent, "missing_documents": services._parse_json(row["missing_documents_json"], [])},
                    created_at=now_text,
                )
                conn.execute(
                    "UPDATE claims SET reminders_sent=?, last_reminder_at=? WHERE claim_id=?",
                    (sent, now_text, row["claim_id"]),
                )
                services.add_audit(
                    conn,
                    row["claim_id"],
                    "system",
                    "REMINDER_SENT",
                    status,
                    status,
                    f"Reminder {sent} of 3 sent for missing documents.",
                    created_at=now_text,
                )
                actions.append({"claim_id": row["claim_id"], "action": "REMINDER_SENT"})
                continue

            anchor = _parse_dt(row["status_updated_at"] or row["created_at"])
            if reminders >= 3 and anchor and now - anchor >= timedelta(days=15):
                conn.execute(
                    "UPDATE claims SET status=?, status_updated_at=? WHERE claim_id=?",
                    ("AUTO_CLOSED", now_text, row["claim_id"]),
                )
                services.add_notification(
                    conn,
                    row["claim_id"],
                    "customer",
                    "AUTO_CLOSED",
                    {"reason": "Documents were not received after three reminders."},
                    created_at=now_text,
                )
                services.add_audit(
                    conn,
                    row["claim_id"],
                    "system",
                    "STATUS_CHANGED",
                    status,
                    "AUTO_CLOSED",
                    "Auto-closed after three reminders and 15 days without documents.",
                    created_at=now_text,
                )
                actions.append({"claim_id": row["claim_id"], "action": "AUTO_CLOSED"})

        elif status in ("MANUAL_REVIEW", "SENIOR_REVIEW"):
            anchor = _parse_dt(row["status_updated_at"] or row["created_at"])
            if anchor and now - anchor > timedelta(hours=48):
                services.add_notification(
                    conn,
                    row["claim_id"],
                    "ops",
                    "SLA_BREACH",
                    {
                        "status": status,
                        "status_updated_at": row["status_updated_at"],
                        "hours_open": round((now - anchor).total_seconds() / 3600, 1),
                    },
                    created_at=now_text,
                )
                services.add_audit(
                    conn,
                    row["claim_id"],
                    "system",
                    "SLA_BREACH",
                    status,
                    status,
                    "Review has been open for more than 48 hours.",
                    created_at=now_text,
                )
                actions.append({"claim_id": row["claim_id"], "action": "SLA_BREACH"})

    return {"actions": actions}
