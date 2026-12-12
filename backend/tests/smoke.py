import json
import time
import urllib.error
import urllib.request

BASE = "http://localhost:8000"


def call(path, body=None, headers=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


last = None
for _ in range(50):
    try:
        last = call("/api/health")
        if last[0] == 200:
            break
    except Exception as exc:  # noqa: BLE001
        last = exc
    time.sleep(0.4)
print("health", last)

status, body = call("/api/customer/policy?policy_no=MP-1006")
print("lookup", status, body.get("summary", body))

status, body = call("/api/customer/session", {"policy_no": "MP-1006", "reg_no": "KA-03-LM-4321"})
print("session", status, body.get("policy", body))
token = body.get("token")
auth = {"Authorization": "Bearer " + token}

pc1 = {
    "claim_type": "accident",
    "incident_date": "2026-12-01",
    "reported_at": "2026-12-01T20:00:00",
    "garage_id": "G-01",
    "description": "Reversed into a pole; rear bumper cracked.",
    "declarations": {
        "driver_had_valid_licence": True,
        "alcohol_involved": False,
        "commercial_use": False,
        "cause": "collision",
    },
    "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "estimate": [
        {"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000},
        {"item": "Paint", "part_type": "paint", "amount_inr": 3000},
        {"item": "Labour", "part_type": "labour", "amount_inr": 2000},
    ],
}

status, body = call("/api/customer/preview", pc1, auth)
print("preview", status, body.get("payout", {}).get("estimated_payable_inr"), body.get("missing_documents"), body.get("coverage"))

status, body = call("/api/customer/claims", pc1, auth)
claim = body.get("claim") or {}
print("file", status, claim.get("claim_id"), claim.get("status"), claim.get("estimated_payable_inr"), body.get("blocked"))

status, body = call("/api/customer/claims", None, auth)
print("my claims", status, [(c["claim_id"], c["status"], c["estimated_payable_inr"]) for c in body.get("items", [])])

ops = {"X-Ops-Key": "ops-demo"}
status, body = call("/api/ops/claims", None, ops)
print("ops queue", status, len(body.get("items", [])), body.get("counts"))

status, body = call("/api/admin/reset", {}, method="POST")
print("reset", status, body)

status, body = call("/api/claims", {"claim_id": "PC-1", "policy_no": "MP-1006", **pc1})
print("contract PC-1", status, body)

pc6 = {
    "claim_id": "PC-6",
    "claim_type": "accident",
    "incident_date": "2026-11-28",
    "reported_at": "2026-11-28T11:00:00",
    "garage_id": "G-01",
    "description": "Engine stopped",
    "declarations": {
        "driver_had_valid_licence": True,
        "alcohol_involved": False,
        "commercial_use": False,
        "cause": "mechanical_breakdown",
    },
    "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "estimate": [
        {"item": "Engine repair", "part_type": "metal", "amount_inr": 40000},
        {"item": "Labour", "part_type": "labour", "amount_inr": 8000},
    ],
}
status, body = call("/api/claims", {"policy_no": "MP-1001", **pc6})
print("contract PC-6", status, body)
call("/api/admin/reset", {}, method="POST")

