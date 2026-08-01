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
cp .env.example .env          # SQLite by default; point at Postgres when you have one
uv sync
uv run python scripts/seed_dev.py   # creates tables + a dev staff user
uv run uvicorn app.main:app --reload

# Web — http://localhost:3000
cd web
cp .env.local.example .env.local
npm install
npm run dev
```

With Postgres, use migrations instead of the seed script's `create_all`:

```bash
uv run --directory api alembic upgrade head
```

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
uv run --directory api pytest        # 39 tests
uv run --directory api ruff check .
npm --prefix web run typecheck
npm --prefix web run build
```

## What is not built yet

Agents. The workshop generator, research, clustering, economics and proposal agents are
being built separately and plug into `api/app/agents/base.py` — the `AgentRunner`
protocol. `StubAgentRunner` returns correctly-shaped fixtures so the product is
buildable and demoable without them.

Also not yet built: Google SSO (a dev header stands in), SSE realtime, the `content`
host for serving generated documents, and everything from Phase 5 onward in the
Technical PRD.
