"""Job observation and cooperative cancellation API."""

import json
import time
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.schemas.job import JobResponse
from app.services.jobs import TERMINAL_STATUSES, cancel, get_job, list_project_jobs

router = APIRouter(prefix="/api/v1", tags=["Jobs"])


def require_job(job_id: str):
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs/{job_id}", response_model=JobResponse)
def job_status(job_id: str):
    return require_job(job_id)


@router.get("/projects/{project_id}/jobs", response_model=list[JobResponse])
def project_jobs(project_id: str):
    return list_project_jobs(project_id)


@router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
def cancel_job(job_id: str):
    require_job(job_id)
    return cancel(job_id)


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str):
    require_job(job_id)

    def events() -> Iterator[str]:
        previous = None
        while True:
            job = get_job(job_id)
            if job is None:
                return
            payload = JobResponse.model_validate(job).model_dump(mode="json")
            current = (job.status, job.progress, job.message)
            if current != previous:
                yield f"event: progress\ndata: {json.dumps(payload)}\n\n"
                previous = current
            if job.status in TERMINAL_STATUSES:
                return
            time.sleep(0.25)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
