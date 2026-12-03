# ADR 0002: Tenant-keyed idempotency and reconciliation for compare runs

Status: accepted for the learning lab.

## Context
A compare run is cheap here, but the same pattern applies to paid model calls and stored evidence.
A caller that loses a response must be able to find out whether the run happened, without running
it twice and without reading another tenant's data.

## Decision
- The Idempotency-Key (or a key derived from the canonical request body) is unique per tenant.
- A replay with the same key and body returns the stored result with `replayed: true`.
- The same key with a different body is `IDEMPOTENCY_CONFLICT` (409).
- When the store commits but the acknowledgement is treated as lost, the API answers 202 with
  `status: unknown_outcome`. Replaying the key reconciles to the stored run.
- Retries are bounded (two retries, backoff 50 to 200 ms) and only for transient errors. Invalid
  model output is never retried.

## Consequences
- Deadlines are enforced with cancellation at each strategy. A timed-out strategy is reported as such
  and does not block the other strategies.
- The fault injection that demonstrates these paths is refused unless `MODEL_PROVIDER=fixture`.
