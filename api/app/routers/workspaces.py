import re
import secrets
import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app.auth import CurrentUser, SessionDep, WorkspaceDep
from app.envelope import Conflict, NotFound, ValidationFailed, ok
from app.models import (
    Membership,
    PainPoint,
    Workshop,
    WorkshopSource,
    WorkshopVersion,
    Workspace,
)
from app.paging import PageDep
from app.realtime import get_bus
from app.schemas import (
    AdmissionUpdate,
    FacilitatorPainPoint,
    PainPointOut,
    StageGateUpdate,
    VersionCreate,
    VersionOut,
    WorkshopCreate,
    WorkshopOut,
    WorkshopSchedule,
    WorkspaceCreate,
    WorkspaceOut,
)
from app.services.html_validation import HtmlValidationError, check_untrusted_html
from app.services.versions import live_version, make_live, publish_if_first

router = APIRouter(prefix="/api/v1")

_JOIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no look-alikes; read aloud in a room


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"


def _unique_slug(session: SessionDep, name: str) -> str:
    base = _slugify(name)
    slug = base
    n = 2
    while session.scalar(select(Workspace).where(Workspace.slug == slug)):
        slug = f"{base}-{n}"
        n += 1
    return slug


def _new_join_code(session: SessionDep) -> str:
    while True:
        code = "".join(secrets.choice(_JOIN_ALPHABET) for _ in range(6))
        if not session.scalar(select(Workshop).where(Workshop.join_code == code)):
            return code


@router.get("/workspaces")
def list_workspaces(user: CurrentUser, session: SessionDep):  # type: ignore[no-untyped-def]
    workspaces = session.scalars(
        select(Workspace)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id)
        .order_by(Workspace.created_at)
    ).all()
    return ok([WorkspaceOut.model_validate(w) for w in workspaces])


@router.post("/workspaces", status_code=201)
def create_workspace(body: WorkspaceCreate, user: CurrentUser, session: SessionDep):  # type: ignore[no-untyped-def]
    workspace = Workspace(name=body.name, slug=_unique_slug(session, body.name))
    session.add(workspace)
    session.flush()
    session.add(Membership(workspace_id=workspace.id, user_id=user.id, role="admin"))
    session.commit()
    return ok(WorkspaceOut.model_validate(workspace), status_code=201)


@router.get("/workspaces/{workspace_id}")
def get_workspace_detail(workspace: WorkspaceDep):  # type: ignore[no-untyped-def]
    return ok(WorkspaceOut.model_validate(workspace))


# --- workshops -------------------------------------------------------------


@router.get("/workspaces/{workspace_id}/workshops")
def list_workshops(workspace: WorkspaceDep, session: SessionDep, page: PageDep):  # type: ignore[no-untyped-def]
    workshops = session.scalars(
        page.apply(select(Workshop).where(Workshop.workspace_id == workspace.id), Workshop, session)
    ).all()
    return ok([_workshop_out(session, w) for w in workshops])


def _source_ids(session: SessionDep, workshop_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        session.scalars(
            select(WorkshopSource.source_workshop_id)
            .where(WorkshopSource.workshop_id == workshop_id)
            .order_by(WorkshopSource.created_at)
        ).all()
    )


def _workshop_out(session: SessionDep, workshop: Workshop) -> WorkshopOut:
    payload = WorkshopOut.model_validate(workshop)
    payload.source_workshop_ids = _source_ids(session, workshop.id)
    # Derived on the way out, so the organizer never has to work out from a
    # status, a schedule and an override whether the room is actually open.
    payload.scheduled_ends_at = workshop.scheduled_ends_at
    payload.closed_reason = workshop.why_closed()
    payload.open_to_attendees = payload.closed_reason is None
    return payload


@router.post("/workspaces/{workspace_id}/workshops", status_code=201)
def create_workshop(body: WorkshopCreate, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    # Resolve every source inside this workspace BEFORE creating anything. A
    # source in another workspace 404s rather than 403s — existence is tenant
    # information, and this is the join where isolation would leak.
    sources: list[Workshop] = []
    for source_id in body.source_workshop_ids:
        sources.append(_resolve_workshop(session, workspace, source_id))

    workshop = Workshop(
        workspace_id=workspace.id,
        title=body.title,
        scheduled_at=body.scheduled_at,
        duration_minutes=body.duration_minutes,
        origin=body.origin,
        join_code=_new_join_code(session),
    )
    session.add(workshop)
    session.flush()

    for source in sources:
        session.add(
            WorkshopSource(
                workspace_id=workspace.id,
                workshop_id=workshop.id,
                source_workshop_id=source.id,
            )
        )
    session.commit()
    return ok(_workshop_out(session, workshop), status_code=201)


def _resolve_workshop(
    session: SessionDep, workspace: Workspace, workshop_id: uuid.UUID
) -> Workshop:
    """Always scoped by workspace — resolving by id alone is the classic tenancy hole."""
    workshop = session.scalar(
        select(Workshop).where(
            Workshop.id == workshop_id, Workshop.workspace_id == workspace.id
        )
    )
    if workshop is None:
        raise NotFound("Workshop not found")
    return workshop


@router.get("/workspaces/{workspace_id}/workshops/{workshop_id}")
def get_workshop(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    return ok(_workshop_out(session, _resolve_workshop(session, workspace, workshop_id)))


@router.post("/workspaces/{workspace_id}/workshops/{workshop_id}/live")
def take_live(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    workshop = _resolve_workshop(session, workspace, workshop_id)
    workshop.status = "live"
    session.commit()
    return ok(_workshop_out(session, workshop))


@router.put("/workspaces/{workspace_id}/workshops/{workshop_id}/admission")
def set_admission(  # type: ignore[no-untyped-def]
    body: AdmissionUpdate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Enable, disable, or hand control back to the schedule."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    workshop.admission = body.admission
    session.commit()
    return ok(_workshop_out(session, workshop))


@router.put("/workspaces/{workspace_id}/workshops/{workshop_id}/stage-gate")
def set_stage_gate(  # type: ignore[no-untyped-def]
    body: StageGateUpdate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Let the room follow the organizer into the analysis, or hold it back.

    Refused before there is an analysis to move to: a Next button that leads
    nowhere is worse in front of a room than no Next button at all.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    if body.gate == "allowed" and workshop.analysis_version_id is None:
        raise Conflict("no_analysis", "Build and publish the opportunities website first")
    workshop.stage_gate = body.gate
    session.commit()
    # Announced, not polled for. The room finding out three seconds late that
    # it may move is the difference between a beat and an awkward pause.
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        kind="stage.gate",
        payload={"gate": workshop.stage_gate},
    )
    return ok(_workshop_out(session, workshop))


@router.put("/workspaces/{workspace_id}/workshops/{workshop_id}/schedule")
def set_schedule(  # type: ignore[no-untyped-def]
    body: WorkshopSchedule, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    workshop.scheduled_at = body.scheduled_at
    workshop.duration_minutes = body.duration_minutes
    session.commit()
    return ok(_workshop_out(session, workshop))


@router.post("/workspaces/{workspace_id}/workshops/{workshop_id}/pain-points", status_code=201)
def add_pain_point(  # type: ignore[no-untyped-def]
    body: FacilitatorPainPoint,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
):
    """Something the room said out loud and nobody typed — spec §2.1.

    Recorded with no participant, which is what keeps it out of the voice
    count. It belongs in the backlog; it is not a person raising a hand, and
    every figure in the economics is multiplied by how many did.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    point = PainPoint(
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        participant_id=None,
        text=body.text,
        category=body.category,
        source="facilitator",
    )
    session.add(point)
    session.commit()
    return ok(PainPointOut.model_validate(point), status_code=201)


@router.get("/workspaces/{workspace_id}/workshops/{workshop_id}/pain-points")
def list_pain_points(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep, page: PageDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    points = session.scalars(
        page.apply(
            select(PainPoint).where(PainPoint.workshop_id == workshop.id), PainPoint, session
        )
    ).all()
    return ok([PainPointOut.model_validate(p) for p in points])


# --- versions --------------------------------------------------------------

versions = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}/versions")


@versions.get("")
def list_versions(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep, page: PageDep
):
    """The most recent versions, oldest first within the page.

    The exception to newest-first, and deliberately so: callers treat this list
    as a numbered history where the last element is the current version. Paging
    is still newest-first — you get the latest N — but the page is handed back
    in ordinal order so `versions[-1]` keeps meaning "the one you are on".
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    rows = session.scalars(
        page.apply(
            select(WorkshopVersion).where(WorkshopVersion.workshop_id == workshop.id),
            WorkshopVersion,
            session,
        )
    ).all()
    return ok([VersionOut.model_validate(v) for v in reversed(rows)])


@versions.post("", status_code=201)
def create_version(  # type: ignore[no-untyped-def]
    body: VersionCreate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    try:
        html = check_untrusted_html(body.html)
    except HtmlValidationError as exc:
        raise ValidationFailed(str(exc)) from exc

    highest = session.scalar(
        select(WorkshopVersion.ordinal)
        .where(WorkshopVersion.workshop_id == workshop.id)
        .order_by(WorkshopVersion.ordinal.desc())
        .limit(1)
    )
    version = WorkshopVersion(
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        ordinal=(highest or 0) + 1,
        kind=body.kind,
        html=html,
    )
    session.add(version)
    session.flush()
    publish_if_first(session, version)
    session.commit()
    return ok(VersionOut.model_validate(version), status_code=201)


@versions.get("/live")
def get_live_version(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """What the room is looking at — the same answer the room's own route gives."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    version = live_version(session, workshop)
    if version is None:
        raise NotFound("No version has been enabled yet")
    return ok(VersionOut.model_validate(version))


@versions.get("/{version_id}")
def get_version(  # type: ignore[no-untyped-def]
    version_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    version = _resolve_version(session, workspace, workshop_id, version_id)
    return ok(VersionOut.model_validate(version))


@versions.get("/{version_id}/html")
def get_version_html(  # type: ignore[no-untyped-def]
    version_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Raw document for the Edit-mode preview.

    Returned as data rather than served as text/html: the app origin must never
    serve generated markup. The `content` host does that — Technical PRD §3.2.
    """
    version = _resolve_version(session, workspace, workshop_id, version_id)
    return ok({"html": version.html})


@versions.get("/{version_id}/content-url")
def version_content_url(  # type: ignore[no-untyped-def]
    version_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """A short-lived capability URL for the content host.

    Membership is checked HERE, once. The content host itself has no session
    auth — it verifies the signature and nothing else, which is what lets it
    live on a different origin with no cookies.
    """
    from app.config import get_settings
    from app.services.content_tokens import DEFAULT_TTL_SECONDS, sign_content_token

    version = _resolve_version(session, workspace, workshop_id, version_id)
    token = sign_content_token(str(version.id))
    origin = get_settings().content_origin.rstrip("/")
    return ok(
        {
            "url": f"{origin}/v/{version.id}?token={token}",
            "expires_in": DEFAULT_TTL_SECONDS,
        }
    )


@versions.post("/{version_id}/enable")
def enable_version(  # type: ignore[no-untyped-def]
    version_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Put a version in front of the room. Naming an earlier one is the revert."""
    version = _resolve_version(session, workspace, workshop_id, version_id)
    make_live(session, version)
    session.commit()
    return ok(VersionOut.model_validate(version))


def _resolve_version(
    session: SessionDep, workspace: Workspace, workshop_id: uuid.UUID, version_id: uuid.UUID
) -> WorkshopVersion:
    workshop = _resolve_workshop(session, workspace, workshop_id)
    version = session.scalar(
        select(WorkshopVersion).where(
            WorkshopVersion.id == version_id,
            WorkshopVersion.workshop_id == workshop.id,
            WorkshopVersion.workspace_id == workspace.id,
        )
    )
    if version is None:
        raise NotFound("Version not found")
    return version
