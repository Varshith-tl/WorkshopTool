---
ticket: none
feature: data-research-agent
branch: Data-research
developer: Tilak
timestamp: 2026-08-01T13:05:00Z
status: IN_PROGRESS
last_action_kind: agent_scaffold
files_in_progress:
  - path: agents/data_research_agent/agent.py
    status: WRITTEN_UNVERIFIED
  - path: agents/data_research_agent/prompt.py
    status: WRITTEN_UNVERIFIED
  - path: agents/data_research_agent/tools/files.py
    status: WRITTEN_UNVERIFIED
  - path: agents/data_research_agent/tests/test_agent.py
    status: WRITTEN_UNVERIFIED
  - path: .gitignore
    status: DONE
blockers:
  - "Design pivot requested (see below) - must be resolved before more code. The single-path research agent no longer matches the intended UX."
  - "Agent code is written but UNPROVEN: deps never installed, tests never run, agent never imported. Do not treat as working."
  - "Persistence undecided: local Postgres chosen, but Option A (bytes in bytea) vs Option B (bytes on disk + metadata row) not picked; no connection string provided; no DB layer exists in repo yet."
estimated_sessions_remaining: 3
---

# Active Session State

> Maintained by /handoff and /resume-session. Don't edit manually.

## What I just did

Scaffolded **Agent 1 - the Data Research Agent** (Google ADK + Vertex AI) from
`~/Downloads/data-research-agent-master-prompt.md`, into a new top-level `agents/` folder.
Wrote `root_agent` + a `web_search` sub-agent (Google Search grounding via `AgentTool`, to sidestep
Gemini's "no built-in tool alongside function tools" limit), a `read_source_file` ingestion tool
(PDF/XLSX/CSV/JSON/text + `gs://`), 9 offline tests, `.env` for `supadha-dev`, and a README.
Also added `*-key.json` / `*-credentials.json` to `.gitignore`.

**None of it is verified.** Deps (`google-adk`, `pypdf`, `openpyxl`, `google-cloud-storage`)
were never installed and the test suite never ran - the install command was interrupted.
The project's standard gate (`npm --prefix web test && uv run --directory api pytest`) is
**not runnable**: `web/` and `api/` do not exist yet. Nothing is committed.

## What's next

**Resolve the design pivot before writing any more agent code.** New requirement for the
organiser-facing UX: on starting, the user picks one of **two options** -

1. **Fresh workshop** - research a new organization from scratch (roughly the current agent).
2. **Knowledge resource from previous workshops** - the agent draws on accumulated knowledge
   from past workshops, i.e. it retrieves and reuses prior experience/briefs rather than (or in
   addition to) starting cold.

This changes agent *structure and design*: option 2 implies a memory / retrieval layer over past
workshop outputs (candidate mechanisms: Vertex AI Agent Engine **Memory Bank**, or **Vertex AI
Search / Discovery Engine** over a corpus of past briefs - note `discoveryengine.admin` was already
granted). First next action: decide how the two entry paths branch (two root agents? one agent with
a mode flag + a `retrieve_past_workshops` tool?) and where past-workshop knowledge is stored and
indexed. Do this as a design pass (grilling), not code.

After the design is settled, the immediately-resumable mechanical task is still open: install deps
into the Python 3.10 interpreter that has `adk` (or a fresh `agents/.venv`) and run
`python -m pytest data_research_agent/tests -v` from `agents/` to finally verify the existing code.

## Notes for the next dev

- **Do not claim the agent works.** It has never been imported or run. The ADK import paths
  (`google.adk.agents.Agent`, `google.adk.tools.google_search`, `google.adk.tools.agent_tool.AgentTool`)
  are written from convention and unverified against the installed `google-adk` version.
- **Persistence is open.** Decision so far: use **local Postgres** for now. Recommended shape was
  **Option B** (file bytes on local disk, a `source_files` metadata row points at the path - mirrors
  the eventual GCS+Postgres prod shape, and `read_source_file` already reads local paths unchanged).
  Option A (bytes in a `bytea` column) needs a materialize-to-temp-file step before the tool can read.
  A Postgres server IS listening on `localhost:5432`, but there's no `psql` client / Docker on PATH,
  and no connection string was provided. No SQLAlchemy/Alembic/`api` layer exists yet.
- **Auth for Vertex**: use existing `gcloud`/ADC to `supadha-dev` (already authed); no service-account
  key on this machine. `agents/data_research_agent/.env` targets `supadha-dev` / `us-central1`,
  model `gemini-2.5-pro`.
- Deploy (`adk deploy agent_engine`) is billable/outward-facing - was intentionally NOT run; confirm
  the exact command before doing so. Gemini Enterprise app registration + user sharing is console-only.
- Process note: the `agents/` folder sits outside the `web/`+`api/` stack in CLAUDE.md; the
  research/company-intelligence tables belong in the future `api/` Postgres layer and should route
  through the `schema-designer` agent + `db-conventions` (ADR + Alembic), not freehand.

## Environment Notes

- `adk` CLI: `/Library/Frameworks/Python.framework/Versions/3.10/bin/adk` (Python 3.10).
- `gcloud` active project: `supadha-dev`. Something already listening on `localhost:5432`.
- No Docker installed.
