"""AI-assisted change impact briefing, caller fix suggestions, and test generation endpoints."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import ai_advisor
from app.services.llm_client import get_llm_status
from app.services.project_service import get_project

router = APIRouter(prefix="/api/v1", tags=["AI Advisor"])


class AiBriefingRequest(BaseModel):
    diff: str = Field(min_length=1)
    analysis_result: dict[str, Any]


class SuggestFixRequest(BaseModel):
    diff: str = Field(min_length=1)
    caller_name: str = Field(min_length=1)
    caller_file: str = Field(min_length=1)
    line_start: int = Field(default=1, ge=1)
    line_end: int = Field(default=80, ge=1)


class GenerateTestsRequest(BaseModel):
    diff: str = Field(min_length=1)
    analysis_result: dict[str, Any]


@router.get("/ai/status")
def ai_status():
    """Return whether Gemini / LLM credentials are configured."""
    return get_llm_status()


@router.post("/projects/{project_id}/ai/briefing")
def get_ai_briefing(project_id: str, request: AiBriefingRequest):
    """Generate a plain-English risk briefing and semantic hidden-dependency report."""
    if not get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return ai_advisor.generate_ai_briefing(
        project_id=project_id,
        diff_text=request.diff,
        analysis_result=request.analysis_result,
    )


@router.post("/projects/{project_id}/ai/suggest-fix")
def suggest_caller_fix(project_id: str, request: SuggestFixRequest):
    """Inspect an impacted caller and suggest a code fix if needed."""
    if not get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return ai_advisor.suggest_caller_fix(
        project_id=project_id,
        diff_text=request.diff,
        caller_name=request.caller_name,
        caller_file=request.caller_file,
        line_start=request.line_start,
        line_end=request.line_end,
    )


@router.post("/projects/{project_id}/ai/generate-tests")
def generate_tests(project_id: str, request: GenerateTestsRequest):
    """Generate runnable pytest unit tests for the changed symbols."""
    if not get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return ai_advisor.generate_missing_tests(
        project_id=project_id,
        diff_text=request.diff,
        analysis_result=request.analysis_result,
    )
