"""Pydantic v2 request/response models.

These are the single source of truth for the OpenAPI schema, which in turn
generates the frontend's TypeScript types via `npm run gen:api`.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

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
    name: str = Field(min_length=1, max_length=200)


class WorkspaceOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    status: str
    created_at: datetime


class WorkshopCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    scheduled_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=600)


class WorkshopOut(ORMModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    join_code: str
    status: str
    scheduled_at: datetime | None
    duration_minutes: int | None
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
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr


class ParticipantOut(ORMModel):
    id: uuid.UUID
    workshop_id: uuid.UUID
    name: str
    email: str
    joined_at: datetime


class PainPointCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    category: PainPointCategory
    source: Literal["pre_gate", "floating"] = "floating"


class PainPointOut(ORMModel):
    id: uuid.UUID
    text: str
    category: str
    source: str
    created_at: datetime
