"""Watchdog service monitoring database, job queue, storage, and telemetry SLOs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import database
from app.database.models import Job
from app.telemetry import get_telemetry_summary


def run_watchdog_check() -> dict[str, Any]:
    """Evaluate system health, worker queue backlog, and telemetry SLOs."""
    checked_at = datetime.now(UTC).isoformat()
    checks: list[dict[str, Any]] = []
    alerts: list[str] = []

    # 1. Database connectivity
    db_status = "healthy"
    db_detail = "Database reachable"
    try:
        database.check_database()
    except SQLAlchemyError as exc:
        db_status = "critical"
        db_detail = f"Database error: {type(exc).__name__}"
        alerts.append(db_detail)
    checks.append({"name": "database", "status": db_status, "detail": db_detail})

    # 2. Worker queue backlog & failed jobs
    queue_counts = {"queued": 0, "running": 0, "failed": 0, "succeeded": 0}
    queue_status = "healthy"
    queue_detail = "Worker queue nominal"
    if db_status == "healthy":
        try:
            with database.SessionLocal() as session:
                rows = session.execute(
                    select(Job.status, func.count(Job.id)).group_by(Job.status)
                ).all()
                for status_name, count in rows:
                    if status_name in queue_counts:
                        queue_counts[status_name] = int(count)
            if queue_counts["queued"] > 20:
                queue_status = "degraded"
                queue_detail = f"High job backlog: {queue_counts['queued']} queued"
                alerts.append(queue_detail)
            elif queue_counts["failed"] > 0:
                queue_status = "degraded"
                queue_detail = f"{queue_counts['failed']} failed job(s) recorded"
            else:
                queue_detail = (
                    f"{queue_counts['queued']} queued, {queue_counts['running']} running, "
                    f"{queue_counts['succeeded']} succeeded"
                )
        except SQLAlchemyError as exc:
            queue_status = "degraded"
            queue_detail = f"Queue inspection error: {type(exc).__name__}"
            alerts.append(queue_detail)
    else:
        queue_status = "critical"
        queue_detail = "Skipped due to database outage"
    checks.append({"name": "worker_queue", "status": queue_status, "detail": queue_detail, "counts": queue_counts})

    # 3. Storage availability
    storage_status = "healthy"
    storage_path = settings.storage_path
    try:
        storage_path.mkdir(parents=True, exist_ok=True)
        storage_detail = f"Writable storage at {storage_path}"
    except OSError as exc:
        storage_status = "critical"
        storage_detail = f"Storage unavailable: {exc}"
        alerts.append(storage_detail)
    checks.append({"name": "storage", "status": storage_status, "detail": storage_detail})

    # 4. Telemetry SLOs (error rate & recent span durations)
    telemetry = get_telemetry_summary()
    counters = telemetry.get("counters", {})
    histograms = telemetry.get("histograms", {})
    recent_spans = telemetry.get("recent_spans", [])
    error_spans = sum(1 for s in recent_spans if s.get("status") == "error")

    slo_status = "healthy"
    if error_spans >= 5:
        slo_status = "degraded"
        alerts.append(f"{error_spans} recent trace spans ended in error")
    slo_detail = f"{len(recent_spans)} recent span(s), {error_spans} error(s)"
    checks.append({"name": "telemetry_slo", "status": slo_status, "detail": slo_detail})

    statuses = {c["status"] for c in checks}
    overall = "critical" if "critical" in statuses else "degraded" if "degraded" in statuses else "healthy"

    return {
        "service": "ripplegraph-watchdog",
        "status": overall,
        "checked_at": checked_at,
        "checks": checks,
        "alerts": alerts,
        "telemetry": {
            "counters": counters,
            "histograms": histograms,
            "recent_spans": recent_spans[-15:],
        },
    }
