# Enterprise AI Workshop

Tilicho Labs runs Enterprise AI workshops for CXOs. This is the platform that makes each
one specific to the customer in the room: AI researches the company, generates a
**web-native workshop** — a website, not slides — and the session captures what the room
says, ranks it, and leaves with an investment case.

- **Business PRD:** `docs/PRD/Enterprise-AI-Workshop-PRD.pdf`
- **Technical PRD:** `docs/TECHNICAL-PRD.md` — architecture, data model, build order
- **Functional spec:** `workshop-platform-test-suite.md` — the behaviour, as ~700 test cases
- **Spec audit:** `docs/SPEC-AUDIT.md` — every gap found against the spec, and how it was closed
- **How we work:** `CLAUDE.md` (rules) and `docs/PLAYBOOK.md` (process)
- **Design system:** `docs/DESIGN.md` — the Tilicho brand, binding

**Picking this up?** Read [Where it stands](#where-it-stands) first — it says what is done,
what is deliberately a placeholder, and what to be careful of.

---

## The flow

Two people use this, and they never see the same screen.

### The organizer — before the day

A **workspace** is one customer engagement. Inside it, a **workshop** is one session.
Opening a workshop walks four steps, and only one is visible at a time.

```
01 FOCUS ──▶ 02 RESEARCH ──▶ 03 EXPERIENCE ──▶ 04 SESSION
   │              │                │                 │
   │              │                │                 └─ polls and lab exercises,
   │              │                │                    written days ahead
   │              │                └─ the generated website, edited by asking
   │              └─ what the agent found, as fields you can correct
   └─ one question, plus whatever the customer sent
```

**01 Focus.** One question — *what should the research cover?* — and a drop zone for
anything the customer already sent. Pasted notes and uploaded files land in the same
list; making someone classify their own material serves the database, not them.

**02 Research.** Runs as a background job and comes back as **editable fields**, not an
opaque blob. The agent produces a first draft; a consultant corrects it; both are
recorded, so any claim in the final proposal can be traced to who said it.

**03 Experience.** Generates the workshop as a website. The preview sits beside a chat —
you shape it by asking, and **every instruction makes a new version**. Nothing is ever
overwritten, so *Versions* can send the room back to any earlier one.

Above the preview: **Launch workshop**, **Versions**, **Present ↗**, **Attendee view**.
Present opens the screen you run the session from. Attendee view
opens the real join flow rather than a mock, because "what will they see?" deserves the
real answer.

**04 Session.** Polls and Google AI Lab exercises, prepared now and driven on the day.
Optional — a workshop with no polls is still a workshop.

### The organizer — during, once the room has spoken

The second half of the product, from the Opportunities tab:

```
Group what the room said  →  40 contributions become a handful of themes
                             each counting the PEOPLE who raised it, not
                             the number of times it was said

Build the opportunities   →  a second website: a ranked bar chart, and under
website                      it the case for whichever theme you press

Versions → Make live      →  it is ready, but the room cannot reach it yet

Present → Next            →  you walk in first, on your own

Present → Allow           →  now the room gets a Next button
```

Grouping is a button rather than something that runs continuously. It could run
continuously — but the output is a chart the room is reading, and re-clustering under
them moves the bars, renames the themes and changes the numbers mid-sentence. Press it
again when the room has finished speaking; regrouping replaces, so nothing is ever
counted twice.

Each theme carries two scores, because the room asks two questions. **Importance** is how
much it matters — how much of the room raised it, and what it costs them. **Priority** is
what to do first, which is importance tempered by whether the thing could plausibly be
built. Bars are sized by importance and ordered by priority. Under the chart sits the
**explainer** — the paragraph you would say standing next to the bar — then the
calculator, then the room's own words.

Every figure is arithmetic on assumptions printed beside it, and the assumptions are
inputs — change "4 hours a week" to 8 in front of the room and the numbers move. That is
the argument for the workshop being a website rather than a deck.

The formula is a **placeholder** and says so on the page. Its shape is what matters:
people × hours × rate is what the work costs today, automation potential is the share a
tool absorbs, and build plus running cost decides when it pays back.

Every theme can be traced back to the individual contributions that formed it. Without
that a grouping cannot be disputed in the room, and a proposal built on it cannot be
defended.

**The schedule** lives in the summary panel throughout: a date, a length, and who decides
who gets in.

### The organizer — on the day

Three screens, because a facilitator is doing three different things.

**Presenter view** (`/present`) is the laptop while you talk: the same document the room
is looking at, with a rail beside it carrying the only things you reach for mid-sentence.

```
┌──────────────────────────────┬── Questions · Polls · Lab · Capture ──┐
│                              │  "How does this handle SAP?"    │
│   the workshop document      │   Answered · Dismiss            │
│   ← → moves it               │                                 │
│                              │  Poll: Finance 7 · 70%          │
│                              │   Reveal                        │
│                              │  ── Ask the room now ──         │
│                              │   Create and launch →           │
│  [ Next → ] [ Allow ]        │  Capture: what was said out     │
│                              │   loud and never typed          │
└──────────────────────────────┴─────────────────────────────────┘
```

Poll counts appear here the moment someone votes — pushed, not polled — while the room
still sees nothing. Creating a poll or an exercise here **launches it in the same press**:
nobody writes a poll mid-session and then leaves it in draft.

**Next** and **Allow** are two buttons because they are two decisions. Next takes *you*
into the opportunities site; Allow is you saying the room may follow. You want the first
number on screen before anyone asks about it. Allow is reversible — pressed too early, in
front of everyone, it has to be.

**Capture** is for what someone says out loud and never types. It joins the backlog and
gets grouped and costed like anything else, but counts as **nobody's voice** — voices are
what every figure in the economics multiplies by, and the facilitator is not one of them.

**Stage mode** is what the projector shows: the document and nothing else. Arrows to move,
`C` to hide the chrome, and a **Full screen** button (`F` still works). Open it on the
second display from **Projector ↗**.

**The run console** is the desk work — five tabs (Room, Polls, Questions, AI Lab,
Opportunities) with room to write a proper poll, triage a backlog, or read every
contribution. Separate from Edit mode, because preparing a workshop and running one are
different jobs.

### The attendee

No account, no password. A six-character code, a name, an email.

```
/join ──▶ the gate ──▶ the workshop ──▶ Vote · Ask · Lab · Score · + Add
            │                              │
            │                              └─ Next → appears once the
            │                                 organizer presses Allow
            │
            └─ "What takes too long where you sit?" — answered BEFORE seeing
               any of our content, and skippable
```

Everyone lands on the presentation, including someone who arrives after the room has
already moved on. Arriving late should not mean skipping the workshop.

**Ask** shows the whole room's questions, oldest first, and marks the ones already
answered. It used to be a send box and nothing else, so nobody could tell whether a
question had already been asked and the same one arrived four times.

The gate comes first on purpose: what someone walks in with is worth more than what our
content prompts, and the two are recorded separately.

Inside, the workshop document fills the screen with a bar underneath — vote in a poll,
ask a question, open a lab exercise, score the backlog, or add another contribution at
any time. **Full screen** sits above it, which on a phone gives back the third of the
screen the browser chrome was using.

### Who sees what, when

This asymmetry is most of the product:

| | The room sees | The facilitator sees |
|---|---|---|
| A poll before Launch | nothing | it, in draft |
| A poll while open | the options | **the counts, live** |
| A poll after Reveal | the counts | the counts |
| An exercise before Start | nothing | it, idle |
| A new version | the old one, until published | both |
| The opportunities site | nothing, until **Allow** | it, from Next |
| A dismissed question | nothing | it, on the list |

Poll counts stay hidden until the facilitator reveals them. If the first answers are on
screen while people are still voting, the room anchors and the poll stops measuring
anything.

### Admission

Whether an attendee can get in is one answer, computed server-side from three facts:

```
open = launched AND ( enabled by the organizer
                    OR ( following the schedule AND now within the slot )
                    OR ( following the schedule AND no slot was set ) )
```

The three modes are named as the spec names them: `scheduled`, `enabled`, `disabled`.
The slot is inclusive at the start and **exclusive at the end**, so a moment never
belongs to two slots at once.

When the room is shut the server also says *why* — not launched, disabled by you, before
the window, after the window — and the screen shows that rather than working it back out.
Deriving it in two places is how the organizer's screen and the attendee's door came to
disagree.

The organizer's override beats the clock **in both directions** — a session that runs
long should not lock the room, and a workshop launched by mistake should shut now.

The gate is enforced on **every** participant request, not only at join: closing the room
empties it, rather than only stopping new arrivals.

---

## Running it locally

**Prerequisites:** Node 22+, Python 3.12+, [uv](https://docs.astral.sh/uv/), `jq`.

### First time

```bash
# 1. The database — a real PostgreSQL 16, as your own user.
#    No Docker, no admin, no port conflict: it listens on a Unix socket only.
cd api
uv sync
uv run python scripts/local_postgres.py        # prints a DATABASE_URL

cp .env.example .env                            # paste that URL in
uv run alembic upgrade head
uv run python scripts/seed_dev.py               # a dev staff user

# 2. The frontend
cd ../web
cp .env.local.example .env.local
npm install
```

### Every time — three processes

```bash
uv run --directory api uvicorn app.main:app --reload        # API           :8000
uv run --directory api uvicorn app.content:app --port 8001  # content host  :8001
npm --prefix web run dev                                    # web           :3000
```

Then open **<http://127.0.0.1:3000>**.

> **Restart both servers before you trust anything.** `--reload` on the API and Fast
> Refresh on the web only work when the file watcher does, and on `/mnt/c` it often does
> not. A stale server looks exactly like a broken feature: a whole afternoon went into a
> "48 failing tests" run that was really one process started before the code it was
> serving. If a wave of failures all point at recently-added code returning 404 or `null`,
> suspect the process first.

> **Use one hostname.** `NEXT_PUBLIC_API_URL` points at `127.0.0.1:8000`, so browse to
> `127.0.0.1:3000` — mixing `localhost` and `127.0.0.1` makes them cross-site and the
> `SameSite=Lax` participant cookie is silently withheld.

**The content host is not optional.** The workshop preview and the attendee's document
both render from it; skip it and you get an empty frame. It is a separate origin on
purpose — AI-authored HTML runs somewhere that cannot reach your API or your cookies.

Stop the database with `uv run python scripts/local_postgres.py --stop`. Production is
Cloud SQL; this is for development and CI.

### On WSL

The project sits on `/mnt/c` (drvfs), where **file-watch events are unreliable**. If you
edit a file and the page does not change, restart `next dev` — it is not your browser
cache.

---

## Walking the whole thing

1. <http://127.0.0.1:3000> — create a workspace, then a workshop.
2. **01 Focus** — type what the research should cover; drop a file or paste notes.
3. **02 Research** — run it; correct a field or two.
4. **03 Experience** — *Generate the experience*, then ask the chat for a change and watch
   a second version appear.
5. **04 Session** — write a poll and an AI Lab exercise.
6. **Launch workshop** → copy the attendee link.
7. Open that link in a private window. Contribute at the gate, then go in.
8. Open **Present**. The document is on the left, the contribution's question on the
   right. Launch the poll from the Polls rail — the attendee sees options but no counts,
   while your rail fills in live as they vote. **Reveal**; now they see both.
9. **Versions** → *Make live* on the second version. The attendee gets a **Next** button.
10. Set **Attendee access** to *Disabled*. Within one poll cycle the attendee's screen
    says the workshop is closed.

---

## Checks

```bash
npm --prefix web test          # 234 frontend tests
npm --prefix web run typecheck
npm --prefix web run lint      # 1 error + 3 warnings are a known baseline
uv run --directory api pytest  # 391 tests; 3 skip without Postgres
uv run --directory api ruff check .
```

The three skipped tests are the only place `PostgresBus` LISTEN/NOTIFY is proven. Run
them against a real engine before trusting realtime — with the **separate** test
database, because the suite drops every table:

```bash
uv run --directory api python scripts/local_postgres.py   # prints both URLs
TEST_DATABASE_URL='<the workshop_test URL>' uv run --directory api pytest
```

### End to end, in a real browser

The unit suites do not catch everything, and the three defects found on 2026-08-03 are
the argument for this: a bar chart that drew no bars (correct data, `display:inline`),
an attendee event stream nothing ever connected to, and every free-text field accepting
whitespace. None of those fail a unit test. All three failed a browser.

Use **agent-browser**, never Playwright — it is a rule in `CLAUDE.md`, and the CLI ships
version-matched skills:

```bash
npm install -g agent-browser && agent-browser install
agent-browser skills get core --full        # read this before guessing flags
```

Drive the organiser and each attendee in their own `--session`, so cookies and refs stay
apart:

```bash
agent-browser --session org  open http://127.0.0.1:3000
agent-browser --session att1 open "http://127.0.0.1:3000/join?code=XXXXXX"
```

Two things that will waste your time otherwise. Buttons below the fold need
`scrollintoview` before `click`, or the click reports success and nothing happens. And
`innerText` returns text **after** CSS `text-transform`, so match case-insensitively —
half this app's labels are uppercased in CSS, not in the markup.

### A room's worth of load

```bash
uv run --directory api python scripts/workshop_load.py
```

Forty concurrent attendees against a running server: everyone joining at once, everyone
voting on one poll, everyone scoring one opportunity, the room being closed and reopened
under them. It needs the API up and a real database, which is why it lives in `scripts/`
rather than the suite.

---

## Layout

```
web/    Next.js (App Router) · TypeScript · Tailwind v4 · vitest
api/    FastAPI · SQLAlchemy 2.0 · Alembic · Pydantic v2 · pytest
docs/   PRDs, design, decisions, tickets
```

Three rules that explain most of the code:

- **Every response is `{ success, data, error }`.** No bare dicts, no raw models.
- **Every tenant-scoped query filters on `workspace_id`** taken from the authenticated
  request. A cross-tenant read returns **404, not 403** — existence is tenant information.
- **AI output is untrusted input.** It is validated by Pydantic, persisted, and rendered
  on an origin with `connect-src 'none'` inside a sandbox with no `allow-same-origin`.

Lists are capped at 50 and refused above 200. Past the first page a client sends `before`
and `before_id` from its oldest row — a cursor rather than an offset, because rows arrive
while a facilitator is reading and an offset would show them the same row twice.

Writes are rate-limited per identity. Joining charges **failed** attempts only: forty
people in a meeting room share one office address, and charging them for getting the code
right would lock the last arrivals out.

---

## Where it stands

Every gap found against the functional spec has been closed — `docs/SPEC-AUDIT.md` is the
record, including the reasoning, which is the part worth reading. Both stages run end to
end today with stub agents.

A few decisions are load-bearing and easy to undo by accident:

| Decision | Why it is that way |
|---|---|
| A workshop **names** its live and analysis versions | `enabled_at` marks every version ever published. Inferring "live" from the highest ordinal made revert impossible — it returned 200 and moved nobody. |
| A version's **kind** decides its stage | So publishing stage two does not drag the room into it, and a late joiner still lands on the workshop. |
| Priority, importance and the explainer are **derived, not stored** | A stored score outlives the assumption it came from and then contradicts the figure printed next to it. |
| A theme counts **people, not contributions** | Everything in the economics multiplies by that number. One person repeating themselves is one person with a problem. |
| Grouping is a **button**, not continuous | Stage two is a chart the room is reading. Re-clustering under them moves the bars and changes the numbers mid-sentence. |
| Free text is **stripped at the boundary** (`schemas.Text`) | `min_length=1` counts characters, not content. Use `Text`, not `str`, for anything a person types. |
| Attendee panels reload on a **`revision`** the page bumps from SSE | They used to load once, on open. Add a new panel and thread `revision` through it, or it will be stale the moment the room does anything. |

## What is not built yet

**The agents.** Research, generate, edit, cluster, economics and proposal are being built
separately against the `AgentRunner` protocol in `api/app/agents/base.py`.
`StubAgentRunner` returns correctly-shaped fixtures, so the whole product is buildable and
demoable without them — everything you see running is real except the words in the
generated document.

The pipeline that will run them is built: `enqueue` writes a row, a dispatcher hands it to
the worker, the client polls. `InlineDispatcher` runs jobs in-process for development;
`CloudTasksDispatcher` pushes to the worker endpoint in production. Swapping
`StubAgentRunner` is the only change an agent needs.

Grouping and the economics are the exception: they run today behind the same seam, as
deliberate placeholders. `services/clustering.py` groups on shared words — it cannot tell
that "chasing PO approvals" and "waiting on sign-off" are one problem, which is exactly
what the agent is for. `services/economics.py` is arithmetic on stated assumptions rather
than a costing. Both are shaped so the agent can replace the innards without anything
downstream moving.

**Also outstanding:** the Google SSO exchange (a dev header stands in; invitations and
memberships are done), and PDF and PPTX export of the executive proposal.
