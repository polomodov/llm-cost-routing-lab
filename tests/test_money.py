import pytest

from gateway import money


def test_parses_decimal_string_into_microcents():
    assert money.parse_amount("0.15") == 15_000_000
    assert money.parse_amount("3.00") == 300_000_000
    assert money.parse_amount("0") == 0


def test_rejects_floats_outright():
    # The point of the module: a float never gets to touch an amount, and the
    # failure is loud rather than a silent rounding.
    with pytest.raises(TypeError):
        money.parse_amount(0.15)


def test_rejects_amounts_finer_than_one_microcent():
    with pytest.raises(money.MoneyError):
        money.parse_amount("0.000000001")


def test_format_round_trips():
    for text in ["0.15", "3.00", "1234.56", "0.00000001"]:
        assert money.parse_amount(money.format_amount(money.parse_amount(text))) == (
            money.parse_amount(text)
        )


def test_format_keeps_at_least_two_decimals():
    assert money.format_amount(money.parse_amount("7")) == "7.00"
    assert money.format_amount(0) == "0.00"


def test_token_cost_is_exact_when_it_divides_evenly():
    # 1M tokens at 0.15 per million is exactly 0.15.
    assert money.token_cost(1_000_000, money.parse_amount("0.15")) == money.parse_amount("0.15")


def test_token_cost_rounds_up_never_down():
    # One token at 0.15/1M is 15 microcents exactly...
    assert money.token_cost(1, money.parse_amount("0.15")) == 15
    # ...but a price that does not divide evenly must not round in the
    # provider's favour.
    cost = money.token_cost(1, money.parse_amount("0.0000001"))
    assert cost == 1, "a sub-microcent cost must round up to 1, not down to 0"


def test_token_cost_rejects_negatives():
    with pytest.raises(money.MoneyError):
        money.token_cost(-1, money.parse_amount("0.15"))
    with pytest.raises(money.MoneyError):
        money.token_cost(1, -1)
