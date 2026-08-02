"""The participant path — join by code, then contribute.

Participants never see a workspace id and never send one. Everything is derived
from the workshop their signed cookie is scoped to.
"""

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.auth import CurrentParticipant, SessionDep, issue_participant_cookie
from app.envelope import Conflict, NotFound, ok
from app.models import PainPoint, Participant, Workshop, WorkshopVersion
from app.paging import PageDep
from app.realtime import get_bus
from app.schemas import JoinRequest, PainPointCreate, PainPointOut, ParticipantOut

router = APIRouter(prefix="/api/v1")


@router.post("/join")
def join(body: JoinRequest, response: Response, session: SessionDep):  # type: ignore[no-untyped-def]
    workshop = session.scalar(
        select(Workshop).where(Workshop.join_code == body.join_code.upper())
    )
    if workshop is None:
        raise NotFound("No workshop with that code")
    if not workshop.is_open_to_attendees():
        raise Conflict("workshop_not_open", "This workshop is not open right now")

    email = body.email.lower()
    participant = session.scalar(
        select(Participant).where(
            Participant.workshop_id == workshop.id, Participant.email == email
        )
    )
    if participant is None:
        participant = Participant(
            workspace_id=workshop.workspace_id,
            workshop_id=workshop.id,
            name=body.name,
            email=email,
        )
        session.add(participant)
        session.commit()

    payload = ok(ParticipantOut.model_validate(participant))
    issue_participant_cookie(payload, participant.id)
    return payload


@router.get("/me")
def me(participant: CurrentParticipant):  # type: ignore[no-untyped-def]
    return ok(ParticipantOut.model_validate(participant))


@router.post("/pain-points", status_code=201)
def submit_pain_point(  # type: ignore[no-untyped-def]
    body: PainPointCreate, participant: CurrentParticipant, session: SessionDep
):
    point = PainPoint(
        workspace_id=participant.workspace_id,
        workshop_id=participant.workshop_id,
        participant_id=participant.id,
        text=body.text,
        category=body.category,
        source=body.source,
    )
    session.add(point)
    session.commit()

    get_bus().publish(
        session,
        workspace_id=participant.workspace_id,
        workshop_id=participant.workshop_id,
        kind="pain_point.created",
        payload={"category": point.category},
    )
    return ok(PainPointOut.model_validate(point), status_code=201)


@router.get("/pain-points/mine")
def my_pain_points(  # type: ignore[no-untyped-def]
    participant: CurrentParticipant, session: SessionDep, page: PageDep
):
    points = session.scalars(
        page.apply(
            select(PainPoint).where(PainPoint.participant_id == participant.id),
            PainPoint,
            session,
        )
    ).all()
    return ok([PainPointOut.model_validate(p) for p in points])


@router.get("/session/document")
def session_document(  # type: ignore[no-untyped-def]
    participant: CurrentParticipant,
    session: SessionDep,
    ordinal: int | None = Query(None, ge=1),
):
    """The currently enabled document for this participant's workshop.

    "Next" in the participant UI is simply: a later enabled version exists.
    """
    version = session.scalar(
        select(WorkshopVersion)
        .where(
            WorkshopVersion.workshop_id == participant.workshop_id,
            WorkshopVersion.enabled_at.is_not(None),
        )
        .order_by(WorkshopVersion.ordinal.desc())
        .limit(1)
    )
    if version is None:
        raise NotFound("The facilitator has not published anything yet")

    # "Next" is simply: an enabled version later than the one you are looking at.
    current = ordinal if ordinal is not None else version.ordinal
    return ok(
        {
            "html": version.html,
            "ordinal": version.ordinal,
            "kind": version.kind,
            "has_next": version.ordinal > current,
        }
    )


@router.get("/session/content-url")
def session_content_url(  # type: ignore[no-untyped-def]
    participant: CurrentParticipant,
    session: SessionDep,
    ordinal: int | None = Query(None, ge=1),
):
    """The live document as a content-host URL, plus whether a later one exists.

    Participants never receive raw HTML: the document is rendered from the
    content host, on its own origin, exactly as it is for facilitators.
    """
    from app.config import get_settings
    from app.services.content_tokens import DEFAULT_TTL_SECONDS, sign_content_token

    version = session.scalar(
        select(WorkshopVersion)
        .where(
            WorkshopVersion.workshop_id == participant.workshop_id,
            WorkshopVersion.enabled_at.is_not(None),
        )
        .order_by(WorkshopVersion.ordinal.desc())
        .limit(1)
    )
    if version is None:
        raise NotFound("The facilitator has not published anything yet")

    current = ordinal if ordinal is not None else version.ordinal
    origin = get_settings().content_origin.rstrip("/")
    token = sign_content_token(str(version.id))
    return ok(
        {
            "url": f"{origin}/v/{version.id}?token={token}",
            "expires_in": DEFAULT_TTL_SECONDS,
            "ordinal": version.ordinal,
            "kind": version.kind,
            "has_next": version.ordinal > current,
        }
    )
