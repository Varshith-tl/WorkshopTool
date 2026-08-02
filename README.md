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

Use **one hostname** for web and API. `NEXT_PUBLIC_API_URL` is `http://127.0.0.1:8000`,
so browse to <http://127.0.0.1:3000> — mixing `localhost` and `127.0.0.1` makes them
cross-site and the `SameSite=Lax` participant cookie is withheld.

On WSL the project sits on `/mnt/c` (drvfs), where **file-watch events are unreliable**.
If an edit does not show up, restart `next dev`; it is not your browser cache.

## Try the whole loop

1. <http://127.0.0.1:3000> — create a workspace, then a workshop.
2. Inside the workshop, the guided setup runs in three steps:
   **01 Focus** (what the research should cover, plus pasted notes or uploaded files) →
   **02 Research** (runs the job, comes back as editable fields) →
   **03 Experience** (**Generate the experience**).
3. Step 03 puts the preview beside the edit chat, with **Launch workshop**,
   **Versions** and **Attendee view** above it.
4. **Launch workshop** → it turns into **Copy attendee link** and shows the join code.
5. New browser (or private window) → paste that link, or <http://127.0.0.1:3000/join>
   and type the code.
6. Add a pain point at the gate, or skip. The bottom bar keeps **+ Add** available
   alongside Vote / Ask / Lab / Score.
7. Back in the organizer view: contributions appear under *From the room*.
8. **Versions** → *Preview* any earlier version, or *Make live* to roll back. Nothing is
   ever overwritten.
9. **Open stage** — `←` `→` to move, `F` for full screen, `C` to hide chrome.

The experience content itself is still a placeholder document — the generator agent is
the agent team's work. Everything around it is real.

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
