"""API endpoints for multi-channel external alerts (Slack, Discord, Email, Webhook, GitHub)."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.services import notification_service
from app.services.project_service import get_project

router = APIRouter(prefix="/api/v1", tags=["Notifications"])


class AlertDispatchRequest(BaseModel):
    analysis_result: dict[str, Any]
    slack_webhook_url: str | None = None
    discord_webhook_url: str | None = None
    email_recipients: list[str] = Field(default_factory=list)
    generic_webhook_url: str | None = None
    github_repo: str | None = None
    github_pr: int | None = None


class TestNotificationRequest(BaseModel):
    channel: str = Field(..., examples=["slack", "discord", "email", "webhook"])
    target: str = Field(..., description="Webhook URL or email address")
    project_name: str = "Demo Project"


@router.get("/notifications/channels")
def get_configured_channels():
    """Returns which notification channels have default credentials configured in backend."""
    return {
        "slack_configured": bool(settings.slack_webhook_url),
        "discord_configured": bool(settings.discord_webhook_url),
        "email_configured": bool(settings.smtp_host and settings.notification_recipients),
        "webhook_configured": bool(settings.generic_webhook_url),
        "github_configured": bool(settings.github_token),
    }


@router.post("/projects/{project_id}/alerts/dispatch")
def dispatch_project_alert(project_id: str, request: AlertDispatchRequest):
    """Broadcast an impact analysis alert to Slack, Discord, Email, Webhooks, or GitHub."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    project_name = project.get("name", "RippleGraph Project")

    overrides = {
        "slack_webhook_url": request.slack_webhook_url,
        "discord_webhook_url": request.discord_webhook_url,
        "email_recipients": request.email_recipients,
        "generic_webhook_url": request.generic_webhook_url,
        "github_repo": request.github_repo,
        "github_pr": request.github_pr,
    }

    # Clean None values so fallback to settings works
    overrides = {k: v for k, v in overrides.items() if v is not None and v != "" and v != []}

    results = notification_service.dispatch_all(
        project_name=project_name,
        analysis_result=request.analysis_result,
        overrides=overrides,
    )

    return {
        "project_id": project_id,
        "project_name": project_name,
        "dispatched_channels": results,
    }


@router.post("/notifications/test")
def test_notification_channel(request: TestNotificationRequest):
    """Test a single notification channel with a mock impact report."""
    mock_alert_data = {
        "project_name": request.project_name,
        "risk": {
            "score": 70.0,
            "level": "critical",
            "merge_decision": "no-go",
            "affected_tests": ["test_checkout", "test_orders"],
        },
        "impact_summary": {
            "affected_entities": 4,
            "affected_files": 3,
            "direct_dependencies": 1,
            "transitive_dependencies": 3,
        },
    }

    channel = request.channel.lower()
    if channel == "slack":
        result = notification_service.send_slack(request.target, mock_alert_data)
    elif channel == "discord":
        result = notification_service.send_discord(request.target, mock_alert_data)
    elif channel == "email":
        result = notification_service.send_email([request.target], mock_alert_data)
    elif channel == "webhook":
        result = notification_service.send_webhook(request.target, mock_alert_data)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported channel '{channel}'")

    masked_target = (
        notification_service._mask_url(request.target)
        if channel in {"slack", "discord", "webhook"}
        else request.target
    )
    return {"channel": channel, "target": masked_target, "result": result}
