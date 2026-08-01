"""Phase 0/1: invitations, workshop lifecycle, documents, and research provenance."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, File, UploadFile
from sqlalchemy import select

from app.auth import CurrentUser, SessionDep, WorkspaceDep
from app.envelope import Conflict, NotFound, ValidationFailed, ok
from app.models import (
    Document,
    Invitation,
    Membership,
    ResearchField,
    ResearchRun,
    User,
    Workshop,
)
from app.routers.workspaces import _resolve_workshop
from app.schemas import (
    AcceptInvitation,
    CloseWorkshop,
    DocumentOut,
    InvitationCreate,
    InvitationOut,
    ResearchFieldOut,
    ResearchFieldUpdate,
    ResearchSeed,
    WorkshopOut,
)
from app.services.storage import (
    MAX_UPLOAD_BYTES,
    UnsupportedDocument,
    extract_text,
    get_storage,
    storage_key,
)

router = APIRouter(prefix="/api/v1")

INVITATION_TTL_DAYS = 14


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --- invitations ------------------------------------------------------------


@router.post("/workspaces/{workspace_id}/invitations", status_code=201)
def invite(body: InvitationCreate, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """The raw token is returned once, for the invite link. Only its hash is stored."""
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        workspace_id=workspace.id,
        email=body.email.lower(),
        role=body.role,
        token_hash=_hash_token(token),
        expires_at=datetime.now(UTC) + timedelta(days=INVITATION_TTL_DAYS),
    )
    session.add(invitation)
    session.commit()
    payload = InvitationOut.model_validate(invitation).model_dump()
    payload["token"] = token
    return ok(payload, status_code=201)


@router.get("/workspaces/{workspace_id}/invitations")
def list_invitations(workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    rows = session.scalars(
        select(Invitation)
        .where(Invitation.workspace_id == workspace.id)
        .order_by(Invitation.created_at.desc())
    ).all()
    return ok([InvitationOut.model_validate(i) for i in rows])


@router.post("/workspaces/{workspace_id}/invitations/{invitation_id}/revoke")
def revoke_invitation(  # type: ignore[no-untyped-def]
    invitation_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    invitation = session.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id, Invitation.workspace_id == workspace.id
        )
    )
    if invitation is None:
        raise NotFound("Invitation not found")
    invitation.revoked_at = datetime.now(UTC)
    session.commit()
    return ok(InvitationOut.model_validate(invitation))


@router.post("/invitations/accept")
def accept_invitation(body: AcceptInvitation, session: SessionDep):  # type: ignore[no-untyped-def]
    """Unauthenticated by design — the token is the credential.

    Google SSO will additionally require the signed-in address to match
    `invitation.email`; until then the token alone is sufficient.
    """
    invitation = session.scalar(
        select(Invitation).where(Invitation.token_hash == _hash_token(body.token))
    )
    if invitation is None:
        raise NotFound("That invitation link is not valid")
    if invitation.accepted_at is not None:
        raise Conflict("already_accepted", "That invitation has already been used")
    if invitation.revoked_at is not None:
        raise Conflict("revoked", "That invitation was revoked")

    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at < datetime.now(UTC):
        raise Conflict("expired", "That invitation has expired")

    user = session.scalar(select(User).where(User.email == invitation.email))
    if user is None:
        user = User(email=invitation.email, name=body.name)
        session.add(user)
        session.flush()

    already = session.scalar(
        select(Membership).where(
            Membership.workspace_id == invitation.workspace_id,
            Membership.user_id == user.id,
        )
    )
    if already is None:
        session.add(
            Membership(
                workspace_id=invitation.workspace_id, user_id=user.id, role=invitation.role
            )
        )
    invitation.accepted_at = datetime.now(UTC)
    session.commit()
    return ok({"workspace_id": invitation.workspace_id, "email": user.email})


# --- workshop lifecycle -----------------------------------------------------


@router.post("/workspaces/{workspace_id}/workshops/{workshop_id}/close")
def close_workshop(  # type: ignore[no-untyped-def]
    body: CloseWorkshop, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """Closing starts the post-session access window — PRD 7.4."""
    workshop: Workshop = _resolve_workshop(session, workspace, workshop_id)
    workshop.status = "closed"
    workshop.access_expires_at = datetime.now(UTC) + timedelta(days=body.access_days)
    session.commit()
    return ok(WorkshopOut.model_validate(workshop))


# --- documents --------------------------------------------------------------


@router.post("/workspaces/{workspace_id}/documents", status_code=201)
async def upload_document(  # type: ignore[no-untyped-def]
    workspace: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
):
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationFailed(f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)}MB limit")

    content_type = file.content_type or "application/octet-stream"
    try:
        text = extract_text(content_type, data)
    except UnsupportedDocument as exc:
        raise ValidationFailed(str(exc)) from exc

    key = storage_key(workspace.id, file.filename or "document")
    get_storage().put(key, data)

    document = Document(
        workspace_id=workspace.id,
        filename=file.filename or "document",
        content_type=content_type,
        storage_key=key,
        size_bytes=len(data),
        extracted_text=text,
        extraction_status="extracted",
    )
    session.add(document)
    session.commit()
    return ok(DocumentOut.model_validate(document), status_code=201)


@router.get("/workspaces/{workspace_id}/documents")
def list_documents(workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    rows = session.scalars(
        select(Document)
        .where(Document.workspace_id == workspace.id)
        .order_by(Document.created_at.desc())
    ).all()
    return ok([DocumentOut.model_validate(d) for d in rows])


# --- research with provenance ----------------------------------------------


def _latest_run(session, workspace_id: uuid.UUID) -> ResearchRun | None:  # type: ignore[no-untyped-def]
    return session.scalar(
        select(ResearchRun)
        .where(ResearchRun.workspace_id == workspace_id)
        .order_by(ResearchRun.created_at.desc())
        .limit(1)
    )


@router.post("/workspaces/{workspace_id}/research", status_code=201)
def seed_research(body: ResearchSeed, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """Where the research agent's validated output lands.

    Until that agent exists this is called directly; the shape does not change
    when it does.
    """
    run = ResearchRun(workspace_id=workspace.id, output=body.fields)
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


@router.get("/workspaces/{workspace_id}/research")
def list_research_fields(workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    run = _latest_run(session, workspace.id)
    if run is None:
        return ok([])
    rows = session.scalars(
        select(ResearchField).where(ResearchField.run_id == run.id).order_by(ResearchField.path)
    ).all()
    return ok([ResearchFieldOut.model_validate(f) for f in rows])


@router.get("/workspaces/{workspace_id}/research/run")
def get_research_run(workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """The agent's original, unedited output."""
    run = _latest_run(session, workspace.id)
    if run is None:
        raise NotFound("No research has been run for this workspace")
    return ok({"id": run.id, "status": run.status, "output": run.output})


def _resolve_field(session, workspace_id: uuid.UUID, path: str) -> ResearchField:  # type: ignore[no-untyped-def]
    run = _latest_run(session, workspace_id)
    if run is None:
        raise NotFound("No research has been run for this workspace")
    field = session.scalar(
        select(ResearchField).where(ResearchField.run_id == run.id, ResearchField.path == path)
    )
    if field is None:
        raise NotFound(f"No research field named {path!r}")
    return field


@router.put("/workspaces/{workspace_id}/research/{path}")
def edit_research_field(  # type: ignore[no-untyped-def]
    path: str,
    body: ResearchFieldUpdate,
    workspace: WorkspaceDep,
    user: CurrentUser,
    session: SessionDep,
):
    field = _resolve_field(session, workspace.id, path)
    field.value = body.value
    field.source = "human"
    field.edited_by = user.id
    field.edited_at = datetime.now(UTC)
    session.commit()
    return ok(ResearchFieldOut.model_validate(field))


@router.post("/workspaces/{workspace_id}/research/{path}/revert")
def revert_research_field(path: str, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """Restore the agent's original answer. Possible because the run is immutable."""
    field = _resolve_field(session, workspace.id, path)
    run = _latest_run(session, workspace.id)
    assert run is not None
    if path not in run.output:
        raise ValidationFailed(f"{path!r} was not part of the original research output")
    field.value = run.output[path]
    field.source = "ai"
    field.edited_by = None
    field.edited_at = None
    session.commit()
    return ok(ResearchFieldOut.model_validate(field))
