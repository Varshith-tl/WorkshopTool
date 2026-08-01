# Enterprise AI Workshop

Workshop tool for conducting workshops for CXOs — a multi-tenant platform that delivers
customer-specific Enterprise AI workshops as a web-native experience. Tilicho Labs LLP.

- **Business PRD:** `docs/PRD/Enterprise-AI-Workshop-PRD.pdf`
- **Technical PRD:** `docs/TECHNICAL-PRD.md` — architecture, data model, build order
- **How we work:** `CLAUDE.md` (rules) and `docs/PLAYBOOK.md` (process)
- **Design system:** `docs/DESIGN.md` — Tilicho brand, binding

## Layout

```
web/    Next.js (App Router) · TypeScript · Tailwind v4
api/    FastAPI · SQLAlchemy 2.0 · Alembic · Pydantic v2
docs/   PRDs, tickets, design, decisions
```

## Running it

**Prerequisites:** Node 22+, Python 3.12+, [uv](https://docs.astral.sh/uv/), and `jq`.
Postgres for anything beyond local exploration.

```bash
# API — http://localhost:8000  (docs at /docs)
cd api
uv sync
uv run python scripts/local_postgres.py   # rootless PostgreSQL 16, prints a URL
cp .env.example .env                      # paste that URL as DATABASE_URL
uv run alembic upgrade head
uv run python scripts/seed_dev.py         # a dev staff user
uv run uvicorn app.main:app --reload      # API          :8000
uv run uvicorn app.content:app --port 8001  # content host :8001

# Web — http://localhost:3000
cd web
cp .env.local.example .env.local
npm install
npm run dev
```

The **content host** is a separate service on its own port. It serves generated workshop
documents and nothing else — no session auth, no cookies. The app mints a short-lived
HMAC capability URL per document; the content host verifies the signature. That is what
lets AI-authored HTML render on an origin that cannot reach anything.

`scripts/local_postgres.py` runs a real PostgreSQL as your own user — no Docker, no
admin, no port conflict with a system Postgres (it listens on a Unix socket only).
Stop it with `--stop`. Production is Cloud SQL; this is for development and CI.

## Try the whole loop

1. <http://localhost:3000> — create a workspace, then a workshop.
2. Open the workshop, **Create placeholder version**, then **Enable** it.
3. **Take live** — note the six-character join code.
4. New browser (or private window) → <http://localhost:3000/join> → enter the code.
5. Add a pain point at the gate, or skip. The floating **+** keeps it available.
6. Back in Edit mode: contributions appear under *From the room*.
7. **Open stage** — `←` `→` to move, `F` for full screen, `C` to hide chrome.

## Checks

```bash
uv run --directory api pytest        # 135 tests on SQLite
uv run --directory api ruff check .
npm --prefix web test                # 44 frontend tests
npm --prefix web run typecheck
npm --prefix web run build

# The full 138, including LISTEN/NOTIFY, need a real Postgres.
# Use the SEPARATE test database — the suite drops every table.
cd api && uv run python scripts/local_postgres.py
TEST_DATABASE_URL='<the workshop_test URL it prints>' uv run pytest
```

The three `test_postgres_notify.py` tests **skip** without `TEST_DATABASE_URL`. They
are the only place `PostgresBus` is proven, so run them before trusting realtime.

## What is not built yet

Agents. The workshop generator, research, clustering, economics and proposal agents are
being built separately and plug into `api/app/agents/base.py` — the `AgentRunner`
protocol. `StubAgentRunner` returns correctly-shaped fixtures so the product is
buildable and demoable without them.

The job pipeline that runs them is built: `enqueue` writes a row, a dispatcher hands it
to the worker, the client polls. `InlineDispatcher` runs jobs in-process for development;
`CloudTasksDispatcher` pushes to the worker endpoint in production. Replacing
`StubAgentRunner` is the only change an agent needs.

Also not yet built: the Google SSO exchange (a dev header stands in; invitations and
memberships are done), and PDF export.
