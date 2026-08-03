"""Rules that belong to a workshop version, wherever it was created from.

There are three ways a version comes into being — the generate job, the edit
job, and the hand-written POST — and a rule enforced in only two of them is a
rule that will be missing from the third.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Workshop, WorkshopVersion


def make_live(session: Session, version: WorkshopVersion) -> WorkshopVersion:
    """Put this version in front of the room, in the stage it belongs to.

    `enabled_at` records that a version was published at some point; it does not
    say which one the room is on. Inferring that from the highest enabled
    ordinal made going back impossible — the organizer enabled the earlier
    version, got a 200, and the room stayed where it was.

    The version's `kind` decides the stage: a presentation replaces the
    presentation, an analysis replaces the analysis. Without that, publishing
    stage two would drag the whole room out of stage one at once, and anyone
    joining afterwards would never see the workshop at all.
    """
    if version.enabled_at is None:
        version.enabled_at = datetime.now(UTC)
    workshop = session.get(Workshop, version.workshop_id)
    if workshop is not None:
        if version.kind == "executive":
            workshop.analysis_version_id = version.id
        else:
            workshop.live_version_id = version.id
    return version


def live_version(session: Session, workshop: Workshop) -> WorkshopVersion | None:
    """The presentation the room is looking at — stage one."""
    if workshop.live_version_id is None:
        return None
    return session.get(WorkshopVersion, workshop.live_version_id)


def analysis_version(session: Session, workshop: Workshop) -> WorkshopVersion | None:
    """The grouped pain points and their economics — stage two, if it exists."""
    if workshop.analysis_version_id is None:
        return None
    return session.get(WorkshopVersion, workshop.analysis_version_id)


def publish_if_first(session: Session, version: WorkshopVersion) -> WorkshopVersion:
    """Publish a version if it is the only one this workshop has.

    A workshop could otherwise be launched, open, and telling the organizer
    "attendees can join" while every attendee got "the facilitator has not
    published anything yet" — because generating an experience made a version
    and nothing enabled it.

    With one version there is nothing to choose between. Later versions are
    left unpublished on purpose: an edit made during a live session must not
    swap the document out from under the room.
    """
    others = session.scalar(
        select(func.count(WorkshopVersion.id)).where(
            WorkshopVersion.workshop_id == version.workshop_id,
            WorkshopVersion.id != version.id,
        )
    )
    if not others:
        make_live(session, version)
    return version
