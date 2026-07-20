# 🚀 Netaro: Founding Engineer III — Atomic Settlement Interview

> **Timebox:** 55 minutes maximum  
> **Stack:** Python, FastAPI, PostgreSQL, SQLAlchemy  
> **Primary signal:** Financial correctness under concurrency and uncertainty

## The Netaro Standard

Netaro moves high-value industrial capital across borders. The hard part is ensuring that a timeout, retry, worker crash, or duplicate request cannot create, lose, or move the same money twice.

This repository contains an intentionally flawed settlement service. Repair and defend it. Correct partial work with an honest risk assessment is better than broad, unproven code.

## AI and recording rules

- Record the entire screen and all AI interactions.
- AI tools and official documentation are allowed and expected.
- Challenge unsafe suggestions and verify generated code.
- Stop at 55 minutes.
- Your final action must be a Git commit. Show the hash before stopping the recording.
- Upload time is excluded, but no work may change after the recorded commit.
- Keep your implementation private. Do not open a public pull request, issue, or
  discussion containing your solution.

## Business operation

```http
POST /settlements
Idempotency-Key: invoice-2026-0042
X-Owner-ID: acme-industrial
Content-Type: application/json

{"amount_usd":"500000.00","target_currency":"PHP"}
```

The service must:

1. Read a quote from the current immutable FX snapshot.
2. Reserve customer USD with balanced ledger postings.
3. Commit before external provider I/O.
4. Initiate payout with a stable operation ID.
5. Consume, release, or retain the reservation from an authoritative outcome.
6. Recover safely from duplicate requests and worker crashes.

## Provider contract

- `PAID`: payout definitely occurred.
- `UNPAID`: payout definitely did not occur.
- Timeout or `UNAVAILABLE`: result is unknown; money may or may not have moved.
- `PROCESSING`: operation exists but is not final.
- `NOT_FOUND`: the provider authoritatively reports that no operation exists.

The provider supports idempotent initiation and later lookup using `operation_id`.

## Required invariants

1. Customer balances never become negative.
2. Every journal balances per currency.
3. One owner/idempotency-key pair creates one settlement and one reserve effect.
4. Provider waits hold no database transaction, connection, or row lock.
5. Unknown payout outcomes never release funds and never trigger blind retry.
6. Success consumes a reservation once; definitive failure releases it once.
7. Ambiguous outcomes retain exactly one reservation.
8. Expired worker claims are automatically recoverable.
9. Stale workers cannot finalize after a newer worker reclaims the attempt.

## Mission

### 1. Write the safety model

In `ADR.md`, state:

- the three most important invariants;
- what PostgreSQL can make atomic;
- what it cannot make atomic with the provider;
- authoritative versus ambiguous outcomes.

### 2. Repair reservation and idempotency

Ensure that:

- concurrent unique settlements cannot overspend;
- concurrent same-key requests create one settlement and reserve;
- a changed payload with the same key conflicts;
- account locks use deterministic order;
- insufficient funds leave no partial rows;
- money uses `Decimal`/`NUMERIC`.

PostgreSQL—not a process-local mutex—is the correctness boundary.

### 3. Repair payout and reconciliation

Ensure that:

- settlement UUID is the stable provider operation ID;
- timeout/unavailable becomes `PENDING_RECONCILIATION` and retains funds;
- recovery looks up before any re-initiation;
- re-initiation is allowed only after authoritative `NOT_FOUND`;
- expired claims can be reclaimed automatically;
- reclaim increments a fencing token;
- stale finalization is rejected;
- terminal journal effects are idempotent.

### 4. Test the safety properties

Make the focused suite pass and add at least one regression test for a bug you fixed. Use PostgreSQL for concurrency behavior.

### 5. Finish the scaling ADR

In no more than 250 words, explain where this design breaks first at 10,000 requests per second. Address hot rows, database/WAL pressure, provider dispatch, reconciliation scheduling, and rate snapshots across replicas. Do not claim distributed exactly-once execution.

## Out of scope

- Front end
- Authentication and onboarding
- Real LP/provider integrations
- Fees, slippage, and liquidity capacity
- Production message broker and observability stack
- Multi-region deployment
- Generalized multi-currency accounting

## Definition of done

You should be able to answer:

> If the API, worker, connection, or payout request fails at any instruction boundary, exactly where is the money and what safely happens next?
