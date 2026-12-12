# ClaimDesk — product note

## The problem

Filing a car claim is usually a paperwork tunnel: the customer does not know
what documents apply, whether the damage is covered, what the repair might pay,
or what happens next. On the other side, an ops team receives half-complete
claims with no narrative and spends its day chasing missing PDFs.

ClaimDesk Phase 1 makes the first five minutes feel obvious for the customer and
gives ops a queue it can actually triage.

## Who it is for

**The customer.** A policyholder after a minor collision, theft, flood, or
windshield break. They are probably on a phone, possibly standing next to the
car. They want to know: *Am I covered? What do I need? What will I get? What
happens now?*

**The ops team.** A shared claims desk working a mixed queue. They need a fast
scan of what is new, what is blocked on the customer, what needs a senior eye,
and what was rejected at intake. They need the full policy context without
switching systems.

## Product principles

1. **No dead ends.** If something is wrong — the policy is inactive, the cause
   is excluded, a document is missing — the customer is told plainly and early,
   not after six screens of typing.
2. **Say the number before asking for commitment.** The payout preview runs the
   same deterministic engine as submission. There is no "surprise" amount after
   filing.
3. **Ask only for what applies.** Document lists are per claim type. The flow
   never asks for an FIR on a windshield claim or a repair estimate on a theft.
4. **Partial is a valid state.** Customers can file without every document. The
   claim is parked in `DOCS_PENDING`, not thrown away, and the missing items are
   shown on the tracking page with an upload control.
5. **One source of truth.** Ops reads the claim's policy snapshot, never the
   policy master. The picture they see is the picture that was true at intake.
6. **Documentation is not a decision.** Invalid attempts are preserved for audit
   in a separate register. They never pollute the claims queue.

## Customer journey

### The happy path

1. **Find policy** — policy number + registration. The screen confirms holder,
   vehicle, cover period, IDV, and zero-dep status before continuing.
2. **What happened** — four large claim-type cards, one date, one cause, an
   optional description, and three quick declarations.
3. **Garage** — network and non-network options, with the network badge visible.
   Theft skips this step entirely.
4. **Documents & estimate** — each required document has a single "I have it"
   action or a file upload. The repair estimate is optional and editable line by
   line (part type matters: metal depreciates by age, plastic and paint by a flat
   rate, glass and labour not at all).
5. **Review** — the payout preview, a plain-language breakdown, the NCB advisory
   when relevant, and a final submit.

After filing, the customer lands on a tracking page with a four-step progress
rail, the documents still outstanding, the payout breakdown, the estimate, the
activity timeline, and a support reference.

### Filing without an estimate

The most common real-world case: the customer has not been to a garage yet.
They can submit with RC, licence, and photos. The claim enters `DOCS_PENDING`
with `REPAIR_ESTIMATE` missing. From tracking they can add the estimate later;
the claim is re-evaluated, the document marked present, and the status and payout
updated by the same engine.

### When the guardrail fires

- **Inactive policy** — the cover period is checked against the incident date
  before the wizard opens. The attempt is written to the invalid-intake register
  with a reason, never to the claims queue.
- **Excluded cause** — mechanical/electrical breakdown and wear and tear are
  stopped inline with a "heads up" before submission. The attempt is still
  recorded for follow-up.

### The NCB advisory

A small claim can cost more than it pays if it resets a no-claim bonus. The
preview compares the payout with `ncb_percent × base_od_premium` and, when the
bonus at stake is larger, says so before the customer submits. The decision stays
with the customer in Phase 1.

## Ops console

- **Queue** — status tabs with live counts, search across claim/policy/vehicle,
  claim-type and sort filters, and a dense table with the estimated payout and a
  missing-documents flag. Stat cards summarize what is in flight.
- **Claim workspace** — claim summary, document grid, declarations and coverage
  context, editable estimate, payout engine breakdown, activity trail, and a
  sticky action panel for status changes with an optional internal note.
- **Invalid intakes** — a documentation-only register with reason codes, the
  captured payload, and a record-keeping state (`NEW`, `REVIEWED`,
  `CLOSED_FOR_RECORD`) plus an internal note.

The action panel only offers transitions the state machine allows, and every
change writes an audit entry and a customer-visible notification.

## Empty, loading, and error states

- Lookup failures are inline, specific, and never wipe the form.
- The wizard disables submission until the preview has loaded, then shows an
  explicit "something went wrong, try again" state rather than a silent spinner.
- The queue, intakes register, claim tracking, and activity timeline all have
  designed empty states.
- Ops login explains the shared passcode model and keeps the key in
  `sessionStorage`.

## Phase 1.1 additions

These extend the same claim without changing the contract endpoint or the
policy master.

- **Private chat.** Each claim has a message thread between the customer and the
  claims desk. Reading a thread marks the other side's messages read; the ops
  queue shows how many customer messages are unseen. Chat writes an audit entry
  per message but never a notification.
- **Late documents.** The tracking page exposes "Add document" only for required
  documents that are still missing. A document uploaded or marked after filing
  is tagged "Added after filing", and customer activity moves the claim back to
  the top of the ops queue.
- **Withdrawal.** A customer can withdraw a `SUBMITTED`, `MANUAL_REVIEW`,
  `FAST_TRACK_APPROVED`, or `APPROVED` claim before settlement. The dialog
  states the payout forgone and the no-claim bonus preserved; the audit entry
  records both amounts. Withdrawal is never available to ops.
- **Zero-dep transparency.** When depreciation reduces a payout and zero-dep was
  not applied, the breakdown explains it in exact rupees: either the policy has
  no add-on, or the add-on is exhausted. The first case offers a renewal
  reminder, stored once per policy and surfaced in the ops console.
- **Customer-provided garage.** Besides network garages, the wizard accepts an
  "Other garage" name/address/phone. The claim snapshots it as out-of-network
  (`garage_id` stays `NULL`) and never inserts anything into the garage master.

## Explicitly out of scope for Phase 1

- Full R1–R8 rules persistence and configurable policy rules
- Risk flags, reminders, SLA automation, and auto-close jobs
- NCB accept/withdraw as a formal customer decision
- A conversational Level 3 agent
- Real authentication, user accounts, or role management
- Payment/settlement execution

The Phase 2 practice harness (`npm run check`) exercises the SLA and automation
contract. It is a forward-looking gate, not a Phase 1 acceptance claim.

## What success looks like

- A first-time customer files a clean claim in under three minutes on a phone.
- The payout shown before filing equals the payout on the filed claim.
- A claim filed without an estimate is still recoverable from tracking.
- Ops never has to open the policy database to understand a claim.
- Invalid attempts are visible for audit without inflating the working queue.
