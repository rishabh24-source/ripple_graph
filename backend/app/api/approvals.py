"""Senior Manager approval workflow endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.approval_service import (
    create_approval_request,
    decide_approval,
    list_approvals,
)

router = APIRouter(prefix="/api/v1/projects", tags=["Approvals"])


class ApprovalCreateRequest(BaseModel):
    requester_name: str = Field(default="Developer", min_length=1)
    manager_name: str = Field(default="Senior Manager", min_length=1)
    manager_email: str | None = None
    summary: str = Field(min_length=1, examples=["Updated pricing tax fallback; requesting merge sign-off."])
    risk_score: float = Field(default=0.0, ge=0.0, le=100.0)
    risk_level: str = Field(default="medium")
    affected_files: list[str] = Field(default_factory=list)
    affected_tests: list[str] = Field(default_factory=list)


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    reviewer_note: str = Field(default="")


@router.get("/{project_id}/approvals")
def get_project_approvals(project_id: str) -> dict[str, Any]:
    """List Senior Manager approval requests for a project."""
    return {"project_id": project_id, "approvals": list_approvals(project_id)}


@router.post("/{project_id}/approvals", status_code=201)
def submit_approval_request(project_id: str, request: ApprovalCreateRequest) -> dict[str, Any]:
    """Create a Senior Manager approval request and notify configured channels."""
    try:
        return create_approval_request(
            project_id,
            requester_name=request.requester_name,
            manager_name=request.manager_name,
            manager_email=request.manager_email,
            summary=request.summary,
            risk_score=request.risk_score,
            risk_level=request.risk_level,
            affected_files=request.affected_files,
            affected_tests=request.affected_tests,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{project_id}/approvals/{approval_id}/decision")
def record_approval_decision(
    project_id: str,
    approval_id: str,
    request: ApprovalDecisionRequest,
) -> dict[str, Any]:
    """Approve or reject a pending Senior Manager approval request."""
    try:
        return decide_approval(
            project_id,
            approval_id,
            decision=request.decision,
            reviewer_note=request.reviewer_note,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
