"""Deterministic motor-claim calculations (Part A of the ops playbook).

No LLM calls. Every number here is reproducible and auditable.
"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from . import config

DEPRECIATION = {
    "plastic": Decimal("0.50"),
    "rubber": Decimal("0.50"),
    "fibreglass": Decimal("0.30"),
    "glass": Decimal("0.00"),
    "paint": Decimal("0.25"),
    "labour": Decimal("0.00"),
    "total": Decimal("0.00"),
}

EXCLUSION_CAUSES = {"mechanical_breakdown", "electrical_breakdown", "wear_and_tear"}

CAUSE_LABELS = {
    "mechanical_breakdown": "mechanical or electrical breakdown",
    "electrical_breakdown": "mechanical or electrical breakdown",
    "wear_and_tear": "wear and tear",
}


def _d(value) -> Decimal:
    return Decimal(str(value or 0))


def round_inr(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_date(value: str) -> date:
    return date.fromisoformat(str(value)[:10])


def full_months(start: str, end: str) -> int:
    a, b = parse_date(start), parse_date(end)
    months = (b.year - a.year) * 12 + (b.month - a.month)
    if b.day < a.day:
        months -= 1
    return max(0, months)


def metal_depreciation(months: int) -> Decimal:
    if months <= 6:
        return Decimal("0.00")
    if months <= 12:
        return Decimal("0.05")
    if months <= 24:
        return Decimal("0.10")
    if months <= 36:
        return Decimal("0.15")
    if months <= 48:
        return Decimal("0.25")
    if months <= 60:
        return Decimal("0.35")
    return Decimal("0.40")


def depreciation_rate(part_type: str, car_age_months: int) -> Decimal:
    part = (part_type or "").lower()
    if part == "metal":
        return metal_depreciation(car_age_months)
    return DEPRECIATION.get(part, Decimal("0.00"))


def required_documents(claim_type: str) -> list[str]:
    return list(config.REQUIRED_DOCUMENTS.get(claim_type, []))


def normalise_documents(documents) -> list[str]:
    seen, out = set(), []
    for doc in documents or []:
        key = str(doc).strip().upper()
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return out


def missing_documents(claim_type: str, submitted) -> list[str]:
    submitted_set = set(normalise_documents(submitted))
    return [doc for doc in required_documents(claim_type) if doc not in submitted_set]


def coverage(policy: dict, incident_date: str, declarations: dict) -> dict:
    active = str(policy["start_date"]) <= str(incident_date) <= str(policy["end_date"])
    exclusions: list[str] = []
    reasons: list[str] = []

    declarations = declarations or {}
    if not declarations.get("driver_had_valid_licence", True):
        exclusions.append("NO_VALID_LICENCE")
        reasons.append("The driver did not hold a valid driving licence.")
    if declarations.get("alcohol_involved"):
        exclusions.append("ALCOHOL_OR_DRUGS")
        reasons.append("Alcohol or drugs were involved.")
    if declarations.get("commercial_use"):
        exclusions.append("COMMERCIAL_USE")
        reasons.append("The private car was being used commercially.")
    cause = str(declarations.get("cause") or "")
    if cause in EXCLUSION_CAUSES:
        exclusions.append("MECHANICAL_WEAR")
        reasons.append(f"The reported cause is {CAUSE_LABELS.get(cause, cause)}, which is not covered.")

    if not active:
        reasons.append(
            f"The policy was not active on {incident_date} "
            f"(cover runs {policy['start_date']} to {policy['end_date']})."
        )

    return {"active_on_incident": active, "exclusions": exclusions, "reasons": reasons}


def compute_payout(policy: dict, claim_type: str, incident_date: str, estimate, approved_count: int) -> dict:
    idv = int(policy["idv_inr"])
    zero_dep_available = bool(int(policy.get("zero_dep_addon") or 0)) and int(approved_count) < 2
    zero_dep_applied = zero_dep_available and claim_type != "theft"
    car_age_months = full_months(policy["first_registration_date"], incident_date)

    gross = Decimal("0")
    after_total = Decimal("0")
    lines = []

    for line in estimate or []:
        amount = _d(line.get("amount_inr"))
        part_type = str(line.get("part_type") or "").lower()
        rate = Decimal("0") if zero_dep_applied else depreciation_rate(part_type, car_age_months)
        after = amount * (Decimal("1") - rate)
        gross += amount
        after_total += after
        lines.append(
            {
                "item": line.get("item") or part_type.title(),
                "part_type": part_type,
                "amount_inr": round_inr(amount),
                "depreciation_rate": float(rate),
                "depreciated_inr": round_inr(after),
            }
        )

    if claim_type == "theft":
        payable = max(0, min(idv, idv - config.DEDUCTIBLE_INR))
        depreciation = 0
    else:
        payable = max(0, min(idv, round_inr(after_total - Decimal(config.DEDUCTIBLE_INR))))
        depreciation = round_inr(gross - after_total)

    return {
        "gross_estimate_inr": round_inr(gross),
        "depreciation_inr": depreciation,
        "zero_dep_applied": bool(zero_dep_applied),
        "zero_dep_available": bool(zero_dep_available),
        "deductible_inr": config.DEDUCTIBLE_INR,
        "idv_cap_inr": idv,
        "estimated_payable_inr": int(payable),
        "car_age_months": car_age_months,
        "lines": lines,
    }


def ncb_summary(policy: dict, payable: int) -> dict:
    percent = int(policy.get("ncb_percent") or 0)
    premium = int(policy.get("base_od_premium_inr") or 0)
    stake = round_inr(_d(percent) * _d(premium) / Decimal("100")) if percent > 0 else 0
    return {
        "percent": percent,
        "at_stake_inr": stake,
        "advisory": stake > 0 and int(payable) > 0 and int(payable) < stake,
    }


def evaluate(conn, policy: dict, payload: dict) -> dict:
    """Evaluate a claim payload against a policy without writing anything."""
    from .services import approved_claim_count

    claim_type = str(payload.get("claim_type") or "").lower()
    incident_date = str(payload.get("incident_date") or "")[:10]
    declarations = payload.get("declarations") or {}
    submitted = normalise_documents(payload.get("documents_submitted") or [])
    estimate = payload.get("estimate") or []

    cov = coverage(policy, incident_date, declarations)
    approved = approved_claim_count(
        conn,
        policy["policy_no"],
        policy["start_date"],
        policy["end_date"],
        payload.get("claim_id"),
    )
    payout = compute_payout(policy, claim_type, incident_date, estimate, approved)
    missing = missing_documents(claim_type, submitted)
    ncb = ncb_summary(policy, payout["estimated_payable_inr"])

    invalid = (not cov["active_on_incident"]) or bool(cov["exclusions"])
    if invalid:
        payout = dict(payout)
        payout["estimated_payable_inr"] = 0
        payout["invalid_reason"] = "; ".join(cov["reasons"])
        ncb = ncb_summary(policy, 0)

    zero_dep_exhausted = bool(int(policy.get("zero_dep_addon") or 0)) and approved >= 2

    return {
        "coverage": cov,
        "payout": payout,
        "missing_documents": missing,
        "ncb": ncb,
        "zero_dep_exhausted": zero_dep_exhausted,
        "ready_to_submit": not invalid and not missing,
        "invalid": invalid,
    }
