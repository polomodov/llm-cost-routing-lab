import pytest

from gateway.providers import (
    MockMode,
    MockProvider,
    ProviderRejectedBeforeAccept,
    ProviderTimeout,
)


def make(mode: MockMode) -> MockProvider:
    return MockProvider(
        "mock-strong-v1",
        mode=mode,
        price_in_per_million=300_000_000,
        price_out_per_million=1_500_000_000,
    )


def test_ok_mode_returns_a_billable_result():
    provider = make(MockMode.OK)
    result = provider.call(request_key="abc", input_tokens=1000)

    assert result.input_tokens == 1000
    assert result.output_tokens > 0
    assert result.provider_usage_id
    assert provider.call_count == 1
    assert provider.usages[0].delivered_to_caller is True


def test_ok_mode_is_deterministic():
    first = make(MockMode.OK).call(request_key="abc", input_tokens=1000)
    second = make(MockMode.OK).call(request_key="abc", input_tokens=1000)

    assert first == second, "same request key must produce an identical result"


def test_different_keys_produce_different_usage_ids():
    provider = make(MockMode.OK)
    first = provider.call(request_key="abc", input_tokens=1000)
    second = provider.call(request_key="xyz", input_tokens=1000)

    assert first.provider_usage_id != second.provider_usage_id
    assert provider.call_count == 2


def test_reject_before_accept_spends_nothing():
    provider = make(MockMode.REJECT_BEFORE_ACCEPT)

    with pytest.raises(ProviderRejectedBeforeAccept):
        provider.call(request_key="abc", input_tokens=1000)

    assert provider.call_count == 1
    assert provider.usages == [], "a confirmed rejection must leave nothing to bill"
    assert provider.billable_tokens == (0, 0)


def test_timeout_still_records_billable_work():
    # This is the case the whole lab exists for: the caller gets nothing, and
    # the provider has work it will bill for. The outcome is unknown, not failed
    # -- so a blind retry here buys the same answer twice.
    provider = make(MockMode.TIMEOUT)

    with pytest.raises(ProviderTimeout):
        provider.call(request_key="abc", input_tokens=1000)

    assert provider.call_count == 1
    assert len(provider.usages) == 1
    assert provider.usages[0].delivered_to_caller is False
    assert provider.billable_tokens[0] == 1000


def test_blind_retry_after_timeout_doubles_the_bill():
    provider = make(MockMode.TIMEOUT)

    for _ in range(2):
        with pytest.raises(ProviderTimeout):
            provider.call(request_key="abc", input_tokens=1000)

    billed_input, _ = provider.billable_tokens
    assert billed_input == 2000, "retrying an unknown outcome charges twice for one request"


def test_each_attempt_gets_its_own_usage_id():
    # Each attempt is a separate unit of billable work. If retries shared one
    # usage id, the UNIQUE(provider_usage_id) constraint arriving in stage 3
    # would collapse the second charge -- and the double-spend scenario this
    # mock exists to demonstrate would quietly become a demonstration of the
    # ledger saving us from a charge that was never duplicated.
    provider = make(MockMode.TIMEOUT)

    for _ in range(2):
        with pytest.raises(ProviderTimeout):
            provider.call(request_key="abc", input_tokens=1000)

    usage_ids = [usage.provider_usage_id for usage in provider.usages]
    assert len(set(usage_ids)) == 2, f"retries must not share a usage id: {usage_ids}"


def test_retried_usage_ids_are_still_deterministic():
    # Distinct per attempt, but reproducible across runs -- the demo's
    # byte-identical output depends on it.
    def ids_from_two_attempts() -> list[str]:
        provider = make(MockMode.TIMEOUT)
        for _ in range(2):
            with pytest.raises(ProviderTimeout):
                provider.call(request_key="abc", input_tokens=1000)
        return [usage.provider_usage_id for usage in provider.usages]

    assert ids_from_two_attempts() == ids_from_two_attempts()


def test_the_answer_itself_stays_stable_across_attempts():
    # Only the usage id varies per attempt; the same question still gets the
    # same answer and the same token counts.
    provider = make(MockMode.OK)
    first = provider.call(request_key="abc", input_tokens=1000)
    second = provider.call(request_key="abc", input_tokens=1000)

    assert first.output == second.output
    assert first.output_tokens == second.output_tokens
    assert first.provider_usage_id != second.provider_usage_id
