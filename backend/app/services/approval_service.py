"""Senior Manager pre-merge approval request persistence and notification dispatch."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from app.config import settings
from app.services import notification_service
from app.services.project_service import get_project


def _approvals_dir() -> Path:
    path = settings.storage_path / "approvals"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _project_file(project_id: str) -> Path:
    safe_id = "".join(ch for ch in project_id if ch.isalnum() or ch in ("-", "_"))
    return _approvals_dir() / f"{safe_id}.json"


def _read_records(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _write_records(path: Path, records: list[dict[str, Any]]) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(records, indent=2), encoding="utf-8")
    tmp.replace(path)


def list_approvals(project_id: str) -> list[dict[str, Any]]:
    """Return approval requests for a project, newest first."""
    records = _read_records(_project_file(project_id))
    return sorted(records, key=lambda item: item.get("created_at", ""), reverse=True)


def create_approval_request(
    project_id: str,
    *,
    requester_name: str,
    manager_name: str,
    manager_email: str | None = None,
    summary: str,
    risk_score: float = 0.0,
    risk_level: str = "medium",
    affected_files: list[str] | None = None,
    affected_tests: list[str] | None = None,
) -> dict[str, Any]:
    """Create a Senior Manager approval request and dispatch configured alerts."""
    project = get_project(project_id)
    if not project:
        raise FileNotFoundError(f"Project {project_id} not found")

    record: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "project_name": project.get("name", project_id),
        "requester_name": requester_name.strip() or "Developer",
        "manager_name": manager_name.strip() or "Senior Manager",
        "manager_email": (manager_email or "").strip() or None,
        "summary": summary.strip(),
        "risk_score": round(float(risk_score), 1),
        "risk_level": risk_level.lower(),
        "affected_files": sorted(set(affected_files or [])),
        "affected_tests": sorted(set(affected_tests or [])),
        "status": "pending",
        "created_at": datetime.now(UTC).isoformat(),
        "decided_at": None,
        "reviewer_note": "",
    }

    path = _project_file(project_id)
    records = _read_records(path)
    records.append(record)
    _write_records(path, records)

    # Best-effort external notification to manager email / Slack / Discord / Webhook.
    analysis_stub = {
        "risk": {
            "score": record["risk_score"],
            "level": record["risk_level"],
            "merge_decision": "review",
            "affected_tests": record["affected_tests"],
        },
        "impact_summary": {
            "affected_entities": len(record["affected_tests"]),
            "affected_files": len(record["affected_files"]),
        },
    }
    overrides = {}
    if record["manager_email"]:
        overrides["email_recipients"] = [record["manager_email"]]
    dispatch = notification_service.dispatch_all(
        project_name=f"{record['project_name']} [Approval Request by {record['requester_name']}]",
        analysis_result=analysis_stub,
        overrides=overrides,
    )
    record["notification_dispatch"] = dispatch.get("dispatched_channels", {})
    return record


def decide_approval(
    project_id: str,
    approval_id: str,
    decision: Literal["approved", "rejected"],
    reviewer_note: str = "",
) -> dict[str, Any]:
    """Record a Senior Manager approval or rejection decision."""
    path = _project_file(project_id)
    records = _read_records(path)
    for item in records:
        if item.get("id") == approval_id:
            item["status"] = decision
            item["decided_at"] = datetime.now(UTC).isoformat()
            item["reviewer_note"] = reviewer_note.strip()
            _write_records(path, records)
            return item
    raise FileNotFoundError(f"Approval request {approval_id} not found")
