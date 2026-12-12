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

## API contract

`POST /api/claims` and `/api/admin/*` are unauthenticated by design and never
return a 4xx for an invalid policy or exclusion — they return `200` with
`status: "REJECT_RECOMMENDED"` and a flag.

```http
POST /api/claims
{
  "claim_id": "PC-1",
  "policy_no": "MP-1006",
  "claim_type": "accident",
  "incident_date": "2026-12-01",
  "reported_at": "2026-12-01T20:00:00",
  "garage_id": "G-01",
  "description": "…",
  "declarations": { "driver_had_valid_licence": true, "alcohol_involved": false,
                    "commercial_use": false, "cause": "collision" },
  "documents_submitted": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
  "estimate": [{ "item": "Rear bumper", "part_type": "plastic", "amount_inr": 7000 }]
}
```

```json
{
  "claim_id": "PC-1",
  "status": "SUBMITTED",
  "flags": [],
  "estimated_payable_inr": 6750,
  "missing_documents": [],
  "notifications": ["ACK"]
}
```

Supporting endpoints: `GET /api/health`, `GET /api/meta`, `GET /api/garages`,
claim chat (`GET/POST /api/customer/claims/{id}/messages`,
`GET/POST /api/ops/claims/{id}/messages`),
`POST /api/customer/claims/{id}/withdraw`,
`POST /api/customer/claims/{id}/renewal-reminder`,
`GET /api/ops/renewal-reminders`, `POST /api/admin/reset` (restores the 13
seed claims), and `POST /api/admin/run-sla` (Phase 2 stub that keeps the
contract endpoint live).

The contract response shape is unchanged:
`claim_id`, `status`, `flags`, `estimated_payable_inr`, `missing_documents`,
`notifications`.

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
- `npm run check` runs the supplied practice harness. It targets the Phase 2
  SLA/automation contract, so treat it as a forward-looking sanity check rather
  than the Phase 1 acceptance gate.

## Repository layout

```
backend/            FastAPI app, engine, seed, routers, tests
customer-app/       Mobile-first customer portal (React + Vite)
ops-app/            Desktop-first ops console (React + Vite)
data/               Synthetic policies, garages, seed + practice claims
check_practice.py   Supplied practice harness
```
