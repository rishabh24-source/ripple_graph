"""Tests for Watchdog monitoring and Senior Manager approval workflow."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import sessionmaker

from app import main
from app.api.approvals import (
    ApprovalCreateRequest,
    ApprovalDecisionRequest,
    get_project_approvals,
    record_approval_decision,
    submit_approval_request,
)
from app.api.watchdog import trigger_watchdog_check, watchdog_status
from app.config import settings
from app.database import database
from app.database.models import Base
from app.services.project_service import import_zip, initialise_storage


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch):
    db_url = f"sqlite:///{(tmp_path / 'watchdog.db').as_posix()}"
    engine = database.create_database_engine(db_url)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "storage_path", tmp_path / "storage")
    monkeypatch.setattr(settings, "db_auto_migrate", False)
    initialise_storage()
    yield tmp_path
    engine.dispose()


def _create_project(tmp_path: Path) -> str:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("app.py", "def hello():\n    return 'hi'\n")
    zf_path = tmp_path / "demo.zip"
    zf_path.write_bytes(buf.getvalue())
    return import_zip(zf_path)["id"]


def test_watchdog_status_and_sweep(isolated_env: Path):
    status = watchdog_status()
    assert status["service"] == "ripplegraph-watchdog"
    assert status["status"] == "healthy"
    names = {chk["name"] for chk in status["checks"]}
    assert {"database", "worker_queue", "storage", "telemetry_slo"} <= names

    sweep = trigger_watchdog_check()
    assert sweep["status"] == "healthy"


def test_senior_manager_approval_lifecycle(isolated_env: Path):
    project_id = _create_project(isolated_env)

    created = submit_approval_request(
        project_id,
        ApprovalCreateRequest(
            requester_name="Alice",
            manager_name="Bob (VP Eng)",
            summary="Changed pricing region fallback",
            risk_score=64.8,
            risk_level="high",
            affected_files=["commerce/pricing.py"],
            affected_tests=["test_calculate_total"],
        ),
    )
    assert created["status"] == "pending"
    assert created["manager_name"] == "Bob (VP Eng)"

    listed = get_project_approvals(project_id)
    assert len(listed["approvals"]) == 1
    assert listed["approvals"][0]["id"] == created["id"]

    decided = record_approval_decision(
        project_id,
        created["id"],
        ApprovalDecisionRequest(decision="approved", reviewer_note="LGTM after test run"),
    )
    assert decided["status"] == "approved"
    assert decided["reviewer_note"] == "LGTM after test run"

    with pytest.raises(HTTPException) as missing:
        submit_approval_request(
            "does-not-exist",
            ApprovalCreateRequest(summary="Missing project"),
        )
    assert missing.value.status_code == 404
