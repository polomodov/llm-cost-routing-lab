# Traceability: 13 functional requirements

The specification's functional requirements, numbered here rather than in
`README.ru.md`. The spec text stays frozen and unnumbered; this file carries the
identifiers, the verbatim quote of each requirement, its honest status, and the
evidence.

**Rule:** no row may sit at `partial` without saying what is missing. "Partial"
with no explanation is how a project talks itself into believing it is nearly
done.

**Status after stage 0: 1 done, 2 partial, 10 not started.**

| ID | Requirement (verbatim, from README.ru.md) | Status | Evidence / what is missing |
|---|---|---|---|
| FR-01 | «предоставить единую точку вызова LLM для продуктовых сервисов» | done | `POST /v1/generate` in `src/gateway/app.py`; contract covered by `tests/test_api.py` |
| FR-02 | «маршрутизировать запросы по сценарию, сложности, арендатору, чувствительности данных, классу задержки и уровню бюджета» | not started | Stage 5. Stage 0 always takes the strong route and says so in `policy_decision.reason = single_strong_route_only` |
| FR-03 | «хранить версионируемые политики и шаблоны запросов» | not started | Stage 5. `POLICY_VERSION` is a constant, not a registry |
| FR-04 | «ограничивать входные и выходные токены, обрезать контекст и проверять формат ответа» | not started | `estimate_input_tokens()` is a deterministic placeholder, not tokenisation. `desired_output_schema` is accepted and ignored |
| FR-05 | «поддерживать одну сильную модель, статические правила и каскад дешёвой и сильной моделей» | not started | Stage 2. Two model cards exist; only the strong one is ever selected |
| FR-06 | «применять точный и семантический кэш, а также prompt caching провайдера там, где это безопасно и полезно» | out of scope | Semantic caching is cut (see README.md). Exact caching deferred. The finding that matters — the cache key is a tenant boundary, not an optimisation — is due in stage 8 |
| FR-07 | «выполнять fallback между моделями и провайдерами только по явной политике» | not started | Stage 5, together with the invariant that a fallback must always be visible in `status` or `reason` |
| FR-08 | «атомарно резервировать бюджет до обращения к провайдеру» | not started | Stage 3. **Stage 0 calls the provider with no budget check at all.** This is the single largest gap |
| FR-09 | «обеспечивать идемпотентность повторных запросов» | partial | Identity is in place: `request_hash()` and a derived `trace_id()`, both deterministic and tested. **Missing:** the replay is not deduplicated — the provider is still called a second time. Stage 3 |
| FR-10 | «отдельно обрабатывать неизвестный исход обращения к провайдеру» | partial | A timeout returns `provider_outcome_unknown`, distinct from `provider_unavailable`, and the demo shows the provider holding billable work the caller never received. **Missing:** nothing holds quota, because there is no ledger yet. Stage 4 |
| FR-11 | «связывать стоимость с арендатором, продуктом, функцией и решённой задачей» | not started | Stages 2 and 8. Cost is computed per request; no notion of a solved task exists |
| FR-12 | «наблюдать качество, задержку, токены, попадания в кэш и стоимость» | not started | A `trace_id` is returned but nothing is recorded anywhere |
| FR-13 | «менять политику без передеплоя всех клиентов шлюза» | not started | Partly satisfied by construction — policy is not on the client side — but there is no policy to change yet |

## Non-functional requirements and operational invariants

Tracked separately once the ledger exists; the failure matrix in stage 4 is
where they get their rows. Recorded here so they are not silently dropped:
predictable cost, provider fault tolerance, sensitive-data rules, visible quality
degradation, policy review and rollback, and no double settlement.
