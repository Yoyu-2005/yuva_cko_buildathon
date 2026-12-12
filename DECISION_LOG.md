# ClaimDesk — decision log

Decisions are listed with the alternative we rejected and the reason. The log
covers Phase 1; Phase 2 items are called out explicitly.

## Architecture

### Two frontends, one backend

**Decision:** Separate React apps for customers (`:3000`) and ops (`:3001`),
both talking to one FastAPI service (`:8000`).

**Rejected:** A single app with a role toggle. The two audiences have opposite
layout needs (mobile-first wizard vs. dense desktop table) and a toggle invites
accidental coupling. Separate apps also make the trust boundary visible: the
ops app sends `X-Ops-Key`, the customer app sends a scoped token.

### Two SQLite databases with a policy snapshot

**Decision:** `valid_policies.db` holds policies and garages and is read-only at
runtime. `current_claims.db` holds claims, documents, estimates, audit,
notifications/outbox, and invalid intakes. Each claim stores a full policy and
garage snapshot at intake.

**Rejected:** One shared database, or joining claims to live policies at read
time. A snapshot gives ops a stable, auditable view ("what we knew when the
claim was filed") and enforces the rule that ops never reads the policy master.
The master stays a pure intake guardrail.

### Raw `sqlite3`, no ORM

**Decision:** Small repository functions with explicit SQL and `sqlite3.Row`.

**Rejected:** SQLAlchemy/Alembic. Phase 1 has six tables and a deterministic
seed; an ORM would add migration surface without buying anything. The database
is recreated by `POST /api/admin/reset`, so schema drift is not a concern yet.

### React + Vite + custom CSS

**Decision:** JavaScript/JSX, React Router, hand-written CSS with a small token
system. npm workspaces + `concurrently` for the three processes.

**Rejected:** A component library. The customer surface needed a distinctive,
warm mobile feel and the ops surface a dense, dark-rail console; a shared kit
would have meant fighting defaults in both directions. Shared primitives live in
each app's `ui.jsx`.

## Identity and access

### Policy number + registration, signed scoped token

**Decision:** Policy lookup is public; starting a session requires the matching
registration number. The API returns an HMAC-signed token (24h TTL, claim/policy
scope) stored in `sessionStorage`. Tracking, uploads, and estimate edits require
it.

**Rejected:** Real accounts, passwords, OTP, or JWTs with a third-party library.
Phase 1 explicitly excludes auth. HMAC over a compact payload is enough to keep
one customer's claim URLs from leaking into another's, and keeps the demo
zero-friction. The secret is environment-overridable for deployment.

### Shared ops passcode

**Decision:** `X-Ops-Key` compared against `OPS_KEY` (default `ops-demo`).

**Rejected:** Per-user ops accounts. Out of scope, and a shared desk is the
stated operating model. The passcode is not a security boundary; it is a
demo-appropriate gate that keeps the console off the public navigation.

## Claims engine

### One engine for preview and submission

**Decision:** `POST /api/customer/preview` and `POST /api/customer/claims` both
call the same `evaluate_payload` path. Preview returns the same payout object
the filed claim will store.

**Rejected:** A lightweight estimate for the UI and a separate authoritative
calculation at submission. Parity is a product promise ("the number you saw is
the number we filed"), and duplicated logic is exactly how estimates drift.

### Deterministic depreciation and deductions

**Decision:**

- Deductible: ₹1,000.
- Plastic/rubber 50%, fibreglass 30%, glass 0%, paint 25%, labour 0%.
- Metal by whole months since first registration: ≤6 → 0%, 7–12 → 5%,
  13–24 → 10%, 25–36 → 15%, 37–48 → 25%, 49–60 → 35%, >60 → 40%.
- Zero-dep waives depreciation on the first two approved claims.
- Theft payout is IDV minus the deductible.
- Payout is clamped to `[0, IDV]`, with Decimal half-up rounding.

**Rejected:** A configurable rules engine. Phase 1 is judged on deterministic,
explainable outcomes. The part-type table doubles as the customer-facing
explanation: every rupee of depreciation is shown on the breakdown.

### Statuses and transitions

**Decision:** A single state machine (`SUBMITTED`, `DOCS_PENDING`,
`MANUAL_REVIEW`, `SENIOR_REVIEW`, `CUSTOMER_CONFIRMATION_PENDING`,
`FAST_TRACK_APPROVED`, `APPROVED`, `REJECT_RECOMMENDED`, `REJECTED`, `SETTLED`,
`AUTO_CLOSED`) with an explicit allowed-transition map. The ops UI only offers
legal moves. Invalid/excluded claims are computed as `REJECT_RECOMMENDED`;
missing documents produce `DOCS_PENDING`; otherwise `SUBMITTED`.

**Rejected:** Free-form status edits. The state machine keeps audit history
coherent and prevents "approve a rejected claim" style drift while still
allowing the review path back from `REJECT_RECOMMENDED`.

### Estimate-later is a first-class path

**Decision:** A claim may be filed without a repair estimate. It lands in
`DOCS_PENDING` with `REPAIR_ESTIMATE` missing. Uploading/adding the estimate
later marks the document present, re-runs coverage and payout, and advances the
claim when nothing else is missing.

**Rejected:** Blocking submission until an estimate exists. Most customers file
before visiting a garage; forcing an estimate creates fake numbers. The
tracking page exposes the gap instead.

### Invalid intakes are not claims

**Decision:** Failing the intake guardrail (inactive policy or an excluded
cause) writes to `invalid_intakes` with a reason code/text and the captured
payload. The ops register is documentation-only (`NEW`, `REVIEWED`,
`CLOSED_FOR_RECORD` + internal note). Deduplication is by policy + incident date
+ reason within 10 minutes.

**Rejected:** Filing a `REJECT_RECOMMENDED` claim for every bad attempt. That
would inflate queue metrics and mix dead leads with real work. Keeping the
payload preserves the audit trail without pretending it is a claim.

## Contract endpoints

### `POST /api/claims` never returns 4xx for bad policy/exclusion

**Decision:** Unauthenticated, deterministic, and always `200`. Inactive policy
or exclusion → `status: "REJECT_RECOMMENDED"` with `POLICY_INACTIVE` or
`EXCLUSION` in `flags`. An unknown policy number also returns `200` with a
rejection recommendation instead of a 404, so automation never has to special
case transport errors.

**Rejected:** REST-pure 404/422 for bad input. The contract is an automation
interface; a rejection is a business outcome, not a transport failure.

### Response shape

**Decision:** `claim_id`, `status`, `flags`, `estimated_payable_inr`,
`missing_documents`, `notifications`. Notifications are `ACK` plus
`DOCS_MISSING` only when the claim is valid and documents are missing.

**Rejected:** Returning the full claim object. Keeping the contract small makes
hidden-test comparison stable and forces the UI to use dedicated read models.

## Data and seeding

### Reset restores the exact seed

**Decision:** `POST /api/admin/reset` recreates both databases, clears uploads,
rebuilds policies/garages from `data/`, and inserts the 13 seed claims with their
recorded statuses, approved amounts, reminder counters, documents, and
estimates. Seed claims are hydrated with policy snapshots from `policies.json`.
Triage is not recomputed on reset.

**Rejected:** Re-deriving seed statuses through the engine. The seed represents
historical operating state; recomputation would rewrite settled amounts and make
demo narration non-reproducible.

### IST-naive timestamps

**Decision:** Store ISO datetimes as naive IST (`Asia/Kolkata` wall clock).

**Rejected:** UTC storage with client-side conversion. The supplied data and
seed claims are IST wall-clock; mixing zones would shift incident and reminder
dates used by the rules. A production build would store UTC and convert at the
edge.

## Frontend experience

### Four-step wizard, not a form

**Decision:** What happened → Garage (skipped for theft) → Documents & optional
estimate → Review. The step rail is visible, steps are editable, and the review
step blocks submission until the preview resolves.

**Rejected:** A single long form. Splitting by mental model keeps each screen
short on a phone and gives the guardrail a natural place to stop the journey
early.

### Payout breakdown + NCB advisory before submission

**Decision:** Show gross estimate, depreciation, zero-dep application,
deductible, and net payout. Compare the payout with
`ncb_percent × base_od_premium` and show a warning when claiming would reset a
more valuable bonus.

**Rejected:** Hiding the mechanics behind a single number. Trust is the product;
customers should be able to audit every subtraction.

### Ops reads the snapshot, action panel is sticky

**Decision:** The claim workspace shows the policy/vehicle data captured at
intake, a document grid, declarations, editable estimate, engine breakdown, and
audit trail. Status changes live in a sticky right-hand panel.

**Rejected:** A modal-driven action flow. Reviewers work down a queue; keeping
the decision controls visible while reading evidence is faster.

## Phase 1.1 decisions

### Chat is its own table, separate from notifications

**Decision:** `claim_messages` stores private customer/ops messages with
per-side read timestamps. Reading a thread marks the other side's messages read;
the ops queue counts unread customer messages. Each message writes an audit
event. Messages never create notification rows.

**Rejected:** Reusing the notifications outbox for chat. Notifications are
one-way, customer-facing events; a conversation needs authorship, read state,
and an ops-side inbox. Keeping them separate also preserves the rule that the
contract endpoint's outbox is untouched by filing.

### Withdrawal is a status, customer-only

**Decision:** `WITHDRAWN` is a terminal status reachable only through
`POST /api/customer/claims/{id}/withdraw` from `SUBMITTED`, `MANUAL_REVIEW`,
`FAST_TRACK_APPROVED`, or `APPROVED`. It is removed from the ops transition list
and rejected by the shared status updater. The audit entry records both the
payout forgone and the no-claim bonus preserved.

**Rejected:** Letting ops withdraw on the customer's behalf. The product rule is
that withdrawal is the customer's decision; keeping it off the ops panel avoids
a silent reversal of a filed claim.

### Renewal reminders are one row per policy and kind

**Decision:** `renewal_reminders` is keyed by `(policy_no, kind)`, with the due
date taken from the policy snapshot. Opting in is idempotent: one
`RENEWAL_REMINDER_SET` notification and audit entry when the reminder becomes
active. Dismissing sets `DISMISSED`; opting in again reactivates the same row.

**Rejected:** One reminder per claim. The reminder is about the policy renewal,
not the individual incident, so two claims on one policy should not create
duplicate renewal prompts.

### Custom garages live only on the claim snapshot

**Decision:** A customer-provided garage is validated in `validate_payload`
(name required, loose phone, optional address), stored in
`garage_snapshot_json` with `garage_id = NULL` and `{"custom": true,
"network": false}`, and never written to `garages`. If both `garage_id` and a
custom garage are sent, the custom garage wins.

**Rejected:** Inserting customer garages into the master. The garage master is
synthetic network data; letting free-text customer entries mutate it would blur
the cashless-network boundary and pollute the lookup.

## Known trade-offs

- The ops passcode and HMAC secret are demo defaults, not production secrets.
- The customer session token lives in `sessionStorage`, so a new tab requires a
  fresh registration check. That is acceptable for Phase 1 and avoids persistent
  tracking on shared devices.
- Uploaded files are stored on local disk and served from `/uploads`; no virus
  scanning, size quotas beyond the API check, or signed URLs.
- Notifications are an outbox table, not a delivery integration.
- SLA automation and auto-close are stubbed for Phase 2; renewal reminders are
  stored and shown, but no message is actually delivered yet. The practice
  harness is not a Phase 1 gate.
