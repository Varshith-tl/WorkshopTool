"""Rules that belong to a workshop version, wherever it was created from.

There are three ways a version comes into being — the generate job, the edit
job, and the hand-written POST — and a rule enforced in only two of them is a
rule that will be missing from the third.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import WorkshopVersion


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
        version.enabled_at = datetime.now(UTC)
    return version
