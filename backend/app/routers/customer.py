import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from .. import config, services
from ..db import claims_conn, policy_conn
from ..schemas import (
    CustomerDecisionIn,
    DocDeclareIn,
    EstimateIn,
    FileClaimIn,
    MessageIn,
    PreviewIn,
    RenewalReminderIn,
    SessionIn,
)
from ..security import issue_token, require_customer

router = APIRouter(prefix="/api/customer", tags=["customer"])

ALLOWED_UPLOADS = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def policy_public(policy: dict) -> dict:
    return {
        "policy_no": policy["policy_no"],
        "holder_first_name": policy["holder_first_name"],
        "city": policy["city"],
        "vehicle": {
            "make_model": policy["make_model"],
            "reg_no": policy["reg_no"],
            "first_registration_date": policy["first_registration_date"],
        },
        "idv_inr": policy["idv_inr"],
        "start_date": policy["start_date"],
        "end_date": policy["end_date"],
        "zero_dep_addon": bool(policy["zero_dep_addon"]),
    }


def mask_reg(reg: str) -> str:
    parts = str(reg or "").split("-")
    if len(parts) >= 4:
        return f"{parts[0]}-{parts[1]}-****-{parts[-1]}"
    if len(reg) > 4:
        return reg[:2] + "****" + reg[-2:]
    return "****"


def reg_key(value: str) -> str:
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _claim_or_404(conn, policy_no: str, claim_id: str):
    row = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row or row["policy_no"] != policy_no:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return row


def _check_custom_garage(body) -> None:
    custom = getattr(body, "custom_garage", None)
    if custom is None:
        return
    if not str(custom.name or "").strip():
        raise HTTPException(
            status_code=400, detail="Enter the name of the garage repairing your car."
        )


@router.get("/samples")
def samples():
    with policy_conn() as conn:
        items = services.list_policies(conn)
    return {
        "items": [
            {
                "policy_no": p["policy_no"],
                "reg_no": p["reg_no"],
                "holder_first_name": p["holder_first_name"],
                "vehicle": p["make_model"],
                "city": p["city"],
            }
            for p in items
        ]
    }


@router.get("/policy")
def lookup_policy(policy_no: str):
    with policy_conn() as conn:
        policy = services.get_policy(conn, policy_no)
    if not policy:
        raise HTTPException(status_code=404, detail="We couldn't find that policy. Check the number or contact support.")
    return {
        "found": True,
        "summary": {
            "policy_no": policy["policy_no"],
            "holder_first_name": policy["holder_first_name"],
            "vehicle": policy["make_model"],
            "city": policy["city"],
            "reg_no_masked": mask_reg(policy["reg_no"]),
            "policy_period": {"start": policy["start_date"], "end": policy["end_date"]},
            "idv_inr": policy["idv_inr"],
            "zero_dep_addon": bool(policy["zero_dep_addon"]),
        },
        "requires_reg_no": True,
    }


@router.post("/session")
def create_session(body: SessionIn):
    with policy_conn() as conn:
        policy = services.get_policy(conn, body.policy_no)
    if not policy:
        raise HTTPException(status_code=404, detail="We couldn't find that policy.")
    if reg_key(policy["reg_no"]) != reg_key(body.reg_no):
        raise HTTPException(
            status_code=403,
            detail="That registration doesn't match this policy. Check the number and try again.",
        )
    return {"token": issue_token(policy["policy_no"]), "policy": policy_public(policy)}


@router.get("/me")
def me(policy_no: str = Depends(require_customer)):
    with policy_conn() as conn:
        policy = services.get_policy(conn, policy_no)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found.")
    return {"policy": policy_public(policy)}


@router.post("/preview")
def preview(body: PreviewIn, policy_no: str = Depends(require_customer)):
    _check_custom_garage(body)
    with policy_conn() as conn:
        policy = services.get_policy(conn, policy_no)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found.")
    with claims_conn() as conn:
        result = services.evaluate_payload(
            conn, policy, body.model_dump(), require_garage=False
        )
    return {"policy_no": policy["policy_no"], **result["evaluation"]}


@router.post("/claims")
def file_claim(body: FileClaimIn, policy_no: str = Depends(require_customer)):
    _check_custom_garage(body)
    with policy_conn() as conn:
        policy = services.get_policy(conn, policy_no)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found.")
    with claims_conn() as conn:
        result = services.evaluate_payload(conn, policy, body.model_dump(), require_garage=True)
        if result["evaluation"]["invalid"]:
            intake = services.create_invalid_intake(conn, policy, result["payload"], result["evaluation"])
            return {
                "blocked": True,
                "intake": intake,
                "reason_code": intake["reason_code"],
                "reason_text": intake["reason_text"],
            }
        claim = services.persist_claim(conn, policy, result["payload"], result["evaluation"])
    return {"blocked": False, "claim": services.customer_claim_view(claim)}


@router.post("/intake")
def log_invalid_intake(body: PreviewIn, policy_no: str = Depends(require_customer)):
    _check_custom_garage(body)
    with policy_conn() as conn:
        policy = services.get_policy(conn, policy_no)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found.")
    with claims_conn() as conn:
        result = services.evaluate_payload(conn, policy, body.model_dump(), require_garage=False)
        if not result["evaluation"]["invalid"]:
            raise HTTPException(status_code=400, detail="This claim passed the intake check.")
        intake = services.create_invalid_intake(conn, policy, result["payload"], result["evaluation"])
    return {"intake": intake}


@router.get("/claims")
def my_claims(policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        items = services.list_customer_claims(conn, policy_no)
    return {"items": items}


@router.get("/claims/{claim_id}")
def claim_detail(claim_id: str, policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        detail = services.claim_detail(conn, claim_id)
    return services.customer_claim_view(detail)


@router.post("/claims/{claim_id}/documents")
def declare_document(claim_id: str, body: DocDeclareIn, policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        try:
            detail = services.declare_document(conn, claim_id, body.doc_type, actor="customer")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.customer_claim_view(detail)


@router.post("/claims/{claim_id}/decision")
def customer_decision(
    claim_id: str,
    body: CustomerDecisionIn,
    policy_no: str = Depends(require_customer),
):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        try:
            detail = services.customer_decision(conn, claim_id, body.choice, actor="customer")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.customer_claim_view(detail)


@router.post("/claims/{claim_id}/documents/upload")
async def upload_document(
    claim_id: str,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    policy_no: str = Depends(require_customer),
):
    with claims_conn() as conn:
        row = _claim_or_404(conn, policy_no, claim_id)
        if doc_type.strip().upper() not in services.engine.required_documents(row["claim_type"]):
            raise HTTPException(status_code=422, detail="That document is not required for this claim type.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_UPLOADS:
        raise HTTPException(status_code=422, detail="Upload a JPG, PNG or PDF file.")
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=422, detail="Files must be 5 MB or smaller.")
    folder = config.UPLOAD_DIR / claim_id
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{doc_type.strip().upper()}_{uuid.uuid4().hex[:10]}{suffix}"
    target = folder / stored_name
    target.write_bytes(raw)
    with claims_conn() as conn:
        try:
            detail = services.declare_document(
                conn,
                claim_id,
                doc_type,
                actor="customer",
                file_meta={
                    "file_name": file.filename,
                    "mime": file.content_type,
                    "size": len(raw),
                    "storage_path": str(target.relative_to(config.UPLOAD_DIR)),
                },
            )
        except ValueError as exc:
            target.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.customer_claim_view(detail)


@router.post("/claims/{claim_id}/estimate")
def customer_estimate(claim_id: str, body: EstimateIn, policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        try:
            detail = services.set_estimate(
                conn, claim_id, [line.model_dump() for line in body.lines], actor="customer"
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.customer_claim_view(detail)


@router.get("/claims/{claim_id}/messages")
def customer_messages(claim_id: str, policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        items = services.list_messages(conn, claim_id, "customer")
    return {"items": items}


@router.post("/claims/{claim_id}/messages")
def send_customer_message(claim_id: str, body: MessageIn, policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        try:
            message = services.add_message(conn, claim_id, "customer", body.body)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return message


@router.post("/claims/{claim_id}/withdraw")
def withdraw_claim(claim_id: str, policy_no: str = Depends(require_customer)):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        try:
            detail = services.withdraw_claim(conn, claim_id, actor="customer")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.customer_claim_view(detail)


@router.post("/claims/{claim_id}/renewal-reminder")
def renewal_reminder(
    claim_id: str,
    body: RenewalReminderIn,
    policy_no: str = Depends(require_customer),
):
    with claims_conn() as conn:
        _claim_or_404(conn, policy_no, claim_id)
        try:
            result = services.set_renewal_reminder(conn, claim_id, body.opt_in, actor="customer")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result
