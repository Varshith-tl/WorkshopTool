"""The agent seam — Technical PRD §6.

Agents are being built by another team. This module is the contract they build
against: the API and the worker depend on `AgentRunner`, never on ADK. Swapping
`StubAgentRunner` for an ADK-backed implementation should require no change to
any route.

Two rules that come from the PRD and are easy to lose in an implementation:

1. `research` MUST be a two-stage SequentialAgent — a search stage producing prose,
   then a no-tools structuring stage with `output_schema`. Gemini returns
   400 INVALID_ARGUMENT when one agent holds both `google_search` and
   `output_schema` (§6.3).

1a. A `connected` workshop passes `prior_research` — what earlier sessions with
   this customer already established. The agent's job is then the *delta*: what
   has changed, what was never covered, what the room has since contributed.
   Re-deriving what is already known wastes a search budget and produces a
   workshop that reads like a rerun.
2. `generate` and `edit` output is untrusted. It goes through
   `app.services.html_validation` before it is stored (§3.6).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

JobKind = Literal["research", "generate", "edit", "cluster", "economics", "proposal"]


@dataclass(frozen=True)
class PriorWorkshop:
    """One earlier session a connected workshop builds on.

    Everything stays attributed: a follow-up room will ask "who said that?", and
    an agent that merges away the provenance makes that unanswerable.
    """

    workshop_id: uuid.UUID
    title: str
    research: dict[str, str] = field(default_factory=dict)
    pain_points: list[str] = field(default_factory=list)
    opportunities: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AgentRequest:
    kind: JobKind
    workspace_id: uuid.UUID
    payload: dict[str, Any] = field(default_factory=dict)
    # Empty for a `new` workshop; populated for a `connected` one. Built by
    # GET /workspaces/{id}/workshops/{id}/research-context.
    prior_research: list[PriorWorkshop] = field(default_factory=list)


@dataclass(frozen=True)
class AgentResult:
    kind: JobKind
    output: dict[str, Any]


class AgentRunner(Protocol):
    """Implemented by the agent team. Synchronous by design — the worker owns concurrency."""

    def run(self, request: AgentRequest) -> AgentResult: ...


class StubAgentRunner:
    """Fixture-returning runner so the product is buildable before agents exist.

    Every output here is shaped exactly like the real contract, so replacing this
    class is the only change needed. It is wired in `app.agents.get_runner`.
    """

    def run(self, request: AgentRequest) -> AgentResult:
        handler = getattr(self, f"_{request.kind}", None)
        if handler is None:  # pragma: no cover - guarded by JobKind
            raise NotImplementedError(f"No stub for agent kind {request.kind!r}")
        if request.kind == "research":
            return AgentResult(
                kind=request.kind, output=self._research(request.payload, request.prior_research)
            )
        return AgentResult(kind=request.kind, output=handler(request.payload))

    def _research(
        self, payload: dict[str, Any], prior: list[PriorWorkshop] | None = None
    ) -> dict[str, Any]:
        company = payload.get("company_name", "the customer")
        prior = prior or []
        if prior:
            # Echoed so a caller can see the context arrived. The real agent
            # researches the delta rather than restating this.
            return {
                "company_overview": f"{company}: stub follow-up building on "
                f"{len(prior)} earlier session(s).",
                "builds_on": [p.title for p in prior],
                "carried_forward": sorted(
                    {key for p in prior for key in p.research},
                ),
                "industry_analysis": "Stub delta analysis.",
                "business_challenges": [],
                "existing_ai_initiatives": [],
                "recommended_capabilities": [],
                "facilitator_briefing": "Stub follow-up briefing.",
            }
        return {
            "company_overview": f"{company} is a stub company profile awaiting the research agent.",
            "industry_analysis": "Stub industry analysis.",
            "business_challenges": ["Stub challenge one", "Stub challenge two"],
            "existing_ai_initiatives": [],
            "recommended_capabilities": [
                {"name": "Gemini", "rationale": "Stub rationale."},
            ],
            "facilitator_briefing": "Stub facilitator briefing.",
        }

    def _generate(self, payload: dict[str, Any]) -> dict[str, Any]:
        title = payload.get("title", "Workshop")
        return {"html": _stub_document(title)}

    def _edit(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"html": payload.get("html", _stub_document("Workshop"))}

    def _cluster(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"clusters": []}

    def _economics(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"models": []}

    def _proposal(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"executive_summary": "Stub executive summary.", "roadmap": []}


def _stub_document(title: str) -> str:
    """A minimal Tilicho-styled document so the three modes have something real to frame."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
  /* The host owns the theme and pushes it in as [data-theme] via the SDK. The
     media query only covers the instant before that message arrives. */
  :root {{ --signal:#E00917; --surface:#0A0E16; --text-hi:#EBEEF3; --text-lo:#8A96A6; }}
  @media (prefers-color-scheme: light) {{
    :root {{ --surface:#F2F3F1; --text-hi:#11161E; --text-lo:#525C69; }}
  }}
  [data-theme="dark"] {{ --surface:#0A0E16; --text-hi:#EBEEF3; --text-lo:#8A96A6; }}
  [data-theme="light"] {{ --surface:#F2F3F1; --text-hi:#11161E; --text-lo:#525C69; }}
  * {{ box-sizing:border-box; margin:0; }}
  body {{ background:var(--surface); color:var(--text-hi);
         font-family:'IBM Plex Sans',system-ui,sans-serif; line-height:1.6; }}
  section {{ min-height:100vh; display:flex; flex-direction:column; justify-content:center;
             max-width:1180px; margin:0 auto; padding:78px 28px; }}
  .kicker {{ font-family:'IBM Plex Mono',monospace; font-size:11px; text-transform:uppercase;
             letter-spacing:.22em; color:var(--text-lo); margin-bottom:24px; }}
  h1 {{ font-family:'Space Grotesk',sans-serif; font-weight:600; letter-spacing:-.02em;
        font-size:clamp(38px,5.4vw,66px); }}
  .rule {{ width:64px; height:3px; background:var(--signal); margin-top:32px; }}
  p {{ max-width:56ch; color:var(--text-lo); margin-top:24px; }}
</style></head>
<body>
<!-- workshop-sdk -->
<section data-section="0">
  <p class="kicker">Enterprise AI Workshop</p>
  <h1>{title}</h1>
  <div class="rule"></div>
  <p>This is placeholder content. The workshop generator agent replaces it with
     a customer-specific Workshop Experience.</p>
</section>
</body></html>"""
