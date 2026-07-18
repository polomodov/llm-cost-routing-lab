# Why this lab is not a worse LiteLLM

**Checked:** 2026-07-18. Every link below was read directly on that date; quotes
are verbatim.

**Tone, deliberately:** the material below cites bugs and documented limitations
in other people's projects. It is evidence that this problem is *hard*, not a
complaint about their engineering. Every one of these teams shipped something
real and then wrote down honestly where it falls short, which is more than most
projects do.

## The claim

Routing by price, caching, a unified API and per-key budgets are solved
problems. LiteLLM, Portkey, Kong, Cloudflare, Envoy, Helicone, OpenRouter and
others do them, in production, better than a teaching repository will.

What none of them offers as an explicit, observable, test-covered protocol is
the chain this lab is about:

> atomic pre-call reservation → explicit `settled` / `refunded` / `unknown`
> semantics when the provider fails → protection against double settlement on
> retry → cost attributed to a solved task rather than to a request.

## The evidence

### A two-phase reservation is hard enough that the most popular gateway got it wrong

LiteLLM is the only surveyed tool with a genuine pre-call reservation:
`reserve_budget_for_request()` atomically increments a Redis counter before the
provider call, and `_finalize_budget_reservation()` is meant to release it
afterwards.

[Issue #27639](https://github.com/BerriAI/litellm/issues/27639) —
*"`reserve_budget_for_request()` leaks Redis spend counters — phantom
BudgetExceededError after upgrade to LiteLLM v1.84.0"*, reported 2026-05-11,
**closed as of 2026-07-18**. The reporter's diagnosis:

> `_finalize_budget_reservation()` is either not being called, failing silently,
> or not properly decrementing the reserved amount.

The symptom was end users randomly hitting budget-exceeded errors at near-zero
actual spend, with a successful request still showing `"finalized": false` and
`"reserved_cost": 49.9012673` held. The bug traces to the PR that introduced the
reservation mechanism in the first place.

That it has since been fixed does not weaken the point — it sharpens it. A
serious team implemented the reserve phase correctly and **the settle phase is
where it broke**, in production, on real users' budgets. That is precisely the
failure the ledger in stage 3 and the failure matrix in stage 4 are built to
make visible and to keep visible under test.

### Where a pre-call check exists, it is documented as approximate

Cloudflare AI Gateway evaluates spend limits before dispatch, and its own
documentation states the consequence plainly
([docs](https://developers.cloudflare.com/ai-gateway/features/spend-limits/)):

> Spend limits are eventually consistent.

> The current request's cost is recorded after completion, so a burst of
> concurrent requests can briefly exceed the limit before enforcement catches
> up.

Kong is more explicit still, under *Known limitations of AI Rate Limiting
Advanced* ([docs](https://developer.konghq.com/plugins/ai-rate-limiting-advanced/)):

> The cost for the AI Proxy or AI Proxy Advanced is only reflected during the
> next request.

A guaranteed one-request window between spending money and accounting for it.

### The unknown outcome has no name anywhere

Across the tools surveyed there is no third state for "we do not know whether
the provider did the work". The model is binary: tokens came back, so charge;
nothing came back, so hope.

OpenRouter states the policy as *"You pay only for successful completions"* and
then documents the exception
([docs](https://openrouter.ai/docs/api-reference/errors)):

> Additionally, be aware that in some cases, you may still be charged for the
> prompt processing cost by the upstream provider, even if no content is
> generated.

Which is the unknown outcome, described accurately, with no mechanism behind it.

### Two more gaps, stated as weaker claims

These were surveyed but not confirmed by exhaustive source reading, so they are
recorded as "not found" rather than "does not exist":

- **Client-side idempotency at the gateway.** Every tool retries *to* the
  provider; no surveyed tool documents deduplicating a repeated call *from* the
  client against a stable key. If a client sends the same logical request twice,
  it is billed twice.
- **Cost per solved task.** All surveyed tools account per request, per token,
  per key or per tag. None attributes spend to a business outcome.

## What this lab therefore claims — and what it does not

**Does not claim:** to be a better gateway, to be production-ready, or to be
worth deploying. Auth is a stub, throughput is out of scope, the mock provider
is a mock.

**Does claim:** to make one protocol explicit, executable and falsifiable — the
one where the money is actually lost, and the one that the tools above either
implement invisibly, implement approximately, or do not name at all.

## This conclusion is wrong if

- Any surveyed tool ships a documented ternary outcome model that holds quota on
  an unknown provider result and reconciles it later. One counter-example
  retires this entire document.
- The reservation gaps above turn out to be misreadings of the documentation
  rather than real behaviour. The quotes are verbatim and dated; check them.
- Cost-per-solved-task turns out to be unmeasurable in practice rather than
  merely unimplemented — in which case the metric this lab is built around is
  the thing that needs revising, not the tools.
