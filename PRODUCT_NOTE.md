# Product note: ClaimDesk

Name: Yuva T

## 1. Who I'm building for

Customer: a car policyholder filing a claim, usually on a phone. They need to know if it is covered, which documents to upload and the claim status.

Ops: a claims executive reviewing many claims a day. They need to see which claims need action and why.

## 2. My bet

No surprises. The customer sees the estimated amount before filing and updates after it. Ops sees why each claim is there.

See it: the review step, the claim page, and the “Why it’s here” column.

## 3. My two screens

Customer (claim page)
```text
+-------------------------------------+
| Approved            ₹11,000         |  <- the amount and what's next
| Updates: We've got your claim       |
| Documents   |   Payout breakdown    |
+-------------------------------------+
```
Ops (queue)
```text
+----------------------------------------------------------+
| Open 9 | Overdue 4 | Needs decision 2 | Chasing docs 5   |
| Claim    Status        Why it's here            Payout   |
| CL-0113  Docs pending  Overdue, 3 documents     ₹2,000   |  <- why it's here
+----------------------------------------------------------+
```

## 4. My assumptions

- A document counts as submitted once it is uploaded or marked available. Its contents are not checked.
- The repair amounts are what the customer enters. They are not verified with the garage.
- When the payout is lower than the no-claim bonus at stake, the claim waits until the customer chooses.

## 5. Plan and cuts

Plan: Level 1 first, then Level 2. Cut: Level 3, real login, real email or SMS, payments.
