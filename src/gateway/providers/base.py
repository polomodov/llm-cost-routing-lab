"""Provider contract, written around the three outcomes that matter for money.

Most client libraries collapse a provider call into "it worked" or "it threw".
That distinction is not good enough to bill against, because it hides the case
this whole lab is built to make visible:

``ok``
    The provider confirmed the work and told us what it cost. The reservation
    can be settled against a usage id.

``rejected before accept``
    The provider confirmed it never accepted the request. Nothing was spent, the
    reservation can be refunded, and a retry is safe.

``timeout``
    We do not know. The provider may have done the work and may bill for it, or
    it may never have seen the request. The reservation must be *held*, and a
    blind retry here is how one logical request becomes two charges -- at the
    exact moment the provider is already in trouble.

The gateway cannot tell the last two apart from the outside. That is not a
limitation of the mock; it is the actual problem.
"""

from __future__ import annotations

from dataclasses import dataclass


class ProviderError(Exception):
    """Base class for provider call failures."""


class ProviderRejectedBeforeAccept(ProviderError):
    """The provider confirmed it did not accept the request.

    Nothing was spent. Refunding the reservation and retrying are both safe.
    """


class ProviderTimeout(ProviderError):
    """The call timed out; the outcome is unknown.

    This is *not* a confirmed failure. Treating it as one is the bug. The
    reservation stays held until it is reconciled against a usage id.
    """


@dataclass(frozen=True)
class ProviderResult:
    """A confirmed, billable provider response."""

    output: dict
    input_tokens: int
    output_tokens: int
    #: Identifier for the provider-side unit of billable work. Settling the same
    #: usage id twice must be impossible -- that is a uniqueness constraint in
    #: the ledger, not a convention.
    provider_usage_id: str


@dataclass(frozen=True)
class ProviderUsage:
    """Work a provider actually performed and would bill for.

    Recorded even when the caller never received a response, which is what makes
    the cost of a blind retry after a timeout observable instead of theoretical.
    """

    provider_usage_id: str
    input_tokens: int
    output_tokens: int
    delivered_to_caller: bool
