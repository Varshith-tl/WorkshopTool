"""The job pipeline — Technical PRD §6.2.

Agent work never runs inside a request. `enqueue` writes a row and hands the id
to a dispatcher; the worker executes it; the client polls. That shape is the same
whether the dispatcher runs the job inline (dev and tests) or pushes a Cloud Task
(production), which is the point — nothing downstream knows the difference.

Jobs are the observability surface: status, attempts, error, timings. A stuck
workshop should be one query, not a log hunt.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.agents.base import AgentRequest, AgentResult, JobKind, PriorWorkshop, StubAgentRunner
from app.config import get_settings
from app.models import Job


class JobDispatcher(Protocol):
    def dispatch(self, job_id: uuid.UUID) -> None: ...


class InlineDispatcher:
    """Runs the job immediately, in-process.

    Used in development and tests. The API contract is unchanged — the client
    still polls — so swapping in Cloud Tasks changes latency, not behaviour.
    """

    def dispatch(self, job_id: uuid.UUID) -> None:
        from app.db import get_engine

        engine = get_engine()
        with Session(engine) as session:
            run_job(session, job_id)


class InlineSessionDispatcher:
    """Inline dispatcher bound to an existing session.

    Tests override the database dependency with a single session bound to an
    in-memory engine; opening a second one would see an empty database.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def dispatch(self, job_id: uuid.UUID) -> None:
        run_job(self._session, job_id)


class CloudTasksDispatcher:  # pragma: no cover - requires GCP credentials
    """Pushes to the worker service via Cloud Tasks, which owns retry and backoff."""

    def __init__(self, queue_path: str, worker_url: str, secret: str) -> None:
        self._queue_path = queue_path
        self._worker_url = worker_url
        self._secret = secret

    def dispatch(self, job_id: uuid.UUID) -> None:
        from google.cloud import tasks_v2  # type: ignore[import-not-found]

        client = tasks_v2.CloudTasksClient()
        client.create_task(
            parent=self._queue_path,
            task={
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": f"{self._worker_url}/api/v1/internal/jobs/{job_id}/run",
                    "headers": {"X-Worker-Secret": self._secret},
                }
            },
        )


_dispatcher: JobDispatcher | None = None


def set_dispatcher(dispatcher: JobDispatcher | None) -> None:
    """Test and startup hook. Passing None restores the default."""
    global _dispatcher
    _dispatcher = dispatcher


def get_dispatcher() -> JobDispatcher:
    if _dispatcher is not None:
        return _dispatcher
    settings = get_settings()
    if settings.cloud_tasks_queue and settings.worker_url:
        return CloudTasksDispatcher(
            settings.cloud_tasks_queue, settings.worker_url, settings.worker_secret
        )
    return InlineDispatcher()


def enqueue(
    session: Session,
    *,
    kind: JobKind,
    workspace_id: uuid.UUID,
    payload: dict[str, Any],
) -> Job:
    job = Job(workspace_id=workspace_id, kind=kind, payload=payload, status="queued")
    session.add(job)
    session.commit()
    session.refresh(job)
    get_dispatcher().dispatch(job.id)
    session.refresh(job)
    return job


def run_job(session: Session, job_id: uuid.UUID) -> Job | None:
    """Execute one job. Idempotent: a finished job is returned untouched.

    Cloud Tasks retries on any non-2xx, so a replay must not duplicate work —
    which for an `edit` would mean a second version nobody asked for.
    """
    job = session.get(Job, job_id)
    if job is None:
        return None
    if job.status in {"succeeded", "failed"}:
        return job

    job.status = "running"
    job.attempts += 1
    job.started_at = datetime.now(UTC)
    session.commit()

    try:
        result = _execute(session, job)
        job.result = result
        job.status = "succeeded"
        job.error = None
    except Exception as exc:  # noqa: BLE001 - the failure is the product here
        session.rollback()
        job = session.get(Job, job_id)
        assert job is not None
        job.status = "failed"
        job.error = str(exc)
    job.finished_at = datetime.now(UTC)
    session.commit()
    return job


def _execute(session: Session, job: Job) -> dict[str, Any]:
    from app.services.jobs_handlers import HANDLERS

    runner = StubAgentRunner()
    handler = HANDLERS.get(job.kind)
    if handler is None:
        raise NotImplementedError(f"No handler for job kind {job.kind!r}")
    return handler(session, job, runner)


def build_request(job: Job, prior: list[PriorWorkshop] | None = None) -> AgentRequest:
    return AgentRequest(
        kind=job.kind,  # type: ignore[arg-type]
        workspace_id=job.workspace_id,
        payload=job.payload or {},
        prior_research=prior or [],
    )


__all__ = [
    "AgentResult",
    "CloudTasksDispatcher",
    "InlineDispatcher",
    "InlineSessionDispatcher",
    "build_request",
    "enqueue",
    "get_dispatcher",
    "run_job",
    "set_dispatcher",
]
