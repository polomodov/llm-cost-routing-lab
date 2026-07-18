"""Deterministic mock provider.

No network, no keys, no cost, no randomness. The same request always produces
the same answer, the same token counts and the same usage id, which is what lets
``make demo`` assert byte-identical output across runs.

The mock is not here to be convenient. It exists to reproduce the three
outcomes in :mod:`gateway.providers.base` on demand, including the one that
costs money without delivering anything.
"""

from __future__ import annotations

import hashlib
from enum import StrEnum

from gateway.providers.base import (
    ProviderRejectedBeforeAccept,
    ProviderResult,
    ProviderTimeout,
    ProviderUsage,
)


class MockMode(StrEnum):
    """What the provider does when called."""

    OK = "ok"
    TIMEOUT = "timeout"
    REJECT_BEFORE_ACCEPT = "reject_before_accept"


def _digest(*parts: str) -> str:
    joined = "\x00".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


class MockProvider:
    """A provider whose failure mode is chosen by the caller, not by luck."""

    def __init__(
        self,
        name: str,
        *,
        mode: MockMode = MockMode.OK,
        price_in_per_million: int,
        price_out_per_million: int,
    ) -> None:
        self.name = name
        self.mode = mode
        self.price_in_per_million = price_in_per_million
        self.price_out_per_million = price_out_per_million

        #: Every attempt, delivered or not. The demo asserts this does not grow
        #: on an idempotent replay.
        self.call_count = 0
        #: Work the provider performed and would bill for. On a timeout this
        #: grows while the caller gets nothing -- the reason a timeout is not a
        #: rejection.
        self.usages: list[ProviderUsage] = []

    def reset(self) -> None:
        self.call_count = 0
        self.usages = []

    @property
    def billable_tokens(self) -> tuple[int, int]:
        """Total (input, output) tokens the provider would bill for."""
        return (
            sum(usage.input_tokens for usage in self.usages),
            sum(usage.output_tokens for usage in self.usages),
        )

    def call(self, *, request_key: str, input_tokens: int) -> ProviderResult:
        """Attempt a generation.

        ``request_key`` is the stable identity of the logical request. The
        *answer* is derived from it, so the same question always gets the same
        response and replays are comparable.

        The *usage id* is not: it also includes the attempt number, because each
        attempt is a separate unit of billable work. A real provider that is
        called twice does the work twice and bills twice -- it has no idea the
        two calls were "the same" logical request unless it was given an
        idempotency key it honours, and this mock deliberately models one that
        was not.

        This distinction is load-bearing. Reusing one usage id across attempts
        would collapse the second charge under the ``UNIQUE(provider_usage_id)``
        constraint arriving in stage 3, and the double-spend scenario this mock
        exists to demonstrate would silently turn into a demonstration of the
        ledger protecting us from a charge that was never duplicated.
        """
        self.call_count += 1
        attempt = self.call_count

        if self.mode is MockMode.REJECT_BEFORE_ACCEPT:
            # Confirmed: the request was never accepted, so nothing was spent
            # and no usage is recorded. This is the only failure a retry may
            # safely follow.
            raise ProviderRejectedBeforeAccept(
                f"{self.name} refused the request before accepting it"
            )

        digest = _digest(self.name, request_key)
        output_tokens = 64 + int(digest[:4], 16) % 192
        usage_id = f"{self.name}-usage-{_digest(self.name, request_key, str(attempt))[:16]}"

        if self.mode is MockMode.TIMEOUT:
            # The work happened and will be billed. The caller will never learn
            # this from the call itself -- only from reconciliation.
            self.usages.append(
                ProviderUsage(
                    provider_usage_id=usage_id,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    delivered_to_caller=False,
                )
            )
            raise ProviderTimeout(f"{self.name} did not respond in time; outcome unknown")

        self.usages.append(
            ProviderUsage(
                provider_usage_id=usage_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                delivered_to_caller=True,
            )
        )
        return ProviderResult(
            output={
                "answer": f"[{self.name}] deterministic answer for {digest[:12]}",
                "needs_human": digest[4] in "0123",
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_usage_id=usage_id,
        )
