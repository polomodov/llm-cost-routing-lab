# ADR 0001: Stack

- **Status:** accepted
- **Date:** 2026-07-18

## Context

The specification ([`docs/specification.md`](../specification.md)) promises that
the stack will be chosen in the first ADR, judged on three things: minimal
complexity, reproducible local startup, and fitness for implementing an atomic
budget ledger.

The ledger is the hard requirement. A reservation must be admitted only if
`settled + reserved + unknown + estimate <= limit`, evaluated and written in one
indivisible step. Everything else in the project is ordinary request handling.

## Decision

**Python 3.12+ with uv, the stdlib `sqlite3` module in WAL mode, FastAPI kept
thin, Pydantic v2, pytest and ruff. Nothing else.**

### Why SQLite for the ledger

`BEGIN IMMEDIATE` in WAL mode gives real writer serialisation, and
`UNIQUE(tenant_id, idempotency_key)` and `UNIQUE(provider_usage_id)` are real
constraints enforced by the engine.

That matters more than it looks. The two central invariants -- *one logical
request creates at most one reservation* and *a usage id cannot be settled
twice* -- are then proven by the database and the OS scheduler rather than by a
hand-rolled mutex and the author's confidence. It is the only external oracle in
the whole project: a test that passes because SQLite refused the write is
evidence, whereas a test that passes because our own lock worked is a tautology.

And it costs no infrastructure: one file, no daemon, no container.

### Why Python

The audience is readers of a system design book with an AI/ML slant, for whom
Python is the default reading language. Go would win on throughput and on
shipping a single binary -- but the load test at 60 rps is deliberately cut
(see `README.md`), so that advantage buys nothing here, while the cost in
hand-written contract validation is real.

### Three decisions that are expensive to reverse later

1. **Money is an `int` count of microcents.** No float anywhere near an amount,
   enforced mechanically by `scripts/check_no_float.py`, which walks the AST and
   rejects float literals, `float()` calls and true division. Grep cannot do
   this job: it flags `0.0` in a comment and misses `float(x)`.
2. **The endpoint is a synchronous `def`.** FastAPI runs it in a threadpool, so
   the blocking SQLite calls arriving in stage 3 cannot stall the event loop.
   Declaring it `async def` and then calling blocking code from it is the
   standard way to build a gateway that stops serving under load.
3. **SQL lives in plain `.sql` files and explicit strings, with no ORM.** The
   transaction boundary is the subject being taught. An ORM would hide it.

## Alternatives considered

**Postgres from the start.** Rejected for stage 0: it puts a container between
`git clone` and the first answer, and the specification requires the project to
run locally with no paid account and no secrets.

The migration trigger is fixed now, in advance, so it is not decided in the heat
of a moment: *when the concurrency test at 200 reservations returns
`SQLITE_BUSY` with `busy_timeout` at 5 s.*

One warning attached to that trigger, because this is exactly where the pattern
gets copied: **the move is not a driver swap.** Postgres `SERIALIZABLE` returns
serialisation failures that the application code must catch and retry itself,
and `SELECT ... FOR UPDATE` is a different query, not a different connection
string. Anyone promising "just change the DSN" is giving wrong advice at the
worst possible place.

**Go.** See above -- the advantage it has is over a requirement that was cut.

**LangChain or a similar wrapper.** Rejected outright: it would hide the exact
critical path this lab exists to expose.

## Consequences

- `git clone && uv sync && make demo` works with no Docker, no keys, no account.
- Concurrency correctness can be demonstrated for real, not simulated.
- The project inherits SQLite's single-writer limit. That is acceptable, because
  the throughput requirement is out of scope by decision, not by oversight.
- CI has exactly five gates: lint, the no-float check, tests, the demo, and the
  demo's byte-for-byte reproducibility. Additional gates are refused by default;
  a flaky red build that nobody can fix is how this kind of project dies.
