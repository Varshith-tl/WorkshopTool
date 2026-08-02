"""What each job kind actually does with the agent's output.

Kept apart from the pipeline so `app.jobs` stays about scheduling and status,
and this stays about persistence. Both `generate` and `edit` route their output
through `check_untrusted_html` before anything is stored — the validator is a
trust boundary, and a job that fails it must leave nothing behind.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import AgentRunner
from app.jobs import build_request
from app.models import EditTurn, Job, ResearchField, ResearchRun, WorkshopVersion
from app.services.html_validation import HtmlValidationError, check_untrusted_html
from app.services.versions import publish_if_first


def _next_ordinal(session: Session, workshop_id: uuid.UUID) -> int:
    highest = session.scalar(
        select(WorkshopVersion.ordinal)
        .where(WorkshopVersion.workshop_id == workshop_id)
        .order_by(WorkshopVersion.ordinal.desc())
        .limit(1)
    )
    return (highest or 0) + 1


def _store_version(
    session: Session, job: Job, html: str, workshop_id: uuid.UUID, kind: str
) -> WorkshopVersion:
    try:
        validated = check_untrusted_html(html)
    except HtmlValidationError as exc:
        # Surfaced as the job's error so the organizer sees why, and no version
        # is written. Retrying with the message is the agent team's job.
        raise ValueError(str(exc)) from exc

    version = WorkshopVersion(
        workspace_id=job.workspace_id,
        workshop_id=workshop_id,
        ordinal=_next_ordinal(session, workshop_id),
        kind=kind,
        html=validated,
        source_job_id=job.id,
    )
    session.add(version)
    session.flush()
    return publish_if_first(session, version)


def handle_edit(session: Session, job: Job, runner: AgentRunner) -> dict[str, Any]:
    payload = job.payload or {}
    workshop_id = uuid.UUID(payload["workshop_id"])
    source_version_id = uuid.UUID(payload["version_id"])

    source = session.get(WorkshopVersion, source_version_id)
    if source is None:
        raise ValueError("The version being edited no longer exists")

    result = runner.run(
        build_request(job)
    )
    html = result.output.get("html")
    if not isinstance(html, str) or not html.strip():
        raise ValueError("The edit agent returned no document")

    version = _store_version(session, job, html, workshop_id, source.kind)

    turn = session.scalar(select(EditTurn).where(EditTurn.job_id == job.id))
    if turn is not None:
        turn.resulting_version_id = version.id
    session.flush()

    return {"version_id": str(version.id), "ordinal": version.ordinal}


def handle_generate(session: Session, job: Job, runner: AgentRunner) -> dict[str, Any]:
    payload = job.payload or {}
    workshop_id = uuid.UUID(payload["workshop_id"])
    result = runner.run(build_request(job))
    html = result.output.get("html")
    if not isinstance(html, str) or not html.strip():
        raise ValueError("The generator agent returned no document")
    version = _store_version(
        session, job, html, workshop_id, payload.get("kind", "primary")
    )
    return {"version_id": str(version.id), "ordinal": version.ordinal}


def handle_research(session: Session, job: Job, runner: AgentRunner) -> dict[str, Any]:
    """Persist research as an immutable run plus editable, attributed fields.

    The run keeps the agent's original answer so "what did the AI say?" survives
    any later correction; the fields are what the consultant actually edits.
    """
    payload = job.payload or {}
    workshop_id = uuid.UUID(payload["workshop_id"])
    output = runner.run(build_request(job)).output

    run = ResearchRun(
        workspace_id=job.workspace_id,
        workshop_id=workshop_id,
        inputs={"focus": payload.get("focus"), "sources": len(payload.get("sources") or [])},
        output=output,
        job_id=job.id,
    )
    session.add(run)
    session.flush()

    for path, value in output.items():
        session.add(
            ResearchField(
                workspace_id=job.workspace_id,
                run_id=run.id,
                path=path,
                # Lists and dicts are stored as text: the field editor is a
                # textarea, and a consultant correcting prose should not have to
                # think about JSON.
                value=value if isinstance(value, str) else json.dumps(value),
                source="ai",
            )
        )
    session.flush()
    return {"run_id": str(run.id), "fields": len(output)}


def handle_passthrough(session: Session, job: Job, runner: AgentRunner) -> dict[str, Any]:
    """Research, clustering, economics and proposals just record their output.

    Persisting those into their own tables is the agent team's work; the shape
    they return is already fixed by AgentResult.
    """
    return runner.run(build_request(job)).output


HANDLERS: dict[str, Callable[[Session, Job, AgentRunner], dict[str, Any]]] = {
    "edit": handle_edit,
    "generate": handle_generate,
    "research": handle_research,
    "cluster": handle_passthrough,
    "economics": handle_passthrough,
    "proposal": handle_passthrough,
}
