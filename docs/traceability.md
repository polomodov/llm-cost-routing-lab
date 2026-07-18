# Traceability: 13 functional requirements

The specification's functional requirements, numbered here rather than in
[specification.md](specification.md). The spec text stays frozen and unnumbered;
this file carries the identifiers, the verbatim quote of each requirement, its
honest status, and the evidence.

**Rule:** no row may sit at `partial` without saying what is missing. "Partial"
with no explanation is how a project talks itself into believing it is nearly
done.

**Status after stage 1: 1 done, 2 partial, 10 not started.**

Stage 1 moved nothing in this table, and that is recorded rather than smoothed
over: it delivered the cascade economics, which is analysis rather than
implementation. A stage that produces understanding instead of features should
show up here as a flat line.

| ID | Requirement (verbatim, from specification.md) | Status | Evidence / what is missing |
|---|---|---|---|
| FR-01 | "provide a single LLM entry point for product services" | done | `POST /v1/generate` in `src/gateway/app.py`; contract covered by `tests/test_api.py` |
| FR-02 | "route requests by scenario, complexity, tenant, data sensitivity, latency class and budget tier" | not started | Stage 5. Stage 0 always takes the strong route and says so in `policy_decision.reason = single_strong_route_only` |
| FR-03 | "store versioned policies and prompt templates" | not started | Stage 5. `POLICY_VERSION` is a constant, not a registry |
| FR-04 | "limit input and output tokens, truncate context and validate response format" | not started | `estimate_input_tokens()` is a deterministic placeholder, not tokenisation. `desired_output_schema` is accepted and ignored |
| FR-05 | "support a single strong model, static rules, and a cascade of a cheap and a strong model" | not started | Stage 2. Two model cards exist; only the strong one is ever selected. The cascade is *analysed* in [cascade-economics.md](cascade-economics.md) and `gateway.economics`, but analysis is not implementation and this row does not move for it |
| FR-06 | "apply exact and semantic caching, as well as provider prompt caching where it is safe and useful" | out of scope | Semantic caching is cut (see README.md). Exact caching deferred. The finding that matters — the cache key is a tenant boundary, not an optimisation — is due in stage 8 |
| FR-07 | "perform fallback between models and providers only under an explicit policy" | not started | Stage 5, together with the invariant that a fallback must always be visible in `status` or `reason` |
| FR-08 | "atomically reserve budget before calling the provider" | not started | Stage 3. **Stage 0 calls the provider with no budget check at all.** This is the single largest gap |
| FR-09 | "guarantee idempotency of repeated requests" | partial | Identity is in place: `request_hash()` and a derived `trace_id()`, both deterministic and tested. **Missing:** the replay is not deduplicated — the provider is still called a second time. Stage 3 |
| FR-10 | "handle an unknown provider outcome as a distinct case" | partial | A timeout returns `provider_outcome_unknown`, distinct from `provider_unavailable`, and the demo shows the provider holding billable work the caller never received. **Missing:** nothing holds quota, because there is no ledger yet. Stage 4 |
| FR-11 | "attribute cost to tenant, product, feature and solved task" | not started | Stages 2 and 8. Cost is computed per request; no notion of a solved task exists |
| FR-12 | "observe quality, latency, tokens, cache hits and cost" | not started | A `trace_id` is returned but nothing is recorded anywhere |
| FR-13 | "change policy without redeploying every gateway client" | not started | Partly satisfied by construction — policy is not on the client side — but there is no policy to change yet |

## Non-functional requirements and operational invariants

Tracked separately once the ledger exists; the failure matrix in stage 4 is
where they get their rows. Recorded here so they are not silently dropped:
predictable cost, provider fault tolerance, sensitive-data rules, visible quality
degradation, policy review and rollback, and no double settlement.
