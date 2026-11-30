"""Durable job queue primitives shared by API processes and external workers."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import database
from app.database.models import Job

Handler = Callable[["JobContext", dict[str, Any]], dict[str, Any] | None]
HANDLERS: dict[str, Handler] = {}
TERMINAL_STATUSES = {"succeeded", "failed", "cancelled"}


class JobCancelled(Exception):
    """Raised cooperatively so handlers can leave resources consistent."""


def now() -> datetime:
    return datetime.now(UTC)


def timestamp(value: datetime | None = None) -> str:
    return (value or now()).isoformat()


def job_handler(kind: str) -> Callable[[Handler], Handler]:
    """Register one deterministic handler per job kind."""
    def register(handler: Handler) -> Handler:
        if kind in HANDLERS and HANDLERS[kind] is not handler:
            raise ValueError(f"Handler already registered for {kind}")
        HANDLERS[kind] = handler
        return handler
    return register


def serialize(job: Job) -> dict[str, Any]:
    return {column.key: getattr(job, column.key) for column in job.__table__.columns}


def enqueue(
    project_id: str,
    kind: str,
    params: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    max_attempts: int = 3,
) -> Job:
    """Persist work before returning; a scoped key safely deduplicates retries."""
    with database.SessionLocal() as session:
        if idempotency_key:
            existing = session.scalar(select(Job).where(
                Job.project_id == project_id,
                Job.kind == kind,
                Job.idempotency_key == idempotency_key,
            ))
            if existing:
                session.expunge(existing)
                return existing
        job = Job(
            id=str(uuid.uuid4()), project_id=project_id, kind=kind, status="queued",
            progress=0, message="Queued", params=params or {}, attempts=0,
            max_attempts=max_attempts, created_at=timestamp(), idempotency_key=idempotency_key,
        )
        session.add(job)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            if not idempotency_key:
                raise
            job = session.scalar(select(Job).where(
                Job.project_id == project_id, Job.kind == kind,
                Job.idempotency_key == idempotency_key,
            ))
            if job is None:
                raise
        session.refresh(job)
        session.expunge(job)
        return job


def recover_stale_jobs() -> int:
    """Requeue abandoned leases, permanently failing exhausted jobs."""
    current = timestamp()
    recovered = 0
    with database.SessionLocal.begin() as session:
        jobs = session.scalars(select(Job).where(
            Job.status == "running", Job.lease_expires_at < current,
        )).all()
        for job in jobs:
            recovered += 1
            job.lease_expires_at = None
            job.heartbeat_at = None
            if job.attempts >= job.max_attempts:
                job.status = "failed"
                job.finished_at = current
                job.message = "Lease expired; attempts exhausted"
                job.error = {"type": "LeaseExpired", "message": job.message}
            else:
                job.status = "queued"
                job.message = "Recovered after worker lease expired"
    return recovered


def claim() -> Job | None:
    """Atomically lease the oldest eligible job across SQLite and PostgreSQL."""
    recover_stale_jobs()
    current = now()
    lease = timestamp(current + timedelta(seconds=settings.worker_lease_seconds))
    with database.SessionLocal.begin() as session:
        query = select(Job.id).where(
            Job.status == "queued",
            (Job.lease_expires_at.is_(None) | (Job.lease_expires_at <= timestamp(current))),
        ).order_by(Job.created_at, Job.id).limit(1)
        if session.bind and session.bind.dialect.name == "postgresql":
            query = query.with_for_update(skip_locked=True)
        job_id = session.scalar(query)
        if job_id is None:
            return None
        result = session.execute(update(Job).where(
            Job.id == job_id, Job.status == "queued",
        ).values(
            status="running", attempts=Job.attempts + 1,
            started_at=timestamp(current), heartbeat_at=timestamp(current),
            lease_expires_at=lease, message="Running",
        ))
        if result.rowcount != 1:
            return None
    return get_job(job_id)


def get_job(job_id: str) -> Job | None:
    with database.SessionLocal() as session:
        job = session.get(Job, job_id)
        if job:
            session.expunge(job)
        return job


def list_project_jobs(project_id: str) -> list[Job]:
    with database.SessionLocal() as session:
        jobs = session.scalars(select(Job).where(Job.project_id == project_id).order_by(
            Job.created_at.desc(), Job.id,
        )).all()
        for job in jobs:
            session.expunge(job)
        return list(jobs)


def heartbeat(job_id: str, progress: int | None = None, message: str | None = None) -> None:
    values: dict[str, Any] = {
        "heartbeat_at": timestamp(),
        "lease_expires_at": timestamp(now() + timedelta(seconds=settings.worker_lease_seconds)),
    }
    if progress is not None:
        values["progress"] = max(0, min(100, progress))
    if message is not None:
        values["message"] = message
    with database.SessionLocal.begin() as session:
        session.execute(update(Job).where(Job.id == job_id, Job.status == "running").values(**values))


def complete(job_id: str, result: dict[str, Any] | None) -> None:
    with database.SessionLocal.begin() as session:
        session.execute(update(Job).where(Job.id == job_id, Job.status == "running").values(
            status="succeeded", progress=100, message="Completed", result_ref=result or {},
            finished_at=timestamp(), lease_expires_at=None,
        ))


def fail(job_id: str, error: Exception) -> None:
    """Retry transient handler failures with bounded deterministic backoff."""
    with database.SessionLocal.begin() as session:
        job = session.get(Job, job_id)
        if job is None or job.status != "running":
            return
        details = {"type": type(error).__name__, "message": str(error)}
        if job.attempts < job.max_attempts:
            job.status = "queued"
            job.message = f"Retrying after {type(error).__name__}"
            job.error = details
            job.lease_expires_at = timestamp(
                now() + timedelta(seconds=settings.worker_retry_backoff_seconds * job.attempts)
            )
        else:
            job.status = "failed"
            job.message = "Failed"
            job.error = details
            job.finished_at = timestamp()
            job.lease_expires_at = None


def cancel(job_id: str) -> Job | None:
    with database.SessionLocal.begin() as session:
        job = session.get(Job, job_id)
        if job and job.status not in TERMINAL_STATUSES:
            job.status = "cancelled"
            job.message = "Cancelled"
            job.finished_at = timestamp()
            job.lease_expires_at = None
    return get_job(job_id)


@dataclass(frozen=True)
class JobContext:
    job_id: str

    def progress(self, pct: int, message: str) -> None:
        self.check_cancelled()
        heartbeat(self.job_id, pct, message)

    def check_cancelled(self) -> None:
        job = get_job(self.job_id)
        if job is None or job.status == "cancelled":
            raise JobCancelled()


def run_once() -> bool:
    job = claim()
    if job is None:
        return False
    handler = HANDLERS.get(job.kind)
    if handler is None:
        fail(job.id, LookupError(f"No handler registered for {job.kind}"))
        return True
    heartbeat_stop = threading.Event()

    def renew_lease() -> None:
        while not heartbeat_stop.wait(settings.worker_heartbeat_seconds):
            heartbeat(job.id)

    heartbeat_thread = threading.Thread(
        target=renew_lease, name=f"job-heartbeat-{job.id}", daemon=True,
    )
    heartbeat_thread.start()
    try:
        result = handler(JobContext(job.id), job.params)
        complete(job.id, result)
    except JobCancelled:
        cancel(job.id)
    except Exception as error:  # worker boundary records sanitized exception metadata
        fail(job.id, error)
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join()
    return True


class WorkerThread:
    """Inline development worker with explicit, testable lifecycle."""
    def __init__(self) -> None:
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="ripplegraph-worker", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=settings.worker_lease_seconds + 1)

    def run(self) -> None:
        while not self.stop_event.is_set():
            if not run_once():
                self.stop_event.wait(settings.worker_poll_interval_seconds)
