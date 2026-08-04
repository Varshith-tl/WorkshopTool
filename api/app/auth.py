"""Three principal types — Technical PRD §4.1.

Staff auth is a dev header for now; Google SSO replaces `_current_user_email`
without touching any route. Participant sessions are signed cookies with the
`__Host-` prefix, which makes host-only scope a browser rule rather than a
convention someone can forget.
"""

import base64
import hmac
import uuid
from hashlib import sha256
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.envelope import Conflict, NotFound, Unauthenticated
from app.models import Membership, Participant, User, Workshop, Workspace

PARTICIPANT_COOKIE = "__Host-participant"

SessionDep = Annotated[Session, Depends(get_session)]


def _sign(value: str) -> str:
    key = get_settings().session_secret.encode()
    digest = hmac.new(key, value.encode(), sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def issue_participant_cookie(response: Response, participant_id: uuid.UUID) -> None:
    raw = str(participant_id)
    response.set_cookie(
        PARTICIPANT_COOKIE,
        f"{raw}.{_sign(raw)}",
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
        max_age=60 * 60 * 24 * 30,
    )


def _read_participant_cookie(request: Request) -> uuid.UUID | None:
    token = request.cookies.get(PARTICIPANT_COOKIE)
    if not token or "." not in token:
        return None
    raw, signature = token.rsplit(".", 1)
    if not hmac.compare_digest(signature, _sign(raw)):
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _current_user_email(request: Request) -> str | None:
    if get_settings().allow_dev_header_auth:
        # EventSource cannot set headers, so SSE passes the dev identity as a
        # query param. Both paths disappear with `allow_dev_header_auth`, which
        # is what Google SSO will turn off.
        return request.headers.get("X-Dev-User") or request.query_params.get("dev_user")
    return None  # Google SSO lands here.


def get_current_user(request: Request, session: SessionDep) -> User:
    email = _current_user_email(request)
    if not email:
        raise Unauthenticated()
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        raise Unauthenticated()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_workspace(workspace_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Workspace:
    """Resolve a workspace the caller is a member of.

    Returns 404 rather than 403 for a workspace that exists but isn't theirs —
    existence is itself tenant information.
    """
    workspace = session.scalar(
        select(Workspace)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Workspace.id == workspace_id, Membership.user_id == user.id)
    )
    if workspace is None:
        raise NotFound("Workspace not found")
    return workspace


WorkspaceDep = Annotated[Workspace, Depends(get_workspace)]


def get_current_participant(request: Request, session: SessionDep) -> Participant:
    participant_id = _read_participant_cookie(request)
    if participant_id is None:
        raise Unauthenticated("Join the workshop to continue")
    participant = session.get(Participant, participant_id)
    if participant is None:
        raise Unauthenticated("Join the workshop to continue")

    # Admission is checked on every request, not only at join. A cookie issued
    # while the room was open must stop working the moment it closes —
    # otherwise "disable" only means "no new arrivals", and the session that
    # was supposed to end keeps running for everyone already inside.
    workshop = session.get(Workshop, participant.workshop_id)
    if workshop is None or not workshop.is_open_to_attendees():
        raise Conflict("workshop_not_open", "This workshop is not open right now")
    return participant


CurrentParticipant = Annotated[Participant, Depends(get_current_participant)]
