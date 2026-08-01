"""The chat edit loop, and the job endpoints it depends on.

The organizer says what to change; a job runs the edit agent; a new version
appears. Nothing is mutated, so every turn is a rollback point.
"""

import uuid

from fastapi import APIRouter, Header
from sqlalchemy import select

from app.auth import CurrentUser, SessionDep, WorkspaceDep
from app.config import get_settings
from app.envelope import NotFound, Unauthenticated, ok
from app.jobs import run_job
from app.models import EditTurn, Job, WorkshopVersion
from app.realtime import get_bus
from app.routers.workspaces import _resolve_workshop
from app.schemas import EditRequest, EditTurnOut, JobOut

workshop_router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}")
router = APIRouter(prefix="/api/v1")


@workshop_router.post("/edit", status_code=202)
def request_edit(  # type: ignore[no-untyped-def]
    body: EditRequest,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    user: CurrentUser,
    session: SessionDep,
):
    """Accepted, not performed: agent work never runs inside a request."""
    workshop = _resolve_workshop(session, workspace, workshop_id)

    version = session.scalar(
        select(WorkshopVersion).where(
            WorkshopVersion.id == body.version_id,
            WorkshopVersion.workshop_id == workshop.id,
            WorkshopVersion.workspace_id == workspace.id,
        )
    )
    if version is None:
        raise NotFound("Version not found")

    job = Job(
        workspace_id=workspace.id,
        kind="edit",
        status="queued",
        payload={
            "workshop_id": str(workshop.id),
            "version_id": str(version.id),
            "instruction": body.instruction,
            "html": version.html,
        },
    )
    session.add(job)
    session.flush()

    # Recorded before the job runs, so a failed edit still leaves a transcript
    # entry explaining what was asked for.
    session.add(
        EditTurn(
            workspace_id=workspace.id,
            workshop_id=workshop.id,
            version_id=version.id,
            job_id=job.id,
            instruction=body.instruction,
            created_by=user.id,
        )
    )
    session.commit()

    from app.jobs import get_dispatcher

    get_dispatcher().dispatch(job.id)
    session.refresh(job)

    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        kind="edit.requested",
        payload={"job_id": str(job.id)},
    )
    return ok({"job_id": job.id, "status": job.status}, status_code=202)


@workshop_router.get("/edit-turns")
def list_edit_turns(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    turns = session.scalars(
        select(EditTurn)
        .where(EditTurn.workshop_id == workshop.id)
        .order_by(EditTurn.created_at)
    ).all()
    return ok([EditTurnOut.model_validate(t) for t in turns])


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, user: CurrentUser, session: SessionDep):  # type: ignore[no-untyped-def]
    """Job status, scoped to a workspace the caller belongs to."""
    from app.models import Membership

    job = session.scalar(
        select(Job)
        .join(Membership, Membership.workspace_id == Job.workspace_id)
        .where(Job.id == job_id, Membership.user_id == user.id)
    )
    if job is None:
        raise NotFound("Job not found")
    return ok(JobOut.model_validate(job))


@router.post("/internal/jobs/{job_id}/run")
def run_job_endpoint(  # type: ignore[no-untyped-def]
    job_id: uuid.UUID,
    session: SessionDep,
    x_worker_secret: str | None = Header(default=None),
):
    """Cloud Tasks push target. Not part of the public API.

    Returns 200 for an already-finished job so a Cloud Tasks retry settles
    instead of looping — `run_job` is idempotent.
    """
    if not x_worker_secret or x_worker_secret != get_settings().worker_secret:
        raise Unauthenticated("Invalid worker credentials")

    job = run_job(session, job_id)
    if job is None:
        raise NotFound("Job not found")
    return ok(JobOut.model_validate(job))
