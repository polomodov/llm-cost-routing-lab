# Contributing

Thanks for the interest. This is a teaching lab: a change should not only work,
it should explain the architectural choice, its limits, and how it was checked.

[docs/specification.md](docs/specification.md) is the source of truth for
requirements. The repository is English-only: code, identifiers, tests, docs,
commits and issues.

## Before you start

1. Check the open issues.
2. For a new direction, open an issue first with the problem, the boundaries and
   the expected result.
3. Do not add production complexity before the current stage needs it. The list
   of things deliberately **not** built — throughput testing, semantic caching,
   streaming, background queueing, real authentication — is in
   [README.md](README.md) and is a decision, not an oversight.

## The scope rule

**A change that contributes to no finding and to no row in
[docs/traceability.md](docs/traceability.md) is out of scope.**

This is the rule that keeps the project about cost and routing rather than
drifting into being a general-purpose gateway. It is not about size: a
ten-line change that closes a traceability row is welcome, a thousand-line
feature that closes nothing is not.

## Pull requests

- One finished idea per PR.
- Add or update tests.
- Describe the effect on cost, on quality, and on the security boundary.

Depending on what you touch, one concrete artifact is required:

| You change | Attach |
|---|---|
| Routing or policy | A table test covering the new combinations, plus the updated traceability row |
| The budget ledger | A test for the invariant you affect, including the concurrent case |
| The critical path | The corresponding row in the failure matrix (`docs/failure-matrix.md`, from stage 4) |
| Money handling | A guarded module entry in `scripts/check_no_float.py` if you added one |
| Infrastructure or a hard-to-reverse choice | An ADR in `docs/adr/` |

These are deliberately things you can actually produce today. Earlier drafts of
this file asked for eval-set results and latency measurements for every routing
change; there is no eval set and load testing is out of scope, so every PR
violated the rules of the project. Rules nobody can follow are worse than no
rules.

## Numbers and provenance

Any number describing model quality, price or latency needs a source. From stage
2 this is enforced by schema: entries in `config/model-cards.yaml` carry a
`source` and a `tier` of `declared`, `elicited` or `measured`, and the schema
test fails on an empty source.

Two habits that matter more than the mechanism:

- **State conclusions as thresholds, not as point savings.** "A cascade pays off
  when verifier precision exceeds X and the price ratio exceeds Y" survives a
  price change; "a cascade is 40% cheaper" does not.
- **Never present a declared parameter as a measurement.** The demo prints the
  distribution of tiers for exactly this reason.

## Local providers and secrets

Use the mock adapters in tests and examples. `make demo`, `make test` and
`make lab` must run with no API keys, ever — that is what makes the artifact
runnable by a reader.

Real integrations read secrets from environment variables. `.env` files and
provider keys are never committed. Test data must contain no personal or
internal company data.

## Discussion style

Critique the decision, not the person. Explain assumptions, give reproducible
examples, and mark explicitly where a conclusion rests on a measurement and
where it rests on a hypothesis.

The same applies to citing other projects: this lab quotes bugs and documented
limitations in production gateways as evidence that the problem is hard, never
as a complaint about their engineering.
