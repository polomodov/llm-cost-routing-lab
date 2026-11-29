"""The critical path, stage 0.

What is real here: the contract, deterministic identities, integer money, and
the three provider outcomes mapped onto three different statuses.

What is deliberately *not* here yet: the budget ledger, idempotent replay, and
routing that decides anything. Stage 0 always takes the strong route and always
calls the provider. The gaps are named in ``policy_decision.reason`` and tracked
in ``docs/traceability.md`` rather than papered over, because a walking skeleton
that pretends to be complete is worse than one that says what it is.
"""

from __future__ import annotations

from dataclasses import dataclass

from gateway import money
from gateway.identity import request_hash, trace_id
from gateway.models import (
    CostEstimate,
    GenerateRequest,
    GenerateResponse,
    PolicyDecision,
    Status,
    TokenUsage,
)
from gateway.providers import (
    MockMode,
    MockProvider,
    ProviderRejectedBeforeAccept,
    ProviderTimeout,
)

POLICY_VERSION = "routing-v0"

#: Assumed output length when estimating cost before the call. Estimates round
#: up and assume the ceiling, because a reservation that underestimates is a
#: reservation that fails to protect the budget.
ASSUMED_OUTPUT_TOKENS = 512


@dataclass(frozen=True)
class ModelCard:
    """Prices are per million tokens, in integer microcents.

    Stage 2 moves these into ``config/model-cards.yaml`` with provenance fields;
    until then they are declared constants and are labelled as such.
    """

    name: str
    price_in_per_million: int
    price_out_per_million: int


def default_models() -> dict[str, ModelCard]:
    return {
        "mock-cheap-v1": ModelCard(
            name="mock-cheap-v1",
            price_in_per_million=money.parse_amount("0.15"),
            price_out_per_million=money.parse_amount("0.60"),
        ),
        "mock-strong-v1": ModelCard(
            name="mock-strong-v1",
            price_in_per_million=money.parse_amount("3.00"),
            price_out_per_million=money.parse_amount("15.00"),
        ),
    }


def estimate_input_tokens(request: GenerateRequest) -> int:
    """Deterministic stand-in for real tokenisation.

    Stage 4 replaces this with an actual token count and a context budget. It is
    a placeholder, but a monotone one: more context references cost more.
    """
    return (
        512
        + 128 * len(request.context_references)
        + len(request.scenario)
        + len(request.prompt_template_id)
    )


class Gateway:
    """One logical request in, one contract response out."""

    def __init__(
        self,
        providers: dict[str, MockProvider] | None = None,
        models: dict[str, ModelCard] | None = None,
    ) -> None:
        self.models = models or default_models()
        self.providers = providers or {
            name: MockProvider(
                name,
                mode=MockMode.OK,
                price_in_per_million=card.price_in_per_million,
                price_out_per_million=card.price_out_per_million,
            )
            for name, card in self.models.items()
        }

    def generate(self, request: GenerateRequest) -> GenerateResponse:
        trace = trace_id(request.tenant_id, request.idempotency_key)
        key = request_hash(request)
        input_tokens = estimate_input_tokens(request)

        if request.stream:
            # Streaming is refused rather than half-supported. A streamed
            # response has no single moment at which the spend is known, which
            # is exactly the moment a reservation has to be settled.
            return self._refusal(
                trace=trace,
                reason="streaming_not_supported",
                input_tokens=input_tokens,
            )

        card = self.models["mock-strong-v1"]
        decision = PolicyDecision(
            policy_version=POLICY_VERSION,
            route="strong",
            reason="single_strong_route_only",
        )
        estimate = money.token_cost(input_tokens, card.price_in_per_million) + money.token_cost(
            ASSUMED_OUTPUT_TOKENS, card.price_out_per_million
        )
        provider = self.providers[card.name]

        try:
            result = provider.call(request_key=key, input_tokens=input_tokens)
        except ProviderRejectedBeforeAccept:
            # Confirmed: nothing was spent. A retry is safe.
            return GenerateResponse(
                status=Status.PROVIDER_UNAVAILABLE,
                selected_model=card.name,
                output=None,
                token_usage=TokenUsage(input=input_tokens, output=0),
                cost_estimate=CostEstimate(amount=money.format_amount(0)),
                policy_decision=decision,
                trace_id=trace,
            )
        except ProviderTimeout:
            # Unknown, not failed. The estimate is reported as money that may be
            # owed, because the provider may well have done the work and will
            # bill for it. It is an upper bound: it assumes ASSUMED_OUTPUT_TOKENS,
            # while the provider bills the tokens it actually generated, which can
            # be fewer. Stage 3 turns this into a held reservation; stage 0 can
            # only report it honestly.
            return GenerateResponse(
                status=Status.PROVIDER_OUTCOME_UNKNOWN,
                selected_model=card.name,
                output=None,
                token_usage=TokenUsage(input=input_tokens, output=0),
                cost_estimate=CostEstimate(amount=money.format_amount(estimate)),
                policy_decision=decision,
                trace_id=trace,
            )

        actual = money.token_cost(
            result.input_tokens, card.price_in_per_million
        ) + money.token_cost(result.output_tokens, card.price_out_per_million)
        return GenerateResponse(
            status=Status.COMPLETED,
            selected_model=card.name,
            output=result.output,
            token_usage=TokenUsage(input=result.input_tokens, output=result.output_tokens),
            cost_estimate=CostEstimate(amount=money.format_amount(actual)),
            policy_decision=decision,
            trace_id=trace,
        )

    def _refusal(self, *, trace: str, reason: str, input_tokens: int) -> GenerateResponse:
        return GenerateResponse(
            status=Status.REFUSED,
            selected_model=None,
            output=None,
            token_usage=TokenUsage(input=input_tokens, output=0),
            cost_estimate=CostEstimate(amount=money.format_amount(0)),
            policy_decision=PolicyDecision(
                policy_version=POLICY_VERSION,
                route="none",
                reason=reason,
            ),
            trace_id=trace,
        )
