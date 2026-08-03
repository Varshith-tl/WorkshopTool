"""The guided setup a workshop starts in.

One question, then whatever material the organizer has, then the research, then
the experience. `GET /setup` is the readiness state the UI drives off: it answers
"is this step done, and what is the next thing to do?" so the interface never has
to work that out from four separate endpoints.

Pasted text and uploaded files are the same thing here. Making the organizer
decide which kind of material they have is a distinction that serves the
database, not them.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, UploadFile
from sqlalchemy import func, select

from app.auth import SessionDep, WorkspaceDep
from app.envelope import Conflict, NotFound, ValidationFailed, ok
from app.jobs import get_dispatcher
from app.models import (
    Document,
    Job,
    Opportunity,
    PainPoint,
    ResearchRun,
    Workshop,
    WorkshopVersion,
)
from app.routers.workspaces import _resolve_workshop
from app.schemas import DocumentOut, FocusUpdate, PastedSource, SetupState, WorkshopOut
from app.services.storage import (
    MAX_UPLOAD_BYTES,
    UnsupportedDocument,
    extract_text,
    get_storage,
    storage_key,
)

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}")


def _sources(session: SessionDep, workshop_id: uuid.UUID) -> list[Document]:
    return list(
        session.scalars(
            select(Document)
            .where(Document.workshop_id == workshop_id)
            .order_by(Document.created_at)
        ).all()
    )


def _latest_research_job(session: SessionDep, workshop_id: uuid.UUID) -> Job | None:
    return session.scalar(
        select(Job)
        .where(Job.kind == "research", Job.payload["workshop_id"].as_string() == str(workshop_id))
        .order_by(Job.created_at.desc())
        .limit(1)
    )


@router.get("/setup")
def get_setup(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """Everything the setup screen needs, in one call."""
    workshop = _resolve_workshop(session, workspace, workshop_id)

    source_count = session.scalar(
        select(func.count(Document.id)).where(Document.workshop_id == workshop.id)
    ) or 0
    run = session.scalar(
        select(ResearchRun)
        .where(ResearchRun.workshop_id == workshop.id)
        .order_by(ResearchRun.created_at.desc())
        .limit(1)
    )
    versions = session.scalar(
        select(func.count(WorkshopVersion.id)).where(
            WorkshopVersion.workshop_id == workshop.id
        )
    ) or 0

    job = _latest_research_job(session, workshop.id)
    if run is not None:
        status = "succeeded"
    elif job is not None and job.status in {"queued", "running"}:
        status = "running"
    elif job is not None and job.status == "failed":
        status = "failed"
    else:
        status = "not_started"

    if not workshop.research_focus:
        step = "focus"
    elif status != "succeeded":
        step = "research"
    elif versions == 0:
        step = "experience"
    else:
        step = "done"

    return ok(
        SetupState(
            step=step,
            focus=workshop.research_focus,
            sources=source_count,
            research_status=status,  # type: ignore[arg-type]
            research_error=job.error if job and job.status == "failed" else None,
            has_experience=versions > 0,
            versions=versions,
        )
    )


@router.put("/focus")
def set_focus(  # type: ignore[no-untyped-def]
    body: FocusUpdate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop: Workshop = _resolve_workshop(session, workspace, workshop_id)
    workshop.research_focus = body.focus
    session.commit()
    return ok(WorkshopOut.model_validate(workshop))


# --- material ---------------------------------------------------------------


def _store(  # type: ignore[no-untyped-def]
    session, workspace, workshop, *, filename, content_type, data
) -> Document:
    try:
        text = extract_text(content_type, data)
    except UnsupportedDocument as exc:
        raise ValidationFailed(str(exc)) from exc

    key = storage_key(workspace.id, filename)
    get_storage().put(key, data)
    document = Document(
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        filename=filename,
        content_type=content_type,
        storage_key=key,
        size_bytes=len(data),
        extracted_text=text,
        extraction_status="extracted",
    )
    session.add(document)
    session.commit()
    return document


@router.post("/sources", status_code=201)
async def upload_source(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationFailed(f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)}MB limit")
    document = _store(
        session,
        workspace,
        workshop,
        filename=file.filename or "document",
        content_type=file.content_type or "application/octet-stream",
        data=data,
    )
    return ok(DocumentOut.model_validate(document), status_code=201)


@router.post("/sources/text", status_code=201)
def paste_source(  # type: ignore[no-untyped-def]
    body: PastedSource, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Pasted notes are material too — stored exactly like an upload."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    document = _store(
        session,
        workspace,
        workshop,
        filename=body.title,
        content_type="text/plain",
        data=body.text.encode("utf-8"),
    )
    return ok(DocumentOut.model_validate(document), status_code=201)


@router.get("/sources")
def list_sources(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    workshop = _resolve_workshop(session, workspace, workshop_id)
    return ok([DocumentOut.model_validate(d) for d in _sources(session, workshop.id)])


@router.delete("/sources/{document_id}")
def remove_source(  # type: ignore[no-untyped-def]
    document_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    document = session.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.workshop_id == workshop.id,
            Document.workspace_id == workspace.id,
        )
    )
    if document is None:
        raise NotFound("Source not found")
    session.delete(document)
    session.commit()
    return ok({"removed": document_id})


# --- running the two agent steps -------------------------------------------


def _enqueue(session: SessionDep, workspace, kind: str, payload: dict) -> Job:  # type: ignore[no-untyped-def]
    job = Job(workspace_id=workspace.id, kind=kind, status="queued", payload=payload)
    session.add(job)
    session.commit()
    session.refresh(job)
    get_dispatcher().dispatch(job.id)
    session.refresh(job)
    return job


@router.post("/research/start", status_code=202)
def start_research(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    workshop = _resolve_workshop(session, workspace, workshop_id)
    if not workshop.research_focus:
        raise Conflict("focus_required", "Set what the research should cover first")

    sources = _sources(session, workshop.id)
    job = _enqueue(
        session,
        workspace,
        "research",
        {
            "workshop_id": str(workshop.id),
            "company_name": workshop.title,
            "focus": workshop.research_focus,
            "sources": [
                {"title": d.filename, "text": (d.extracted_text or "")[:50_000]} for d in sources
            ],
        },
    )
    return ok({"job_id": job.id, "status": job.status}, status_code=202)


@router.post("/cluster", status_code=202)
def start_clustering(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """Group everything the room has said so far into themes.

    Organizer-triggered rather than continuous, which settles open question 4.
    The spec's §6.2 describes grouping as running in the background as
    submissions arrive, and it could — but the output is a chart the room is
    looking at. Re-clustering while they read it moves the bars, renames the
    themes and changes the numbers under whoever is mid-sentence. The
    facilitator regrouping when the room has finished speaking is a decision,
    not a limitation.

    Run it again after more people speak — regrouping replaces, so a
    contribution is never counted twice.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    contributions = session.scalar(
        select(func.count(PainPoint.id)).where(PainPoint.workshop_id == workshop.id)
    )
    if not contributions:
        raise Conflict("nothing_to_group", "Nobody has contributed anything yet")

    job = _enqueue(session, workspace, "cluster", {"workshop_id": str(workshop.id)})
    return ok({"job_id": job.id, "status": job.status}, status_code=202)


@router.post("/experience/opportunities", status_code=202)
def build_opportunity_site(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """The second website: the themes, each with a calculator attached."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    themes = session.scalar(
        select(func.count(Opportunity.id)).where(Opportunity.workshop_id == workshop.id)
    )
    if not themes:
        raise Conflict("nothing_to_group", "Group the room's contributions first")

    job = _enqueue(
        session,
        workspace,
        "opportunity_site",
        {"workshop_id": str(workshop.id), "title": workshop.title},
    )
    return ok({"job_id": job.id, "status": job.status}, status_code=202)


@router.post("/experience/generate", status_code=202)
def generate_experience(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    run = session.scalar(
        select(ResearchRun)
        .where(ResearchRun.workshop_id == workshop.id)
        .order_by(ResearchRun.created_at.desc())
        .limit(1)
    )
    if run is None:
        raise Conflict("research_required", "Run the research before generating the experience")

    job = _enqueue(
        session,
        workspace,
        "generate",
        {
            "workshop_id": str(workshop.id),
            "title": workshop.title,
            "kind": "primary",
            "research": run.output,
        },
    )
    return ok({"job_id": job.id, "status": job.status}, status_code=202)
