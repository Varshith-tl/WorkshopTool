"""Data model — Technical PRD §5.

Every tenant-owned table carries a non-nullable, indexed workspace_id with
ON DELETE CASCADE. That is not a convention here; tests/integration/test_tenancy_guard.py
is what enforces it at the API boundary.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    """When the row was written, to the microsecond.

    Both defaults on purpose. `server_default` covers anything inserted outside
    the app; the Python default is what ORM inserts actually use, and it is the
    one that carries microseconds. CURRENT_TIMESTAMP is second-resolution, which
    makes cursor paging impossible to order — forty contributions in the same
    second are indistinguishable, and on SQLite the bind and the stored value do
    not even compare equal.
    """
    return mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = _created_at()

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class User(Base):
    """Tilicho staff. Participants are a separate principal type — see Participant."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    created_at: Mapped[datetime] = _created_at()


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(32))  # admin | facilitator

    workspace: Mapped[Workspace] = relationship(back_populates="memberships")


class Workshop(Base):
    __tablename__ = "workshops"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    join_code: Mapped[str] = mapped_column(String(6), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="draft")  # draft | live | closed
    # new = starts from nothing; connected = builds on earlier workshops.
    origin: Mapped[str] = mapped_column(String(16), default="new")
    # The one question setup asks before any research runs.
    research_focus: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Who decides whether attendees get in: the schedule, or the organizer.
    # Named as the spec names them — §4.1.
    #   scheduled — open during the slot, shut outside it (the default)
    #   enabled   — the organizer forced it open, clock ignored
    #   disabled  — the organizer forced it shut, clock ignored
    # No end date on an override. It stays until someone changes it, because
    # an override that silently expires is worse than one that does not.
    admission: Mapped[str] = mapped_column(
        String(16), default="scheduled", server_default="scheduled"
    )
    access_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Which document the room is looking at. Stored, not inferred: "the enabled
    # version with the highest ordinal" cannot express going back, so enabling
    # an earlier version reported success and moved nobody.
    #
    # use_alter because workshop_versions points back at workshops — Postgres
    # has to create one table before the other, so this FK is added afterwards.
    live_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "workshop_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_workshops_live_version",
        ),
        nullable=True,
    )
    # Stage two: the grouped pain points and their economics. Kept apart from
    # the presentation so that publishing it does not drag the room into it,
    # and so that someone joining late still lands on the workshop itself.
    analysis_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "workshop_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_workshops_analysis_version",
        ),
        nullable=True,
    )
    # Whether the room may move to stage two yet. The organizer walks in first;
    # `allowed` is them saying the room can follow.
    stage_gate: Mapped[str] = mapped_column(
        String(16), default="locked", server_default="locked"
    )
    created_at: Mapped[datetime] = _created_at()

    @property
    def scheduled_ends_at(self) -> datetime | None:
        """The organizer gives a start and a length; the end is arithmetic."""
        if self.scheduled_at is None or self.duration_minutes is None:
            return None
        return _utc(self.scheduled_at) + timedelta(minutes=self.duration_minutes)

    def why_closed(self, now: datetime | None = None) -> str | None:
        """Why the room is shut, or None when it is open.

        The reason is returned rather than inferred by the caller because the
        one departure from the spec's §4.3 lives here: `enabled` does NOT open
        a workshop that was never launched. That precondition is right — an
        unlaunched workshop has nothing published, and a room that arrives to
        an empty document is worse than a room that cannot arrive — but a rule
        that silently disagrees with the switch the organizer just pressed is
        indistinguishable from a bug. So it says so.

        Named `why_closed` rather than `closed_reason`: Pydantic's
        `from_attributes` reads a same-named attribute off the model, and would
        serialise the bound method instead of calling it. `open_to_attendees`
        was renamed for exactly this once already.
        """
        if self.status != "live":
            return "not_launched"
        if self.admission == "enabled":
            return None
        if self.admission == "disabled":
            return "disabled_by_organizer"

        starts, ends = self.scheduled_at, self.scheduled_ends_at
        if starts is None or ends is None:
            # "Nobody set a window" is not the same as "the window is empty".
            return None
        moment = now or datetime.now(UTC)
        if moment < _utc(starts):
            return "before_the_window"
        # Exclusive at the end, per §4.3: the last instant of a slot belongs to
        # whatever comes next, not to two slots at once.
        if moment >= ends:
            return "after_the_window"
        return None

    def is_open_to_attendees(self, now: datetime | None = None) -> bool:
        """Can an attendee get in right now?"""
        return self.why_closed(now) is None


def _utc(value: datetime) -> datetime:
    """SQLite hands back naive datetimes; Postgres does not. Treat naive as UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class WorkshopVersion(Base):
    """Immutable. Editing produces a new row — see Technical PRD §8.

    There is deliberately no update path. The API returns 405 for PATCH.
    """

    __tablename__ = "workshop_versions"
    __table_args__ = (UniqueConstraint("workshop_id", "ordinal"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32), default="primary")  # primary | executive
    html: Mapped[str] = mapped_column(Text)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = _created_at()


class Participant(Base):
    """Email is self-asserted and NOT a security boundary — Technical PRD §4.1."""

    __tablename__ = "participants"
    __table_args__ = (UniqueConstraint("workshop_id", "email"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PainPoint(Base):
    __tablename__ = "pain_points"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    # Null when the facilitator wrote it down on the room's behalf — somebody
    # said it out loud and never typed it. Such a contribution belongs in the
    # backlog but is nobody's voice, and voices are what the economics
    # multiply by.
    participant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True, nullable=True
    )
    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(16))  # pre_gate | floating | facilitator
    # Which theme this ended up in. Null until the room's contributions are
    # grouped, and re-pointed if they are grouped again.
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = _created_at()


class Job(Base):
    """Agent work. Rows are the observability surface — Technical PRD §6.2.

    Nothing writes to this yet beyond the stub runner; it exists so the agent
    seam is real before the agents are.
    """

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = _created_at()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Event(Base):
    """Append-only realtime log — Technical PRD §7.

    `seq` is the cursor clients resume from. NOTIFY carries only this number;
    the payload is read from the row, so the 8000-byte notify cap never binds.
    """

    __tablename__ = "events"

    # `seq` IS the identity: events are append-only and clients resume from it.
    # A separate UUID would be a second key nobody reads.
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = _created_at()


class Poll(Base):
    __tablename__ = "polls"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    # draft -> open -> revealed. Results stay hidden until revealed so the first
    # answer does not anchor the room.
    status: Mapped[str] = mapped_column(String(16), default="draft")
    created_at: Mapped[datetime] = _created_at()

    options: Mapped[list["PollOption"]] = relationship(
        back_populates="poll", cascade="all, delete-orphan", order_by="PollOption.position"
    )


class PollOption(Base):
    __tablename__ = "poll_options"

    id: Mapped[uuid.UUID] = _pk()
    poll_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("polls.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(300))
    position: Mapped[int] = mapped_column(Integer, default=0)

    poll: Mapped[Poll] = relationship(back_populates="options")


class PollVote(Base):
    __tablename__ = "poll_votes"
    __table_args__ = (UniqueConstraint("poll_id", "participant_id"),)

    id: Mapped[uuid.UUID] = _pk()
    poll_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("polls.id", ondelete="CASCADE"), index=True
    )
    option_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("poll_options.id", ondelete="CASCADE"), index=True
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = _created_at()


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    # Null when the facilitator asked it themselves — putting a question to the
    # room is a thing they do, and it reads the same to everyone else.
    participant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True, nullable=True
    )
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|answered|dismissed
    created_at: Mapped[datetime] = _created_at()


class Exercise(Base):
    """A guided Google AI exercise — Technical PRD §10.

    The platform never proxies a prompt. It holds the task, the deep link into
    Google's own surface, and the participant's reflection.
    """

    __tablename__ = "exercises"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    instructions: Mapped[str] = mapped_column(Text)
    surface: Mapped[str] = mapped_column(String(32))  # gemini | ai_studio | notebooklm
    deep_link: Mapped[str] = mapped_column(String(1000))
    suggested_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created_at()


class ExerciseSubmission(Base):
    """A participant's reflection. One per participant per exercise — re-submitting edits it."""

    __tablename__ = "exercise_submissions"
    __table_args__ = (UniqueConstraint("exercise_id", "participant_id"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), index=True
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), index=True
    )
    what_i_tried: Mapped[str] = mapped_column(Text)
    what_i_noticed: Mapped[str] = mapped_column(Text)
    where_it_applies: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = _created_at()


class Opportunity(Base):
    __tablename__ = "opportunities"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Populated by the clustering agent when it exists; null until then.
    cluster_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    # How many distinct people raised it. Every figure in the economics is
    # multiplied by this, so it is stored rather than recounted.
    voices: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = _created_at()

    economics: Mapped["EconomicsModel | None"] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan", uselist=False
    )


class EconomicsModel(Base):
    """The assumptions behind one opportunity's numbers — Technical PRD §12.

    Only the inputs are stored. Every figure a CXO reads is derived from these
    at read time by services/economics.py, so a number can never disagree with
    the assumption it was supposedly calculated from.
    """

    __tablename__ = "economics_models"
    __table_args__ = (UniqueConstraint("opportunity_id"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), index=True
    )
    people_affected: Mapped[int] = mapped_column(Integer)
    hours_each_per_week: Mapped[float] = mapped_column(Float)
    hourly_cost: Mapped[float] = mapped_column(Float)
    automation_potential: Mapped[float] = mapped_column(Float)
    build_cost: Mapped[float] = mapped_column(Float)
    run_cost_ratio: Mapped[float] = mapped_column(Float)
    #: ai when the model seeded it, facilitator once anyone has corrected it.
    source: Mapped[str] = mapped_column(String(16), default="ai")
    created_at: Mapped[datetime] = _created_at()

    opportunity: Mapped[Opportunity] = relationship(back_populates="economics")


class Score(Base):
    """One row per (opportunity, dimension, scorer).

    `source` is what makes a ranking explainable after the fact: ai pre-fill,
    the room, or a facilitator override.
    """

    __tablename__ = "scores"
    __table_args__ = (
        UniqueConstraint("opportunity_id", "dimension", "source", "participant_id"),
    )

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), index=True
    )
    dimension: Mapped[str] = mapped_column(String(32))
    value: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(16))  # ai | participant | facilitator
    participant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("participants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = _created_at()


class Invitation(Base):
    """Single-use, revocable, expiring. Only the hash is stored."""

    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[str] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _created_at()


class Document(Base):
    """A customer-supplied file. Its text is extracted without any AI involved."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    # Null means workspace-wide material; set means it belongs to one workshop's
    # setup, so a second session does not silently inherit the first one's files.
    workshop_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), nullable=True, index=True
    )
    filename: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(200))
    storage_key: Mapped[str] = mapped_column(String(1000))
    size_bytes: Mapped[int] = mapped_column(Integer)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = _created_at()


class ResearchRun(Base):
    """Immutable record of what the agent produced. Never mutated by edits."""

    __tablename__ = "research_runs"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    # Null means a workspace-level baseline that predates workshop-scoped research.
    workshop_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="succeeded")
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = _created_at()


class ResearchField(Base):
    """The effective value of one research field, with provenance.

    Authoritative for reads. `ResearchRun.output` keeps the AI's original answer
    so 'what did the AI actually say?' stays answerable after an edit.
    """

    __tablename__ = "research_fields"
    __table_args__ = (UniqueConstraint("run_id", "path"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(200))
    value: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(8), default="ai")  # ai | human
    edited_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkshopSource(Base):
    """Which earlier workshops a connected workshop builds on.

    Both sides carry workspace_id so the tenancy guard covers the join itself,
    not just the endpoints. Sources are same-workspace today; the column is here
    so a cross-workspace variant would not need a migration.
    """

    __tablename__ = "workshop_sources"
    __table_args__ = (UniqueConstraint("workshop_id", "source_workshop_id"),)

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    source_workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = _created_at()


class EditTurn(Base):
    """One turn of the chat edit loop: an instruction and the version it produced.

    The transcript is the history of how a workshop got its shape, and pairs with
    immutable versions — every turn is a rollback point.
    """

    __tablename__ = "edit_turns"

    id: Mapped[uuid.UUID] = _pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    workshop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshops.id", ondelete="CASCADE"), index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workshop_versions.id", ondelete="CASCADE"), index=True
    )
    resulting_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workshop_versions.id", ondelete="SET NULL"), nullable=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    instruction: Mapped[str] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = _created_at()
