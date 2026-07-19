# LLM Cost & Routing Lab

An executable lab for one system design problem: **routing LLM requests without
losing money on them.** Companion to the "LLM cost and routing" problem from
Alexander Polomodov's book on system design interviews.

The full problem statement is in
[docs/specification.md](docs/specification.md) — the source of truth for
requirements. This file describes what actually runs.

## What it demonstrates

Four things that are hard to believe from prose and expensive to learn in
production:

1. **A timeout is not a failure — it is an *unknown* outcome.** The provider may
   have done the work and may bill for it. A blind retry here doubles the spend
   at the exact moment the provider is already in trouble.
2. **A budget reservation has to be atomic,** and the atomicity belongs in a
   database constraint, not in application code.
3. **A cascade does not save money by itself.** It saves money through a
   verifier with a specific recall, a specific false positive rate and a cost of
   its own — and only above a price ratio you can compute.
4. **Cost per solved task is only comparable at equal solve rate.** Otherwise the
   metric is a way of lying to yourself.

Points 3 and 4 are worked out in closed form in
[docs/cascade-economics.md](docs/cascade-economics.md), with an interactive
version in [docs/breakeven.html](docs/breakeven.html) — one file, no
dependencies, opens by double-clicking.

The headline example: a configuration that is **46% cheaper per request** while
being **1% more expensive per solved task** and solving barely half as many
tasks. The first number is the one that reaches the slide.

## Quickstart

```bash
git clone <repo> && cd llm-cost-routing-lab
uv sync
make demo
```

No Docker, no API keys, no paid account. The provider is a deterministic mock,
so the demo produces identical output on every run — there is a test that
asserts exactly that.

Timings, measured on Apple Silicon macOS with uv 0.11 — two separate numbers on
purpose, because a single blended figure hides the part where people actually
give up:

| Step | Time | Conditions |
|---|---|---|
| `uv sync`, no cached wheels | ~35 s | dominated by downloads, once per machine |
| `uv sync`, uv cache warm | under 1 s | every subsequent clone |
| `make demo` | under 1 s | deterministic, no network |

Not yet re-measured on a clean VM; the numbers above come from a developer
machine and should be treated as indicative until they are.

```bash
make test    # unit and contract tests
make lint    # ruff, plus an AST check that no float can touch an amount
make check   # all of the above, then the demo
```

## What the demo shows

Six scenarios, each stating what was expected, what happened, and which
invariant the result proves. Three of them look like failures and are not — that
is why the output is narrated rather than dumped.

The last one is the point of the project: after a provider timeout, a retry
buys the same answer twice, the caller still has nothing, and no error message
anywhere mentions money.

## What this is not

**It is not a gateway you should deploy.** Authentication is a stub. Throughput
is out of scope by decision. The provider is a mock.

**It is not competing with LiteLLM, Portkey, Kong, Cloudflare AI Gateway or
OpenRouter.** They do routing, caching and per-key budgets in production, better
than this will.

What they do not offer as an explicit, observable, test-covered protocol is the
chain this lab is about: atomic pre-call reservation → explicit
`settled`/`refunded`/`unknown` semantics on provider failure → protection
against double settlement on retry → cost attributed to a solved task.

That claim is backed by dated, verbatim citations, including a real production
bug where a two-phase reservation was implemented correctly and the *settle*
phase broke: [docs/findings/why-not-litellm.md](docs/findings/why-not-litellm.md).

## Project status

**Stage 1 of 8. Of the 13 functional requirements in the specification: 1 done,
2 partial, 10 not started** — tracked honestly, row by row, in
[docs/traceability.md](docs/traceability.md), where no row is allowed to sit at
"partial" without saying what is missing.

Stage 0 built the contract, deterministic identities, integer money and the three
provider outcomes. Stage 1 added the cascade economics: a closed-form model, a
calculator, and the correction that the escalation term takes a false positive
rate rather than `1 − precision`.

Note that stage 1 moved no requirement forward, and the table says so. It is
analysis, not implementation — deliberately placed before the ledger so that if
work stops here the repository still answers the question the book chapter is
about. There is still **no budget ledger**, which leaves the largest gap exactly
where it was: nothing checks a budget before calling the provider.

This is a lab, worked on in the open at an unhurried pace. Each stage is merged
when it is finished, and the README describes what exists rather than what is
planned.

## Design decisions

- [ADR 0001 — Stack](docs/adr/0001-stack.md): why Python and SQLite, why money is
  an integer, and the numeric trigger for moving to Postgres.
- [ADR 0002 — HTTP semantics](docs/adr/0002-http-semantics.md): why a budget
  exhaustion is an HTTP 200 and a provider timeout is not a 504.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Short version: one finished idea per PR,
tests required, and a change that contributes to no finding and no traceability
row is out of scope by definition.

## License

[MIT](LICENSE).
