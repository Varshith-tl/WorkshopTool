---
name: testing-patterns
description: Use when writing tests for Enterprise AI Workshop. Covers test taxonomy, file placement, framework conventions, and the test plan requirements per ticket.
---
# Testing Patterns — Enterprise AI Workshop

## Test taxonomy

| Layer | Framework | Location | When required |
|-------|-----------|----------|---------------|
| Unit (web) | Vitest + Testing Library | co-located `*.test.tsx` | Any pure function, hook, or component with branching logic |
| Unit (api) | pytest | `api/tests/unit/` | Any service function, scorer, clusterer, or transform |
| Integration (api) | pytest + `httpx.AsyncClient` | `api/tests/integration/` | **Every route** — written before the route exists |
| Contract | pytest schema snapshot | `api/tests/contract/` | Any change to a Pydantic response model |
| E2E | Playwright | `web/e2e/` | Edit → Stage → Participant flows, pain-point capture, proposal export |
| Agent | pytest with recorded fixtures | `api/tests/agents/` | Any Google ADK agent — assert on the validated output schema, never on prose |

## Test-first rule

For API routes: write the integration test **before** the route implementation. This is non-negotiable — it forces clarity on the contract before any code exists.

## File placement

- Integration/E2E tests: `api/tests/integration/`
- Unit tests: co-located with the source file (`{module}.test.{ts,tsx}`)
- Shared tests: `api/tests/contract/ (schema snapshots shared between api and web)`

## What to test

- **Happy path** — the main user action succeeds.
- **Error paths** — 400 (bad input), 403 (permission), 404 (not found), 409 (conflict).
- **Component states** — empty, loading, error, and success for every list/detail view.
- **Edge cases** — only ones with real risk of regression, not exhaustive enumeration.

## What NOT to test

- Framework behavior (routing, ORM queries by themselves) — test at integration level instead.
- Implementation details — test behavior (inputs → outputs), not internal structure.
- Every possible input combination — property-based testing only when the logic warrants it.

## Test plan in tickets

The `## Test Plan` section in every ticket lists a concrete file path per layer, or `N/A — {reason}`. `/complete-feature` enforces that every checked-box path exists on disk before the PR opens.
