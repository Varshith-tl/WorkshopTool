# Spec audit — Functional Specification v0.1 vs. the build

**Date:** 2026-08-03 · **Branch:** `feature/technical-prd` · **Baseline:** API suite green (3 skipped), 192 frontend tests green.

Audited adversarially: every clause of the spec treated as unmet until located in code. Line references are to the commit audited.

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

## B. Defects — spec says X, build does Y

### B1 · Attendees cannot see any questions — **§6.3 violated**
Spec: *"Questions are visible to all attendees and to the organiser."*
Only `POST /api/v1/questions` exists for participants (`live.py:217`). The list route is facilitator-only (`live.py:239`). `AskPanel` (`SessionPanels.tsx:162`) posts and never reads.
**Impact:** the Q&A module is write-only for the room. An attendee cannot tell whether their question landed, and duplicates are guaranteed.
**Action:** add `GET /api/v1/session/questions`; render the list in `AskPanel`; push `question.asked` into the attendee's SSE handling so it appears live.

### B2 · Questions are newest-first; spec mandates FIFO — **§6.3 violated**
`Page.apply` orders `created_at DESC` (`paging.py:82`) and the question list uses it (`live.py:239`).
**Impact:** "first submitted, first served" is exactly inverted. The organiser answers the newest question first.
**Action:** order open questions ascending. Needs a paging variant — the cursor comparison (`<`) and the `ORDER BY` must flip together or the cursor silently skips rows.

### B3 · No Next / Allow gate — **§7 not built**
Spec requires two organiser controls: **Next** (organiser, always) and **Allow** (reveals Next to attendees). Today the *only* gate is enabling a version (`workspaces.py:327`), and the attendee's Next appears purely because a later enabled version exists (`participants.py:129` `has_next`).
**Impact, three separate losses:**
- The organiser **cannot** walk into Stage 2 ahead of the room — the moment they publish, everyone can move.
- "Allow" and "publish" are conflated, so the organiser cannot prepare Stage 2 quietly and release it on a beat.
- Spec places both at the *end of the presentation website*; ours sits in the session chrome (`session/page.tsx:197`), outside the generated document.
**Action:** add a `stage_gate` (`locked` | `allowed`) on the workshop, organiser-settable; `has_next` for attendees becomes `later version exists AND gate == allowed`; organiser preview ignores the gate. Decide whether the buttons render in the chrome or via the workshop SDK inside the document.

### B4 · No `priority_score` / `importance_score` — **§8.2 contract unmet, §8.1 ranking unmet**
Neither field exists anywhere in `api/` or `web/`. Ranking today is facilitator/participant score, then voices (`lab.py:333`).
**Impact:** Stage 2 cannot be "ranked by priority and importance" as specified. Voice-count is a proxy for frequency only — it says nothing about importance.
**Action:** add both to `opportunities`, populate from the grouping agent (stub: derive from voices + category weight until the agent lands), expose in `OpportunityOut`, sort Stage 2 by them.

### B5 · No `explainer` — **§8.2 and §8.1 unmet**
No narrative explanation per group exists. The second website shows numbers and raw contributions, no prose.
**Action:** add `explainer` text to the opportunity, render it beside the calculator, stub it from the grouping service until the agent exists.

### B6 · Groups are not traceable back to submissions — **§8.2 requirement violated**
`PainPoint.opportunity_id` is stored, but `_opportunity_payload` returns only `contribution_count` (`lab.py:241`) and `PainPointOut` (`schemas.py:138`) omits `opportunity_id` entirely. Through the API, a group cannot be traced to the raw submissions that formed it.
**Impact:** spec calls traceability a *requirement*. Without it nobody can audit or dispute a grouping — and a proposal built on it cannot be defended in the room.
**Action:** add `opportunity_id` to `PainPointOut` **and** `member_submissions[]` (ids + text) to the opportunity detail route.

### B7 · Stage 2 is a list, not a visualisation — **§8.1 unmet**
`opportunity_site.py:187` renders `<ul class="themes">`; the calculator is a sticky right-hand `<aside>` (`:244`). Spec asks for a visual ranking (*"e.g. a bar chart"*) with the calculator + explainer revealed **below** it on selection.
**Action:** render each group as a proportional bar (voices/priority), move the calculator+explainer panel below the chart, keep the select-to-drill interaction.

### B8 · AI Labs cannot be edited live — **§6.5 violated**
`lab.py` exposes create, activate, deactivate — no `PUT`/`PATCH`. Spec: *"the organiser can update AI Labs live from within the website during the presentation."*
**Action:** add `PUT /exercises/{id}`; publish an `exercise.updated` event so attendees' open lab panels refresh.

### B9 · Cannot revert to an earlier version — **§5 Step 5 requirement unmet**
Both `session_document` (`participants.py:104`) and `session_content_url` (`participants.py:141`) select `MAX(ordinal)` among enabled versions.
**Impact:** this is a **silent failure**, the worst kind. An organiser who enables v2 after v5 sees the call succeed and the room stays on v5. There is no error and no way to go back mid-session.
**Action:** store `live_version_id` on the workshop and serve that, rather than inferring "live" from max-ordinal. Add an explicit revert.

### B10 · Only one preview mode — **§5 Step 6 unmet**
`ExperienceStep.tsx:234` has a single preview. Spec requires *Preview as Organiser* (with Next/Allow/close/poll controls) and *Preview as Attendee* (exactly what an attendee sees).
**Action:** a role toggle over the preview frame, passed to the SDK so organiser-only affordances disappear in attendee mode. Depends on B3 existing first.

### B11 · Research brief accepted however vague — **§5 Step 2 unmet**
`FocusUpdate` (`schemas.py:431`) rejects blank and nothing else. Spec: *"must validate that the brief is specific enough to research. If it is vague, prompt the organiser for clarification before dispatching."*
**Impact:** "AI" as a focus dispatches happily and the research agent gets nothing to work with — a bad workshop that costs a full agent run to discover.
**Action:** minimum substance check now (length, distinct terms, names an audience/objective); a clarification round-trip when the Deep Research Agent lands.

### B12 · Organiser cannot submit a pain point or ask a question — **§2.1 matrix unmet**
The matrix grants the organiser both (pain point marked optional). Only participant routes exist.
**Action:** facilitator-authored variants, attributed as facilitator so they never inflate `voices`.

---

## C. Discrepancies to confirm — deliberate, but off-spec

### C1 · An `ENABLED` workshop that was never launched is still shut
`models.py:137`: `if self.status != "live": return False`. Spec §4.3 says `mode == ENABLED → true`, unconditionally.
Defensible (you must publish something before a room can arrive) but it is an extra precondition the spec does not have, and it has already produced one user-visible contradiction. **Confirm intent, then make the UI state the precondition explicitly.**

### C2 · Mode naming
Build uses `admission: scheduled | open | closed`; spec uses `SCHEDULED | ENABLED | DISABLED`. Semantics match. Cosmetic — worth aligning before the vocabulary sets.

### C3 · Window end is inclusive
`models.py:148` uses `<= ends`; spec §4.3 says `now < end_time`. One-second edge. Trivial, but free to fix.

### C4 · Grouping is manual, spec says continuous
§6.1/§6.2 describe pain points streaming to the agent *as they arrive*, with continuous re-clustering. Ours is an organiser-pressed `/cluster` (`setup.py:253`). Spec §10 Q4 lists the cadence as open, so this is a decision, not yet a defect — but §6.2's prose currently contradicts the build.

---

## D. Open questions (§10) — what the build currently implies

Answering these is cheaper than discovering the answer in a live workshop.

| # | Question | What the code does today | Needs |
|---|---|---|---|
| 1 | Poll results visibility | Withheld until organiser reveals (`live.py:157`) | Ratify — build already decides it |
| 2 | Anonymity | Attributed internally (`participant_id` on pain points and questions); never shown to the room | Decide whether the organiser sees names |
| 3 | Late joiners | Land on **Stage 2** immediately (max enabled ordinal), skipping the presentation entirely | **Decide.** Likely wrong; folds into B3 |
| 4 | Re-grouping cadence | Manual, organiser-pressed | Decide (see C4) |
| 5 | Pain points after Stage 2 | Still accepted — no stage check on `POST /pain-points` | Decide; regrouping then invalidates displayed numbers |
| 6 | Deactivation mid-session | Attendees ejected on their next request (`auth.py:115`) | Verify the UI explains it rather than showing a bare error |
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

## F. Suggested order

1. **B9** — silent data-correctness failure; a revert that reports success and does nothing.
2. **B1, B2** — Q&A is materially broken for the room, and both are small.
3. **B3** — the missing stage gate; **B10** and open Q3 both depend on it.
4. **B4, B5, B6** — close the §8.2 contract before the agent arrives.
5. **B7** — Stage 2 visualisation.
6. **B8, B11, B12** — smaller conformance gaps.
7. **C1–C4, §D** — decisions; cheap to settle, expensive to discover live.
