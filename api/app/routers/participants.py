"""The participant path — join by code, then contribute.

Participants never see a workspace id and never send one. Everything is derived
from the workshop their signed cookie is scoped to.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.auth import CurrentParticipant, SessionDep, issue_participant_cookie
from app.envelope import Conflict, NotFound, ok
from app.models import PainPoint, Participant, Workshop, WorkshopVersion
from app.paging import PageDep
from app.realtime import get_bus
from app.schemas import JoinRequest, PainPointCreate, PainPointOut, ParticipantOut
from app.services.versions import analysis_version, live_version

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


Stage = Literal["presentation", "analysis"]
# Annotated rather than a Query() default, so it is not a call in a default arg.
StageParam = Annotated[Stage, Query(description="Which part of the workshop.")]


def _stage_document(  # type: ignore[no-untyped-def]
    session, participant: Participant, stage: Stage
) -> tuple[WorkshopVersion, bool]:
    """The document for one stage, and whether there is a stage after it.

    Named by the workshop rather than inferred from the highest enabled
    ordinal. Inferring it meant three things went wrong at once: enabling an
    earlier version could not take the room back, publishing the analysis
    dragged everyone into it, and anyone joining afterwards landed in the
    analysis without ever seeing the workshop.
    """
    workshop = session.get(Workshop, participant.workshop_id)
    if workshop is None:
        raise NotFound("The facilitator has not published anything yet")

    analysis = analysis_version(session, workshop)
    allowed = workshop.stage_gate == "allowed" and analysis is not None

    if stage == "analysis":
        if not allowed:
            raise Conflict("stage_locked", "The facilitator has not opened this part yet")
        return analysis, False  # type: ignore[return-value]

    presentation = live_version(session, workshop)
    if presentation is None:
        raise NotFound("The facilitator has not published anything yet")
    return presentation, allowed


@router.get("/session/document")
def session_document(  # type: ignore[no-untyped-def]
    participant: CurrentParticipant,
    session: SessionDep,
    stage: StageParam = "presentation",
):
    """The document for the stage this participant is on."""
    version, has_next = _stage_document(session, participant, stage)
    return ok(
        {
            "html": version.html,
            "ordinal": version.ordinal,
            "kind": version.kind,
            "has_next": has_next,
        }
    )


@router.get("/session/content-url")
def session_content_url(  # type: ignore[no-untyped-def]
    participant: CurrentParticipant,
    session: SessionDep,
    stage: StageParam = "presentation",
):
    """The document as a content-host URL, plus whether the room may move on.

    Participants never receive raw HTML: the document is rendered from the
    content host, on its own origin, exactly as it is for facilitators.
    """
    from app.config import get_settings
    from app.services.content_tokens import DEFAULT_TTL_SECONDS, sign_content_token

    version, has_next = _stage_document(session, participant, stage)
    origin = get_settings().content_origin.rstrip("/")
    token = sign_content_token(str(version.id))
    return ok(
        {
            "url": f"{origin}/v/{version.id}?token={token}",
            "expires_in": DEFAULT_TTL_SECONDS,
            "ordinal": version.ordinal,
            "kind": version.kind,
            "has_next": has_next,
        }
    )
