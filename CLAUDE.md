# Enterprise AI Workshop — Claude Operating Manual

> **Loaded every session.** Keep short. Anything you can derive from code, git, or skills does NOT belong here.

## Project

**Enterprise AI Workshop** — a multi-tenant SaaS platform (Tilicho Labs LLP) that lets Tilicho and Google Cloud deliver personalized Enterprise AI workshops at scale. AI researches the customer, generates an interactive **web-native workshop** with Edit / Stage / Participant modes, captures participant pain points, clusters them into an opportunity backlog, prioritizes them, generates AI Economics, and emits a board-ready executive proposal — all in one workspace.

Full scope: `docs/PRD/Enterprise-AI-Workshop-PRD.pdf` (TIL-EAW-PRD-001 v1.0). Read it before designing anything non-trivial.

**Terminology, per the PRD:** the generated artifact is a **Workshop Experience** — never a "presentation", never "slides". The website *is* the workshop. This applies in copy, code, types, and routes.

## Stack

| Layer | Tech | Path |
|-------|------|------|
| Web | Next.js (App Router) · React · TypeScript · Tailwind · shadcn/ui · TanStack Query · Zustand · react-hook-form + Zod | `web/` |
| API | FastAPI · Python 3.12 · Google ADK agents (behind a service layer) · Pydantic v2 | `api/` |
| DB | Postgres · SQLAlchemy 2.0 · Alembic | `api/app/models/`, `api/alembic/` |
| Contracts | Pydantic → OpenAPI → generated TS types | `api/app/schemas/` → `web/src/lib/api/types.gen.ts` |
| Design | Tilicho design system (tokens, type scale, layout rhythm) | `docs/DESIGN.md` |

## Commands cheat sheet

```bash
# frontend
npm --prefix web run dev
npm --prefix web test
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web run gen:api        # regenerate TS types from the API OpenAPI schema

# backend
uv run --directory api uvicorn app.main:app --reload
uv run --directory api pytest
uv run --directory api ruff check .
uv run --directory api mypy .

# database
uv run --directory api alembic revision --autogenerate -m "..."
uv run --directory api alembic upgrade head
uv run --directory api alembic downgrade -1

# full gate (what /complete-feature runs)
npm --prefix web test && uv run --directory api pytest
```

## Process — non-negotiable

The slash commands run this chain. Do not improvise around it.

**Design** (`/new-feature` → `/groom-ticket` → `/review-ticket`): `superpowers:brainstorming` for the design, `grilling` for the risk round — one question at a time. No code during design, not even a stub.
**Plan**: `superpowers:writing-plans` writes the ticket's `## Implementation Plan`. No TBDs — an unfilled step is a plan failure.
**Build** (`/build-ticket`): `superpowers:test-driven-development`. **No production code without a failing test first.** Code written before its test gets deleted, not adapted. Anything breaks → `superpowers:systematic-debugging`: no fix without root cause, and three failed fixes means stop and question the design.
**Fix** (`/fix-bug`): a bug report is a symptom, not a cause. Reproduce it, trace the root cause, **stop and get the diagnosis confirmed before writing anything**, then failing-test-first and fix at the root — once, where the callers route through. Grep every caller: the reported path is rarely the only broken one.
**Restyle** (`/ui-fix`): visual changes only — no ticket, no plan, no test. But grep every render site before editing a component (a shared atom is not a local change), and look at the result at 1440 and 390 rather than reading the diff. The moment it touches data, a props contract, a route, or permissions, it is not a UI fix — route it.
**Ship** (`/complete-feature`): `superpowers:verification-before-completion`. **No completion claim without fresh evidence** — if you did not run the command in this message, you cannot say it passes.

**Ponytail is active.** Before writing anything, climb the ladder: does this need to exist at all → is it already in this codebase (grep first) → stdlib → native platform feature → an already-installed dependency → one line → only then, the minimum code that works. Deliberate corner-cuts get a `// ponytail:` comment naming the ceiling and the upgrade trigger.

Never lazy about: input validation at trust boundaries, error handling that prevents data loss, security, accessibility, or anything explicitly asked for.

## Code rules — non-negotiable (universal)

- **Tenant isolation is a correctness property, not a feature.** Every query touching customer data filters on `workspace_id` resolved from the authenticated request — never from the request body or a URL the client controls. A missing filter is a data leak, not a style issue.
- **Every API response uses the `{ success, data, error }` envelope.** No bare dicts, no raw model returns from a route.
- **Pydantic v2 validates every trust boundary** — request bodies, query params, and **the output of every Google ADK agent**. AI output is untrusted input: validate it, persist it, never interpolate it straight into a response or a query.
- **Never hand-edit generated artifacts.** `web/src/lib/api/types.gen.ts` comes from the OpenAPI schema; migrations come from Alembic. Fix the source and regenerate.
- **Never edit an applied migration.** Once it is on `develop` or beyond, add a new one. Every migration has a working `downgrade()`.
- **Design tokens only.** No raw hex, no arbitrary spacing. One `#E00917` accent per view; `#39B98A` is status-only. Flat — no gradients, shadows, or glow. See `docs/DESIGN.md`.
- **ADK agents live behind a service layer** and run as background jobs with persisted status. No `google.adk` import in a route handler; no long-running agent call inside a request/response cycle.

## Domain map

| Domain | Tables / Modules | Status |
|--------|-----------------|--------|
| Workspaces & tenancy | `workspaces`, `memberships`, `users` | not started |
| Company intelligence | `research_runs`, `company_profiles`, ADK research agent | not started |
| Workshop generator | `workshops`, `workshop_versions`, generator agent | not started |
| Workshop Experience | `sections`, `blocks` — Edit / Stage / Participant modes | not started |
| Google AI lab | `exercises`, `submissions` | not started |
| Opportunities | `pain_points`, `opportunities` | not started |
| Opportunity intelligence | clustering / dedup / theming agent | not started |
| Prioritization | `evaluations`, `scores` | not started |
| AI Economics | `economics_models` | not started |
| Executive proposal | `proposals`, exporters (PDF / PPTX) | not started |

## Available agents

`code-reviewer` · `api-builder` · `schema-designer` · `frontend-architect` · `design-review`

## Available skills

`grilling` · `api-contracts` · `db-conventions` · `testing-patterns` · `ui-rules` · `component-patterns` · `state-management` · `forms` · `error-handling`

## Slash commands

- `/new-feature {slug}` — scope interview → ticket
- `/groom-ticket {id}` — deep design + implementation plan
- `/review-ticket {id}` — **lead only.** Approve or request changes
- `/claim-ticket {id}` — pick up an approved ticket
- `/build-ticket {slug}` — write the code, TDD, task by task
- `/fix-bug {slug}` — reproduce → root cause → your confirmation → test-first fix
- `/ui-fix {slug}` — visual-only change, no ticket, no plan
- `/complete-feature {slug}` — pre-merge gates + PR
- `/handoff` · `/resume-session` — pause and restore
- `/dev-deploy` — `integration` → `develop`
- `/prod-deploy` — `develop` → `main`

**Ticket pipeline (team mode).** A dev's ticket travels `TODO` → `/groom-ticket` → `GROOMED` → a lead's `/review-ticket` → `APPROVED` before it can be claimed. A lead's own tickets are auto-approved. Identity comes from `git config user.email` matched against `docs/TEAM.md` — if your email isn't on the roster, the ticket commands refuse to run.

Branches: base `main` · feature PRs target `integration` · `develop` is the dev environment. `main`, `develop`, and `integration` are hook-protected against direct edits.

## Before starting any work

1. Read `docs/STATE.md` — what's the active session?
2. Read `docs/tickets/_active.md` — who owns what?
3. `git status` + `git log --oneline -5` — confirm clean state.
4. Run `npm --prefix web run gen:api` if `api/app/models/` or `api/app/schemas/` was recently changed.

## When you're stuck or context is full

- `/clear` between unrelated tasks.
- `Esc-Esc` or `/rewind` to undo a misstep.
- Use a subagent (`> use the code-reviewer agent to ...`) to investigate without polluting your context.
