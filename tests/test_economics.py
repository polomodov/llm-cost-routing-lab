"""Golden vectors for the cascade model.

These are what keep three artifacts agreeing: `gateway.economics`,
`docs/cascade-economics.md`, and the sliders in `docs/breakeven.html`. When a
number in the prose or the calculator changes, one of these tests should be the
thing that objects.
"""

import pytest

from gateway.economics import (
    CascadeParams,
    breakeven_price_ratio,
    escalation_probability,
    evaluate,
    solve_given_cheap_right,
    solve_given_cheap_wrong,
    structural_cost_floor,
)


class TestConditionalSolveBounds:
    def test_independent_bound_is_the_strong_models_base_rate(self):
        assert solve_given_cheap_wrong(0.7, 0.9, correlation=0.0) == pytest.approx(0.9)

    def test_nested_bound_is_the_hard_residue(self):
        # (0.9 - 0.7) / (1 - 0.7)
        assert solve_given_cheap_wrong(0.7, 0.9, correlation=1.0) == pytest.approx(0.6667, abs=1e-4)

    def test_the_gap_between_the_bounds_is_large(self):
        independent = solve_given_cheap_wrong(0.7, 0.9, correlation=0.0)
        nested = solve_given_cheap_wrong(0.7, 0.9, correlation=1.0)
        # Assuming independence overstates the value of escalating by ~35%.
        assert independent / nested == pytest.approx(1.35, abs=0.01)

    @pytest.mark.parametrize("theta_cheap", [0.3, 0.5, 0.7, 0.9])
    @pytest.mark.parametrize("correlation", [0.0, 0.3, 1.0])
    def test_joint_distribution_preserves_the_strong_models_marginal(
        self, theta_cheap, correlation
    ):
        # theta_s = theta_c * q_right + (1 - theta_c) * q_wrong, always.
        # Without this the model quietly describes a different strong model
        # from the one that was measured.
        theta_strong = 0.9
        q_wrong = solve_given_cheap_wrong(theta_cheap, theta_strong, correlation)
        q_right = solve_given_cheap_right(theta_cheap, theta_strong, correlation)
        recovered = theta_cheap * q_right + (1 - theta_cheap) * q_wrong
        assert recovered == pytest.approx(theta_strong)


class TestEscalationProbability:
    def test_worked_example(self):
        assert escalation_probability(0.7, recall=0.9, false_positive_rate=0.1) == pytest.approx(
            0.34
        )

    def test_precision_is_not_the_false_positive_rate(self):
        # Same verifier, three different base rates, three different precisions.
        # This is why precision cannot be a free parameter of the model.
        precisions = []
        for theta_cheap in (0.5, 0.7, 0.9):
            outcome = evaluate(
                CascadeParams(
                    theta_cheap=theta_cheap,
                    theta_strong=0.95,
                    recall=0.9,
                    false_positive_rate=0.1,
                    price_ratio=5.0,
                )
            )
            precisions.append(outcome.verifier_precision)

        assert precisions[0] == pytest.approx(0.900, abs=1e-3)
        assert precisions[1] == pytest.approx(0.794, abs=1e-3)
        assert precisions[2] == pytest.approx(0.500, abs=1e-3)

    def test_substituting_one_minus_precision_overstates_escalations(self):
        theta_cheap, recall, fpr = 0.7, 0.9, 0.1
        correct = escalation_probability(theta_cheap, recall, fpr)

        precision = ((1 - theta_cheap) * recall) / ((1 - theta_cheap) * recall + theta_cheap * fpr)
        wrong = (1 - theta_cheap) * recall + theta_cheap * (1 - precision)

        assert correct == pytest.approx(0.34)
        assert wrong == pytest.approx(0.4141, abs=1e-4)
        assert wrong / correct == pytest.approx(1.22, abs=0.01)


class TestPerfectVerifierWithNestedDifficulty:
    """The case where the cascade should exactly reproduce the strong model."""

    params = CascadeParams(
        theta_cheap=0.7,
        theta_strong=0.9,
        recall=1.0,
        false_positive_rate=0.0,
        price_ratio=10.0,
        verify_ratio=0.0,
        correlation=1.0,
    )

    def test_quality_is_identical_to_the_strong_model(self):
        outcome = evaluate(self.params)
        assert outcome.solve_rate == pytest.approx(outcome.strong_solve_rate)
        assert outcome.solve_rate_gap == pytest.approx(0.0, abs=1e-12)

    def test_breakeven_collapses_to_one_over_theta_cheap(self):
        # With a perfect verifier, zero verifier cost and nested difficulty, the
        # threshold has a closed form: the strong model must cost more than
        # 1 / theta_cheap times the cheap one.
        assert breakeven_price_ratio(self.params) == pytest.approx(1 / 0.7, abs=1e-9)

    def test_cost_matches_the_structural_floor(self):
        outcome = evaluate(self.params)
        assert outcome.cost_per_request == pytest.approx(structural_cost_floor(self.params))


class TestIndependenceIsOptimistic:
    def test_independence_claims_the_cascade_improves_quality(self):
        # A cascade cannot normally beat the strong model on quality. Assuming
        # independent failures says it can, which is a tell that the assumption
        # is wrong rather than a discovery.
        outcome = evaluate(
            CascadeParams(
                theta_cheap=0.7,
                theta_strong=0.9,
                recall=1.0,
                false_positive_rate=0.0,
                price_ratio=10.0,
                correlation=0.0,
            )
        )
        assert outcome.solve_rate == pytest.approx(0.97)
        assert outcome.solve_rate_gap > 0.05

    def test_independence_makes_the_cascade_look_cheaper_to_justify(self):
        common = dict(
            theta_cheap=0.7,
            theta_strong=0.9,
            recall=1.0,
            false_positive_rate=0.0,
            price_ratio=10.0,
        )
        optimistic = breakeven_price_ratio(CascadeParams(**common, correlation=0.0))
        realistic = breakeven_price_ratio(CascadeParams(**common, correlation=1.0))

        assert optimistic == pytest.approx(1.2857, abs=1e-4)
        assert realistic == pytest.approx(1.4286, abs=1e-4)
        assert optimistic < realistic


class TestTheTrap:
    """Cheaper per request, dearer per solved task, half the quality."""

    params = CascadeParams(
        theta_cheap=0.4,
        theta_strong=0.95,
        recall=0.2,
        false_positive_rate=0.05,
        price_ratio=2.5,
        verify_ratio=0.0,
        correlation=1.0,
    )

    def test_the_headline_number_looks_like_a_win(self):
        outcome = evaluate(self.params)
        saving = 1 - outcome.cost_per_request / outcome.strong_cost_per_request
        assert outcome.cascade_is_cheaper_per_request
        assert saving == pytest.approx(0.46, abs=0.01)

    def test_cost_per_solved_task_says_otherwise(self):
        outcome = evaluate(self.params)
        assert not outcome.cascade_is_cheaper_per_solved_task
        assert outcome.cost_per_solved_task == pytest.approx(2.647, abs=1e-3)
        assert outcome.strong_cost_per_solved_task == pytest.approx(2.632, abs=1e-3)

    def test_and_the_comparison_was_never_valid_anyway(self):
        # The solve rates differ by 44 points. Comparing cost per solved task
        # across strategies that deliver different products is the failure mode
        # the metric was supposed to prevent.
        outcome = evaluate(self.params)
        assert outcome.solve_rate == pytest.approx(0.51, abs=1e-9)
        assert outcome.solve_rate_gap == pytest.approx(-0.44, abs=1e-9)

    def test_a_verifier_that_escalates_everything_can_never_win(self):
        # recall = 1 and false_positive_rate = 1 means every request goes up.
        # The cascade is then "the strong model, plus a wasted cheap call", so
        # it loses at every price ratio and the threshold does not exist. That
        # is a real answer, not a numerical failure.
        escalates_everything = CascadeParams(
            theta_cheap=0.05,
            theta_strong=0.9,
            recall=1.0,
            false_positive_rate=1.0,
            price_ratio=5.0,
            correlation=1.0,
        )
        outcome = evaluate(escalates_everything)
        assert outcome.escalation_rate == pytest.approx(1.0)
        assert outcome.solve_rate == pytest.approx(outcome.strong_solve_rate)
        assert outcome.cost_per_request > outcome.strong_cost_per_request
        assert breakeven_price_ratio(escalates_everything) is None


class TestValidation:
    @pytest.mark.parametrize("bad", [-0.1, 1.1])
    def test_probabilities_are_range_checked(self, bad):
        with pytest.raises(ValueError):
            CascadeParams(
                theta_cheap=bad,
                theta_strong=0.9,
                recall=0.5,
                false_positive_rate=0.0,
                price_ratio=2.0,
            )

    def test_price_ratio_must_be_positive(self):
        with pytest.raises(ValueError):
            CascadeParams(
                theta_cheap=0.5,
                theta_strong=0.9,
                recall=0.5,
                false_positive_rate=0.0,
                price_ratio=0.0,
            )

    def test_degenerate_thetas_do_not_divide_by_zero(self):
        assert solve_given_cheap_wrong(1.0, 1.0, correlation=1.0) == 0.0
        assert solve_given_cheap_right(0.0, 0.9, correlation=1.0) == 0.0
