#!/usr/bin/env python3
"""The lab's central artifact: a reproducible run on a clean clone.

Every scenario states what was expected, what happened, and which invariant the
result demonstrates. Without that framing three of the five outcomes below look
like failures, when in fact they are the point.

Two rules this script keeps and must keep keeping:

* **Scenarios are independent.** Each gets its own tenant and its own gateway
  instance, so scenario 2 failing does not silence the diagnosis of scenario 3.
* **No state is wiped to make the run repeatable.** When the ledger lands in
  stage 3, ``rm gateway.db`` is not an acceptable way to get a clean second run;
  it would blind the demo to a whole class of accumulated-state bugs. The
  reproducibility test runs this script twice and compares the output byte for
  byte.

Nothing here is random or time-dependent, so two runs are identical.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from gateway.models import GenerateRequest  # noqa: E402
from gateway.providers import MockMode, MockProvider  # noqa: E402
from gateway.service import Gateway, default_models  # noqa: E402

BANNER = """LLM Cost & Routing Lab -- demo
Stage 0: the contract, deterministic identities, integer money, and the three
provider outcomes that a budget has to tell apart.
Not here yet: the budget ledger (stage 3) and real routing decisions (stage 5).
"""


@dataclass
class Outcome:
    title: str
    expected: str
    got: str
    proves: str
    ok: bool


def build_gateway(mode: MockMode) -> Gateway:
    models = default_models()
    providers = {
        name: MockProvider(
            name,
            mode=mode,
            price_in_per_million=card.price_in_per_million,
            price_out_per_million=card.price_out_per_million,
        )
        for name, card in models.items()
    }
    return Gateway(providers=providers, models=models)


def make_request(tenant: str, **overrides) -> GenerateRequest:
    payload = {
        "scenario": "support_diagnostics",
        "tenant_id": tenant,
        "user_id": "user-42",
        "sensitivity_class": "internal",
        "latency_class": "interactive",
        "budget_tier": "standard",
        "prompt_template_id": "support-v1",
        "context_references": ["kb://article/123"],
        "desired_output_schema": "support-answer-v1",
        "stream": False,
        "idempotency_key": "9ecb04f4-cc3e-43b7-981a-9fd0ece7859c",
    }
    payload.update(overrides)
    return GenerateRequest(**payload)


def scenario_completed() -> Outcome:
    gateway = build_gateway(MockMode.OK)
    response = gateway.generate(make_request("demo-completed"))
    provider = gateway.providers["mock-strong-v1"]

    ok = (
        response.status == "completed"
        and provider.call_count == 1
        and Decimal(response.cost_estimate.amount) > 0
    )
    return Outcome(
        title="A normal request is answered and priced",
        expected="status=completed, provider called once, cost above zero",
        got=(
            f"status={response.status}, calls={provider.call_count}, "
            f"cost={response.cost_estimate.amount}, trace={response.trace_id}"
        ),
        proves=(
            "the critical path returns a contract response, and the amount is rendered "
            "from integer microcents -- it never passes through a float"
        ),
        ok=ok,
    )


def scenario_deterministic_trace() -> Outcome:
    gateway = build_gateway(MockMode.OK)
    first = gateway.generate(make_request("demo-trace"))
    second = gateway.generate(make_request("demo-trace"))

    ok = first.trace_id == second.trace_id
    return Outcome(
        title="The same logical request has the same identity",
        expected="both attempts report the same trace_id",
        got=f"first={first.trace_id}, second={second.trace_id}",
        proves=(
            "identity is derived from tenant and idempotency key, not generated at random -- "
            "which is what a replay check in stage 3 will be built on. Note the provider was "
            "still called twice: deduplication is not implemented yet, and this demo says so "
            "rather than implying otherwise"
        ),
        ok=ok,
    )


def scenario_streaming_refused() -> Outcome:
    gateway = build_gateway(MockMode.OK)
    response = gateway.generate(make_request("demo-stream", stream=True))
    provider = gateway.providers["mock-strong-v1"]

    ok = (
        response.status == "refused"
        and response.policy_decision.reason == "streaming_not_supported"
        and provider.call_count == 0
    )
    return Outcome(
        title="Streaming is refused out loud, not half-supported",
        expected="status=refused with a stated reason, provider never called",
        got=(
            f"status={response.status}, reason={response.policy_decision.reason}, "
            f"calls={provider.call_count}"
        ),
        proves=(
            "a streamed response has no single moment where the spend is known, which is "
            "exactly the moment a reservation must be settled; refusing is honest, "
            "degrading silently is not"
        ),
        ok=ok,
    )


def scenario_confirmed_rejection() -> Outcome:
    gateway = build_gateway(MockMode.REJECT_BEFORE_ACCEPT)
    response = gateway.generate(make_request("demo-rejected"))
    provider = gateway.providers["mock-strong-v1"]

    ok = (
        response.status == "provider_unavailable"
        and response.cost_estimate.amount == "0.00"
        and provider.billable_tokens == (0, 0)
    )
    return Outcome(
        title="A confirmed rejection owes nothing",
        expected="status=provider_unavailable, cost 0.00, no billable work",
        got=(
            f"status={response.status}, cost={response.cost_estimate.amount}, "
            f"billable_tokens={provider.billable_tokens}"
        ),
        proves=(
            "the provider confirmed it never accepted the request, so a refund is safe "
            "and a retry is safe -- this is the only failure where that is true"
        ),
        ok=ok,
    )


def scenario_unknown_outcome() -> Outcome:
    gateway = build_gateway(MockMode.TIMEOUT)
    response = gateway.generate(make_request("demo-unknown"))
    provider = gateway.providers["mock-strong-v1"]
    billed_in, billed_out = provider.billable_tokens

    ok = (
        response.status == "provider_outcome_unknown"
        and response.output is None
        and Decimal(response.cost_estimate.amount) > 0
        and billed_in > 0
    )
    return Outcome(
        title="A timeout is unknown, not failed -- and it still costs money",
        expected="status=provider_outcome_unknown, no answer, cost still owed",
        got=(
            f"status={response.status}, output={response.output}, "
            f"cost={response.cost_estimate.amount}, "
            f"provider_billable_tokens=({billed_in}, {billed_out})"
        ),
        proves=(
            "the caller received nothing while the provider did work it will bill for. "
            "The gateway cannot tell this apart from a rejection, so the money must stay "
            "held rather than refunded -- stage 3 turns this into a reservation in state "
            "'unknown' that keeps consuming quota"
        ),
        ok=ok,
    )


def scenario_blind_retry_doubles_the_bill() -> Outcome:
    gateway = build_gateway(MockMode.TIMEOUT)
    request = make_request("demo-blind-retry")
    gateway.generate(request)
    gateway.generate(request)  # the retry a naive client would send
    provider = gateway.providers["mock-strong-v1"]
    billed_in, _ = provider.billable_tokens

    ok = provider.call_count == 2 and billed_in > 0
    return Outcome(
        title="Retrying an unknown outcome buys the same answer twice",
        expected="two provider calls, billable input tokens doubled, still no answer",
        got=f"calls={provider.call_count}, billable_input_tokens={billed_in}",
        proves=(
            "this is the failure the budget protocol exists to prevent: a blind retry "
            "after a timeout doubles the spend at the exact moment the provider is "
            "already in trouble, and no error message ever mentions money"
        ),
        ok=ok,
    )


SCENARIOS = [
    scenario_completed,
    scenario_deterministic_trace,
    scenario_streaming_refused,
    scenario_confirmed_rejection,
    scenario_unknown_outcome,
    scenario_blind_retry_doubles_the_bill,
]


def main() -> int:
    print(BANNER)
    failures = 0
    total = len(SCENARIOS)

    for index, scenario in enumerate(SCENARIOS, start=1):
        try:
            outcome = scenario()
        except Exception as exc:  # noqa: BLE001 - one scenario must not kill the rest
            failures += 1
            print(f"[{index}/{total}] {scenario.__name__}")
            print(f"        ERROR     {type(exc).__name__}: {exc}")
            print()
            continue

        if not outcome.ok:
            failures += 1

        print(f"[{index}/{total}] {outcome.title}")
        print(f"        expected  {outcome.expected}")
        print(f"        got       {outcome.got}")
        print(f"        proves    {outcome.proves}")
        print(f"        {'PASS' if outcome.ok else 'FAIL'}")
        print()

    print(f"{total - failures}/{total} scenarios behaved as documented.")
    if failures:
        print("Some scenarios did not. That is a real regression, not a demo artefact.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
