# ADR 0002: HTTP codes versus the `status` field

- **Status:** accepted
- **Date:** 2026-07-18

## Context

The contract in [`docs/specification.md`](../specification.md) defines six domain
outcomes in a `status` field:
`completed`, `refused`, `budget_exhausted`, `queued`, `provider_unavailable`,
`provider_outcome_unknown`.

It does not say which HTTP status code carries them. Left undecided, this
surfaces as a contradiction the first time idempotency lands: a replay carrying
a known key with a different body is naturally a `409 Conflict`, but there is no
`conflict` value in the `status` enum. Deciding it now costs a page; deciding it
in stage 3 means changing a published contract.

## Decision

**A domain outcome is always HTTP 200 with a `status` field. HTTP status codes
are reserved for protocol errors — cases where the gateway did not get far
enough to have a domain outcome at all.**

| Situation | Response |
|---|---|
| Answer produced | `200`, `status=completed` |
| Policy refused the request (e.g. streaming) | `200`, `status=refused` |
| Budget window exhausted | `200`, `status=budget_exhausted` |
| Provider confirmed it did not accept the request | `200`, `status=provider_unavailable` |
| Provider timed out, outcome unknown | `200`, `status=provider_outcome_unknown` |
| Malformed body: unknown field, bad enum value, missing or empty required field (including `idempotency_key`) | `422` |
| Known `idempotency_key`, different request hash | `409` |
| Gateway bug | `500` |

`queued` is part of the published contract but is never returned by this
implementation: background queueing is out of scope. The enum keeps the value so
it matches the specification instead of quietly narrowing it.

## Why this way round

**A budget exhaustion is not a server error.** If it came back as a `500`, every
client retry policy in the building would treat a deliberate financial decision
as a transient fault and hammer the gateway — which is the one thing a budget
control must not cause. The specification says as much: exhaustion is not
disguised as a technical failure.

**A provider timeout is not a `504` either.** A `504` tells the caller "the
upstream failed", and the honest answer is "we do not know whether it failed".
That difference is the entire point of `provider_outcome_unknown`: it is a
statement about our knowledge, not about the provider's state, and it is what
stops the caller from retrying into a double charge.

**The conflict case is genuinely protocol-level.** "You reused a key with a
different body" is not an outcome of processing the request; it is a refusal to
process it. `409` is right, and no `status` value is needed. Note that the body
here is perfectly well-formed — that is exactly what separates this case from
validation.

**One code for all shape errors, deliberately.** An earlier draft of this ADR
gave a missing or empty `idempotency_key` its own `400`, separate from the `422`
used for every other validation failure. That rule was invented rather than
reasoned: a missing required field *is* a malformed body, and singling out one
field would mean a hand-written exception handler that changes a number without
telling the caller anything new. `422` is what Pydantic produces, it carries a
structured description of what was wrong, and one consistent rule is easier to
implement against than a table of exceptions.

The distinction that actually matters is not `400` versus `422`. It is
*protocol error* versus *domain outcome* — and that one is worth the whole ADR.

## Consequences

- Clients branch on `status`, not on the HTTP code, for anything to do with
  money or quality. This must be stated in the README, because the default
  assumption runs the other way.
- Ordinary HTTP monitoring will show a flat 200 rate during a provider outage.
  That is intended, and the reason cost and outcome live in traces rather than
  in status-code dashboards.
- `422` comes free from Pydantic validation and is already covered by tests.
