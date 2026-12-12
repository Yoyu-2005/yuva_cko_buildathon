"""Deterministic Phase 2 triage rules.

No LLM calls. The same context always produces the same decision, so every
claim can be explained from its stored payload and policy snapshot.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from . import config

APPROVED_SQL = "(" + ",".join("?" for _ in config.APPROVED_STATUSES) + ")"

EARLY_CLAIM_DAYS = 15
LATE_INTIMATION_DAYS = 7
DUPLICATE_WINDOW_DAYS = 3
TOTAL_LOSS_RATIO = Decimal("0.75")
HIGH_VALUE_INR = 100_000
FAST_TRACK_MAX_INR = 25_000

B2_FLAGS = {
    "EARLY_CLAIM",
    "LATE_INTIMATION",
    "DUPLICATE_SUSPECTED",
    "TOTAL_LOSS_CANDIDATE",
    "HIGH_VALUE",
    "ZERO_DEP_EXHAUSTED",
}

BUCKET_LABELS = {
    "A": "Likely fine",
    "B": "Needs decision",
    "C": "Needs verification",
    "DOCS": "Chasing docs",
    "CLOSED": "Closed",
}

BUCKET_DESCRIPTIONS = {
    "A": "Low-touch claims that look routine or are already approved.",
    "B": "Claims that need an ops decision.",
    "C": "Claims worth checking before a decision.",
    "DOCS": "Claims waiting on the customer to send documents.",
    "CLOSED": "Settled, rejected, closed or withdrawn claims.",
}

FLAG_LABELS = {
    "EARLY_CLAIM": "Incident within 15 days of the policy start.",
    "LATE_INTIMATION": "Reported more than 7 days after the incident.",
    "DUPLICATE_SUSPECTED": "Another claim on this policy is within 3 days.",
    "TOTAL_LOSS_CANDIDATE": "Repair estimate is above 75% of the IDV.",
    "HIGH_VALUE": "Payout is above ₹1,00,000.",
    "ZERO_DEP_EXHAUSTED": "The zero-dep add-on is already used twice this policy year.",
    "NCB_ADVISORY": "Payout is lower than the no-claim bonus at stake.",
    "POLICY_INACTIVE": "The policy was not active on the incident date.",
    "EXCLUSION": "The reported cause or driver details are outside cover.",
}


@dataclass
class ClaimContext:
    claim_id: str
    policy: dict
    claim_type: str
    incident_date: str
    reported_date: str
    policy_active: bool
    exclusions: list[str]
    missing: list[str]
    payout: int
    gross: int
    ncb_stake: int
    garage_network: bool | None
    approved_count: int
    zero_dep_exhausted: bool
    duplicate_of: str | None = None


@dataclass
class Decision:
    rule: str
    status: str
    flags: list[str] = field(default_factory=list)
    reason: str = ""
    payout: int = 0


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _rupees(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def approved_claim_count(conn, policy_no: str, start: str, end: str, claim_id: str | None = None) -> int:
    query = (
        "SELECT COUNT(*) AS c FROM claims WHERE policy_no=? AND status IN "
        + APPROVED_SQL
        + " AND incident_date>=? AND incident_date<=?"
    )
    params = [policy_no, *config.APPROVED_STATUSES, start, end]
    if claim_id:
        query += " AND claim_id<>?"
        params.append(claim_id)
    row = conn.execute(query, params).fetchone()
    return int(row["c"] or 0)


def duplicate_claim_id(conn, policy_no: str, incident_date: str, claim_id: str | None = None) -> str | None:
    """Return the nearest sibling claim within the 3-day duplicate window."""
    target = _date(incident_date)
    if not target:
        return None
    rows = conn.execute(
        "SELECT claim_id, incident_date FROM claims"
        " WHERE policy_no=? AND status NOT IN ('REJECTED','AUTO_CLOSED')",
        (policy_no,),
    ).fetchall()
    candidates = []
    for row in rows:
        if claim_id and row["claim_id"] == claim_id:
            continue
        other = _date(row["incident_date"])
        if not other:
            continue
        distance = abs((other - target).days)
        if distance <= DUPLICATE_WINDOW_DAYS:
            candidates.append((distance, row["claim_id"]))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]


def build_context(
    conn,
    policy: dict,
    claim_type: str,
    incident_date: str,
    reported_at: str | None,
    evaluation: dict,
    claim_id: str | None = None,
    garage_network: bool | None = None,
) -> ClaimContext:
    approved = approved_claim_count(
        conn,
        policy["policy_no"],
        policy["start_date"],
        policy["end_date"],
        claim_id,
    )
    payout = int(evaluation.get("payout", {}).get("estimated_payable_inr") or 0)
    gross = int(evaluation.get("payout", {}).get("gross_estimate_inr") or 0)
    ncb = evaluation.get("ncb") or {}
    return ClaimContext(
        claim_id=claim_id or "",
        policy=policy,
        claim_type=str(claim_type or "").lower(),
        incident_date=str(incident_date or "")[:10],
        reported_date=str(reported_at or incident_date or "")[:10],
        policy_active=bool(evaluation.get("coverage", {}).get("active_on_incident")),
        exclusions=list(evaluation.get("coverage", {}).get("exclusions") or []),
        missing=sorted(evaluation.get("missing_documents") or []),
        payout=payout,
        gross=gross,
        ncb_stake=int(ncb.get("at_stake_inr") or 0),
        garage_network=garage_network,
        approved_count=approved,
        zero_dep_exhausted=bool(policy.get("zero_dep_addon")) and approved >= 2,
        duplicate_of=duplicate_claim_id(conn, policy["policy_no"], incident_date, claim_id),
    )


def compute_flags(ctx: ClaimContext) -> list[str]:
    flags: set[str] = set()

    start = _date(ctx.policy.get("start_date"))
    incident = _date(ctx.incident_date)
    reported = _date(ctx.reported_date)
    if start and incident and 0 <= (incident - start).days < EARLY_CLAIM_DAYS:
        flags.add("EARLY_CLAIM")
    if incident and reported and (reported - incident).days > LATE_INTIMATION_DAYS:
        flags.add("LATE_INTIMATION")
    if ctx.duplicate_of:
        flags.add("DUPLICATE_SUSPECTED")

    idv = int(ctx.policy.get("idv_inr") or 0)
    if (
        ctx.claim_type != "theft"
        and ctx.gross > 0
        and idv > 0
        and Decimal(ctx.gross) > Decimal(idv) * TOTAL_LOSS_RATIO
    ):
        flags.add("TOTAL_LOSS_CANDIDATE")
    if ctx.payout > HIGH_VALUE_INR:
        flags.add("HIGH_VALUE")
    if ctx.zero_dep_exhausted:
        flags.add("ZERO_DEP_EXHAUSTED")
    return sorted(flags)


def _r4_why(ctx: ClaimContext, flags: set[str]) -> str:
    parts = []
    if ctx.claim_type == "theft":
        parts.append("theft claim")
    if "TOTAL_LOSS_CANDIDATE" in flags:
        parts.append("repair estimate above 75% of IDV")
    if "HIGH_VALUE" in flags:
        parts.append("payout above ₹1,00,000")
    return ", ".join(parts) or "senior review"


def _r5_why(flags: set[str]) -> str:
    labels = {
        "EARLY_CLAIM": "early claim",
        "LATE_INTIMATION": "late intimation",
        "DUPLICATE_SUSPECTED": "possible duplicate",
    }
    return ", ".join(labels[f] for f in ("EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED") if f in flags)


def decide(ctx: ClaimContext, bypass_ncb: bool = False) -> Decision:
    flags = compute_flags(ctx)
    flag_set = set(flags)

    if not ctx.policy_active:
        return Decision(
            "R1",
            "REJECT_RECOMMENDED",
            sorted(flag_set | {"POLICY_INACTIVE"}),
            f"R1: policy inactive on {ctx.incident_date} "
            f"(cover {ctx.policy.get('start_date')} to {ctx.policy.get('end_date')})",
            0,
        )
    if ctx.exclusions:
        return Decision(
            "R2",
            "REJECT_RECOMMENDED",
            sorted(flag_set | {"EXCLUSION"}),
            f"R2: exclusion — {', '.join(ctx.exclusions)}",
            0,
        )
    if ctx.missing:
        return Decision(
            "R3",
            "DOCS_PENDING",
            flags,
            f"R3: missing {', '.join(ctx.missing)}",
            ctx.payout,
        )
    if ctx.claim_type == "theft" or flag_set & {"TOTAL_LOSS_CANDIDATE", "HIGH_VALUE"}:
        return Decision(
            "R4",
            "SENIOR_REVIEW",
            flags,
            f"R4: senior review ({_r4_why(ctx, flag_set)})",
            ctx.payout,
        )
    if flag_set & {"EARLY_CLAIM", "LATE_INTIMATION", "DUPLICATE_SUSPECTED"}:
        return Decision(
            "R5",
            "MANUAL_REVIEW",
            flags,
            f"R5: {_r5_why(flag_set)}",
            ctx.payout,
        )
    if not bypass_ncb and ctx.gross > 0 and ctx.ncb_stake > 0 and ctx.payout < ctx.ncb_stake:
        return Decision(
            "R6",
            "CUSTOMER_CONFIRMATION_PENDING",
            sorted(flag_set | {"NCB_ADVISORY"}),
            f"R6: payout ₹{ctx.payout:,} < NCB at stake ₹{ctx.ncb_stake:,} — customer decides",
            ctx.payout,
        )
    if ctx.payout <= FAST_TRACK_MAX_INR and ctx.garage_network is True:
        return Decision(
            "R7",
            "FAST_TRACK_APPROVED",
            flags,
            f"R7: payout ₹{ctx.payout:,} ≤ ₹25,000, network garage → fast track",
            ctx.payout,
        )
    return Decision(
        "R8",
        "MANUAL_REVIEW",
        flags,
        "R8: default review",
        ctx.payout,
    )


def bucket_for(claim: dict) -> str:
    status = claim.get("status")
    flags = set(claim.get("flags") or [])
    if status in config.TERMINAL_STATUSES:
        return "CLOSED"
    if status == "DOCS_PENDING":
        return "DOCS"
    if status in ("FAST_TRACK_APPROVED", "CUSTOMER_CONFIRMATION_PENDING"):
        return "A"
    if status == "REJECT_RECOMMENDED":
        return "C"
    if status in ("MANUAL_REVIEW", "SENIOR_REVIEW") and flags & {
        "DUPLICATE_SUSPECTED",
        "EARLY_CLAIM",
        "LATE_INTIMATION",
    }:
        return "C"
    return "B"


def bucket_counts(summaries: list[dict]) -> dict:
    counts = {"ALL": len(summaries), "A": 0, "B": 0, "C": 0, "DOCS": 0, "CLOSED": 0}
    for item in summaries:
        bucket = item.get("bucket") or bucket_for(item)
        counts[bucket] = counts.get(bucket, 0) + 1
    return counts


def flag_label(flag: str) -> str:
    return FLAG_LABELS.get(flag, str(flag).replace("_", " ").title())
