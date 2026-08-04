# Spec audit — Functional Specification v0.1 vs. the build

**Date:** 2026-08-03 · **Branch:** `feature/technical-prd` · **Baseline:** API suite green (3 skipped), 192 frontend tests green.

Audited adversarially: every clause of the spec treated as unmet until located in code.

> **Status: closed.** Every finding below has been fixed. Sections B and C are kept as
> the record of what was wrong and what was decided — the reasoning is the part worth
> keeping, and several of the decisions are load-bearing. Section D records where the
> spec's ten open questions now stand.

---

## A. Conforms — verified, no action

| Spec | Where | Note |
|---|---|---|
| §4.3 derived activation state | `models.py:129` `is_open_to_attendees` | Manual override wins both directions; `SCHEDULED` re-evaluates on read, so no re-arm step needed. |
| §4.2 r3 organiser never blocked | facilitator routers carry no admission check | |
| §4.2 r4 attendee iff active | `auth.py:115` — enforced on **every** participant request, not just join | Answers open Q6 in code. |
| §5 Step 1 schedule | `workspaces.py:187`, `WhenPicker.tsx` | |
| §5 Step 3 persistence-before-downstream | `setup.py:292` reads `ResearchRun.output` from DB | Generation is hard-blocked without it (`research_required`). |
| §5 "each step gated" | `setup.py:233` `focus_required`, `:292` `research_required`, `:265`/`:280` `nothing_to_group` | Sequencing is enforced server-side, not just in the UI. |
| §5 Step 5 versioning | `workspaces.py:238`, immutable `workshop_versions` | Every edit turn creates a version; history retained. |
| §5 Step 7 publish | `workspaces.py:327` `/enable` | |
| §5 Step 8 pre-staged polls | poll `draft` → `/launch` (`live.py:120`) | |
| §6.1 optional pain point | `participants.py:56`, skippable in UI | |
| §6.4 poll results withheld | `live.py:157` — counts only when `revealed` | Resolves open Q1 as *organiser-revealed*. |
| §3 fixed vs generated | fixed modules are platform React; generated HTML is sandboxed | Boundary holds structurally. |

---

## B. Defects — all fixed

Each entry keeps the original finding, then what was done about it.

### B1 · Attendees cannot see any questions — **§6.3 violated**

Spec: *"Questions are visible to all attendees and to the organiser."*
Only `POST /api/v1/questions` exists for participants (`live.py:217`). The list route is facilitator-only (`live.py:239`). `AskPanel` (`SessionPanels.tsx:162`) posts and never reads.
**Impact:** the Q&A module is write-only for the room. An attendee cannot tell whether their question landed, and duplicates are guaranteed.

**Fixed** (`36ebdaa`) — `GET /api/v1/session/questions`, and the queue now sits under the ask form. Dismissed questions are withheld from the room and kept on the facilitator's list; otherwise dismissing one would achieve nothing.

### B2 · Questions are newest-first; spec mandates FIFO — **§6.3 violated**

`Page.apply` orders `created_at DESC` (`paging.py:82`) and the question list uses it (`live.py:239`).
**Impact:** "first submitted, first served" is exactly inverted. The organiser answers the newest question first.

**Fixed** (`36ebdaa`) — `Page.apply_oldest_first`. The comparison and the `ORDER BY` flip together. Reading a queue forward also means a reload cannot just re-fetch page one, because page one is the oldest rows and never holds the question just asked.

### B3 · No Next / Allow gate — **§7 not built**

Spec requires two organiser controls: **Next** (organiser, always) and **Allow** (reveals Next to attendees). Today the *only* gate is enabling a version (`workspaces.py:327`), and the attendee's Next appears purely because a later enabled version exists (`participants.py:129` `has_next`).
**Impact, three separate losses:**
- The organiser **cannot** walk into Stage 2 ahead of the room — the moment they publish, everyone can move.
- "Allow" and "publish" are conflated, so the organiser cannot prepare Stage 2 quietly and release it on a beat.
- Spec places both at the *end of the presentation website*; ours sits in the session chrome (`session/page.tsx:197`), outside the generated document.

**Fixed** (`36ebdaa`) — `stage_gate` on the workshop, and a version's `kind` decides which stage it belongs to. The organizer walks in via Next; Allow releases the room. Publishing stage two no longer drags anyone into it, and a late joiner lands on the presentation — which settles open question 3.

### B4 · No `priority_score` / `importance_score` — **§8.2 contract unmet, §8.1 ranking unmet**

Neither field exists anywhere in `api/` or `web/`. Ranking today is facilitator/participant score, then voices (`lab.py:333`).
**Impact:** Stage 2 cannot be "ranked by priority and importance" as specified. Voice-count is a proxy for frequency only — it says nothing about importance.

**Fixed** (`e66a8c6`) — `services/ranking.py`. Two scores, derived rather than stored so they cannot drift from the assumptions they came from. Importance is reach and materiality; priority tempers it with whether the thing could be built.

### B5 · No `explainer` — **§8.2 and §8.1 unmet**

No narrative explanation per group exists. The second website shows numbers and raw contributions, no prose.

**Fixed** (`e66a8c6`) — `ranking.explain`, in the API payload and baked into the stage-two document.

### B6 · Groups are not traceable back to submissions — **§8.2 requirement violated**

`PainPoint.opportunity_id` is stored, but `_opportunity_payload` returns only `contribution_count` (`lab.py:241`) and `PainPointOut` (`schemas.py:138`) omits `opportunity_id` entirely. Through the API, a group cannot be traced to the raw submissions that formed it.
**Impact:** spec calls traceability a *requirement*. Without it nobody can audit or dispute a grouping — and a proposal built on it cannot be defended in the room.

**Fixed** (`e66a8c6`) — `member_submissions[]` on the opportunity detail route, and `opportunity_id` on `PainPointOut`.

### B7 · Stage 2 is a list, not a visualisation — **§8.1 unmet**

`opportunity_site.py:187` renders `<ul class="themes">`; the calculator is a sticky right-hand `<aside>` (`:244`). Spec asks for a visual ranking (*"e.g. a bar chart"*) with the calculator + explainer revealed **below** it on selection.

**Fixed** (`e66a8c6`) — a ranked bar chart with the explainer and calculator below it. Bars are sized by importance and ordered by priority, and labelled with both.

### B8 · AI Labs cannot be edited live — **§6.5 violated**

`lab.py` exposes create, activate, deactivate — no `PUT`/`PATCH`. Spec: *"the organiser can update AI Labs live from within the website during the presentation."*

**Fixed** (`dcb6a68`) — `PUT /exercises/{id}`, reusing `ExerciseCreate` so the Google-surface check cannot be bypassed by editing. Publishes `exercise.updated`.

### B9 · Cannot revert to an earlier version — **§5 Step 5 requirement unmet**

Both `session_document` (`participants.py:104`) and `session_content_url` (`participants.py:141`) select `MAX(ordinal)` among enabled versions.
**Impact:** this is a **silent failure**, the worst kind. An organiser who enables v2 after v5 sees the call succeed and the room stays on v5. There is no error and no way to go back mid-session.

**Fixed** (`36ebdaa`) — workshops name their live version. The UI half was worse: "Make live" was hidden whenever `enabled_at` was set, so the revert was unreachable by construction.

### B10 · Only one preview mode — **§5 Step 6 unmet**

`ExperienceStep.tsx:234` has a single preview. Spec requires *Preview as Organiser* (with Next/Allow/close/poll controls) and *Preview as Attendee* (exactly what an attendee sees).

**Fixed** — a role toggle on the preview. Its chrome is explicitly a picture and says so; "Attendee view ↗" still opens the real join flow, because a mock can drift and the real thing cannot.

### B11 · Research brief accepted however vague — **§5 Step 2 unmet**

`FocusUpdate` (`schemas.py:431`) rejects blank and nothing else. Spec: *"must validate that the brief is specific enough to research. If it is vague, prompt the organiser for clarification before dispatching."*
**Impact:** "AI" as a focus dispatches happily and the research agent gets nothing to work with — a bad workshop that costs a full agent run to discover.

**Fixed** (`dcb6a68`) — `services/brief.py`, a floor rather than a judgement: distinct meaningful words, since length is not specificity.

### B12 · Organiser cannot submit a pain point or ask a question — **§2.1 matrix unmet**

The matrix grants the organiser both (pain point marked optional). Only participant routes exist.

---

**Fixed** (`dcb6a68`) — both routes, recording no participant. That is what keeps a facilitator's note out of the voice count.

## C. Discrepancies — all settled

### C1 · An `ENABLED` workshop that was never launched is still shut
`models.py:137`: `if self.status != "live": return False`. Spec §4.3 says `mode == ENABLED → true`, unconditionally.
**Settled: the precondition stays, and now says so.** An unlaunched workshop has nothing published, and a room that arrives to an empty document is worse than one that cannot arrive. But a rule that silently disagrees with the switch the organizer just pressed is indistinguishable from a bug — so the workshop returns `closed_reason`, and the UI reads it rather than re-deriving it.

### C2 · Mode naming
Build uses `admission: scheduled | open | closed`; spec uses `SCHEDULED | ENABLED | DISABLED`. **Settled: renamed** to `scheduled | enabled | disabled`. Done now rather than later because every place that reads it sets the word a little harder each release.

### C3 · Window end is inclusive
**Fixed** — the window is now exclusive at the end, with the boundary pinned in a unit test. Through the API it cannot be tested: by the time the request is served, "now" has moved.

### C4 · Grouping is manual, spec says continuous
§6.1/§6.2 describe pain points streaming to the agent *as they arrive*, with continuous re-clustering. Ours is an organiser-pressed `/cluster` (`setup.py:253`). **Settled: it stays organizer-triggered**, and `setup.py` now says why. Stage two is a chart the room is reading; re-clustering under them moves the bars, renames the themes and changes the numbers mid-sentence.

---

## D. Open questions (§10) — what the build currently implies

Answering these is cheaper than discovering the answer in a live workshop.

| # | Question | What the code does today | Needs |
|---|---|---|---|
| 1 | Poll results visibility | Withheld until organiser reveals (`live.py:157`) | Ratify — build already decides it |
| 2 | Anonymity | Attributed internally (`participant_id` on pain points and questions); never shown to the room | Decide whether the organiser sees names |
| 3 | Late joiners | **Settled by B3** — they land on the presentation and get a Next if the gate is open | Done |
| 4 | Re-grouping cadence | **Settled** — organizer-triggered, reasoning in `setup.py` | Done |
| 5 | Pain points after Stage 2 | Still accepted — no stage check on `POST /pain-points` | Decide; regrouping then invalidates displayed numbers |
| 6 | Deactivation mid-session | Attendees ejected on their next request; the session shows the closed screen, not an error | Done |
| 7 | Attendee auth | 6-char join code + name + email; rate-limited on failures only | Ratify |
| 8 | Multiple organisers | Workspace memberships — many facilitators per workshop | Ratify |
| 9 | Research re-runs | Re-runnable; a new run does **not** invalidate the existing website | Decide what happens to the old website |
| 10 | AI Lab definition | Deep link to a Google surface + instructions + suggested prompt + a reflection form | Ratify — it is built and in use |

---

## E. Not built, contract only — expected

Both agents are stubbed behind `AgentRunner`, as the spec anticipates.

- **Deep Research Agent** (§5 Step 3) — stub runs, output persists to `research_runs`. Contract satisfied; intelligence absent.
- **Pain Point Grouping Agent** (§8.2) — `services/clustering.py` matches on shared significant words. It genuinely cannot tell that *"chasing PO approvals"* and *"waiting on sign-off"* are one problem. The economics formula (`services/economics.py`) is a declared placeholder and says so on the page.

Note that B4 and B5 are output fields the grouping agent is contracted to produce — building them now with stub values keeps the shell honest and means the agent drops in without a schema change.

---

## F. What is still open

Nothing from this audit. What remains is what the spec itself defers:

- **Deep Research Agent** and **Pain Point Grouping Agent** — contracts are built and stubbed.
- The economics formula and the ranking weights are declared placeholders and say so on the page.
- Open questions 2, 5, 7, 8, 9 in §D are ratifications rather than work.
