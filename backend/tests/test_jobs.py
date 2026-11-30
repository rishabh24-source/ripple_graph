import threading
import time
from collections import Counter
from datetime import timedelta

import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import database
from app.database.models import Base, Job, Project
from app.services import jobs


@pytest.fixture
def job_database(tmp_path, monkeypatch):
    engine = database.create_database_engine(f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "worker_retry_backoff_seconds", 0)
    with database.SessionLocal.begin() as session:
        session.add(Project(
            id="project", name="project", source="zip", language="python",
            project_type="python", status="imported", indexing_status="pending",
            repository_path=str(tmp_path), statistics={}, indexed_at=None, index_summary=None,
        ))
    yield
    engine.dispose()


def test_two_workers_execute_fifty_jobs_exactly_once(job_database):
    kind = "concurrency-test"
    calls: Counter[str] = Counter()
    lock = threading.Lock()

    @jobs.job_handler(kind)
    def handler(context, params):
        with lock:
            calls[context.job_id] += 1
        return params

    queued = [jobs.enqueue("project", kind, {"number": number}) for number in range(50)]

    def worker():
        while jobs.run_once():
            pass

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert calls == Counter({job.id: 1 for job in queued})
    assert all(jobs.get_job(job.id).status == "succeeded" for job in queued)


def test_expired_lease_recovers_then_caps_attempts(job_database):
    job = jobs.enqueue("project", "missing", max_attempts=2)
    with database.SessionLocal.begin() as session:
        stored = session.get(Job, job.id)
        stored.status = "running"
        stored.attempts = 1
        stored.lease_expires_at = jobs.timestamp(jobs.now() - timedelta(seconds=1))
    assert jobs.recover_stale_jobs() == 1
    assert jobs.get_job(job.id).status == "queued"

    with database.SessionLocal.begin() as session:
        stored = session.get(Job, job.id)
        stored.status = "running"
        stored.attempts = 2
        stored.lease_expires_at = jobs.timestamp(jobs.now() - timedelta(seconds=1))
    assert jobs.recover_stale_jobs() == 1
    failed = jobs.get_job(job.id)
    assert failed.status == "failed"
    assert failed.error["type"] == "LeaseExpired"


def test_cancellation_is_cooperative_and_idempotency_deduplicates(job_database):
    kind = "cancel-test"
    started = threading.Event()

    @jobs.job_handler(kind)
    def handler(context, params):
        started.set()
        while True:
            context.check_cancelled()
            time.sleep(0.005)

    first = jobs.enqueue("project", kind, idempotency_key="same")
    assert jobs.enqueue("project", kind, idempotency_key="same").id == first.id
    worker = threading.Thread(target=jobs.run_once)
    worker.start()
    assert started.wait(1)
    jobs.cancel(first.id)
    worker.join(1)
    assert not worker.is_alive()
    assert jobs.get_job(first.id).status == "cancelled"
