"""Money as integers. No floats, anywhere, ever.

A budget ledger that loses fractions of a cent to binary rounding is worse than
no ledger at all: the errors are small, silent, and accumulate in exactly the
place nobody audits. So money in this project is an ``int`` count of
*microcents*, and the only way a decimal ever enters the system is
:func:`parse_amount`, which goes through :class:`decimal.Decimal` and refuses
anything it cannot represent exactly.

`scripts/check_no_float.py` enforces this mechanically for this module: no float
literals, no ``float()`` calls, no true division. Integer division (``//``) and
``divmod`` are allowed and are what the arithmetic below is built from.

Units
-----
1 currency unit (e.g. one dollar) = 100 cents = 100_000_000 microcents.

Microcents give room for per-token prices without rounding: a model at 0.15 per
million input tokens costs 15 microcents per token, an exact integer.

Prices are quoted per million tokens, matching how providers publish them.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

MICROCENTS_PER_CENT = 1_000_000
CENTS_PER_UNIT = 100
MICROCENTS_PER_UNIT = CENTS_PER_UNIT * MICROCENTS_PER_CENT

#: Provider prices are quoted per this many tokens.
TOKENS_PER_PRICE_QUOTE = 1_000_000

#: Decimal digits needed to render one microcent exactly.
_FRACTION_DIGITS = 8


class MoneyError(ValueError):
    """Raised when an amount cannot be represented exactly in microcents."""


def parse_amount(text: str) -> int:
    """Parse a decimal string of currency units into microcents.

    ``parse_amount("0.15")`` -> ``15_000_000`` microcents.

    Only strings are accepted. Passing a float is a programming error and
    raises :class:`TypeError` rather than silently rounding: the whole point of
    this module is that a float never gets to touch an amount.

    An amount with more precision than one microcent is rejected rather than
    rounded, because silently dropping precision from a *price* is how a
    per-token cost ends up off by a factor nobody notices until the invoice.
    """
    if isinstance(text, bool) or not isinstance(text, str):
        raise TypeError(
            f"amounts must be given as decimal strings, got {type(text).__name__}; "
            "this keeps floats out of the ledger"
        )
    try:
        units = Decimal(text.strip())
    except (InvalidOperation, ArithmeticError) as exc:
        raise MoneyError(f"not a decimal amount: {text!r}") from exc
    if not units.is_finite():
        raise MoneyError(f"amount must be finite, got {text!r}")

    scaled = units * MICROCENTS_PER_UNIT
    if scaled != scaled.to_integral_value():
        raise MoneyError(
            f"amount {text!r} is finer than one microcent and would have to be rounded"
        )
    return int(scaled)


def _require_int(value: object, name: str) -> int:
    """Reject anything that is not a plain ``int``.

    The AST check in ``scripts/check_no_float.py`` guards this module's *source*.
    It cannot guard its *inputs*: hand a float to an arithmetic helper and the
    result silently becomes a float, invariant intact on paper and broken in
    practice. ``bool`` is excluded too -- ``True`` is an ``int`` in Python, and a
    boolean price is a bug worth shouting about.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(
            f"{name} must be an int, got {type(value).__name__} ({value!r}); "
            "amounts and token counts never travel as floats"
        )
    return value


def format_amount(microcents: int) -> str:
    """Render microcents as a decimal string of currency units.

    The result is exact and round-trips through :func:`parse_amount`. Trailing
    zeros are trimmed but at least two decimals are kept, so amounts still read
    like money.
    """
    _require_int(microcents, "microcents")

    sign = "-" if microcents < 0 else ""
    whole, fraction = divmod(abs(microcents), MICROCENTS_PER_UNIT)
    digits = f"{fraction:0{_FRACTION_DIGITS}d}".rstrip("0")
    if len(digits) < 2:
        digits = digits.ljust(2, "0")
    return f"{sign}{whole}.{digits}"


def token_cost(tokens: int, price_per_million: int) -> int:
    """Cost of ``tokens`` at ``price_per_million`` microcents per million tokens.

    Rounds **up**. Every caller of this function is either estimating a budget
    reservation or settling one, and in both directions the conservative
    rounding is the same: never claim the request was cheaper than it was.

    Both arguments must be plain ints. Passing a float here used to produce a
    float result -- ``token_cost(1, 0.5)`` returned ``1.0`` -- because ``divmod``
    happily works in float space. The AST check cannot see that, since the
    offending value arrives from a caller rather than appearing in this file.
    """
    _require_int(tokens, "tokens")
    _require_int(price_per_million, "price_per_million")

    if tokens < 0:
        raise MoneyError(f"token count cannot be negative, got {tokens}")
    if price_per_million < 0:
        raise MoneyError(f"price cannot be negative, got {price_per_million}")

    quotient, remainder = divmod(tokens * price_per_million, TOKENS_PER_PRICE_QUOTE)
    if remainder:
        quotient += 1
    return quotient
