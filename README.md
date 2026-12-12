# ClaimDesk

A car-insurance claims product with two surfaces on one backend: a customer
portal that feels like ordering on Amazon, and a dense ops console that never
touches the policy database at runtime.

| Surface | URL | What it is |
| --- | --- | --- |
| Customer portal | http://localhost:3000 | Policy lookup → guided filing → live tracking |
| Ops console | http://localhost:3001 | Queue, claim workspace, invalid-intake register |
| API + docs | http://localhost:8000/docs | FastAPI, SQLite, deterministic payout engine |

## Quickstart

```bat
setup.bat
npm run dev
```

Then open **http://localhost:3000**. That is the whole setup: the first command
creates the Python venv, installs backend + frontend dependencies, and the
second runs the API, customer app, and ops app together.

On macOS/Linux, run the same steps manually: create `backend/.venv`, install
`backend/requirements.txt`, run `npm install`, then `npm run dev`.

## Demo data

Every policy is synthetic. Pick one from the "demo policy" dropdown on the
landing page — the registration number is filled in for you.

| Policy | Holder | Vehicle | Registration |
| --- | --- | --- | --- |
| MP-1001 | Arjun | Hyundai i20 | KA-01-AB-1234 |
| MP-1002 | Sneha | Maruti Swift | MH-12-CD-5678 |
| MP-1003 | Imran | Honda City | TS-09-EF-2468 |
| MP-1004 | Kavya | Tata Nexon | TN-10-GH-1357 |
| MP-1005 | Rohit | Kia Seltos | DL-8C-JK-9090 |
| MP-1006 | Neha | Maruti Baleno | KA-03-LM-4321 |
| MP-1007 | Vikram | Mahindra XUV700 | MH-02-NP-7777 |
| MP-1008 | Priyanka | Hyundai Creta | WB-06-QR-1122 |
| MP-1009 | Sameer | Renault Kwid | RJ-14-ST-3344 |
| MP-1010 | Ayesha | Toyota Innova Crysta | KA-05-UV-5566 |
| MP-1011 | Manoj | Maruti Dzire | GJ-01-WX-7788 |
| MP-1012 | Divya | Honda Amaze | KL-07-YZ-9900 |

**Ops passcode:** `ops-demo`

Good first runs:

- **File a clean claim** — MP-1006, accident, mark documents ready, add a
  repair item; the preview and the filed claim show the same payout.
- **File with missing documents** — leave the repair estimate out; the claim
  lands in `DOCS_PENDING` and can be completed later from tracking.
- **Trigger the intake guardrail** — MP-1005 is outside its cover period, and
  MP-1006 is active but a "mechanical breakdown" cause is excluded. Either
  attempt is recorded in the ops **Invalid intakes** register instead of the
  claims queue.
- **See the NCB advisory** — MP-1002 with a small metal repair shows a payout
  below the no-claim bonus at stake, with a warning before submission.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    C[Customer app :3000<br/>React + Vite]
    O[Ops console :3001<br/>React + Vite]
  end

  C -->|/api/customer/*<br/>signed 24h token| A[FastAPI :8000]
  O -->|/api/ops/*<br/>X-Ops-Key| A
  A --> V[(valid_policies.db<br/>read-only at runtime)]
  A --> D[(current_claims.db<br/>claims, docs, audit, outbox, intakes)]
  C -->|/uploads| U[File store]
  O -->|/uploads| U
```

- `valid_policies` is the **intake guardrail** only: policy lookup and session
  verification read it. Once a claim is filed, the full policy snapshot lives
  on the claim, so ops reads `current_claims` exclusively.
- Customer identity is policy number + registration number. A signed 24-hour
  token scopes tracking and document operations to that policy. There is no
  account system in Phase 1.
- The ops app uses a shared passcode (`X-Ops-Key: ops-demo`).

## What the customer flow does

1. **Find policy** — checks the policy exists and the vehicle matches, then
   shows holder, vehicle, period, IDV, and zero-dep status.
2. **What happened** — claim type, incident date, cause, plain-language
   description, and three quick declarations. Invalid policies and excluded
   causes are stopped here with a clear explanation.
3. **Garage** — network and non-network garages, skipped for theft.
4. **Documents & estimate** — only the documents allowed for that claim type
   appear. Partial documents are allowed. The repair estimate is optional; a
   claim without one stays `DOCS_PENDING` and the customer can add it later.
5. **Review** — payout preview from the same engine used at submission, with a
   line-by-line breakdown and an NCB advisory when the claim would cost more
   than it pays.

## Phase 1.1 additions

- **Private claim chat.** Customer and ops exchange messages on the claim
  itself, with unread badges in the ops queue. Messages are never mixed into
  the notifications outbox.
- **Add documents after filing.** Tracking shows an "Add document" action only
  for required documents that are still missing, and tags anything uploaded
  after the claim was created as "Added after filing".
- **Customer withdrawal.** Before settlement, the customer can withdraw an
  active claim from tracking. The confirmation shows the payout given up and
  the no-claim bonus preserved; ops cannot set `WITHDRAWN`.
- **Zero-dep transparency + renewal reminders.** When depreciation reduces a
  payout because the policy has no zero-dep cover (or the add-on is exhausted),
  the breakdown says so in exact rupees and offers a one-tap renewal reminder
  that appears in the ops console.
- **Customer-provided garages.** A network garage or an "Other garage" with
  name/address/phone. Custom garages are snapshotted on the claim as
  out-of-network and never written to the garage master.

## API documentation

Base URL: `http://localhost:8000`. Interactive docs: `http://localhost:8000/docs`. Long responses are shortened with `...`.

The `curl` examples are for Git Bash, macOS or Linux, run top to bottom. Customer calls need a token; set it once:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/customer/session -H "Content-Type: application/json" -d '{"policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788"}' | grep -o '"token":"[^"]*"' | cut -d'"' -f4)
```

The upload example needs any small image saved as `car.png`.

### Judging API (no auth)

#### `POST /api/admin/reset`

Auth: none  
Request body: `{}`

Example:
```bash
curl -X POST http://localhost:8000/api/admin/reset -H "Content-Type: application/json" -d '{}'
```
Response `200`:
```json
{"ok": true}
```

#### `POST /api/claims`

Auth: none  
Request body: `{"claim_id": "PC-1", "policy_no": "MP-1006", "claim_type": "accident", "incident_date": "2026-12-01", "reported_at": "2026-12-01T20:00:00", "garage_id": "G-01", "description": "Reversed into a pole; rear bumper cracked.", "declarations": {"driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false, "cause": "collision"}, "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"], "estimate": [{"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000}, {"item": "Paint", "part_type": "paint", "amount_inr": 3000}, {"item": "Labour", "part_type": "labour", "amount_inr": 2000}]}`

Example:
```bash
curl -X POST http://localhost:8000/api/claims -H "Content-Type: application/json" -d '{"claim_id": "PC-1", "policy_no": "MP-1006", "claim_type": "accident", "incident_date": "2026-12-01", "reported_at": "2026-12-01T20:00:00", "garage_id": "G-01", "description": "Reversed into a pole; rear bumper cracked.", "declarations": {"driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false, "cause": "collision"}, "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"], "estimate": [{"item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000}, {"item": "Paint", "part_type": "paint", "amount_inr": 3000}, {"item": "Labour", "part_type": "labour", "amount_inr": 2000}]}'
```
Response `200`:
```json
{"claim_id": "PC-1", "status": "FAST_TRACK_APPROVED", "flags": [], "estimated_payable_inr": 6750, "missing_documents": [], "notifications": ["ACK", "APPROVED"]}
```

#### `POST /api/admin/run-sla`

Auth: none  
Request body: `{"now": "2026-12-12T18:00:00"}`

Example:
```bash
curl -X POST http://localhost:8000/api/admin/run-sla -H "Content-Type: application/json" -d '{"now": "2026-12-12T18:00:00"}'
```
Response `200`:
```json
{"actions": [{"claim_id": "CL-0111", "action": "REMINDER_SENT"}, {"claim_id": "CL-0113", "action": "AUTO_CLOSED"}, {"claim_id": "CL-0115", "action": "SLA_BREACH"}]}
```

### Public

#### `GET /api/health`

Auth: none  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/health
```
Response `200`:
```json
{"ok": true, "policies": 12, "engine_version": "phase1-1.0"}
```

#### `GET /api/meta`

Auth: none  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/meta
```
Response `200`:
```json
{"claim_types": [{"value": "accident", "label": "Accident or collision", "documents": [{"code": "RC", "label": "Registration certificate (RC)"}]}], "part_types": ["plastic"], "causes": ["collision"], "statuses": [{"value": "SUBMITTED", "label": "Submitted"}], "transitions": {"SUBMITTED": ["DOCS_PENDING"], "DOCS_PENDING": ["SUBMITTED"], "MANUAL_REVIEW": ["SUBMITTED"], "SENIOR_REVIEW": ["MANUAL_REVIEW"], "...": "..."}, "doc_labels": {"RC": "Registration certificate (RC)", "DRIVING_LICENCE": "Driving licence", "REPAIR_ESTIMATE": "Repair estimate", "PHOTOS": "Photos of the damage", "...": "..."}, "claim_type_labels": {"accident": "Accident or collision", "theft": "Theft", "flood": "Flood or water damage", "glass": "Glass or windshield"}, "deductible_inr": 1000, "ops_uses_key": true}
```

#### `GET /api/garages`

Auth: none  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/garages
```
Response `200`:
```json
{"items": [{"garage_id": "G-10", "name": "SG Highway Car Point", "city": "Ahmedabad", "network": 1}]}
```

### Customer

#### `GET /api/customer/samples`

Auth: none  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/customer/samples
```
Response `200`:
```json
{"items": [{"policy_no": "MP-1001", "reg_no": "KA-01-AB-1234", "holder_first_name": "Arjun", "vehicle": "Hyundai i20", "...": "..."}]}
```

#### `POST /api/customer/session`

Auth: none  
Request body: `{"policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788"}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/session -H "Content-Type: application/json" -d '{"policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788"}'
```
Response `200`:
```json
{"token": "<signed token>", "policy": {"policy_no": "MP-1011", "holder_first_name": "Manoj", "city": "Ahmedabad", "vehicle": {"make_model": "Maruti Dzire", "reg_no": "GJ-01-WX-7788", "first_registration_date": "2020-04-22"}, "...": "..."}}
```

#### `GET /api/customer/me`

Auth: `Authorization: Bearer <token>`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/customer/me -H "Authorization: Bearer $TOKEN"
```
Response `200`:
```json
{"policy": {"policy_no": "MP-1011", "holder_first_name": "Manoj", "city": "Ahmedabad", "vehicle": {"make_model": "Maruti Dzire", "reg_no": "GJ-01-WX-7788", "first_registration_date": "2020-04-22"}, "...": "..."}}
```

#### `GET /api/customer/policy`

Auth: none  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/customer/policy?policy_no=MP-1011
```
Response `200`:
```json
{"found": true, "summary": {"policy_no": "MP-1011", "holder_first_name": "Manoj", "vehicle": "Maruti Dzire", "city": "Ahmedabad", "...": "..."}, "requires_reg_no": true}
```

#### `POST /api/customer/preview`

Auth: `Authorization: Bearer <token>`  
Request body: `{"claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "declarations": {"cause": "collision", "driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false}, "documents_submitted": ["RC"], "estimate": [{"item": "windshield", "part_type": "glass", "amount_inr": 12000}]}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/preview -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "declarations": {"cause": "collision", "driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false}, "documents_submitted": ["RC"], "estimate": [{"item": "windshield", "part_type": "glass", "amount_inr": 12000}]}'
```
Response `200`:
```json
{"policy_no": "MP-1011", "coverage": {"active_on_incident": true, "exclusions": [], "reasons": []}, "payout": {"gross_estimate_inr": 12000, "depreciation_inr": 0, "zero_dep_applied": false, "zero_dep_available": false, "...": "..."}, "missing_documents": ["DRIVING_LICENCE"], "ncb": {"percent": 45, "at_stake_inr": 3825, "advisory": false}, "zero_dep_exhausted": false, "ready_to_submit": false, "invalid": false}
```

#### `POST /api/customer/claims`

Auth: `Authorization: Bearer <token>`  
Request body: `{"claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "declarations": {"cause": "collision", "driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false}, "documents_submitted": ["RC"], "estimate": [{"item": "windshield", "part_type": "glass", "amount_inr": 12000}]}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "declarations": {"cause": "collision", "driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false}, "documents_submitted": ["RC"], "estimate": [{"item": "windshield", "part_type": "glass", "amount_inr": 12000}]}'
```
Response `200`:
```json
{"blocked": false, "claim": {"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "...": "..."}}
```

#### `POST /api/customer/intake`

Auth: `Authorization: Bearer <token>`  
Request body: `{"claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "declarations": {"cause": "collision", "driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": true}, "documents_submitted": ["RC"], "estimate": [{"item": "windshield", "part_type": "glass", "amount_inr": 12000}]}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/intake -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "declarations": {"cause": "collision", "driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": true}, "documents_submitted": ["RC"], "estimate": [{"item": "windshield", "part_type": "glass", "amount_inr": 12000}]}'
```
Response `200`:
```json
{"intake": {"intake_id": "IN-A1F2A7", "policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788", "claim_type": "accident", "...": "..."}}
```

#### `GET /api/customer/claims`

Auth: `Authorization: Bearer <token>`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/customer/claims -H "Authorization: Bearer $TOKEN"
```
Response `200`:
```json
{"items": [{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "...": "..."}]}
```

#### `GET /api/customer/claims/{claim_id}`

Auth: `Authorization: Bearer <token>`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/customer/claims/CL-0117 -H "Authorization: Bearer $TOKEN"
```
Response `200`:
```json
{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "status": "DOCS_PENDING", "status_updated_at": "2026-12-12T15:53:06", "created_at": "2026-12-12T15:53:06", "last_customer_activity_at": "2026-12-12T15:53:06", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 11000, "...": "..."}
```

#### `POST /api/customer/claims/{claim_id}/documents`

Auth: `Authorization: Bearer <token>`  
Request body: `{"doc_type": "DRIVING_LICENCE"}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/CL-0117/documents -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"doc_type": "DRIVING_LICENCE"}'
```
Response `200`:
```json
{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "status": "DOCS_PENDING", "status_updated_at": "2026-12-12T15:53:06", "created_at": "2026-12-12T15:53:06", "last_customer_activity_at": "2026-12-12T15:53:06", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 11000, "...": "..."}
```

#### `POST /api/customer/claims/{claim_id}/documents/upload`

Auth: `Authorization: Bearer <token>`  
Request body: multipart form: `doc_type`, `file` (jpg, png or pdf, up to 5 MB)

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/CL-0117/documents/upload -H "Authorization: Bearer $TOKEN" -F doc_type=PHOTOS -F file=@car.png
```
Response `200`:
```json
{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "status": "DOCS_PENDING", "status_updated_at": "2026-12-12T15:53:06", "created_at": "2026-12-12T15:53:06", "last_customer_activity_at": "2026-12-12T15:53:06", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 11000, "...": "..."}
```

#### `POST /api/customer/claims/{claim_id}/estimate`

Auth: `Authorization: Bearer <token>`  
Request body: `{"lines": [{"item": "windshield", "part_type": "glass", "amount_inr": 14000}]}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/CL-0117/estimate -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"lines": [{"item": "windshield", "part_type": "glass", "amount_inr": 14000}]}'
```
Response `200`:
```json
{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "status": "FAST_TRACK_APPROVED", "status_updated_at": "2026-12-12T15:53:06", "created_at": "2026-12-12T15:53:06", "last_customer_activity_at": "2026-12-12T15:53:06", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 13000, "...": "..."}
```

#### `POST /api/customer/claims/{claim_id}/messages`

Auth: `Authorization: Bearer <token>`  
Request body: `{"body": "Any update?"}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/CL-0117/messages -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"body": "Any update?"}'
```
Response `200`:
```json
{"id": 1, "claim_id": "CL-0117", "sender": "customer", "body": "Any update?", "created_at": "2026-12-12T15:53:06", "read_by_ops_at": null, "read_by_customer_at": null}
```

#### `GET /api/customer/claims/{claim_id}/messages`

Auth: `Authorization: Bearer <token>`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/customer/claims/CL-0117/messages -H "Authorization: Bearer $TOKEN"
```
Response `200`:
```json
{"items": [{"id": 1, "claim_id": "CL-0117", "sender": "customer", "body": "Any update?", "...": "..."}]}
```

#### `POST /api/customer/claims/{claim_id}/renewal-reminder`

Auth: `Authorization: Bearer <token>`  
Request body: `{"opt_in": true}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/CL-0117/renewal-reminder -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"opt_in": true}'
```
Response `200`:
```json
{"opted_in": true, "reminder": {"id": 1, "policy_no": "MP-1011", "kind": "ZERO_DEP", "source_claim_id": "CL-0117", "...": "..."}}
```

### Ops

#### `GET /api/ops/me`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/me -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"ok": true}
```

#### `GET /api/ops/garages`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/garages -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"items": [{"garage_id": "G-10", "name": "SG Highway Car Point", "city": "Ahmedabad", "network": 1}]}
```

#### `GET /api/ops/summary`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/summary -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"counts": {"ALL": 15, "SUBMITTED": 0, "DOCS_PENDING": 3, "MANUAL_REVIEW": 1, "...": "..."}, "buckets": {"ALL": 15, "A": 4, "B": 2, "C": 0, "...": "..."}, "total": 15, "needs_action": 3, "intake_new": 1, "intake_total": 1}
```

#### `GET /api/ops/claims`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/claims -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"items": [{"claim_id": "PC-1", "policy_no": "MP-1006", "claim_type": "accident", "incident_date": "2026-12-01", "...": "..."}], "counts": {"ALL": 15, "SUBMITTED": 0, "DOCS_PENDING": 3, "MANUAL_REVIEW": 1, "...": "..."}, "buckets": {"ALL": 15, "A": 4, "B": 2, "C": 0, "...": "..."}, "bucket_counts": {"ALL": 15, "A": 4, "B": 2, "C": 0, "...": "..."}, "total": 15}
```

#### `GET /api/ops/claims/{claim_id}`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/claims/CL-0117 -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "status": "FAST_TRACK_APPROVED", "status_updated_at": "2026-12-12T15:53:06", "created_at": "2026-12-12T15:53:06", "last_customer_activity_at": "2026-12-12T15:53:06", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 13000, "...": "..."}
```

#### `POST /api/ops/claims/{claim_id}/nudge`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X POST http://localhost:8000/api/ops/claims/CL-0111/nudge -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"claim_id": "CL-0111", "policy_no": "MP-1010", "claim_type": "accident", "incident_date": "2026-11-20", "reported_at": "2026-12-08T10:00:00", "garage_id": "G-01", "description": "Hit a speed breaker hard, front bumper and fog lamp broken.", "status": "DOCS_PENDING", "status_updated_at": "2026-12-08T10:00:00", "created_at": "2026-12-08T10:00:00", "last_customer_activity_at": "2026-12-08T10:00:00", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 16500, "...": "..."}
```

#### `POST /api/ops/claims/{claim_id}/estimate`

Auth: `X-Ops-Key: ops-demo`  
Request body: `{"lines": [{"item": "windshield", "part_type": "glass", "amount_inr": 13000}]}`

Example:
```bash
curl -X POST http://localhost:8000/api/ops/claims/CL-0117/estimate -H "X-Ops-Key: ops-demo" -H "Content-Type: application/json" -d '{"lines": [{"item": "windshield", "part_type": "glass", "amount_inr": 13000}]}'
```
Response `200`:
```json
{"claim_id": "CL-0117", "policy_no": "MP-1011", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "garage_id": "G-10", "description": "Windshield cracked", "status": "FAST_TRACK_APPROVED", "status_updated_at": "2026-12-12T15:53:06", "created_at": "2026-12-12T15:53:06", "last_customer_activity_at": "2026-12-12T15:53:06", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 12000, "...": "..."}
```

#### `POST /api/ops/claims/{claim_id}/messages`

Auth: `X-Ops-Key: ops-demo`  
Request body: `{"body": "We are checking it."}`

Example:
```bash
curl -X POST http://localhost:8000/api/ops/claims/CL-0117/messages -H "X-Ops-Key: ops-demo" -H "Content-Type: application/json" -d '{"body": "We are checking it."}'
```
Response `200`:
```json
{"id": 2, "claim_id": "CL-0117", "sender": "ops", "body": "We are checking it.", "created_at": "2026-12-12T15:53:07", "read_by_ops_at": null, "read_by_customer_at": null}
```

#### `GET /api/ops/claims/{claim_id}/messages`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/claims/CL-0117/messages -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"items": [{"id": 1, "claim_id": "CL-0117", "sender": "customer", "body": "Any update?", "...": "..."}]}
```

#### `PATCH /api/ops/claims/{claim_id}`

Auth: `X-Ops-Key: ops-demo`  
Request body: `{"status": "APPROVED", "note": "Checked documents"}`

Example:
```bash
curl -X PATCH http://localhost:8000/api/ops/claims/CL-0115 -H "X-Ops-Key: ops-demo" -H "Content-Type: application/json" -d '{"status": "APPROVED", "note": "Checked documents"}'
```
Response `200`:
```json
{"claim_id": "CL-0115", "policy_no": "MP-1002", "claim_type": "accident", "incident_date": "2026-11-18", "reported_at": "2026-11-19T12:00:00", "garage_id": "G-03", "description": "Collision at a junction, front grille and bonnet damaged.", "status": "APPROVED", "status_updated_at": "2026-12-12T15:53:07", "created_at": "2026-11-19T12:00:00", "last_customer_activity_at": "2026-11-19T12:00:00", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 21600, "...": "..."}
```

#### `GET /api/ops/renewal-reminders`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/renewal-reminders -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"items": [{"id": 1, "policy_no": "MP-1011", "kind": "ZERO_DEP", "source_claim_id": "CL-0117", "...": "..."}]}
```

#### `GET /api/ops/intakes`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/intakes -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"items": [{"intake_id": "IN-A1F2A7", "policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788", "claim_type": "accident", "...": "..."}]}
```

Intake IDs are random, so pick one up first:

```bash
INTAKE_ID=$(curl -s -X GET http://localhost:8000/api/ops/intakes -H "X-Ops-Key: ops-demo" | grep -o 'IN-[A-Z0-9]*' | head -1)
```

#### `GET /api/ops/intakes/{intake_id}`

Auth: `X-Ops-Key: ops-demo`  
Request body: none

Example:
```bash
curl -X GET http://localhost:8000/api/ops/intakes/$INTAKE_ID -H "X-Ops-Key: ops-demo"
```
Response `200`:
```json
{"intake_id": "IN-A1F2A7", "policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "declarations_json": "{\"driver_had_valid_licence\": true, \"alcohol_involved\": fa...", "garage_id": "G-10", "description": "Windshield cracked", "reason_code": "EXCLUSION", "reason_text": "The private car was being used commercially.", "payload_json": "{\"claim_type\": \"accident\", \"incident_date\": \"2026-12-12\",...", "created_at": "2026-12-12T15:53:06", "ops_state": "NEW", "...": "..."}
```

#### `PATCH /api/ops/intakes/{intake_id}`

Auth: `X-Ops-Key: ops-demo`  
Request body: `{"ops_state": "REVIEWED", "ops_note": "Called customer"}`

Example:
```bash
curl -X PATCH http://localhost:8000/api/ops/intakes/$INTAKE_ID -H "X-Ops-Key: ops-demo" -H "Content-Type: application/json" -d '{"ops_state": "REVIEWED", "ops_note": "Called customer"}'
```
Response `200`:
```json
{"intake_id": "IN-A1F2A7", "policy_no": "MP-1011", "reg_no": "GJ-01-WX-7788", "claim_type": "accident", "incident_date": "2026-12-12", "reported_at": "2026-12-12T15:00:00", "declarations_json": "{\"driver_had_valid_licence\": true, \"alcohol_involved\": fa...", "garage_id": "G-10", "description": "Windshield cracked", "reason_code": "EXCLUSION", "reason_text": "The private car was being used commercially.", "payload_json": "{\"claim_type\": \"accident\", \"incident_date\": \"2026-12-12\",...", "created_at": "2026-12-12T15:53:06", "ops_state": "REVIEWED", "...": "..."}
```

### Customer decisions

First file a claim that needs a customer decision:

```bash
curl -X POST http://localhost:8000/api/claims -H "Content-Type: application/json" -d '{"claim_id": "PC-7", "policy_no": "MP-1011", "claim_type": "glass", "incident_date": "2026-10-25", "reported_at": "2026-10-25T09:30:00", "garage_id": "G-10", "description": "Small crack in the windshield from a stone.", "declarations": {"driver_had_valid_licence": true, "alcohol_involved": false, "commercial_use": false, "cause": "collision"}, "documents_submitted": ["RC", "PHOTOS", "REPAIR_ESTIMATE"], "estimate": [{"item": "Windshield", "part_type": "glass", "amount_inr": 3500}, {"item": "Labour", "part_type": "labour", "amount_inr": 800}]}'
```

#### `POST /api/customer/claims/{claim_id}/decision`

Auth: `Authorization: Bearer <token>`  
Request body: `{"choice": "PROCEED"}`

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/PC-7/decision -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"choice": "PROCEED"}'
```
Response `200`:
```json
{"claim_id": "PC-7", "policy_no": "MP-1011", "claim_type": "glass", "incident_date": "2026-10-25", "reported_at": "2026-10-25T09:30:00", "garage_id": "G-10", "description": "Small crack in the windshield from a stone.", "status": "FAST_TRACK_APPROVED", "status_updated_at": "2026-12-12T15:53:07", "created_at": "2026-12-12T15:53:07", "last_customer_activity_at": "2026-12-12T15:53:07", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 3300, "...": "..."}
```

#### `POST /api/customer/claims/{claim_id}/withdraw`

Auth: `Authorization: Bearer <token>`  
Request body: none

Example:
```bash
curl -X POST http://localhost:8000/api/customer/claims/PC-7/withdraw -H "Authorization: Bearer $TOKEN"
```
Response `200`:
```json
{"claim_id": "PC-7", "policy_no": "MP-1011", "claim_type": "glass", "incident_date": "2026-10-25", "reported_at": "2026-10-25T09:30:00", "garage_id": "G-10", "description": "Small crack in the windshield from a stone.", "status": "WITHDRAWN", "status_updated_at": "2026-12-12T15:53:07", "created_at": "2026-12-12T15:53:07", "last_customer_activity_at": "2026-12-12T15:53:07", "new_activity": false, "unread_messages": 0, "estimated_payable_inr": 3300, "...": "..."}
```

## Level 3

Not included in this submission. The option I chose is **3B, the claims reviewer copilot**, because a person checks every suggestion before anything happens.

## What's done, what isn't

**Done:** customer app, ops app, shared backend, triage rules R1-R8, flags, payout, outbox notifications, SLA job (hourly and on demand), judging API.

**Not done:** no real email or SMS; demo-level login; uploaded files are open to anyone with the link; SLA breach alerts repeat on each run; ops-approved claims still show under "Needs decision"; Level 3 is not included.

## Data, resets, and tests

- Data lives in `backend/var/` and survives restarts. The whole directory is
  ignored by git because SQLite WAL (`-wal`/`-shm`) files live alongside the
  database.
- `POST /api/admin/reset` reseeds both databases, clears uploads, wipes chat and
  renewal reminders, and restores the 13 seed claims with their original
  statuses and counters.
- `backend/tests/e2e.py` walks the Phase 1 flows against a running API.
- `backend/tests/features_e2e.py` covers Phase 1.1: chat + unread counts, late
  documents, withdrawal, renewal reminders, custom garages, reset fidelity, and
  the unchanged contract shape.
- `npm run check` runs the supplied practice harness against the running API
  (all 7 practice claims match).

## Repository layout

```
backend/            FastAPI app, engine, seed, routers, tests
customer-app/       Mobile-first customer portal (React + Vite)
ops-app/            Desktop-first ops console (React + Vite)
data/               Synthetic policies, garages, seed + practice claims
check_practice.py   Supplied practice harness
```
