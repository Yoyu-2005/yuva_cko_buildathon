from fastapi import APIRouter

from .. import seed, services
from ..db import claims_conn, policy_conn
from ..schemas import ContractClaimIn

router = APIRouter(tags=["contract"])


@router.post("/api/admin/reset")
def reset():
    seed.seed_all()
    return {"ok": True}


@router.post("/api/claims")
def contract_file_claim(body: ContractClaimIn):
    payload = body.model_dump()
    with policy_conn() as conn:
        policy = services.get_policy(conn, body.policy_no)
    if not policy:
        # The contract endpoint never fails with a 4xx: an unknown policy is
        # reported as a rejection recommendation so automation can log it.
        return {
            "claim_id": body.claim_id or "CL-UNKNOWN",
            "status": "REJECT_RECOMMENDED",
            "flags": ["POLICY_INACTIVE"],
            "estimated_payable_inr": 0,
            "missing_documents": [],
            "notifications": [],
        }
    with claims_conn() as conn:
        result = services.evaluate_payload(
            conn, policy, payload, claim_id=body.claim_id, require_garage=False
        )
        evaluation = result["evaluation"]
        claim = services.persist_claim(
            conn,
            policy,
            result["payload"],
            evaluation,
            claim_id=body.claim_id,
            channel="api",
        )

    flags = []
    if not evaluation["coverage"]["active_on_incident"]:
        flags.append("POLICY_INACTIVE")
    elif evaluation["coverage"]["exclusions"]:
        flags.append("EXCLUSION")

    return {
        "claim_id": claim["claim_id"],
        "status": claim["status"],
        "flags": flags,
        "estimated_payable_inr": claim["estimated_payable_inr"],
        "missing_documents": claim["missing_documents"],
        "notifications": [n["template"] for n in claim["notifications"]],
    }


@router.post("/api/admin/run-sla")
def run_sla(body: dict | None = None):
    # SLA automation lands in Phase 2. Keep the contract endpoint live.
    return {"actions": []}
