# Specification: LLM cost and routing

The problem statement this lab implements, from Alexander Polomodov's book on
system design interviews for applied and AI/ML problems.

The goal is to turn an architectural problem statement into a minimal working
project: implement the critical path of an LLM gateway and check in practice how
model routing, budgets, data sensitivity, caching, retries, fallback, quality and
observability actually connect.

> This document is the source of truth for **requirements**. What is currently
> implemented is tracked in [traceability.md](traceability.md); what runs today
> is described in [README.md](../README.md). Where the two disagree, this file
> states the intent and traceability states the reality.

## Problem statement

Build an LLM gateway for several internal products: a RAG assistant, a support
copilot, summarisation, a coding assistant and internal automation. A product
sends a request to a single API; the gateway classifies the scenario, applies
policy, selects a model, manages context and budget, handles cache, retries and
fallback, and then records cost and outcome.

The gateway must not automatically pick the strongest model for every request.
Its job is to deliver sufficient quality at a reasonable cost, given the
scenario, the complexity, the budget, the data sensitivity and the latency
requirements.

The primary metric is **cost per solved task**, not the price of an individual
request. If a cheap model causes repeat requests or escalations, the total cost
can end up higher.

### Functional requirements

- provide a single LLM entry point for product services;
- route requests by scenario, complexity, tenant, data sensitivity, latency class
  and budget tier;
- store versioned policies and prompt templates;
- limit input and output tokens, truncate context and validate response format;
- support a single strong model, static rules, and a cascade of a cheap and a
  strong model;
- apply exact and semantic caching, as well as provider prompt caching where it
  is safe and useful;
- perform fallback between models and providers only under an explicit policy;
- atomically reserve budget before calling the provider;
- guarantee idempotency of repeated requests;
- handle an unknown provider outcome as a distinct case;
- attribute cost to tenant, product, feature and solved task;
- observe quality, latency, tokens, cache hits and cost;
- change policy without redeploying every gateway client.

### Non-functional requirements

- predictable cost;
- resilience to provider failures;
- compliance with sensitive-data rules;
- controlled quality degradation that is visible to the product;
- policy review, audit and rollback;
- no double budget charging on retries and timeouts.

## Scope of the first version

In the MVP all model calls go through the gateway. Mock provider adapters are
used first, so the project runs locally with no paid account and no secrets.
Real providers may be added as separate adapters once the critical path is
covered by tests.

Out of scope for the first version:

- training in-house foundation models;
- customer billing and a budget management UI;
- detailed chargeback between teams;
- deep GPU cluster optimisation and reserving dedicated capacity;
- unifying all errors of existing LLM providers;
- full policy simulation before release;
- protection against every possible form of abuse.

## External API

### Generate a response

```http
POST /v1/generate
Content-Type: application/json
```

```json
{
  "scenario": "support_diagnostics",
  "tenant_id": "demo",
  "user_id": "user-42",
  "sensitivity_class": "internal",
  "latency_class": "interactive",
  "budget_tier": "standard",
  "prompt_template_id": "support-v1",
  "context_references": ["kb://article/123"],
  "desired_output_schema": "support-answer-v1",
  "stream": false,
  "idempotency_key": "9ecb04f4-cc3e-43b7-981a-9fd0ece7859c"
}
```

```json
{
  "status": "completed",
  "selected_model": "mock-strong-v1",
  "output": {
    "answer": "...",
    "needs_human": false
  },
  "token_usage": {
    "input": 1840,
    "output": 276
  },
  "cost_estimate": {
    "amount": "0.00",
    "currency": "configured"
  },
  "policy_decision": {
    "policy_version": "routing-v1",
    "route": "strong",
    "reason": "complex_diagnostics"
  },
  "trace_id": "01JZ8X2J8G81R2Y16B8H4R0H3F"
}
```

The `amount` field is a decimal **string**, not a number. Money inside the
gateway is stored as integers in microcents and never passes through a float,
including during response serialisation. See [ADR 0001](adr/0001-stack.md).

The `status` field takes one of:

- `completed`;
- `refused`;
- `budget_exhausted`;
- `queued`;
- `provider_unavailable`;
- `provider_outcome_unknown`.

Budget exhaustion is not disguised as a technical failure. The gateway returns an
explicit status, applies a pre-agreed cheap mode, or asks for confirmation,
depending on the scenario policy.

## Critical path

```mermaid
flowchart LR
    A[Product request] --> B[Auth and data policy]
    B --> C[Scenario and template]
    C --> D{Cache}
    D -->|hit| J[Response and trace]
    D -->|miss| E[Tokens and context]
    E --> F[Route and upper cost estimate]
    F --> G[Atomic budget reservation]
    G --> H[Provider adapter]
    H --> I[Reconcile actual spend]
    I --> J
```

Processing sequence:

1. Check authentication, authorisation and the data sensitivity policy.
2. Classify the scenario and select a template version.
3. Check the cache.
4. Count tokens and apply the context budget policy.
5. Select a route and estimate the upper cost of the whole permitted chain of
   attempts.
6. Atomically reserve budget against the pair `tenant_id + idempotency_key`.
7. Call the provider with a stable idempotency key, if it supports one.
8. Settle the reservation against confirmed spend, refund it on a confirmed
   rejection before acceptance, or hold it on an unknown outcome.
9. Write the result to the cache, the trace and the cost attribution system.

## Budget and unknown-outcome protocol

The budget ledger is the source of truth for admitting a request. A record is
unique by the pair `tenant_id + idempotency_key` and stores `request_id`, the
request hash, the estimate, the actual spend, the attempts, the provider usage
identifier, the reconciliation deadline, and a state:

| State | Meaning |
|---|---|
| `reserved` | The upper cost estimate is reserved before the model call |
| `settled` | The provider confirmed the spend; the remainder of the reservation is released |
| `refunded` | Confirmed that the provider did not accept the request |
| `unknown` | The outcome is unknown; the reservation is held until reconciliation |

A repeat with the same key and the same hash receives the original reservation
and result. The same key with a different request is rejected. A single usage
identifier cannot be charged twice.

A new reservation is created atomically only if the sum of settled spend, active
and unknown reservations, together with the new estimate, does not exceed the
current window's limit. If a confirmed charge unexpectedly exceeds the
reservation, the quota is frozen and the discrepancy is recorded as an incident.

A confirmed rejection before acceptance permits a retry. **A timeout means
`unknown`, not a confirmed rejection**: a blind retry or fallback at that moment
can double the spend. Such a reservation is closed only after reconciliation
against a response, a usage identifier, or a provider export.

If reconciliation of an `unknown` is overdue, the gateway enters a conservative
mode: it blocks expensive and parallel routes, reduces token limits, queues
background tasks and notifies the budget owner. Being overdue is not in itself
grounds to release the reservation.

## Reference load profile

The numbers below exist to test architectural decisions and are not a universal
production norm:

- 1.2 million logical requests per day;
- peak load of 60 requests/s;
- on average 2,000 input and 300 output tokens per attempt;
- 8% of requests need one retry, attempt multiplier 1.08;
- mean attempt duration 2.5 s, p95 6 s;
- one raw trace occupies 2 KB without indexes or replication.

Derived values:

| Metric | Value |
|---|---:|
| Attempts per day | 1.296 million |
| Input tokens per day | 2.592 billion |
| Output tokens per day | 388.8 million |
| Peak input token throughput | 129,600 tokens/s |
| Peak output token throughput | 19,440 tokens/s |
| Mean concurrent attempts | 162 |
| Slots with 30% headroom | 211 |
| Raw traces | about 2.6 GB/day and 78 GB/30 days |

Daily generation cost:

```text
2592 × C_in + 388.8 × C_out
```

`C_in` and `C_out` are the current weighted prices of a million input and output
tokens across the selected routes. Provider prices are deliberately not baked
into the problem statement: they must come from configuration. A 25% growth in
average context increases input token throughput, and the corresponding share of
cost, by the same 25%.

## Routing strategy

The project must make it possible to compare three approaches:

1. **A single strong model.** Quality is easier to control, but high cost and
   latency spread to every scenario.
2. **Static rules.** The route is explainable and cheap, but accounts poorly for
   the complexity of a specific request.
3. **A cascade.** Simple cases stay on the cheap route; doubtful ones escalate to
   the strong model or to a human.

The baseline MVP policy is a cascade with static constraints: the cheap route is
used only where its quality is confirmed by an evaluation set. Sensitive data is
never sent to a forbidden model, even if that model is cheaper.

Fallback is part of the product contract. If the strong model is unavailable, the
gateway explicitly states that deep analysis is unavailable, queues a background
task, or routes the case to a human. Silent quality degradation is not permitted.

## Caching

The cache is treated as derived data. The key must include at least:

- the model;
- the prompt template version;
- the context retrieval and truncation policy;
- source versions;
- the tenant scope;
- the security policy.

Exact caching suits repeated deterministic requests. Semantic caching can be
useful for FAQs but requires separate validation for policies, user data and
ACLs. Provider prompt caching is applied only as an optimisation of a repeated
prefix and does not replace the gateway's own correctness policy.

## Observability and quality

Every trace links:

- the selected model and the routing reason;
- the policy and template version;
- input and output tokens;
- cache hit;
- attempts and the outcome of each call;
- estimated and actual cost;
- tenant, product, feature and experiment;
- the task outcome, once it becomes known.

A dashboard must show not only the total bill but also the cost–quality frontier,
expensive scenarios and budget states. Quality checking depends on the product:
for support, the escalation rate matters; for RAG, grounding in sources and
citation correctness; for code, whether tests pass; for summarisation, factual
consistency.

## Operational invariants

- one logical request creates no more than one financial reservation;
- `reserved` and `unknown` reduce the available quota;
- policy changes only through review, audit and a versioned release with
  rollback;
- savings never breach the security boundary;
- cost is measured against the task outcome, not the token count alone;
- a change to routing or context truncation is validated against the quality
  evaluation set.

## Implementation plan

1. **Walking skeleton.** `POST /v1/generate`, a mock provider adapter, and a full
   local run.
2. **Policies and templates.** A versioned registry, scenario classification and
   an explainable route decision.
3. **Budget and idempotency.** Atomic reservation, request replay and protection
   against double charging.
4. **Routing.** Rules, cascade, and several interchangeable model adapters.
5. **Context and cache.** Token limits, a composite key and safe invalidation.
6. **Failures.** Retry only after a confirmed rejection, the `unknown` state,
   reconciliation and explicit fallback.
7. **Observability.** Traces, cost per solved task, an evaluation set and a
   cost–quality dashboard.
8. **Scale check.** The load scenario from this statement, and tail latency
   measurement.

The concrete stack is chosen in the first ADR, after comparing minimal
complexity, reproducibility of the local run, and fitness for implementing an
atomic budget ledger.

> The order in which these are actually built, and which of them are cut, is
> decided in [README.md](../README.md) and the ADRs. Notably, step 8 is cut:
> load-testing a mock adapter measures the HTTP framework, not the gateway.

## MVP acceptance criteria

- all model calls go through the gateway;
- `POST /v1/generate` implements the contract and returns explicit statuses;
- policy accounts for scenario, complexity, sensitivity, latency and budget;
- policies are versioned, reviewed and support rollback;
- exactly one budget reservation is created atomically before the provider call;
- a repeat with the same key does not create a new financial operation;
- an unknown outcome holds the reservation and is closed only after
  reconciliation;
- the cache key accounts for model, template, context, sources, tenant and
  security;
- the cheap route is validated against the quality evaluation set;
- sensitive data does not reach a forbidden model;
- traces make it possible to compute cost per solved task;
- a load test reproduces the reference profile, including latency tail;
- savings are not accompanied by hidden quality degradation.

---

Contribution guidelines are in [CONTRIBUTING.md](../CONTRIBUTING.md); the project
is MIT licensed, see [LICENSE](../LICENSE).
