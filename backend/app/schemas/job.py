from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class JobResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"examples": [{
            "id": "52bbc1c8-c199-42d7-91ec-057321915dc1",
            "project_id": "ccdd133b-a12f-4651-a205-b14d704e4390",
            "kind": "index", "status": "running", "progress": 40,
            "message": "Indexing Python files", "params": {}, "result_ref": None,
            "error": None, "attempts": 1, "max_attempts": 3,
            "created_at": "2026-11-30T10:00:00+00:00", "started_at": None,
            "finished_at": None,
        }]},
    )
    id: str
    project_id: str
    kind: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    progress: int = Field(ge=0, le=100)
    message: str | None
    params: dict[str, Any]
    result_ref: dict[str, Any] | None
    error: dict[str, Any] | None
    attempts: int
    max_attempts: int
    created_at: str
    started_at: str | None
    finished_at: str | None


class JobAccepted(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "job_id": "52bbc1c8-c199-42d7-91ec-057321915dc1",
        "status_url": "/api/v1/jobs/52bbc1c8-c199-42d7-91ec-057321915dc1",
    }]})
    job_id: str
    status_url: str
