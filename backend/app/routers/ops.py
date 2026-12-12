from fastapi import APIRouter, Depends, HTTPException

from .. import services
from ..db import claims_conn, policy_conn
from ..schemas import EstimateIn, IntakeUpdateIn, MessageIn, OpsStatusIn
from ..security import require_ops

router = APIRouter(prefix="/api/ops", tags=["ops"], dependencies=[Depends(require_ops)])


@router.get("/me")
def me():
    return {"ok": True}


@router.get("/garages")
def garages():
    with policy_conn() as conn:
        return {"items": services.list_garages(conn)}


@router.get("/summary")
def summary():
    with claims_conn() as conn:
        items = services.ops_summaries(conn)
        counts = services.ops_counts(items)
        intakes = services.list_intakes(conn)
    return {
        "counts": counts,
        "buckets": services.ops_bucket_counts(items),
        "total": len(items),
        "needs_action": counts.get("DOCS_PENDING", 0) + counts.get("SUBMITTED", 0),
        "intake_new": sum(1 for i in intakes if i["ops_state"] == "NEW"),
        "intake_total": len(intakes),
    }


@router.get("/claims")
def list_claims(
    bucket: str | None = None,
    status: str | None = None,
    claim_type: str | None = None,
    city: str | None = None,
    garage_id: str | None = None,
    q: str | None = None,
    sort: str = "activity",
):
    with claims_conn() as conn:
        items = services.ops_summaries(conn)
        counts = services.ops_counts(items)
        buckets = services.ops_bucket_counts(items)
    filtered = services.filter_claims(
        items,
        bucket=bucket,
        status=status,
        claim_type=claim_type,
        city=city,
        garage_id=garage_id,
        q=q,
        sort=sort,
    )
    return {
        "items": filtered,
        "counts": counts,
        "buckets": buckets,
        "bucket_counts": buckets,
        "total": len(filtered),
    }


@router.get("/claims/{claim_id}")
def get_claim(claim_id: str):
    with claims_conn() as conn:
        detail = services.claim_detail(conn, claim_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return detail


@router.patch("/claims/{claim_id}")
def update_claim(claim_id: str, body: OpsStatusIn):
    with claims_conn() as conn:
        try:
            detail = services.update_status(
                conn,
                claim_id,
                body.status,
                note=body.note,
                approved_amount_inr=body.approved_amount_inr,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not detail:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return detail


@router.post("/claims/{claim_id}/nudge")
def nudge_claim(claim_id: str):
    with claims_conn() as conn:
        try:
            detail = services.nudge_customer(conn, claim_id, actor="ops")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not detail:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return detail


@router.post("/claims/{claim_id}/estimate")
def ops_estimate(claim_id: str, body: EstimateIn):
    with claims_conn() as conn:
        try:
            detail = services.set_estimate(
                conn, claim_id, [line.model_dump() for line in body.lines], actor="ops"
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not detail:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return detail


@router.get("/claims/{claim_id}/messages")
def ops_messages(claim_id: str):
    with claims_conn() as conn:
        row = conn.execute("SELECT claim_id FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Claim not found.")
        items = services.list_messages(conn, claim_id, "ops")
    return {"items": items}


@router.post("/claims/{claim_id}/messages")
def send_ops_message(claim_id: str, body: MessageIn):
    with claims_conn() as conn:
        try:
            message = services.add_message(conn, claim_id, "ops", body.body)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not message:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return message


@router.get("/renewal-reminders")
def renewal_reminders():
    with claims_conn() as conn:
        return {"items": services.list_renewal_reminders(conn)}


@router.get("/intakes")
def list_intakes():
    with claims_conn() as conn:
        return {"items": services.list_intakes(conn)}


@router.get("/intakes/{intake_id}")
def get_intake(intake_id: str):
    with claims_conn() as conn:
        detail = services.intake_detail(conn, intake_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Intake not found.")
    return detail


@router.patch("/intakes/{intake_id}")
def update_intake(intake_id: str, body: IntakeUpdateIn):
    with claims_conn() as conn:
        try:
            detail = services.update_intake(conn, intake_id, body.ops_state, body.ops_note)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not detail:
        raise HTTPException(status_code=404, detail="Intake not found.")
    return detail
