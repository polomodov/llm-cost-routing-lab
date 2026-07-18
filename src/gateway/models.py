"""The `/v1/generate` contract, as specified in docs/specification.md.

Two things here are load-bearing rather than cosmetic:

* ``cost_estimate.amount`` is a **string**. It is rendered from integer
  microcents by :func:`gateway.money.format_amount` and never passes through a
  float, not even during JSON serialisation.
* ``status`` carries the domain outcome at HTTP 200. HTTP status codes are
  reserved for protocol errors. See ``docs/adr/0002-http-semantics.md``.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class SensitivityClass(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class LatencyClass(StrEnum):
    INTERACTIVE = "interactive"
    BATCH = "batch"


class BudgetTier(StrEnum):
    ECONOMY = "economy"
    STANDARD = "standard"
    PREMIUM = "premium"


class Status(StrEnum):
    """Domain outcomes from the specification.

    ``QUEUED`` is part of the published contract but is never produced by this
    implementation: background queueing is explicitly out of scope. It is listed
    so the enum matches the spec rather than quietly narrowing it.
    """

    COMPLETED = "completed"
    REFUSED = "refused"
    BUDGET_EXHAUSTED = "budget_exhausted"
    QUEUED = "queued"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_OUTCOME_UNKNOWN = "provider_outcome_unknown"


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    sensitivity_class: SensitivityClass
    latency_class: LatencyClass
    budget_tier: BudgetTier
    prompt_template_id: str = Field(min_length=1)
    context_references: list[str] = Field(default_factory=list)
    desired_output_schema: str | None = None
    stream: bool = False
    idempotency_key: str = Field(min_length=1)


class TokenUsage(BaseModel):
    input: int
    output: int


class CostEstimate(BaseModel):
    #: Decimal string, never a float. See gateway.money.
    amount: str
    #: The spec deliberately does not hardcode a currency: it comes from config.
    currency: str = "configured"


class PolicyDecision(BaseModel):
    policy_version: str
    route: str
    reason: str


class GenerateResponse(BaseModel):
    status: Status
    selected_model: str | None
    output: dict | None
    token_usage: TokenUsage
    cost_estimate: CostEstimate
    policy_decision: PolicyDecision
    trace_id: str
