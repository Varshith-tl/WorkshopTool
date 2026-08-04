"""Pydantic v2 request/response models.

These are the single source of truth for the OpenAPI schema, which in turn
generates the frontend's TypeScript types via `npm run gen:api`.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


def _stripped(value: object) -> object:
    """Strip before anything else looks at it.

    `min_length=1` counts characters, not content, so every free-text field
    accepted a string of spaces. That is not cosmetic: a whitespace
    contribution becomes a row in the backlog, gets grouped, counts towards a
    theme's total and can end up as the theme's own title. Stripping first
    means the length check measures the thing a person actually typed.

    It also collapses "  invoice matching  " and "invoice matching" into one
    string, so the same contribution submitted twice does not group as two.
    """
    return value.strip() if isinstance(value, str) else value


#: Free text that has to contain something. Use this rather than `str` for
#: anything a person types.
Text = Annotated[str, BeforeValidator(_stripped)]

PainPointCategory = Literal[
    "pain_point",
    "manual_process",
    "repetitive_work",
    "department_challenge",
    "ai_opportunity",
]

VersionKind = Literal["primary", "executive"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WorkspaceCreate(BaseModel):
    name: Text = Field(min_length=1, max_length=200)


class WorkspaceOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    status: str
    created_at: datetime


WorkshopOrigin = Literal["new", "connected"]
# Who decides whether attendees get in — the schedule, or the organizer.
# Spec §4.1 names these SCHEDULED / ENABLED / DISABLED.
Admission = Literal["scheduled", "enabled", "disabled"]


class WorkshopCreate(BaseModel):
    title: Text = Field(min_length=1, max_length=300)
    scheduled_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=600)
    origin: WorkshopOrigin = "new"
    # Capped: beyond a handful, "builds on" stops meaning anything and the
    # research prompt stops fitting.
    source_workshop_ids: list[uuid.UUID] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def _origin_matches_sources(self) -> "WorkshopCreate":
        if self.origin == "connected" and not self.source_workshop_ids:
            raise ValueError("a connected workshop must name at least one source workshop")
        if self.origin == "new" and self.source_workshop_ids:
            raise ValueError("a new workshop cannot have source workshops")
        # Dedupe while preserving the order they were chosen in.
        self.source_workshop_ids = list(dict.fromkeys(self.source_workshop_ids))
        return self


class WorkshopSchedule(BaseModel):
    """Set, change or clear the slot. Both fields move together."""

    scheduled_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=600)

    @model_validator(mode="after")
    def _a_start_needs_a_length(self) -> "WorkshopSchedule":
        # A start with no duration has no end, so the window could never close
        # and "only during the slot" would quietly mean "forever after it".
        if (self.scheduled_at is None) != (self.duration_minutes is None):
            raise ValueError("give both a start time and a duration, or neither")
        return self


class AdmissionUpdate(BaseModel):
    admission: Admission


# Whether the room may move from the presentation to the analysis. The
# organizer walks in first; `allowed` is them saying the room can follow.
StageGate = Literal["locked", "allowed"]


class StageGateUpdate(BaseModel):
    gate: StageGate


class WorkshopOut(ORMModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    join_code: str
    status: str
    scheduled_at: datetime | None
    duration_minutes: int | None
    # Derived, not stored — a second stored field would be a second thing to
    # keep in step with the first.
    scheduled_ends_at: datetime | None = None
    admission: str
    # Why the room is shut, or null when it is open. Saves every caller
    # re-deriving it from a status, a slot and an override.
    closed_reason: str | None = None
    # Which version the room is on. `enabled_at` only records that a version was
    # published at some point — after a revert, several carry it.
    live_version_id: uuid.UUID | None = None
    # Stage two, and whether the room may reach it yet.
    analysis_version_id: uuid.UUID | None = None
    stage_gate: str = "locked"
    open_to_attendees: bool = False
    access_expires_at: datetime | None
    origin: str
    source_workshop_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime


class VersionCreate(BaseModel):
    html: str = Field(min_length=1)
    kind: VersionKind = "primary"


class VersionOut(ORMModel):
    id: uuid.UUID
    workshop_id: uuid.UUID
    ordinal: int
    kind: str
    enabled_at: datetime | None
    created_at: datetime


class JoinRequest(BaseModel):
    join_code: str = Field(min_length=6, max_length=6)
    name: Text = Field(min_length=1, max_length=200)
    email: EmailStr


class ParticipantOut(ORMModel):
    id: uuid.UUID
    workshop_id: uuid.UUID
    name: str
    email: str
    joined_at: datetime


class PainPointCreate(BaseModel):
    text: Text = Field(min_length=1, max_length=2000)
    category: PainPointCategory
    source: Literal["pre_gate", "floating"] = "floating"


class FacilitatorPainPoint(BaseModel):
    """Written down on the room's behalf. No `source` — the route decides it,
    because a client that could claim `pre_gate` could claim to be a person."""

    text: Text = Field(min_length=1, max_length=2000)
    category: PainPointCategory


class PainPointOut(ORMModel):
    id: uuid.UUID
    text: str
    category: str
    source: str
    # Which theme took it, once the room has been grouped. The traceability
    # the grouping contract requires — spec §8.2.
    opportunity_id: uuid.UUID | None = None
    created_at: datetime


# --- realtime ---------------------------------------------------------------


class EventOut(ORMModel):
    seq: int
    kind: str
    payload: dict
    created_at: datetime


class EventFeed(BaseModel):
    events: list[EventOut]
    cursor: int


# --- polls ------------------------------------------------------------------


class PollCreate(BaseModel):
    question: Text = Field(min_length=1, max_length=500)
    # Two options is the floor: a one-option poll is not a question.
    options: list[Text] = Field(min_length=2, max_length=8)

    @field_validator("options")
    @classmethod
    def _every_option_says_something(cls, value: list[str]) -> list[str]:
        # The list length is checked before this, so two options where one is
        # blank would otherwise pass as a one-option poll in disguise.
        if any(not option for option in value):
            raise ValueError("every option needs a label")
        return value


class PollOptionOut(ORMModel):
    id: uuid.UUID
    label: str


class PollOptionResult(PollOptionOut):
    votes: int


class PollOut(ORMModel):
    id: uuid.UUID
    question: str
    status: str
    created_at: datetime
    options: list[PollOptionOut]


class PollResultOut(ORMModel):
    id: uuid.UUID
    question: str
    status: str
    options: list[PollOptionResult]


class VoteRequest(BaseModel):
    option_id: uuid.UUID


# --- questions --------------------------------------------------------------

QuestionStatus = Literal["open", "answered", "dismissed"]


class QuestionCreate(BaseModel):
    text: Text = Field(min_length=1, max_length=1000)


class QuestionStatusUpdate(BaseModel):
    status: QuestionStatus


class QuestionOut(ORMModel):
    id: uuid.UUID
    text: str
    status: str
    created_at: datetime


# --- Google AI Lab ----------------------------------------------------------

LabSurface = Literal["gemini", "ai_studio", "notebooklm"]

# The lab links out to Google's own products. Anything else is a mistake, not a
# preference — Technical PRD §10.
ALLOWED_LAB_HOSTS = (
    "gemini.google.com",
    "aistudio.google.com",
    "notebooklm.google.com",
    "labs.google",
)


class ExerciseCreate(BaseModel):
    title: Text = Field(min_length=1, max_length=300)
    instructions: Text = Field(min_length=1)
    surface: LabSurface
    deep_link: Text = Field(min_length=1, max_length=1000)
    suggested_prompt: str | None = None

    @field_validator("deep_link")
    @classmethod
    def _must_be_a_google_surface(cls, value: str) -> str:
        host = urlparse(value).hostname or ""
        if host not in ALLOWED_LAB_HOSTS:
            raise ValueError(
                f"deep_link must point at a Google AI surface ({', '.join(ALLOWED_LAB_HOSTS)})"
            )
        return value


class ExerciseOut(ORMModel):
    id: uuid.UUID
    title: str
    instructions: str
    surface: str
    deep_link: str
    suggested_prompt: str | None
    is_active: bool
    created_at: datetime


class ReflectionCreate(BaseModel):
    what_i_tried: Text = Field(min_length=1, max_length=4000)
    what_i_noticed: Text = Field(min_length=1, max_length=4000)
    where_it_applies: str | None = Field(default=None, max_length=4000)


class ReflectionOut(ORMModel):
    id: uuid.UUID
    exercise_id: uuid.UUID
    what_i_tried: str
    what_i_noticed: str
    where_it_applies: str | None
    created_at: datetime


# --- prioritization ---------------------------------------------------------

DIMENSIONS = (
    "business_value",
    "strategic_alignment",
    "technical_feasibility",
    "organizational_readiness",
    "risk",
    "expected_impact",
)

Dimension = Literal[
    "business_value",
    "strategic_alignment",
    "technical_feasibility",
    "organizational_readiness",
    "risk",
    "expected_impact",
]


class AssumptionsUpdate(BaseModel):
    """A correction. Everything is optional — sending one field moves one number."""

    people_affected: int | None = Field(default=None, ge=0, le=100_000)
    hours_each_per_week: float | None = Field(default=None, ge=0, le=168)
    hourly_cost: float | None = Field(default=None, ge=0, le=100_000)
    automation_potential: float | None = Field(default=None, ge=0, le=1)
    build_cost: float | None = Field(default=None, ge=0, le=100_000_000)
    run_cost_ratio: float | None = Field(default=None, ge=0, le=10)


class OpportunityCreate(BaseModel):
    title: Text = Field(min_length=1, max_length=300)
    summary: str | None = None


class ScoreSubmission(BaseModel):
    """All six dimensions, 1-5. Partial scoring would make rankings incomparable."""

    scores: dict[Dimension, int]

    @field_validator("scores")
    @classmethod
    def _complete_and_in_range(cls, value: dict[str, int]) -> dict[str, int]:
        missing = set(DIMENSIONS) - set(value)
        if missing:
            raise ValueError(f"missing dimensions: {', '.join(sorted(missing))}")
        for dimension, score in value.items():
            if not 1 <= score <= 5:
                raise ValueError(f"{dimension} must be between 1 and 5, got {score}")
        return value


class OpportunityOut(ORMModel):
    id: uuid.UUID
    title: str
    summary: str | None
    score: float | None
    score_source: str | None
    participant_count: int
    created_at: datetime


# --- foundations ------------------------------------------------------------


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Literal["admin", "facilitator"] = "facilitator"


class InvitationOut(ORMModel):
    id: uuid.UUID
    email: str
    role: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class AcceptInvitation(BaseModel):
    token: str = Field(min_length=10)
    name: Text = Field(min_length=1, max_length=200)


class CloseWorkshop(BaseModel):
    # PRD 7.4 calls the post-session window configurable.
    access_days: int = Field(default=30, ge=0, le=365)


class DocumentOut(ORMModel):
    id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    extraction_status: str
    extracted_text: str | None
    created_at: datetime


class ResearchSeed(BaseModel):
    fields: dict[str, str] = Field(min_length=1)


class ResearchFieldUpdate(BaseModel):
    value: Text = Field(min_length=1)


class ResearchFieldOut(ORMModel):
    path: str
    value: str
    source: str
    edited_at: datetime | None


# --- editing and jobs -------------------------------------------------------


class EditRequest(BaseModel):
    version_id: uuid.UUID
    instruction: Text = Field(min_length=1, max_length=2000)

    @field_validator("instruction")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("instruction cannot be blank")
        return value.strip()


class EditTurnOut(ORMModel):
    id: uuid.UUID
    version_id: uuid.UUID
    resulting_version_id: uuid.UUID | None
    job_id: uuid.UUID | None
    instruction: str
    created_at: datetime


class JobOut(ORMModel):
    id: uuid.UUID
    kind: str
    status: str
    attempts: int
    result: dict | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


# --- guided setup -----------------------------------------------------------


class FocusUpdate(BaseModel):
    focus: Text = Field(min_length=1, max_length=4000)

    @field_validator("focus")
    @classmethod
    def _researchable(cls, value: str) -> str:
        """Spec §5 step 2 — a brief too thin to research is refused here rather
        than discovered after a full agent run."""
        from app.services.brief import TOO_VAGUE, is_researchable

        brief = value.strip()
        if not brief:
            raise ValueError("focus cannot be blank")
        if not is_researchable(brief):
            raise ValueError(TOO_VAGUE)
        return brief


class PastedSource(BaseModel):
    """Pasted text is material like any other — it lands beside the uploads."""

    title: Text = Field(min_length=1, max_length=200)
    text: Text = Field(min_length=1, max_length=200_000)


class SetupState(BaseModel):
    step: Literal["focus", "research", "experience", "done"]
    focus: str | None
    sources: int
    research_status: Literal["not_started", "running", "succeeded", "failed"]
    research_error: str | None
    has_experience: bool
    versions: int
