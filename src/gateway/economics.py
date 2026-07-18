"""Closed-form economics of a two-stage cascade.

Everything here is **dimensionless**. Costs are expressed in units of one cheap
call, so the inputs are ratios (`price_ratio = c_strong / c_cheap`) rather than
amounts. That is deliberate on two counts:

* No money type is involved, so no float ever touches an amount -- the integer
  microcents of :mod:`gateway.money` stay in the ledger where they belong.
* Conclusions come out as **thresholds** ("a cascade pays off above this price
  ratio") rather than as point savings ("40% cheaper"). A threshold survives a
  provider price change; a percentage does not.

Probabilities are ordinary floats. They are not money.

This module is the reference implementation for ``docs/cascade-economics.md``
and for the sliders in ``docs/breakeven.html``; the golden vectors in
``tests/test_economics.py`` are what keep all three agreeing.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "CascadeParams",
    "CascadeOutcome",
    "breakeven_price_ratio",
    "escalation_probability",
    "solve_given_cheap_right",
    "solve_given_cheap_wrong",
]


def _check_probability(value: float, name: str) -> float:
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a probability in [0, 1], got {value}")
    return value


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


def solve_given_cheap_wrong(
    theta_cheap: float, theta_strong: float, correlation: float
) -> float:
    """P(strong model solves it | cheap model got it wrong).

    This single number is where most cascade estimates go wrong, and it is not
    directly observable -- it has to be assumed or measured. Two extremes bound
    it:

    ``correlation = 0`` -- **independent failures.** The strong model succeeds at
    its base rate ``theta_strong``, as though escalation handed it a task drawn
    at random. This is the optimistic bound, and it is the one people reach for
    by default.

    ``correlation = 1`` -- **fully nested.** The strong model solves everything
    the cheap one solves and some more, so escalation hands it precisely the
    hardest residue: ``(theta_strong - theta_cheap) / (1 - theta_cheap)``.

    Reality sits between, and the literature says it sits closer to the nested
    end than intuition suggests: errors across models are strongly correlated,
    and more capable models correlate *more*, not less. See
    ``docs/cascade-economics.md`` for the citations.
    """
    _check_probability(theta_cheap, "theta_cheap")
    _check_probability(theta_strong, "theta_strong")
    _check_probability(correlation, "correlation")

    independent = theta_strong
    if theta_cheap >= 1.0:
        # The cheap model never fails, so the conditional is vacuous. Any value
        # works because it is multiplied by P(cheap wrong) = 0.
        nested = 0.0
    else:
        nested = _clamp01((theta_strong - theta_cheap) / (1.0 - theta_cheap))

    return _clamp01((1.0 - correlation) * independent + correlation * nested)


def solve_given_cheap_right(
    theta_cheap: float, theta_strong: float, correlation: float
) -> float:
    """P(strong model solves it | cheap model got it right).

    Derived rather than assumed, so that the joint distribution stays consistent
    with the strong model's own marginal success rate:
    ``theta_strong = theta_cheap * q_right + (1 - theta_cheap) * q_wrong``.

    Getting this wrong is how a model of a cascade quietly starts describing a
    strong model that is better or worse than the one you measured.
    """
    if theta_cheap <= 0.0:
        # Vacuous, and multiplied by P(cheap right) = 0 everywhere it is used.
        return 0.0

    q_wrong = solve_given_cheap_wrong(theta_cheap, theta_strong, correlation)
    return _clamp01((theta_strong - (1.0 - theta_cheap) * q_wrong) / theta_cheap)


def escalation_probability(theta_cheap: float, recall: float, false_positive_rate: float) -> float:
    """P(the verifier sends the request up to the strong model).

    Two ways to escalate: the cheap answer was wrong and the verifier caught it
    (``recall``), or the cheap answer was fine and the verifier panicked
    (``false_positive_rate``).

    **The second parameter is the false positive rate, not ``1 - precision``.**
    They are different numbers and the difference is not academic. Precision is
    ``P(genuinely bad | escalated)``, which depends on the base rate: hold a
    verifier fixed at recall 0.9 and FPR 0.1, and its precision moves from 0.90
    to 0.50 as ``theta_cheap`` goes from 0.5 to 0.9. So precision is not a knob
    you can turn independently of model quality, and substituting it here
    overstates escalations -- by 22% at the worked example in the docs.

    Precision is still worth reporting, as a *derived* quantity. See
    :meth:`CascadeOutcome.verifier_precision`.
    """
    _check_probability(theta_cheap, "theta_cheap")
    _check_probability(recall, "recall")
    _check_probability(false_positive_rate, "false_positive_rate")

    return (1.0 - theta_cheap) * recall + theta_cheap * false_positive_rate


@dataclass(frozen=True)
class CascadeParams:
    """Inputs to the cascade model, all dimensionless."""

    #: P(cheap model produces an acceptable answer)
    theta_cheap: float
    #: P(strong model produces an acceptable answer)
    theta_strong: float
    #: P(escalate | cheap answer was wrong). The share of bad answers caught.
    recall: float
    #: P(escalate | cheap answer was fine). Needless escalations.
    false_positive_rate: float
    #: c_strong / c_cheap
    price_ratio: float
    #: c_verify / c_cheap. Zero for a free heuristic; around `price_ratio` when
    #: the verifier is the strong model acting as a judge.
    verify_ratio: float = 0.0
    #: 0 = independent failures, 1 = fully nested. See solve_given_cheap_wrong.
    correlation: float = 1.0

    def __post_init__(self) -> None:
        _check_probability(self.theta_cheap, "theta_cheap")
        _check_probability(self.theta_strong, "theta_strong")
        _check_probability(self.recall, "recall")
        _check_probability(self.false_positive_rate, "false_positive_rate")
        _check_probability(self.correlation, "correlation")
        if self.price_ratio <= 0:
            raise ValueError(f"price_ratio must be positive, got {self.price_ratio}")
        if self.verify_ratio < 0:
            raise ValueError(f"verify_ratio cannot be negative, got {self.verify_ratio}")


@dataclass(frozen=True)
class CascadeOutcome:
    """What the cascade costs and how often it works.

    Costs are in units of one cheap call.
    """

    escalation_rate: float
    solve_rate: float
    cost_per_request: float
    cost_per_solved_task: float
    #: Same figures for always calling the strong model.
    strong_solve_rate: float
    strong_cost_per_request: float
    strong_cost_per_solved_task: float
    verifier_precision: float | None

    @property
    def solve_rate_gap(self) -> float:
        """Cascade solve rate minus strong-only solve rate.

        **Cost per solved task is only comparable when this is ~0.** Otherwise
        the two strategies are delivering different products and the cheaper
        number is not the better one. Callers are expected to surface this, not
        to quietly divide.
        """
        return self.solve_rate - self.strong_solve_rate

    @property
    def cascade_is_cheaper_per_request(self) -> bool:
        return self.cost_per_request < self.strong_cost_per_request

    @property
    def cascade_is_cheaper_per_solved_task(self) -> bool:
        return self.cost_per_solved_task < self.strong_cost_per_solved_task


def evaluate(params: CascadeParams) -> CascadeOutcome:
    """Evaluate the cascade in closed form.

    Four disjoint outcomes for one request:

    ========================  ==========================  ==================
    Case                      Probability                 Cost (cheap units)
    ========================  ==========================  ==================
    cheap right, accepted     theta_c * (1 - fpr)         1 + v
    cheap right, escalated    theta_c * fpr               1 + v + k
    cheap wrong, accepted     (1 - theta_c) * (1 - r)     1 + v
    cheap wrong, escalated    (1 - theta_c) * r           1 + v + k
    ========================  ==========================  ==================

    Note the third row: a wrong answer that the verifier waved through is
    delivered to the user. It costs money and solves nothing.
    """
    theta_c = params.theta_cheap
    theta_s = params.theta_strong
    k = params.price_ratio
    v = params.verify_ratio

    escalation = escalation_probability(theta_c, params.recall, params.false_positive_rate)
    q_wrong = solve_given_cheap_wrong(theta_c, theta_s, params.correlation)
    q_right = solve_given_cheap_right(theta_c, theta_s, params.correlation)

    solve_rate = (
        theta_c * (1.0 - params.false_positive_rate)  # kept, and it was right
        + theta_c * params.false_positive_rate * q_right  # escalated needlessly, still fine
        + (1.0 - theta_c) * params.recall * q_wrong  # escalated correctly, strong rescued it
    )

    cost = 1.0 + v + escalation * k

    escalated_and_bad = (1.0 - theta_c) * params.recall
    escalated_total = escalation
    precision = escalated_and_bad / escalated_total if escalated_total > 0 else None

    return CascadeOutcome(
        escalation_rate=escalation,
        solve_rate=solve_rate,
        cost_per_request=cost,
        cost_per_solved_task=cost / solve_rate if solve_rate > 0 else float("inf"),
        strong_solve_rate=theta_s,
        strong_cost_per_request=k,
        strong_cost_per_solved_task=k / theta_s if theta_s > 0 else float("inf"),
        verifier_precision=precision,
    )


def breakeven_price_ratio(params: CascadeParams) -> float | None:
    """The price ratio above which the cascade wins on cost per solved task.

    Solving ``(1 + v + P_esc * k) / solve_cascade < k / theta_s`` for ``k``::

        k > theta_s * (1 + v) / (solve_cascade - theta_s * P_esc)

    Returns ``None`` when the denominator is non-positive, which means no price
    ratio can save this configuration: the cascade escalates so much, or solves
    so little, that it loses at every price. That is a real answer, not an
    error -- and it is the answer a structurally bad cascade deserves.

    Note that ``solve_cascade`` does not depend on ``k``, so this is exact
    rather than iterative.
    """
    outcome = evaluate(params)
    denominator = outcome.solve_rate - params.theta_strong * outcome.escalation_rate
    if denominator <= 0:
        return None
    return params.theta_strong * (1.0 + params.verify_ratio) / denominator


def structural_cost_floor(params: CascadeParams) -> float:
    """Cost per request with a perfect verifier (recall 1, no false positives).

    A cascade always pays for the cheap call before it can decide anything, so
    this floor exists no matter how good the verifier gets. It is the reason a
    cascade is not automatically cheaper than routing the request correctly in
    the first place.
    """
    return 1.0 + params.verify_ratio + (1.0 - params.theta_cheap) * params.price_ratio
