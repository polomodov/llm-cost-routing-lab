# Cascade economics in closed form

When does a cheap-then-strong cascade actually save money?

The answer is a threshold, not a percentage, and it depends on three things that
are usually left implicit: how good the verifier is, what the verifier itself
costs, and — most consequentially — whether the strong model can solve the tasks
the cheap one failed.

Reference implementation: [`src/gateway/economics.py`](../src/gateway/economics.py).
Interactive version: [`breakeven.html`](breakeven.html). Golden vectors keeping
all three in agreement: [`tests/test_economics.py`](../tests/test_economics.py).

Everything below is dimensionless. Costs are in units of one cheap call, so a
conclusion survives the next provider price change.

## The model

A request arrives. The cheap model answers. A verifier looks at that answer and
either accepts it or escalates to the strong model.

| Symbol | Meaning |
|---|---|
| `θ_c` | P(cheap model produces an acceptable answer) |
| `θ_s` | P(strong model produces an acceptable answer) |
| `r` | **recall**: P(escalate \| cheap answer was wrong) |
| `f` | **false positive rate**: P(escalate \| cheap answer was fine) |
| `k` | `c_strong / c_cheap` — the price ratio |
| `v` | `c_verify / c_cheap` — what the verifier costs |
| `ρ` | correlation between model failures, 0 to 1 |

Four disjoint outcomes:

| Case | Probability | Cost | Solved? |
|---|---|---|---|
| cheap right, accepted | `θ_c(1−f)` | `1 + v` | yes |
| cheap right, escalated | `θ_c·f` | `1 + v + k` | usually |
| cheap wrong, accepted | `(1−θ_c)(1−r)` | `1 + v` | **no** |
| cheap wrong, escalated | `(1−θ_c)·r` | `1 + v + k` | sometimes |

Row three is the one that quietly destroys the economics: a wrong answer the
verifier waved through. It costs money and solves nothing, and it is invisible in
any metric based on requests rather than outcomes.

## Escalation rate

```
P(escalate) = (1 − θ_c)·r + θ_c·f
```

### A correction worth stating plainly

An earlier draft of this analysis wrote the second term as `θ_c·(1 − precision)`.
**That is wrong**, and the error is easy to make.

Precision is `P(genuinely bad | escalated)` — a property of the *output* of the
verifier, which depends on the base rate of bad answers. The false positive rate
is `P(escalate | answer was fine)` — a property of the *verifier itself*.

Hold one verifier fixed at `r = 0.9`, `f = 0.1`, and watch its precision move as
the cheap model gets better:

| `θ_c` | precision |
|---|---|
| 0.5 | 0.900 |
| 0.7 | 0.794 |
| 0.9 | 0.500 |

Same verifier, same behaviour, three different precisions. So precision cannot be
a free parameter of this model — it is a *consequence* of the parameters. At
`θ_c = 0.7`, substituting `1 − precision` for `f` overstates the escalation rate
by 22% (0.414 against 0.340), and the error grows as the cheap model improves.

Precision remains worth reporting, and the calculator shows it. It is just not an
input.

## Does the strong model actually rescue the escalated task?

The key quantity is the strong model’s success rate on tasks the cheap model
got wrong. The model compares two scenarios:

**Independent failures (`ρ = 0`).** The strong model succeeds at its base rate:

```
P(strong solves | cheap failed) = θ_s
```

Independence makes the cheap model’s failure subset no harder for the strong
model than the full task set. Actual escalations can also include false positives.

**Fully nested (`ρ = 1`).** The strong model solves everything the cheap one
solves, plus some. The cheap model’s failure subset therefore contains only
the harder tasks:

```
P(strong solves | cheap failed) = (θ_s − θ_c) / (1 − θ_c)
```

At `θ_c = 0.7`, `θ_s = 0.9` these give **0.90 and 0.667**. The independence
scenario predicts a rescue rate about 35% higher than the nested scenario.

Under independence the model predicts **93.6%** with the `r = 0.9`, `f = 0.1`
verifier above, and **97%** with a perfect one. The perfect verifier keeps the
cheap model’s correct 70% and rescues 90% of the remaining 30%:
`0.7 + 0.3 × 0.9 = 0.97`. Complementary successes can put the cascade above
the strong model’s 90%; the gain alone does not disprove independence. These
are model outputs, not measurements.

Interpolating between the two scenarios, the conditional for the other branch is
*derived* rather than assumed, so the strong model's marginal success rate stays
what you measured:

```
θ_s = θ_c·P(solves | cheap right) + (1 − θ_c)·P(solves | cheap wrong)
```

### Where reality sits

Published studies motivate testing for shared failures. They do not estimate
this pair’s conditional rescue rate:

- [**Correlated Errors in Large Language Models**](https://arxiv.org/abs/2506.07962)
  (ICML 2025, >350 models): models agree in their errors 60% of the time when
  both are wrong — far above chance. And counter-intuitively, *larger and more
  accurate models have more correlated errors*, across distinct architectures
  and providers. Escalating to a better model does not buy independence.
- [**The Routing Plateau**](https://arxiv.org/pdf/2606.07587) names this as the
  cause of an accuracy ceiling that routers cannot break: queries that stump
  weaker models often remain hard for stronger ones.
- [**Is Escalation Worth It?**](https://arxiv.org/abs/2605.06350) adds a
  structural argument, discussed below, and reports that a lightweight
  pre-generation router beat the best cascade policy on 4 of 5 datasets.

Treat `ρ = 1` as the default and justify anything lower with a measurement.
Stage 7 measures it directly: run both models over one task set, then compare the
strong model's accuracy *on the subset the cheap model failed* with its overall
accuracy. Also measure verification recall on cheap-model failures and the
false-positive rate on correct cheap-model answers.

## Solve rate and cost

```
solve_rate = θ_c(1−f) + θ_c·f·q_right + (1−θ_c)·r·q_wrong

E[cost]    = 1 + v + P(escalate)·k

CPST       = E[cost] / solve_rate
```

Always calling the strong model gives `solve_rate = θ_s`, `E[cost] = k`, and
`CPST = k / θ_s`.

## The breakeven threshold

The cascade wins on cost per solved task when

```
(1 + v + P_esc·k) / solve_rate  <  k / θ_s
```

Since `solve_rate` does not depend on `k`, this solves exactly:

```
        θ_s · (1 + v)
k  >  ─────────────────────────
      solve_rate − θ_s · P_esc
```

**If the denominator is not positive, no price ratio saves this configuration.**
The clearest example: a verifier that escalates everything (`r = 1`, `f = 1`)
makes the cascade "the strong model plus a wasted cheap call", which loses at
every price.

### A clean special case

With a perfect verifier (`r = 1`, `f = 0`), a free verifier (`v = 0`) and nested
difficulty (`ρ = 1`), the threshold collapses to:

```
k > 1 / θ_c
```

If the cheap model handles 70% of tasks, the strong model must cost more than
1.43× the cheap one before the cascade is worth building. That is a much lower
bar than most cascades clear — but it is also the most generous case that exists,
and every real parameter moves it upward.

## The structural floor

A cascade pays for the cheap call *before* it can decide anything. So even with a
perfect verifier:

```
E[cost] ≥ 1 + v + (1 − θ_c)·k
```

No verifier improvement removes this. It is why a cascade is not automatically
cheaper than routing the request correctly in the first place — and why a
pre-generation router, which skips the cheap call for tasks it predicts are hard,
is a genuinely different strategy rather than a worse cascade.

## The trap

Concrete parameters — a weak cheap model, a verifier that catches only a fifth of
its mistakes, a modest price ratio:

`θ_c = 0.40`, `θ_s = 0.95`, `r = 0.20`, `f = 0.05`, `k = 2.5`, `v = 0`, `ρ = 1`

| | Cascade | Strong only |
|---|---|---|
| Cost per request | 1.35 | 2.50 |
| Solve rate | **0.51** | **0.95** |
| Cost per solved task | 2.647 | 2.632 |

The dashboard reports **46% cheaper**. The truth is that it is 1% *more*
expensive per solved task while solving barely half as many tasks.

Three levels of wrong, and they are worth separating:

1. **Cost per request says the cascade wins by 46%.** This is the number that
   gets into the slide.
2. **Cost per solved task says it does not win at all.** Attributing spend to
   outcomes rather than calls reverses the verdict.
3. **The comparison was never valid.** The solve rates differ by 44 points. Two
   strategies delivering different products cannot be ranked by cost per solved
   task at all — the cheaper number is not the better one.

## The iso-quality rule

**Cost per solved task is only comparable at equal solve rate.**

Otherwise the metric silently rewards giving up: a strategy that answers only the
easy questions has a wonderful cost per solved task and is useless. The
`solve_rate_gap` is reported next to every comparison for this reason, and the
calculator refuses to declare a winner when the gap is material.

Comparing at equal quality means fixing the solve rate and asking which strategy
reaches it more cheaply — not fixing the strategy and reading off two numbers.

## This analysis is wrong if

- **Verifier quality depends on task difficulty.** The model treats `r` and `f`
  as constants. If verifiers are worse precisely on hard tasks — which is
  plausible, since both the model and the verifier struggle on the same
  material — then `r` is not a constant and the cascade looks better here than
  it is.
- **The strong model's accuracy depends on which tasks are escalated.** The
  correlation parameter captures the marginal effect but assumes `θ_s` itself is
  fixed. UCCI's Theorem 1 makes the same assumption and flags it as a limitation.
- **A wrong answer costs more than nothing.** Row three of the outcomes table is
  priced at the call cost. A wrong answer delivered to a user has a downstream
  cost — a support escalation, a bad decision — that is real and not modelled.
  Including it makes low-recall cascades look considerably worse.
- **Retries are correlated with failures.** The model prices one attempt per
  route. The reference load profile assumes an 8% retry rate, which is not
  reflected here.

## References

- Chen, Zaharia, Zou — [FrugalGPT](https://arxiv.org/abs/2305.05176). Reports up
  to 98% cost reduction on some datasets. Note it measures *cost to reach the
  same aggregate accuracy*, which is close to but not the same as cost per solved
  task, and it does not price the verifier separately.
- Ong et al. — [RouteLLM](https://arxiv.org/abs/2406.18665). Savings vary sharply
  by benchmark: against a random router, the best router needs about 73% fewer
  GPT-4 calls on MT Bench at 50% PGR (13.4% of calls against 49.0%), but 29% fewer
  on MMLU and 33% on GSM8K; at 80% PGR it is 60%, 12% and 21% (Tables 1–3, 6).
  That spread is itself the argument for thresholds over headline percentages.
- Kim, Garg, Peng, Garg — [Correlated Errors in LLMs](https://arxiv.org/abs/2506.07962).
- Lu et al. — [The Routing Plateau](https://arxiv.org/pdf/2606.07587).
- Bouchard — [Is Escalation Worth It?](https://arxiv.org/abs/2605.06350).
- [UCCI](https://arxiv.org/html/2605.18796): at fixed quality, calibrating the
  verifier alone moved total cost by 5–11%.

**Where this lab differs:** the verifier's own cost `v` appears in the formula
from the start. It is absent from FrugalGPT's reported savings and is not broken
out as a separate budget line in UCCI — a blind spot visible across several
papers at once. When the verifier is a strong model acting as a judge, `v ≈ k`,
and the cascade's advantage can vanish entirely.
