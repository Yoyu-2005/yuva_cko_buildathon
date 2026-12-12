from fastapi import APIRouter, HTTPException

from .. import seed, services, sla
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
        raise HTTPException(status_code=404, detail="Policy not found.")
    with claims_conn() as conn:
        result = services.evaluate_payload(
            conn, policy, payload, claim_id=body.claim_id, require_garage=False
        )
        claim = services.persist_claim(
            conn,
            policy,
            result["payload"],
            result["evaluation"],
            claim_id=body.claim_id,
            channel="api",
        )

    return {
        "claim_id": claim["claim_id"],
        "status": claim["status"],
        "flags": sorted(claim["flags"]),
        "estimated_payable_inr": claim["estimated_payable_inr"],
        "missing_documents": sorted(claim["missing_documents"]),
        "notifications": [n["template"] for n in claim["notifications"]],
    }


@router.post("/api/admin/run-sla")
def run_sla(body: dict | None = None):
    now_value = (body or {}).get("now")
    with claims_conn() as conn:
        try:
            return sla.run_sla(conn, now_value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
