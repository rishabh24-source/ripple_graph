"""Tests for isolated pytest test runner service and API endpoint."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import sessionmaker

from app import main
from app.api.changes import get_working_diff
from app.api.jobs import job_status
from app.api.projects import RunTestsRequest, run_project_tests
from app.config import settings
from app.database import database
from app.database.models import Base
from app.indexing.indexing_service import index_repository
from app.services.jobs import run_once
from app.services.project_service import import_zip, initialise_storage
from app.services.test_runner import resolve_test_targets, run_impacted_tests
from app.services.working_copy import write_file


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch):
    db_url = f"sqlite:///{(tmp_path / 'test_runner.db').as_posix()}"
    engine = database.create_database_engine(db_url)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "storage_path", tmp_path / "storage")
    monkeypatch.setattr(settings, "db_auto_migrate", False)
    monkeypatch.setattr(settings, "worker_mode", "external")
    initialise_storage()
    yield tmp_path
    engine.dispose()


def _make_project_zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_path, content in files.items():
            zf.writestr(rel_path, content)
    return buf.getvalue()


def _create_sample_project(tmp_path: Path) -> str:
    zip_bytes = _make_project_zip(
        {
            "pricing.py": "def quote(x: int) -> int:\n    return x * 2\n",
            "tests/test_pricing.py": (
                "import os\n"
                "from pricing import quote\n\n"
                "def test_quote_pass():\n"
                "    assert quote(3) == 6\n\n"
                "def test_quote_fail():\n"
                "    assert quote(3) == 999\n\n"
                "def test_no_secret_leak():\n"
                "    assert 'GITHUB_TOKEN' not in os.environ\n"
            ),
        }
    )
    zip_file = tmp_path / "sample.zip"
    zip_file.write_bytes(zip_bytes)
    project = import_zip(zip_file)
    index_repository(project["id"])
    return project["id"]


def test_resolve_rejects_traversal_and_flags(isolated_env: Path):
    project_id = _create_sample_project(isolated_env)
    for bad in ("-k", "../outside.py::test_x", "tests/test_pricing.py::test_x;rm", "nonexistent_test"):
        try:
            resolve_test_targets(project_id, isolated_env / "storage", [bad])
            raise AssertionError(f"Expected ValueError for {bad}")
        except ValueError:
            pass


def test_run_impacted_tests_pass_fail_and_no_secret_leak(isolated_env: Path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_super_secret_should_not_leak")
    project_id = _create_sample_project(isolated_env)

    result = run_impacted_tests(
        project_id,
        ["test_quote_pass", "test_quote_fail", "test_no_secret_leak"],
    )
    assert result["status"] == "failed", result
    assert result["summary"]["passed"] == 2, result
    assert result["summary"]["failed"] == 1
    by_name = {item["requested_name"]: item for item in result["tests"]}
    assert by_name["test_quote_pass"]["status"] == "passed"
    assert by_name["test_no_secret_leak"]["status"] == "passed"
    assert by_name["test_quote_fail"]["status"] == "failed"


def test_run_tests_endpoint_and_disabled_guard(isolated_env: Path, monkeypatch):
    project_id = _create_sample_project(isolated_env)

    accepted = run_project_tests(project_id, RunTestsRequest(tests=["test_quote_pass"]), idempotency_key=None)
    job_id = accepted["job_id"]
    assert accepted["status_url"] == f"/api/v1/jobs/{job_id}"

    assert run_once() is True
    job_data = job_status(job_id)
    assert job_data.status == "succeeded"
    assert job_data.result_ref["status"] == "passed"
    assert job_data.result_ref["summary"]["passed"] == 1

    # Invalid test target raises 400
    with pytest.raises(HTTPException) as bad_exc:
        run_project_tests(project_id, RunTestsRequest(tests=["../bad.py::test_x"]), idempotency_key=None)
    assert bad_exc.value.status_code == 400

    # Missing project raises 404
    with pytest.raises(HTTPException) as missing_exc:
        run_project_tests("missing-project", RunTestsRequest(tests=["test_quote_pass"]), idempotency_key=None)
    assert missing_exc.value.status_code == 404

    # Disabled runner returns 403
    monkeypatch.setattr(settings, "enable_test_runner", False)
    with pytest.raises(HTTPException) as disabled_exc:
        run_project_tests(project_id, RunTestsRequest(tests=["test_quote_pass"]), idempotency_key=None)
    assert disabled_exc.value.status_code == 403


def test_working_diff_endpoint_returns_edited_changes(isolated_env: Path):
    project_id = _create_sample_project(isolated_env)
    initial = get_working_diff(project_id)
    assert initial["has_changes"] is False
    assert initial["diff"] == ""

    from app.services.project_service import get_project, get_working_copy

    root = get_working_copy(get_project(project_id))
    write_file(root, "pricing.py", "def quote(x: int) -> int:\n    return x * 3\n", None)

    updated = get_working_diff(project_id)
    assert updated["has_changes"] is True
    assert "pricing.py" in updated["diff"]
    assert "+    return x * 3" in updated["diff"]
