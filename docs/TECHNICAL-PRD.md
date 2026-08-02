# Enterprise AI Workshop — Technical PRD

**Owner:** Tilicho Labs LLP
**Reference:** TIL-EAW-TPRD-001 · Version 1.0
**Status:** Approved for decomposition
**Date:** 1 August 2026
**Companion:** `docs/PRD/Enterprise-AI-Workshop-PRD.pdf` (TIL-EAW-PRD-001) — the business PRD. Where the two disagree, the business PRD wins on *what*; this document wins on *how*.

---

## 1. Purpose and scope

This document is the engineering counterpart to the business PRD. Its job is to make the platform **decomposable**: to fix the architecture, the trust boundaries, the data model, and the build order so that each subsystem can be groomed and built independently without re-litigating cross-cutting decisions.

It is deliberately **not** an exhaustive specification of every subsystem. Endpoint-level and screen-level detail belongs in per-ticket grooming (`/groom-ticket`), which produces it against the constraints fixed here.

**What is fixed by this document:** service boundaries, the generated-code trust model, identity and tenancy, the core data model, the agent execution model, the realtime strategy, the versioning model, and the phase order.

**What is left to per-ticket grooming:** exact endpoint shapes, screen layouts, copy, component decomposition, and per-feature test scenarios.

---

## 2. System context

### 2.1 Deployables

| Service | Runtime | Responsibility |
|---|---|---|
| `web` | Cloud Run (Next.js, App Router) | All application chrome. Holds the session cookie. The only component that calls `api` with credentials. Hosts Edit, Stage, and Participant chrome. |
| `api` | Cloud Run (FastAPI) | Owns Postgres, authentication, tenancy enforcement, SSE streams. Enqueues agent jobs. **Never executes an agent.** |
| `worker` | Cloud Run (FastAPI, Cloud Tasks push target) | Imports `google-adk`. Executes agent jobs. Writes results back through the same repository layer as `api`. |
| `content` | Cloud Run or GCS+CDN, **separate host** | Serves generated workshop HTML. Serves nothing else. No credentials, no database access. |
| Cloud SQL (Postgres) | — | Single source of truth for all state. |
| GCS | — | Customer document uploads; generated workshop-version blobs. |
| Cloud Tasks | — | Durable job dispatch to `worker`, with retry and backoff. |

There is no Redis. Cross-instance realtime fanout uses Postgres `LISTEN/NOTIFY` (§7).

### 2.2 Request paths

```
Facilitator browser ──► web (session cookie) ──► api ──► Postgres
                                                  │
                                                  └──► Cloud Tasks ──► worker ──► Gemini / ADK
                                                                          │
                                                                          └──► Postgres, GCS

Participant browser ──► web (participant cookie) ──► api
                    └──► content (iframe, opaque origin, no credentials)
```

---

## 3. Trust and isolation model for generated code

This is the highest-risk area of the system and the reason most other decisions look the way they do.

### 3.1 The decision and its consequence

The workshop generator emits **AI-authored HTML/CSS/JS**, not structured content rendered by fixed components. This buys unlimited visual range. It also means **every workshop page is untrusted code authored by a language model from partly customer-supplied input** — customer documents are attacker-controlled from a security standpoint, so prompt injection into generated markup is a realistic threat, not a theoretical one.

The mitigation is not to trust the model. It is to make trusted actions **unreachable** from generated code.

### 3.2 Execution model

- Generated documents are self-contained HTML. **There is no build step.** The agent's output is validated, stored as a blob in GCS, and served verbatim.
- Documents are served from `content.<domain>` — a **different host** from the application — and are only ever rendered inside:

  ```html
  <iframe sandbox="allow-scripts" src="https://content.…/v/{version_id}"></iframe>
  ```

- `allow-scripts` **without** `allow-same-origin` places the document in an **opaque origin**. It has no access to cookies, `localStorage`, `sessionStorage`, or same-origin reads of the parent.

### 3.3 Content Security Policy

Served on every `content` response:

```
default-src 'none';
script-src  'unsafe-inline';
style-src   'unsafe-inline';
img-src     data: https://storage.googleapis.com;
font-src    'self';
connect-src 'none';
frame-src   'none';
form-action 'none';
base-uri    'none';
```

`connect-src 'none'` is the load-bearing directive: **AI-authored JavaScript cannot make a network request at all** — not to the API, not to an attacker's server. `'unsafe-inline'` for script and style is required (the whole document is inline) and is acceptable *only* because the origin is opaque and the document has no network reach and no credentials.

Fonts are self-hosted; there are no external font or CDN requests.

### 3.4 The host SDK — the only way out

Interactivity is provided by a small script the platform injects above the generated body:

```js
window.workshop = {
  submitPainPoint(text, category) { … },
  vote(pollId, optionId)          { … },
  askQuestion(text)               { … },
  ready()                         { … },
  goToSection(index)              { … },
};
```

Every method does exactly one thing: `postMessage` to the parent. The parent (`web`) validates the message against a small closed protocol — known message type, known field shape, size caps — and then makes the authenticated call itself.

**No token, cookie, session identifier, or `workspace_id` ever exists inside AI-authored code.** A hallucinated or injected `fetch` has nothing to call and no credential to call it with.

Message flow is bidirectional but asymmetric: the parent may send `SET_MODE`, `GOTO_SECTION`, and `STATE_UPDATE` into the frame; the frame may only send the SDK's enumerated intents out. Unknown message types are dropped and logged.

### 3.5 Cookie discipline

Application and participant sessions are subdomain-adjacent to `content.<domain>`, so cookie scope is enforced by the browser rather than by convention:

**All session cookies use the `__Host-` prefix.** The browser then *requires* `Secure`, `Path=/`, and **no `Domain` attribute** — making the cookie host-only by rule. If a future change adds a `Domain` attribute, the browser rejects the cookie outright and authentication fails loudly in development rather than silently widening scope in production.

This is defence in depth: §3.2's opaque origin already prevents generated code from reading cookies. `__Host-` covers the day someone removes the `sandbox` attribute.

### 3.6 Output validation

Before any generated document is stored, the worker validates it:

1. Parses as HTML.
2. Contains no `<script src=…>`, no `<iframe>`, no `<object>`, no `<embed>`.
3. Contains no `http://` or `https://` URL outside the permitted `img-src` bucket prefix.
4. Is under the size cap (1 MB).
5. Contains the host-SDK placeholder marker.

A validation failure retries the agent **twice**, feeding the specific failure back as input. A third failure fails the job visibly with the validation error attached. **A workshop that cannot be validated is never served.**

### 3.7 Residual risks, accepted

- **Visual inconsistency with the Tilicho design system.** No mechanism forces a model to obey `docs/DESIGN.md`. Mitigation is prompt-level (tokens injected as a required CSS preamble) and human-level (the facilitator reviews in Edit mode before enabling). This is a real, accepted cost of the code-generation approach.
- **Content quality regressions between versions.** Mitigated by immutable versions (§8) — rollback is always one click.

---

## 4. Identity, authentication, tenancy

### 4.1 Three principal types

| Principal | Auth | Scope |
|---|---|---|
| Tilicho staff (admin, facilitator) | Google SSO (Workspace) | Membership in one or more workspaces |
| Participant | Join code + name + work email → signed `__Host-` cookie | Exactly one workshop |
| Service (`worker`) | Workload identity | Acts within an explicit `workspace_id` from the job payload |

### Reading a list

Every list endpoint is capped. `limit` defaults to 50 and is refused above 200,
so a client cannot ask for everything and neither can an attacker.

Past the first page, the caller sends `before` and `before_id` — the `created_at`
and `id` of the oldest row it already holds. A cursor rather than an offset,
because rows arrive while a facilitator is reading: with an offset a new
contribution at the top pushes everything down and page two repeats a row from
page one. Both halves of the cursor are needed — forty people submitting in the
same second share a timestamp, and the id breaks the tie the same way the
ordering does.

`data` stays an array. Paging metadata does not go in the envelope; adding a
fourth key would change the shape of every response in the product to solve a
problem four endpoints have.

The ranked backlog is the exception: its order is by score, so "the oldest row I
have" says nothing about where to resume. It caps instead — the ranking is
computed over at most 200 rows. A workshop with more than that needs the
clustering agent, not a second page.

### Rate limits

Only writes spend an allowance; reads are never limited, because the participant
UI polls and throttling that would break the product to no purpose.

| Bucket | Keyed on | Allowance |
|---|---|---|
| `join` | client address | 30 **failed** attempts / minute |
| participant writes | the participant cookie | 120 / minute |
| staff writes | the staff identity | 120 / minute |

Join charges failures only. Forty people in a meeting room share one office
address, and charging them for getting the code right would lock the last
arrivals out of a workshop they travelled to. A correct code is not an attack.
32^6 is a billion codes, so even this rate leaves a script needing millennia.

Counted in memory, per process. On Cloud Run with N instances the effective
limit is N times the number above — that is a real ceiling and an honest one. It
stops a script from one connection, which is the threat that exists today; it is
not a defence against a distributed one. `RateLimiter` is the seam, the same way
`Dispatcher` and `EventBus` are.

### Admission

Whether an attendee can get in is one derived answer, computed server-side from three
stored facts and never recomputed on the client:

```
open = status == "live" AND (
         admission == "open"                                  # organizer forced it open
    OR ( admission == "closed"    -> never )                   # organizer forced it shut
    OR ( admission == "scheduled" -> no slot set, or now within the slot )
  )
```

`scheduled_at + duration_minutes` gives the window; there is no stored end column, because a
second stored field is a second thing to keep in step with the first.

The override wins over the schedule in both directions. A session that runs long should not
lock the room, and a workshop launched by mistake should shut immediately rather than at the
end of a window someone typed in a week ago. An override has no expiry — it holds until
someone changes it, because an override that silently lapses is worse than one that does not.

The gate is enforced in `get_current_participant`, so it applies to **every** participant
request, not only `POST /join`. A cookie issued while the room was open stops working the
moment it closes; otherwise "disable" would only mean "no new arrivals".

Participants do not create accounts and do not set passwords. The cookie is long-lived and bounded by `workshops.access_expires_at`, which implements the business PRD's post-session continued-access window (PRD §7.4).

Participant email is **self-asserted and not verified**. It is used for re-identification across devices and for attributing contributions by department — not as a security boundary. This is stated explicitly so no future feature treats it as verified.

### 4.2 Facilitator invitations

Workspace admins invite facilitators by email. An invitation is a row with a single-use token and an expiry; accepting it requires signing in with Google SSO using the invited address, and creates the `memberships` row. Invitations are revocable before acceptance.

### 4.3 Tenancy

**Every tenant-owned table carries a non-nullable, indexed `workspace_id` with `ON DELETE CASCADE` from `workspaces`.**

`workspace_id` is resolved from the authenticated principal — never from a request body, never from a client-supplied URL parameter that has not been authorised against the principal's memberships.

**The tenancy guard is a test, not a convention.** A shared integration-test fixture creates two workspaces with parallel data and asserts that every cross-workspace read returns 404 (not 403 — existence is itself tenant information). Every ticket that adds a tenant-owned resource adds a case to it. This test is what makes "multi-tenant with complete isolation" a claim that can be defended in a customer security review.

---

## 5. Data model

Core entities. Column lists are indicative, not exhaustive — per-ticket grooming fills them in. Every table below except `workspaces` and `users` carries `workspace_id`.

### 5.1 Tenancy and people

| Table | Purpose |
|---|---|
| `workspaces` | One per customer engagement. `name`, `slug`, `status`, `created_at` |
| `users` | Tilicho staff. `email`, `name`, `google_sub` |
| `memberships` | `user_id`, `workspace_id`, `role` (`admin` \| `facilitator`) |
| `invitations` | `email`, `role`, `token_hash`, `expires_at`, `accepted_at`, `revoked_at` |

### 5.2 Company intelligence

| Table | Purpose |
|---|---|
| `documents` | Customer-supplied files. `gcs_uri`, `mime_type`, `extracted_text`, `extraction_status` |
| `research_runs` | `status`, `inputs`, `output` (validated JSONB), `job_id`. **Immutable** — the agent's output as produced |
| `research_fields` | The **effective** value of each field. `path`, `value`, `source` (`ai` \| `human`), `edited_by`, `edited_at` |
| `ai_capabilities` | Recommended Google AI capabilities. Structured and **reused by the executive proposal** rather than re-derived |
| `briefings` | Facilitator briefing — generated, internal, never shown to the customer |

Research output is **editable**. The business workflow is "AI *and consultant* perform research", so AI output is a first draft with per-field provenance, not a frozen artifact.

`research_fields` is authoritative for reads. `research_runs.output` is never mutated — it is seeded into `research_fields` with `source: ai` when the job completes, and every consultant edit updates the field row to `source: human`. Keeping the original intact makes "what did the AI actually say?" answerable after editing, and lets a field be reverted.

### 5.3 Workshops and versions

| Table | Purpose |
|---|---|
| `workshops` | `title`, `join_code`, `status`, `scheduled_at`, `duration_minutes`, `admission`, `access_expires_at` |
| `workshop_versions` | **Immutable.** `ordinal`, `kind` (`primary` \| `executive`), `html_gcs_uri`, `enabled_at`, `created_by`, `source_job_id` |
| `edit_turns` | `version_id`, `prompt`, `resulting_version_id`, `created_by` |

### 5.4 Live session

| Table | Purpose |
|---|---|
| `participants` | `name`, `email`, `joined_at`, `last_seen_at`. `unique(workshop_id, email)` |
| `pain_points` | `participant_id`, `text`, `category`, `source` (`pre_gate` \| `floating`), `created_at` |
| `polls`, `poll_options`, `poll_votes` | Facilitator-run live polls |
| `questions` | Participant Q&A. `text`, `status` (`open` \| `answered` \| `dismissed`) |
| `exercises` | Guided Google AI exercise definitions: task, suggested prompts, target Google surface, deep link |
| `exercise_submissions` | Participant reflections and takeaways per exercise. Feeds the opportunity pipeline |

`pain_points.category` is an enum reflecting the five submission types the product asks for: `pain_point`, `manual_process`, `repetitive_work`, `department_challenge`, `ai_opportunity`.

### 5.5 Opportunity pipeline

| Table | Purpose |
|---|---|
| `clusters` | `title`, `theme`, `summary`, `suggested_solution`, `implementation_approach`, `estimated_value`, `run_id` |
| `pain_point_cluster` | Join table with `confidence` |
| `opportunities` | Promoted clusters that enter prioritization |
| `scores` | `opportunity_id`, `dimension`, `value`, `source` (`ai` \| `participant` \| `facilitator`), `participant_id` nullable |
| `economics` | Per shortlisted opportunity: effort, operating cost, business value, ROI, payback period, recommendation |
| `proposals` | Executive summary, roadmap, generated document reference |

`scores.dimension` is an enum of the six evaluation dimensions: `business_value`, `strategic_alignment`, `technical_feasibility`, `organizational_readiness`, `risk`, `expected_impact`.

### 5.6 Infrastructure tables

| Table | Purpose |
|---|---|
| `jobs` | `kind`, `status` (`queued` \| `running` \| `succeeded` \| `failed`), `attempts`, `payload`, `result`, `error`, timestamps |
| `events` | Append-only realtime log. `workshop_id`, `kind`, `payload`, `created_at` |

---

## 6. Agent execution model

### 6.1 Where agents run

ADK agents execute **inside the `worker` service**, not on Agent Runtime (`reasoningEngines`).

Rationale: ADK is a Python library, and self-hosting keeps one authentication model, one tenancy model, and one observability story. It also avoids Agent Runtime's default quotas — 90 queries/minute per project/region and 100 agent resources — which are low for concurrent workshops, and its lack of persistent disk. Agent Runtime's principal benefits (managed sessions, Memory Bank) do not apply here: all durable state is Postgres, scoped by `workspace_id`.

This decision should be revisited if agents ever need to be registered in Gemini Enterprise or expose A2UI, both of which require the managed runtime.

### 6.2 Job lifecycle

1. `api` writes a `jobs` row (`queued`) and enqueues a Cloud Task.
2. Cloud Tasks pushes to `worker`, which marks the job `running`.
3. The agent runs. Output is validated against a Pydantic model before persistence.
4. `worker` writes results and marks the job `succeeded` or `failed`, then appends an `events` row.
5. Cloud Tasks retries transport failures with backoff; `attempts` is capped and a job that exhausts it fails visibly.

**Jobs are the observability surface.** A stuck workshop is one query, not a log hunt.

### 6.3 Agent shapes

```
research   SequentialAgent[
             Search(tools=[google_search])         → prose
             Structure(no tools, output_schema=CompanyIntelligence)
           ]

generate   LlmAgent(no tools)  → HTML string → validate (§3.6) → GCS → new version

edit       LlmAgent(no tools)  → current HTML + instruction → HTML → new version

cluster    LlmAgent(no tools, output_schema=ClusterSet)

economics  LlmAgent(no tools, output_schema=EconomicsModel)

proposal   LlmAgent(no tools, output_schema=ProposalContent)
```

**The `research` split is mandatory, not stylistic.** Gemini returns `400 INVALID_ARGUMENT: controlled generation is not supported with Search tool` when one agent holds both `google_search` and `output_schema`. Any future agent that needs both search and structured output must use the same two-stage shape.

Customer documents are passed to the structuring stage as context. They are **not** given to the search stage.

### 6.4 Prompt injection posture

Customer-supplied documents and participant-submitted text are untrusted input to every agent. Two controls:

1. Agent output is validated against a Pydantic schema before it is persisted or rendered (§3.6 for HTML, `output_schema` for everything else). A model that has been talked into producing something else fails validation.
2. Generated HTML has no network reach and no credentials (§3.3, §3.4), so a successful injection cannot exfiltrate anything or act on the user's behalf.

---

## 7. Realtime

Server-Sent Events from `api`, with cross-instance fanout over Postgres `LISTEN/NOTIFY`.

**Why SSE:** every realtime case in this product is server-to-client push — the *Next* button appearing, live pain-point counts, poll results, generation-job progress. Bidirectional transport is not needed, and browsers reconnect automatically.

**Why `LISTEN/NOTIFY` and not Redis:** Postgres already exists. Adding Memorystore would add a managed dependency, a failure mode, and monthly spend before the first workshop runs.

Three constraints this imposes, designed around rather than discovered later:

- **`NOTIFY` payloads are capped at 8000 bytes.** The notification carries only an `events` row id; the SSE handler reads the row. Payload size is therefore unbounded.
- **Each listener needs a dedicated connection.** SSE connection count per instance is capped and enforced; exceeding it returns 503 with `Retry-After` rather than exhausting the pool.
- **`LISTEN` is incompatible with pgbouncer transaction pooling.** The listener uses a direct connection; only the request path may use a transaction pooler.

Every client also reconciles on reconnect by fetching current state, so a missed event never leaves a stale screen.

---

## 8. Workshop version lifecycle

`workshop_versions` rows are **immutable**. Every generation and every chat edit writes a new row and a new GCS blob. "Save" sets `enabled_at`.

This buys four things for one cost:

- **Undo and history are free** — every edit turn is a version.
- **Rollback is one click** — enable an earlier version.
- **A live workshop never mutates under a participant mid-view.**
- **The two-website flow is not a special case.** Workshop 1 is `ordinal 1, kind: primary`. The executive workspace is `ordinal 2, kind: executive`. The participant's **Next** button is simply *"a later enabled version exists"*.

Cost: a full HTML blob per version, a few hundred KB, perhaps thirty versions per workshop. Negligible.

**The executive workspace (`ordinal 2`) depends on clustering, prioritization, and economics all being complete.** It is not a re-render of workshop 1 with pain points appended; it is the engagement's deliverable.

---

## 9. Live session subsystems

**Pain-point capture** appears twice: a **pre-gate** screen before the participant reaches the workshop (skippable, per product requirement), and a **floating button** available throughout. Both write `pain_points` with the appropriate `source`.

**Polls** are facilitator-launched. Results stream to Stage mode over SSE and are visible to participants when the facilitator reveals them.

**Q&A** is a separate surface from polls: participants submit questions, the facilitator triages (`open` → `answered` | `dismissed`) from Stage mode.

**Stage mode** owns the keyboard controller in the parent chrome — arrow keys, space, `Esc` to exit fullscreen, and a presenter-visible section index. Section changes are sent into the iframe as `GOTO_SECTION`; the generated document never handles keyboard navigation itself, so navigation behaves identically regardless of what the model generated.

---

## 10. Google AI Lab

Participants get hands-on with Google AI by using **the real Google products, signed in as themselves** — Gemini and AI Studio in their own browser tab. The platform does not proxy prompts to Gemini on their behalf.

This is a deliberate architectural decision, not a limitation. Proxying participant prompts would mean sending arbitrary, potentially confidential text to Gemini under Tilicho's API credentials from inside a customer's building — which drags in per-participant rate limiting, a per-workshop spend cap, and a prompt-retention agreement negotiated before every engagement. All of that disappears when participants use their own accounts, and the experience is *better*: they leave having used the actual product, on their own login, in a way they can repeat on Monday.

What the platform provides:

- **Exercise definitions**, authored per workshop and chosen by the facilitator — the task, the suggested prompts, the Google surface to use, and what to look for.
- **Deep links** into the relevant Google surface.
- **A reflection-capture surface**: what participants tried, what they observed, what they would apply. These submissions feed the opportunity pipeline (§11) alongside pain points.
- **Facilitator visibility** of who has completed which exercise, live over SSE.

Consequences that simplify the rest of the system: no Gemini credentials are exposed to participants, no participant-facing rate limiting or spend cap is needed, participant prompt text never enters Tilicho's systems unless the participant chooses to paste it into a reflection, and Phase 4 carries no bespoke security review burden.

**Accepted dependency:** the experience relies on participants being able to reach Google AI surfaces on the customer's network with their own accounts. Corporate network restrictions or an absent Google account will block individuals. Mitigation is operational — the facilitator briefing includes a pre-session connectivity and access check, and exercises are designed to be completable in pairs.

---

## 11. Opportunity pipeline

```
pain_points ──► cluster job ──► clusters (+ suggested_solution,
                                          implementation_approach,
                                          estimated_value)
                                   │
                                   ▼
                              opportunities
                                   │
              AI pre-fills all six dimensions ──► scores (source: ai)
              participants score live         ──► scores (source: participant)
              facilitator adjusts             ──► scores (source: facilitator)
                                   │
                                   ▼
                        ranked backlog ──► economics ──► proposal
                                                            │
                                                            ▼
                                             executive workspace (ordinal 2)
```

Scoring is **collaborative**: AI proposes a value per dimension, participants score live on their own devices, and the facilitator can override. All three are rows in `scores` distinguished by `source`, so the ranking is reproducible and it is always possible to show *how* an opportunity ranked where it did.

Aggregation across participants, tie-breaking, and weighting per dimension are specified during Phase 6 grooming.

---

## 12. Exports

**PDF** is produced by rendering an enabled workshop version in headless Chrome. Because versions are self-contained HTML with no network dependencies, this is deterministic and reproducible from the stored blob alone.

**PowerPoint is out of scope for v1.** PPTX means re-authoring HTML into slide XML — a project, not a feature. The business PRD positions exports as *"for offline sharing or customer requests"*; PDF satisfies that. PPTX ships when a customer actually asks.

---

## 13. Observability and cost

- **Structured logs** carry `workspace_id` and, where applicable, `job_id` and `workshop_id`.
- **`jobs` rows are the primary operational view** — status, attempts, duration, error.
- **Per-workshop Gemini spend is tracked from the first commit**, broken down by job kind. The business PRD's central claim is that preparation drops from days to minutes; that only holds if it is also economical, and a cost number that is added later is a cost number nobody trusts.
- **Gemini API quota is a shared, finite resource.** Concurrent workshops contend for it. Quota headroom is monitored and alerted before it is hit during a live session.

---

## 14. Testing strategy

Layers and paths are defined in `.claude/skills/testing-patterns/SKILL.md`. Three project-specific rules:

1. **The tenancy guard test is mandatory per tenant-owned resource** (§4.3).
2. **Agent tests use recorded fixtures and assert on the validated output schema, never on prose.** A test that string-matches model output is a flaky test with extra steps.
3. **Generated-HTML validation (§3.6) has its own test suite**, including adversarial cases: injected `<script src>`, external URLs, oversized output, and a document that omits the SDK marker.

---

## 15. Build order

| Phase | Subsystem | Contents |
|---|---|---|
| **0** | Foundations | Monorepo, Cloud SQL, staff SSO, workspaces + memberships, facilitator invitations, workshop scheduling, tenancy guard, `jobs` + Cloud Tasks worker, SSE plumbing |
| **1** | Company Intelligence | Document upload + extraction, split research agent, Google AI capability recommendations, facilitator briefing, editable fields with provenance |
| **2** | Generation + Edit Mode | Generator agent, `workshop_versions`, `content` host + sandbox + host SDK, chat-edit loop, preview, enable |
| **3** | Delivery | Join flow, pain-point gate (5 categories), Participant + Stage modes, keyboard controller, floating capture, polls, Q&A, live counts |
| **4** | Google AI Lab | Exercise authoring, facilitator selection, deep links into Google surfaces, reflection capture, live completion tracking |
| **5** | Opportunity Intelligence | Clustering, dedup, themes, suggested solutions, implementation approaches, estimated value |
| **6** | Collaborative Prioritization | Six dimensions, AI pre-fill, participant scoring surface, aggregation, facilitator override |
| **7** | Executive Workspace | AI Economics, executive summary, roadmap, `ordinal 2` generation, Next button, PDF export |

**Phases 0–4 produce a workshop that can be run in a customer's room.** Phases 5–7 turn a run workshop into the engagement's deliverable.

Each phase is one or more `/new-feature` → `/groom-ticket` → `/review-ticket` → `/build-ticket` cycles against the constraints fixed here.

---

## 16. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Generated code cannot be held to the Tilicho design system | High | Tokens injected as a required CSS preamble; facilitator review in Edit mode before enabling; accepted residual cost of the generation approach (§3.7) |
| Prompt injection via customer documents or participant text | High | No network reach and no credentials in generated code (§3.3–3.4); schema validation on every agent output (§6.4) |
| Participants cannot reach Google AI surfaces on the customer network, or lack a Google account | Medium | Pre-session connectivity and access check in the facilitator briefing; exercises completable in pairs (§10) |
| Gemini quota contention during a live workshop | Medium | Quota monitoring and pre-session headroom checks (§13) |
| Generation quality varies between versions | Medium | Immutable versions; one-click rollback (§8) |
| SSE connection exhaustion at scale | Medium | Per-instance connection cap with 503 + `Retry-After`; clients reconcile on reconnect (§7) |
| `LISTEN/NOTIFY` breaks if a transaction pooler is introduced | Medium | Listener uses a direct connection; documented constraint (§7) |

---

## 17. Non-goals for v1

From the business PRD's own future roadmap, explicitly out of scope: multi-language workshop generation, AI governance assessment, AI maturity benchmarking, industry-specific workshop templates, Google Workspace integrations, advanced workshop analytics, executive dashboards, and vertical AI playbooks.

Also out of scope for v1: PowerPoint export (§12), and participant email verification (§4.1).

---

## 18. Open questions

These require a decision before the phase that depends on them; none block Phase 0.

| # | Question | Needed by |
|---|---|---|
| 1 | Domain names for the application and `content` hosts | Phase 2 |
| 2 | Default participant access window after a workshop closes (`access_expires_at`) | Phase 3 |
| 3 | Score aggregation and per-dimension weighting for the ranked backlog | Phase 6 |
| 4 | The starting set of Google AI exercises, and which Google surface each targets | Phase 4 |
| 5 | Gemini model selection per job kind, and whether facilitators may override it | Phase 1 |
