"""Google AI Lab (Phase 4) and collaborative prioritization (Phase 6).

The lab holds exercises, deep links into Google's own surfaces, and participant
reflections. It never proxies a prompt — see Technical PRD §10 for why that is
an architectural decision rather than a gap.
"""

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.auth import CurrentParticipant, SessionDep, WorkspaceDep
from app.envelope import Conflict, NotFound, ok
from app.models import (
    Exercise,
    ExerciseSubmission,
    Opportunity,
    PainPoint,
    Participant,
    Score,
)
from app.paging import MAX_LIMIT, PageDep
from app.realtime import get_bus
from app.routers.workspaces import _resolve_workshop
from app.schemas import (
    DIMENSIONS,
    AssumptionsUpdate,
    ExerciseCreate,
    ExerciseOut,
    OpportunityCreate,
    ReflectionCreate,
    ReflectionOut,
    ScoreSubmission,
)
from app.services.economics import with_overrides
from app.services.opportunities import (
    assumptions_of,
    economics_payload,
    explainer_for,
    ranking_for,
)

facilitator = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/workshops/{workshop_id}")
participant = APIRouter(prefix="/api/v1")


# --- exercises: facilitator -------------------------------------------------


@facilitator.post("/exercises", status_code=201)
def create_exercise(  # type: ignore[no-untyped-def]
    body: ExerciseCreate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    count = session.scalar(
        select(func.count(Exercise.id)).where(Exercise.workshop_id == workshop.id)
    )
    exercise = Exercise(
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        position=count or 0,
        **body.model_dump(),
    )
    session.add(exercise)
    session.commit()
    return ok(ExerciseOut.model_validate(exercise), status_code=201)


@facilitator.get("/exercises")
def list_exercises(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep, page: PageDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    rows = session.scalars(
        select(Exercise).where(Exercise.workshop_id == workshop.id).order_by(Exercise.position)
    ).all()
    return ok([ExerciseOut.model_validate(e) for e in rows])


@facilitator.get("/exercises/progress")
def exercise_progress(workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep):  # type: ignore[no-untyped-def]
    """Who has finished what — the facilitator's cue to move the room on."""
    workshop = _resolve_workshop(session, workspace, workshop_id)
    participants = session.scalar(
        select(func.count(Participant.id)).where(Participant.workshop_id == workshop.id)
    )
    rows = session.scalars(
        select(Exercise).where(Exercise.workshop_id == workshop.id).order_by(Exercise.position)
    ).all()
    return ok(
        [
            {
                "exercise_id": exercise.id,
                "title": exercise.title,
                "is_active": exercise.is_active,
                "completed": session.scalar(
                    select(func.count(ExerciseSubmission.id)).where(
                        ExerciseSubmission.exercise_id == exercise.id
                    )
                ),
                "participants": participants or 0,
            }
            for exercise in rows
        ]
    )


def _resolve_exercise(session, workspace, workshop_id, exercise_id) -> Exercise:  # type: ignore[no-untyped-def]
    workshop = _resolve_workshop(session, workspace, workshop_id)
    exercise = session.scalar(
        select(Exercise).where(
            Exercise.id == exercise_id, Exercise.workshop_id == workshop.id
        )
    )
    if exercise is None:
        raise NotFound("Exercise not found")
    return exercise


@facilitator.put("/exercises/{exercise_id}")
def update_exercise(  # type: ignore[no-untyped-def]
    body: ExerciseCreate,
    exercise_id: uuid.UUID,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
):
    """Correct a lab with the room already in it — spec §6.5.

    An edit rather than a replacement, so the reflections people have already
    written stay attached. `ExerciseCreate` is reused deliberately: it carries
    the check that a deep link points at a Google surface, and an update route
    with a looser body would be the way around that check.
    """
    exercise = _resolve_exercise(session, workspace, workshop_id, exercise_id)
    for field, value in body.model_dump().items():
        setattr(exercise, field, value)
    session.commit()

    # People have the lab open on their phones. A silent change is one nobody
    # in the room ever sees.
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=exercise.workshop_id,
        kind="exercise.updated",
        payload={"exercise_id": str(exercise.id)},
    )
    return ok(ExerciseOut.model_validate(exercise))


@facilitator.post("/exercises/{exercise_id}/activate")
def activate_exercise(  # type: ignore[no-untyped-def]
    exercise_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    exercise = _resolve_exercise(session, workspace, workshop_id, exercise_id)
    exercise.is_active = True
    session.commit()
    get_bus().publish(
        session,
        workspace_id=workspace.id,
        workshop_id=exercise.workshop_id,
        kind="exercise.activated",
        payload={"exercise_id": str(exercise.id)},
    )
    return ok(ExerciseOut.model_validate(exercise))


@facilitator.post("/exercises/{exercise_id}/deactivate")
def deactivate_exercise(  # type: ignore[no-untyped-def]
    exercise_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    exercise = _resolve_exercise(session, workspace, workshop_id, exercise_id)
    exercise.is_active = False
    session.commit()
    return ok(ExerciseOut.model_validate(exercise))


@facilitator.get("/exercises/{exercise_id}/submissions")
def list_submissions(  # type: ignore[no-untyped-def]
    exercise_id: uuid.UUID, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    exercise = _resolve_exercise(session, workspace, workshop_id, exercise_id)
    rows = session.scalars(
        select(ExerciseSubmission)
        .where(ExerciseSubmission.exercise_id == exercise.id)
        .order_by(ExerciseSubmission.created_at)
    ).all()
    return ok([ReflectionOut.model_validate(r) for r in rows])


# --- exercises: participant -------------------------------------------------


@participant.get("/session/exercises")
def session_exercises(participant_: CurrentParticipant, session: SessionDep):  # type: ignore[no-untyped-def]
    rows = session.scalars(
        select(Exercise)
        .where(Exercise.workshop_id == participant_.workshop_id, Exercise.is_active.is_(True))
        .order_by(Exercise.position)
    ).all()
    return ok([ExerciseOut.model_validate(e) for e in rows])


@participant.post("/session/exercises/{exercise_id}/reflection", status_code=201)
def submit_reflection(  # type: ignore[no-untyped-def]
    exercise_id: uuid.UUID,
    body: ReflectionCreate,
    participant_: CurrentParticipant,
    session: SessionDep,
):
    exercise = session.scalar(
        select(Exercise).where(
            Exercise.id == exercise_id, Exercise.workshop_id == participant_.workshop_id
        )
    )
    if exercise is None:
        raise NotFound("Exercise not found")
    if not exercise.is_active:
        raise Conflict("exercise_not_active", "The facilitator has not started this exercise")

    submission = session.scalar(
        select(ExerciseSubmission).where(
            ExerciseSubmission.exercise_id == exercise.id,
            ExerciseSubmission.participant_id == participant_.id,
        )
    )
    if submission is None:
        submission = ExerciseSubmission(
            workspace_id=participant_.workspace_id,
            exercise_id=exercise.id,
            participant_id=participant_.id,
            **body.model_dump(),
        )
        session.add(submission)
    else:
        for field, value in body.model_dump().items():
            setattr(submission, field, value)
    session.commit()

    get_bus().publish(
        session,
        workspace_id=participant_.workspace_id,
        workshop_id=participant_.workshop_id,
        kind="exercise.completed",
        payload={"exercise_id": str(exercise.id)},
    )
    return ok(ReflectionOut.model_validate(submission), status_code=201)


# --- opportunities and scoring ---------------------------------------------


def _score_summary(session, opportunity: Opportunity) -> dict:  # type: ignore[no-untyped-def]
    """Facilitator overrides beat the room; the room beats the AI pre-fill.

    Averaging across sources would let one facilitator adjustment be diluted by
    thirty participants, which is the opposite of an override.
    """
    for source in ("facilitator", "participant", "ai"):
        rows = session.scalars(
            select(Score).where(
                Score.opportunity_id == opportunity.id, Score.source == source
            )
        ).all()
        if rows:
            average = sum(r.value for r in rows) / len(rows)
            participants = len({r.participant_id for r in rows if r.participant_id})
            return {
                "score": round(average, 2),
                "score_source": source,
                "participant_count": participants,
            }
    return {"score": None, "score_source": None, "participant_count": 0}


def _opportunity_payload(  # type: ignore[no-untyped-def]
    session, opportunity: Opportunity, *, with_submissions: bool = False
) -> dict:
    """One theme as the room sees it — Technical spec 8.2.

    Priority, importance and the explainer are derived here rather than stored,
    for the same reason the economics are: a stored score outlives the
    assumption it came from, and then contradicts the figure beside it.

    `member_submissions` is the traceability the spec requires — without it a
    grouping cannot be disputed in the room and a proposal built on it cannot
    be defended. It rides on the detail route only; the list is read forty
    themes at a time on a projector.
    """
    contributions = session.scalars(
        select(PainPoint)
        .where(PainPoint.opportunity_id == opportunity.id)
        .order_by(PainPoint.created_at)
    ).all()
    ranking = ranking_for(opportunity)

    payload = {
        "id": opportunity.id,
        "title": opportunity.title,
        "summary": opportunity.summary,
        "voices": opportunity.voices,
        "contribution_count": len(contributions),
        "economics": economics_payload(opportunity),
        # None rather than 0 when there is nothing to score. Zero reads as
        # "we looked at this and it is worthless".
        "priority_score": ranking.priority if ranking else None,
        "importance_score": ranking.importance if ranking else None,
        "explainer": explainer_for(opportunity),
        "created_at": opportunity.created_at,
        **_score_summary(session, opportunity),
    }
    if with_submissions:
        payload["member_submissions"] = [
            {
                "id": point.id,
                "text": point.text,
                "category": point.category,
                "created_at": point.created_at,
            }
            for point in contributions
        ]
    return payload


@facilitator.put("/opportunities/{opportunity_id}/economics")
def correct_economics(  # type: ignore[no-untyped-def]
    body: AssumptionsUpdate,
    opportunity_id: uuid.UUID,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
):
    """The facilitator arguing with a number in front of the room.

    Only what they changed is applied — a body with one field in it means one
    assumption moved, not that the rest reverted to a default.
    """
    opportunity = _resolve_opportunity(session, workspace, workshop_id, opportunity_id)
    stored = opportunity.economics
    if stored is None:
        raise NotFound("This opportunity has no economics yet")

    corrected = with_overrides(
        assumptions_of(stored), **body.model_dump(exclude_none=True)
    )
    stored.people_affected = corrected.people_affected
    stored.hours_each_per_week = corrected.hours_each_per_week
    stored.hourly_cost = corrected.hourly_cost
    stored.automation_potential = corrected.automation_potential
    stored.build_cost = corrected.build_cost
    stored.run_cost_ratio = corrected.run_cost_ratio
    # Once a person has touched it, it is theirs — the proposal has to be able
    # to say which figures were the model's and which were the room's.
    stored.source = "facilitator"
    session.commit()
    return ok(_opportunity_payload(session, opportunity))


@facilitator.post("/opportunities", status_code=201)
def create_opportunity(  # type: ignore[no-untyped-def]
    body: OpportunityCreate, workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep
):
    workshop = _resolve_workshop(session, workspace, workshop_id)
    opportunity = Opportunity(
        workspace_id=workspace.id,
        workshop_id=workshop.id,
        title=body.title,
        summary=body.summary,
    )
    session.add(opportunity)
    session.commit()
    return ok(_opportunity_payload(session, opportunity), status_code=201)


@facilitator.get("/opportunities")
def list_opportunities(  # type: ignore[no-untyped-def]
    workshop_id: uuid.UUID, workspace: WorkspaceDep, session: SessionDep, page: PageDep
):
    """The backlog, best first.

    A ranked list cannot use the time cursor — the order is by score, and the
    caller's "oldest row I have" says nothing about where to resume. So this one
    caps rather than pages: the ranking is computed over at most MAX_LIMIT rows
    and the best `limit` of those are returned.

    A workshop with more than 200 opportunities does not need a second page; it
    needs the clustering agent to have done its job. If that stops being true,
    the fix is ranking in SQL, not a cursor.
    """
    workshop = _resolve_workshop(session, workspace, workshop_id)
    rows = session.scalars(
        select(Opportunity)
        .where(Opportunity.workshop_id == workshop.id)
        .order_by(Opportunity.created_at.desc())
        .limit(MAX_LIMIT)
    ).all()
    payloads = [_opportunity_payload(session, o) for o in rows]
    # Scored by the room first, best first — a room that has scored has said
    # something no model knows. Below that, priority: what matters, tempered by
    # what could actually be built. Voices break the tie, and alphabetical
    # order says nothing about anything.
    payloads.sort(
        key=lambda p: (
            p["score"] is None,
            -(p["score"] or 0),
            -(p["priority_score"] or 0),
            -p["voices"],
            p["title"],
        )
    )
    return ok(payloads[: page.limit])


def _resolve_opportunity(session, workspace, workshop_id, opportunity_id) -> Opportunity:  # type: ignore[no-untyped-def]
    workshop = _resolve_workshop(session, workspace, workshop_id)
    opportunity = session.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id, Opportunity.workshop_id == workshop.id
        )
    )
    if opportunity is None:
        raise NotFound("Opportunity not found")
    return opportunity


@facilitator.get("/opportunities/{opportunity_id}")
def get_opportunity(  # type: ignore[no-untyped-def]
    opportunity_id: uuid.UUID,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
):
    opportunity = _resolve_opportunity(session, workspace, workshop_id, opportunity_id)
    return ok(_opportunity_payload(session, opportunity, with_submissions=True))


def _replace_scores(  # type: ignore[no-untyped-def]
    session,
    opportunity: Opportunity,
    scores: dict[str, int],
    source: str,
    participant_id: uuid.UUID | None,
) -> None:
    existing = session.scalars(
        select(Score).where(
            Score.opportunity_id == opportunity.id,
            Score.source == source,
            Score.participant_id == participant_id,
        )
    ).all()
    by_dimension = {row.dimension: row for row in existing}
    for dimension in DIMENSIONS:
        value = scores[dimension]
        row = by_dimension.get(dimension)
        if row is None:
            session.add(
                Score(
                    workspace_id=opportunity.workspace_id,
                    opportunity_id=opportunity.id,
                    dimension=dimension,
                    value=value,
                    source=source,
                    participant_id=participant_id,
                )
            )
        else:
            row.value = value
    session.commit()


@facilitator.post("/opportunities/{opportunity_id}/scores")
def facilitator_score(  # type: ignore[no-untyped-def]
    opportunity_id: uuid.UUID,
    body: ScoreSubmission,
    workshop_id: uuid.UUID,
    workspace: WorkspaceDep,
    session: SessionDep,
):
    opportunity = _resolve_opportunity(session, workspace, workshop_id, opportunity_id)
    _replace_scores(session, opportunity, body.scores, "facilitator", None)
    return ok(_opportunity_payload(session, opportunity))


@participant.get("/session/opportunities")
def session_opportunities(participant_: CurrentParticipant, session: SessionDep):  # type: ignore[no-untyped-def]
    rows = session.scalars(
        select(Opportunity).where(Opportunity.workshop_id == participant_.workshop_id)
    ).all()
    return ok([{"id": o.id, "title": o.title, "summary": o.summary} for o in rows])


@participant.post("/session/opportunities/{opportunity_id}/scores")
def participant_score(  # type: ignore[no-untyped-def]
    opportunity_id: uuid.UUID,
    body: ScoreSubmission,
    participant_: CurrentParticipant,
    session: SessionDep,
):
    opportunity = session.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.workshop_id == participant_.workshop_id,
        )
    )
    if opportunity is None:
        raise NotFound("Opportunity not found")
    _replace_scores(session, opportunity, body.scores, "participant", participant_.id)
    get_bus().publish(
        session,
        workspace_id=participant_.workspace_id,
        workshop_id=participant_.workshop_id,
        kind="opportunity.scored",
        payload={"opportunity_id": str(opportunity.id)},
    )
    return ok({"opportunity_id": opportunity.id})
