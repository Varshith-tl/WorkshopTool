"""Workshop-scoped research, and the context a connected workshop inherits.

A connected workshop names earlier workshops in the same workspace. Its research
agent should not start from a blank page: it receives what those sessions already
established, and does the *extra* research on top.

Everything here is attributed to the workshop it came from. A follow-up room will
ask "who said that, and when?" — the answer has to survive the merge.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select

from app.auth import CurrentUser, SessionDep, WorkspaceDep
from app.envelope import NotFound, ValidationFailed, ok
from app.models import (
    Document,
    Opportunity,
    PainPoint,
    ResearchField,
    ResearchRun,
    Workshop,
    WorkshopSource,
)
from app.routers.workspaces import _resolve_workshop
from app.schemas import ResearchFieldOut, ResearchSeed

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}")


def _latest_run(session: SessionDep, workshop_id: uuid.UUID) -> ResearchRun | None:
    return session.scalar(
        select(ResearchRun)
        .where(ResearchRun.workshop_id == workshop_id)
        .order_by(ResearchRun.created_at.desc())
        .limit(1)
    )


# --- workshop-scoped research ----------------------------------------------


@router.post("/research", status_code=201)
def seed_workshop_research(  # type: ignore[no-untyped-def]
    body: ResearchSeed, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Where this workshop's research agent output lands."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    run = ResearchRun(
        workspace_id=workspace.id, workshop_id=workshop.id, output=body.fields
    )
    session.add(run)
    session.flush()
    for path, value in body.fields.items():
        session.add(
            ResearchField(
                workspace_id=workspace.id, run_id=run.id, path=path, value=value, source="ai"
            )
        )
    session.commit()
    return ok({"run_id": run.id, "fields": len(body.fields)}, status_code=201)


@router.get("/research")
def list_workshop_research(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    run = _latest_run(session, workshop.id)
    if run is None:
        return ok([])
    rows = session.scalars(
        select(ResearchField).where(ResearchField.run_id == run.id).order_by(ResearchField.path)
    ).all()
    return ok([ResearchFieldOut.model_validate(f) for f in rows])


@router.put("/research/{path}")
def edit_workshop_research_field(  # type: ignore[no-untyped-def]
    path: str,
    body: dict,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    user: CurrentUser,
    session: SessionDep,
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    run = _latest_run(session, workshop.id)
    if run is None:
        raise NotFound("No research has been run for this workshop")
    field = session.scalar(
        select(ResearchField).where(ResearchField.run_id == run.id, ResearchField.path == path)
    )
    if field is None:
        raise NotFound(f"No research field named {path!r}")
    value = body.get("value")
    if not isinstance(value, str) or not value.strip():
        raise ValidationFailed("value must be a non-empty string")
    field.value = value
    field.source = "human"
    field.edited_by = user.id
    field.edited_at = datetime.now(UTC)
    session.commit()
    return ok(ResearchFieldOut.model_validate(field))


# --- inherited context ------------------------------------------------------


@router.get("/research-context")
def research_context(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """What a connected workshop inherits, ready to hand to the research agent.

    Documents are workspace-level, so a same-workspace follow-up can already see
    them; they are included here so the agent receives one payload rather than
    having to know that distinction.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)

    source_ids = list(
        session.scalars(
            select(WorkshopSource.source_workshop_id)
            .where(WorkshopSource.workshop_id == workshop.id)
            .order_by(WorkshopSource.created_at)
        ).all()
    )

    documents = (
        session.scalars(
            select(Document).where(Document.workspace_id == workspace.id)
        ).all()
        if source_ids
        else []
    )

    sources = []
    for source_id in source_ids:
        source = session.get(Workshop, source_id)
        if source is None or source.workspace_id != workspace.id:
            continue  # defensive: the guard at creation should make this unreachable

        run = _latest_run(session, source.id)
        research = (
            session.scalars(
                select(ResearchField)
                .where(ResearchField.run_id == run.id)
                .order_by(ResearchField.path)
            ).all()
            if run
            else []
        )
        pain_points = session.scalars(
            select(PainPoint).where(PainPoint.workshop_id == source.id)
        ).all()
        opportunities = session.scalars(
            select(Opportunity).where(Opportunity.workshop_id == source.id)
        ).all()

        sources.append(
            {
                "workshop_id": source.id,
                "title": source.title,
                "held_at": source.scheduled_at or source.created_at,
                "research": [
                    {"path": f.path, "value": f.value, "source": f.source} for f in research
                ],
                "pain_points": [
                    {"text": p.text, "category": p.category} for p in pain_points
                ],
                "opportunities": [
                    {"title": o.title, "summary": o.summary} for o in opportunities
                ],
            }
        )

    return ok(
        {
            "origin": workshop.origin,
            "sources": sources,
            "documents": [
                {"filename": d.filename, "extracted_text": d.extracted_text} for d in documents
            ],
            "totals": {
                "sources": len(sources),
                "research_fields": sum(len(s["research"]) for s in sources),
                "pain_points": sum(len(s["pain_points"]) for s in sources),
                "opportunities": sum(len(s["opportunities"]) for s in sources),
                "documents": len(documents),
            },
        }
    )
