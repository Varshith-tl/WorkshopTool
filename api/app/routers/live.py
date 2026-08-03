"""Live-session surfaces: the event feed, polls, and Q&A.

Facilitator routes are workspace-scoped and go through `_resolve_workshop`, so
they inherit the tenancy guard. Participant routes derive everything from the
signed cookie and never accept a workspace or workshop id from the client.
"""

import uuid

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.auth import CurrentParticipant, SessionDep, WorkspaceDep
from app.envelope import Conflict, NotFound, ValidationFailed, ok
from app.models import Poll, PollOption, PollVote, Question
from app.paging import PageDep
from app.realtime import get_bus
from app.routers.workspaces import _resolve_workshop
from app.schemas import (
    EventOut,
    PollCreate,
    PollOut,
    PollResultOut,
    QuestionCreate,
    QuestionOut,
    QuestionStatusUpdate,
    VoteRequest,
)

facilitator = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}")
participant = APIRouter(prefix="/api/v1")


# --- event feed -------------------------------------------------------------


@facilitator.get("/events")
def event_feed(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
    after: int = Query(0, ge=0),
):
    """Cursor-based catch-up feed. The SSE stream is a thin wrapper over this.

    Kept as plain JSON because it is what tests and reconnecting clients need —
    a stream you cannot replay is a stream you cannot trust.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    events = get_bus().read_since(session, workshop.id, after_id=after)
    cursor = events[-1].seq if events else after
    return ok({"events": [EventOut.model_validate(e) for e in events], "cursor": cursor})


# --- polls: facilitator -----------------------------------------------------


def _poll_payload(poll: Poll, *, with_votes: bool, session=None) -> dict:  # type: ignore[no-untyped-def]
    options: list[dict] = []
    for option in poll.options:
        entry = {"id": option.id, "label": option.label}
        if with_votes:
            entry["votes"] = session.scalar(
                select(func.count(PollVote.id)).where(PollVote.option_id == option.id)
            )
        options.append(entry)
    return {
        "id": poll.id,
        "question": poll.question,
        "status": poll.status,
        "created_at": poll.created_at,
        "options": options,
    }


@facilitator.post("/polls", status_code=201)
def create_poll(  # type: ignore[no-untyped-def]
    body: PollCreate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    poll = Poll(workspace_id=workspace.id, workshop_id=workshop.id, question=body.question)
    poll.options = [
        PollOption(label=label, position=index) for index, label in enumerate(body.options)
    ]
    session.add(poll)
    session.commit()
    return ok(PollOut.model_validate(poll), status_code=201)


@facilitator.get("/polls")
def list_polls(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep, page: PageDep
):
    """The most recent polls, oldest first within the page — as the room met them."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    polls = session.scalars(
        page.apply(select(Poll).where(Poll.workshop_id == workshop.id), Poll, session)
    ).all()
    return ok([_poll_payload(p, with_votes=True, session=session) for p in reversed(polls)])


def _resolve_poll(session, workspace, workshop_id: uuid.UUID, poll_id: uuid.UUID) -> Poll:  # type: ignore[no-untyped-def]
    workshop = _resolve_workshop(session, workspace, workshop_id)
    poll = session.scalar(
        select(Poll).where(Poll.id == poll_id, Poll.workshop_id == workshop.id)
    )
    if poll is None:
        raise NotFound("Poll not found")
    return poll


@facilitator.get("/polls/{poll_id}")
def get_poll(  # type: ignore[no-untyped-def]
    poll_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    poll = _resolve_poll(session, workspace, workshop_id, poll_id)
    return ok(_poll_payload(poll, with_votes=True, session=session))


@facilitator.post("/polls/{poll_id}/launch")
def launch_poll(  # type: ignore[no-untyped-def]
    poll_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    poll = _resolve_poll(session, workspace, workshop_id, poll_id)
    poll.status = "open"
    session.commit()
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=poll.workshop_id,
        kind="poll.launched",
        payload={"poll_id": str(poll.id)},
    )
    return ok(PollOut.model_validate(poll))


@facilitator.post("/polls/{poll_id}/reveal")
def reveal_poll(  # type: ignore[no-untyped-def]
    poll_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    poll = _resolve_poll(session, workspace, workshop_id, poll_id)
    poll.status = "revealed"
    session.commit()
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=poll.workshop_id,
        kind="poll.revealed",
        payload={"poll_id": str(poll.id)},
    )
    return ok(PollResultOut.model_validate(_poll_payload(poll, with_votes=True, session=session)))


# --- polls: participant -----------------------------------------------------


@participant.get("/session/polls")
def session_polls(participant_: CurrentParticipant, session: SessionDep):  # type: ignore[no-untyped-def]
    """Open and revealed polls. Counts are withheld until the facilitator reveals."""
    polls = session.scalars(
        select(Poll)
        .where(Poll.workshop_id == participant_.workshop_id, Poll.status != "draft")
        .order_by(Poll.created_at)
    ).all()
    return ok(
        [_poll_payload(p, with_votes=p.status == "revealed", session=session) for p in polls]
    )


@participant.post("/polls/{poll_id}/vote")
def vote(  # type: ignore[no-untyped-def]
    poll_id: uuid.UUID,
    body: VoteRequest,
    participant_: CurrentParticipant,
    session: SessionDep,
):
    poll = session.scalar(
        select(Poll).where(Poll.id == poll_id, Poll.workshop_id == participant_.workshop_id)
    )
    if poll is None:
        raise NotFound("Poll not found")
    if poll.status != "open":
        raise Conflict("poll_not_open", "This poll is not accepting votes")

    option = session.scalar(
        select(PollOption).where(PollOption.id == body.option_id, PollOption.poll_id == poll.id)
    )
    if option is None:
        raise ValidationFailed("That option does not belong to this poll")

    existing = session.scalar(
        select(PollVote).where(
            PollVote.poll_id == poll.id, PollVote.participant_id == participant_.id
        )
    )
    if existing is not None:
        existing.option_id = option.id
    else:
        session.add(
            PollVote(poll_id=poll.id, option_id=option.id, participant_id=participant_.id)
        )
    session.commit()

    get_bus().publish(
        session,
        workspace_id=participant_.workspace_id,
        workshop_id=poll.workshop_id,
        kind="poll.voted",
        payload={"poll_id": str(poll.id)},
    )
    return ok({"poll_id": poll.id, "option_id": option.id})


# --- questions --------------------------------------------------------------


@participant.post("/questions", status_code=201)
def ask_question(  # type: ignore[no-untyped-def]
    body: QuestionCreate, participant_: CurrentParticipant, session: SessionDep
):
    question = Question(
        workspace_id=participant_.workspace_id,
        workshop_id=participant_.workshop_id,
        participant_id=participant_.id,
        text=body.text,
    )
    session.add(question)
    session.commit()
    get_bus().publish(
        session,
        workspace_id=participant_.workspace_id,
        workshop_id=participant_.workshop_id,
        kind="question.asked",
        payload={"question_id": str(question.id)},
    )
    return ok(QuestionOut.model_validate(question), status_code=201)


@facilitator.post("/questions", status_code=201)
def facilitator_asks(  # type: ignore[no-untyped-def]
    body: QuestionCreate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    """The organizer putting a question to the room — spec §2.1.

    No participant against it: it reads to everyone else exactly like any
    other question, and it is nobody's seat.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    question = Question(
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        participant_id=None,
        text=body.text,
    )
    session.add(question)
    session.commit()
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        kind="question.asked",
        payload={"question_id": str(question.id)},
    )
    return ok(QuestionOut.model_validate(question), status_code=201)


@participant.get("/session/questions")
def session_questions(  # type: ignore[no-untyped-def]
    participant_: CurrentParticipant, session: SessionDep, page: PageDep
):
    """What the room has asked, oldest first.

    Q&A was write-only for attendees: you could ask and never see it land, so
    the same question arrived four times. Dismissed questions are withheld —
    the facilitator ruled them out, and showing them anyway would make
    dismissing one mean nothing. They stay on the facilitator's own list.
    """
    questions = session.scalars(
        page.apply_oldest_first(
            select(Question).where(
                Question.workshop_id == participant_.workshop_id,
                Question.status != "dismissed",
            ),
            Question,
            session,
        )
    ).all()
    return ok([QuestionOut.model_validate(q) for q in questions])


@facilitator.get("/questions")
def list_questions(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep, page: PageDep
):
    """Every question, in the order it was asked.

    First submitted, first served — the one list in the product that is not
    newest-first, because a queue answered from the back is not a queue.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    questions = session.scalars(
        page.apply_oldest_first(
            select(Question).where(Question.workshop_id == workshop.id), Question, session
        )
    ).all()
    return ok([QuestionOut.model_validate(q) for q in questions])


@facilitator.post("/questions/{question_id}/status")
def set_question_status(  # type: ignore[no-untyped-def]
    question_id: uuid.UUID,
    body: QuestionStatusUpdate,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    question = session.scalar(
        select(Question).where(
            Question.id == question_id, Question.workshop_id == workshop.id
        )
    )
    if question is None:
        raise NotFound("Question not found")
    question.status = body.status
    session.commit()
    # Every phone in the room is showing this question. Triaging it on the
    # laptop has to reach them, or the queue is only correct where you are
    # standing. One event kind for both outcomes — the room re-reads the list
    # either way, and a dismissed question leaves it entirely.
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        kind="question.answered",
        payload={"question_id": str(question.id), "status": question.status},
    )
    return ok(QuestionOut.model_validate(question))
