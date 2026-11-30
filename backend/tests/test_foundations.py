import io
import json
import os
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from alembic import command
from app import main
from app.config import Settings, settings
from app.database import database
from app.database.models import Base
from app.services import project_service
from app.services.working_copy import BASELINE_REF, MAX_PREVIEW_BYTES, run_git
from app.storage.layout import StorageLayout


@pytest.fixture
def local_storage(tmp_path, monkeypatch):
    database_url = os.getenv("TEST_DATABASE_URL") or (
        f"sqlite:///{(tmp_path / 'projects.db').as_posix()}"
    )
    engine = database.create_database_engine(database_url)
    repositories = tmp_path / "projects"
    Base.metadata.drop_all(engine)

    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "storage_path", tmp_path)
    monkeypatch.setattr(settings, "db_auto_migrate", False)

    yield engine, repositories
    engine.dispose()
    cleanup_engine = database.create_database_engine(database_url)
    Base.metadata.drop_all(cleanup_engine)
    cleanup_engine.dispose()


def test_settings_load_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        'CORS_ORIGINS=["https://ui.example.test"]\n'
        "MAX_UPLOAD_MB=2\n"
        "LLM_PROVIDER=example\n"
        "LLM_API_KEY=secret\n"
        "EMBEDDING_MODEL=example-model\n",
        encoding="utf-8",
    )
    configured = Settings(_env_file=env)
    assert configured.cors_origins == ["https://ui.example.test"]
    assert configured.max_upload_bytes == 2 * 1024 * 1024
    assert configured.llm_provider == "example"
    assert configured.llm_api_key.get_secret_value() == "secret"
    assert configured.embedding_model == "example-model"


def test_production_settings_reject_weak_secrets_and_wildcard_cors():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(environment="prod", cors_origins=["https://ui.example.test"])
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(environment="prod", jwt_secret="strong-secret", cors_origins=["*"])
    with pytest.raises(ValidationError, match="LLM_API_KEY"):
        Settings(
            environment="prod",
            jwt_secret="strong-secret",
            cors_origins=["https://ui.example.test"],
            llm_provider="openai",
        )
    configured = Settings(
        environment="prod",
        jwt_secret="strong-secret",
        cors_origins=["https://ui.example.test"],
    )
    assert configured.environment == "prod"
    assert configured.max_edit_bytes == 1024 * 1024


def test_storage_layout_prefers_canonical_and_reads_legacy(tmp_path):
    layout = StorageLayout(tmp_path)
    legacy = layout.legacy_indexes / "legacy" / "index.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("{}", encoding="utf-8")
    assert layout.existing_index("legacy") == legacy

    canonical = layout.index("legacy")
    canonical.parent.mkdir(parents=True)
    canonical.write_text("{}", encoding="utf-8")
    assert layout.existing_index("legacy") == canonical
    assert layout.vectors("legacy", "rev") == tmp_path / "projects/legacy/vectors/rev"
    assert layout.run("legacy", "run") == tmp_path / "projects/legacy/runs/run"


def test_migration_upgrade_and_downgrade(tmp_path):
    database_url = os.getenv("TEST_DATABASE_URL") or (
        f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    )
    config = database.alembic_config(database_url)
    migration_engine = database.create_database_engine(database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    assert set(inspect(migration_engine).get_table_names()) == {
        "alembic_version", "projects", "index_runs", "analyses", "suggestions", "revisions", "jobs"
    }
    command.downgrade(config, "base")
    assert set(inspect(migration_engine).get_table_names()) == {"alembic_version"}
    command.upgrade(config, "head")
    migration_engine.dispose()


def test_readiness_and_existing_health(local_storage, monkeypatch):
    engine, _ = local_storage
    with TestClient(main.app) as client:
        application_tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
        assert application_tables == {
            "projects", "index_runs", "analyses", "suggestions", "revisions", "jobs"
        }
        response = client.get("/api/v1/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}

        def unavailable():
            raise OperationalError(None, None, RuntimeError("database offline"))

        monkeypatch.setattr(engine, "connect", unavailable)
        response = client.get("/api/v1/health/ready")
        assert response.status_code == 503
        assert response.json() == {"detail": "Database unavailable"}
        assert client.get("/api/v1/health").json() == {
            "status": "healthy", "service": "RippleGraph Backend"
        }


def test_project_upload_and_index_persist_across_startups(local_storage):
    _, repositories = local_storage
    contents = io.BytesIO()
    with zipfile.ZipFile(contents, "w") as archive:
        archive.writestr("example.py", "def example():\n    return 1\n")

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/projects/upload",
            files={"file": ("example.zip", contents.getvalue(), "application/zip")},
        )
        assert response.status_code == 200, response.text
        project = response.json()
        assert project["indexing_status"] == "pending"
        assert "indexed_at" not in project
        assert not (repositories / project["id"] / "project.json").exists()

        response = client.post(f"/api/v1/projects/{project['id']}/index")
        assert response.status_code == 202, response.text
        job_id = response.json()["job_id"]
        for _ in range(200):
            job = client.get(f"/api/v1/jobs/{job_id}").json()
            if job["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.01)
        assert job["status"] == "succeeded", job

    with TestClient(main.app) as client:
        (listed,) = client.get("/api/v1/projects").json()
        assert listed["id"] == project["id"]
        assert listed["indexing_status"] == "completed"
        assert listed["index_summary"]["total_symbols"] == 1
        assert listed["indexed_at"]
        details = client.get(f"/api/v1/projects/{project['id']}").json()
        assert details == {
            key: value for key, value in listed.items() if key != "repository_path"
        }


def test_job_api_idempotency_listing_and_cancellation(local_storage, monkeypatch):
    monkeypatch.setattr(settings, "worker_mode", "external")
    contents = io.BytesIO()
    with zipfile.ZipFile(contents, "w") as archive:
        archive.writestr("example.py", "pass\n")
    with TestClient(main.app) as client:
        project = client.post(
            "/api/v1/projects/upload",
            files={"file": ("example.zip", contents.getvalue(), "application/zip")},
        ).json()
        endpoint = f"/api/v1/projects/{project['id']}/index"
        first = client.post(endpoint, headers={"Idempotency-Key": "browser-retry"})
        second = client.post(endpoint, headers={"Idempotency-Key": "browser-retry"})
        assert first.status_code == second.status_code == 202
        assert first.json() == second.json()
        job_id = first.json()["job_id"]
        listed = client.get(f"/api/v1/projects/{project['id']}/jobs")
        assert [item["id"] for item in listed.json()] == [job_id]
        cancelled = client.post(f"/api/v1/jobs/{job_id}/cancel")
        assert cancelled.json()["status"] == "cancelled"


def test_health_stays_responsive_while_large_repository_indexes(local_storage):
    contents = io.BytesIO()
    with zipfile.ZipFile(contents, "w") as archive:
        for number in range(2_000):
            archive.writestr(f"package/module_{number:04d}.py", f"def value_{number}():\n    return {number}\n")
    with TestClient(main.app) as client:
        project = client.post(
            "/api/v1/projects/upload",
            files={"file": ("large.zip", contents.getvalue(), "application/zip")},
        ).json()
        accepted = client.post(f"/api/v1/projects/{project['id']}/index")
        assert accepted.status_code == 202
        job_id = accepted.json()["job_id"]
        durations = []
        job = {"status": "queued"}
        for _ in range(100):
            started = time.perf_counter()
            assert client.get("/api/v1/health").status_code == 200
            durations.append(time.perf_counter() - started)
            job = client.get(f"/api/v1/jobs/{job_id}").json()
            if job["status"] in {"succeeded", "failed"} and len(durations) >= 20:
                break
            time.sleep(0.005)
        deadline = time.monotonic() + 60
        while job["status"] not in {"succeeded", "failed"} and time.monotonic() < deadline:
            time.sleep(0.05)
            job = client.get(f"/api/v1/jobs/{job_id}").json()
        assert job["status"] == "succeeded", job
        p95 = sorted(durations)[max(0, int(len(durations) * 0.95) - 1)]
        assert p95 < 0.2, f"health p95 was {p95:.3f}s"


def test_legacy_metadata_is_imported_once(local_storage):
    _, repositories = local_storage
    legacy_dir = repositories.parent / "repositories" / "legacy-id"
    legacy_dir.mkdir(parents=True)
    source = legacy_dir / "extracted"
    source.mkdir()
    (source / "legacy.py").write_bytes(b"pass\n")
    metadata = {
        "id": legacy_dir.name,
        "name": "legacy",
        "source": "zip",
        "language": "python",
        "project_type": "python",
        "status": "imported",
        "indexing_status": "completed",
        "repository_path": str(source),
        "created_at": "2026-01-01T00:00:00+00:00",
        "statistics": {},
        "indexed_at": "2026-01-02T00:00:00+00:00",
        "index_summary": {"total_symbols": 2},
    }
    legacy_path = legacy_dir / "project.json"
    legacy_path.write_text(json.dumps(metadata), encoding="utf-8")

    with TestClient(main.app) as client:
        assert client.get("/api/v1/projects").json() == [metadata]
        assert not (legacy_dir / "working").exists()
        preview = client.get("/api/v1/projects/legacy-id/file", params={"path": "legacy.py"})
        assert preview.json()["content"] == "pass\n"
        assert run_git(legacy_dir / "working", "rev-parse", BASELINE_REF)
        updated = {**metadata, "name": "updated"}
        project_service.save_metadata(updated)

    with TestClient(main.app) as client:
        assert client.get("/api/v1/projects").json() == [updated]
        assert json.loads(legacy_path.read_text(encoding="utf-8")) == metadata


def test_upload_limit_comes_from_settings(local_storage, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/projects/upload",
            files={"file": ("example.zip", b"x" * (1024 * 1024 + 1), "application/zip")},
        )

    assert response.status_code == 413
    assert response.json() == {"detail": "Upload exceeds 1 MB limit"}


def test_git_import_rejects_loopback_and_cleans_up(local_storage):
    _, repositories = local_storage
    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/projects/git",
            json={"repository_url": "https://127.0.0.1/example.git"},
        )
        assert response.status_code == 400
        assert response.json() == {
            "detail": "Git repository host must resolve only to public IP addresses"
        }
        assert client.get("/api/v1/projects").json() == []

    assert not list(repositories.iterdir())


def test_zip_working_tree_tracks_changes_and_previews_current_text(local_storage):
    _, repositories = local_storage
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("wrapper/src/a.py", "print('original')\n")
        archive.writestr("wrapper/src/remove.py", "pass\n")
        archive.writestr("wrapper/.gitignore", "README.md\n")
        archive.writestr("wrapper/README.md", "# Baseline\n")
        archive.writestr("wrapper/node_modules/hidden.js", "")
        archive.writestr("wrapper/.venv/hidden.py", "")

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/projects/upload",
            files={"file": ("example.zip", content.getvalue(), "application/zip")},
        )
        assert response.status_code == 200, response.text
        project = response.json()
        project_id = project["id"]
        endpoint = f"/api/v1/projects/{project_id}"
        working = repositories / project_id / "working"
        assert run_git(working, "log", "-1", "--format=%s").strip() == b"baseline"
        baseline = run_git(working, "rev-parse", BASELINE_REF)
        assert baseline == run_git(working, "rev-parse", "HEAD")
        assert b"README.md" in run_git(working, "ls-tree", "--name-only", BASELINE_REF)
        assert not (working / "node_modules").exists()
        assert not (working / ".venv").exists()

        source = repositories / project_id / "source" / "wrapper" / "src" / "a.py"
        assert source.read_bytes() == b"print('original')\n"
        edited = "print('working copy')\n"
        (working / "src" / "a.py").write_bytes(edited.encode())
        (working / "src" / "remove.py").unlink()
        (working / "src" / "new file.ts").write_bytes(b"const answer = 42;")
        (working / "node_modules").mkdir()
        (working / "node_modules" / "local.js").touch()
        (working / "large.txt").write_bytes(b"x" * (MAX_PREVIEW_BYTES + 1))
        (working / "binary.dat").write_bytes(b"\0\x01")

        tree = client.get(f"{endpoint}/tree")
        assert tree.status_code == 200, tree.text
        assert tree.json()["project_id"] == project_id
        nodes = tree.json()["tree"]
        assert {node["name"] for node in nodes}.isdisjoint({".git", "node_modules", ".venv"})
        src = nodes[0]
        assert src["type"] == "directory" and src["path"] == "src"
        assert [(item["path"], item["git_status"]) for item in src["children"]] == [
            ("src/a.py", "M"), ("src/new file.ts", "A"), ("src/remove.py", "D")
        ]
        assert src["children"][1]["language"] == "typescript"
        assert src["children"][0]["size"] == len(edited)
        assert src["children"][2]["size"] is None

        response = client.get(f"{endpoint}/file", params={"path": "src/a.py"})
        assert response.json() == {"path": "src/a.py", "content": edited, "line_count": 1}
        assert client.get(f"{endpoint}/file", params={"path": "README.md"}).json()["content"] == "# Baseline\n"
        for path in ("../extracted/wrapper/src/a.py", ".git/HEAD", "node_modules/local.js"):
            assert client.get(f"{endpoint}/file", params={"path": path}).status_code == 400
        assert client.get(f"{endpoint}/file", params={"path": "large.txt"}).status_code == 413
        assert client.get(f"{endpoint}/file", params={"path": "binary.dat"}).status_code == 400
        assert client.get(f"{endpoint}/file", params={"path": "src/remove.py"}).status_code == 404
        assert source.read_bytes() == b"print('original')\n"

        accepted = client.post(f"{endpoint}/index").json()
        for _ in range(200):
            result = client.get(accepted["status_url"]).json()
            if result["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.01)
        assert result["result_ref"]["summary"]["indexed_files"] == 1

    with TestClient(main.app) as client:
        assert client.get(f"{endpoint}/tree").json() == tree.json()
        assert run_git(working, "rev-parse", BASELINE_REF) == baseline


def test_git_import_records_cloned_head(local_storage, tmp_path, monkeypatch):
    _, repositories = local_storage
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    (upstream / "module.py").write_bytes(b"pass\n")
    run_git(upstream, "init", "--template=")
    run_git(upstream, "add", "module.py")
    run_git(
        upstream, "-c", "user.name=Test", "-c", "user.email=test@example.test",
        "commit", "-m", "upstream commit",
    )
    head = run_git(upstream, "rev-parse", "HEAD")

    def clone(_, destination):
        run_git(destination.parent, "clone", "--depth=1", upstream.as_uri(), str(destination))

    monkeypatch.setattr(project_service, "clone_repository", clone)
    with TestClient(main.app) as client:
        result = client.post(
            "/api/v1/projects/git",
            json={"repository_url": "https://repo.example.test/upstream.git"},
        )
        assert result.status_code == 200, result.text
        project_id = result.json()["id"]
        working = repositories / project_id / "working"
        assert run_git(working, "rev-parse", BASELINE_REF) == head
        assert run_git(working, "rev-parse", "HEAD") == head
        tree = client.get(f"/api/v1/projects/{project_id}/tree").json()["tree"]
        assert tree == [
            {"name": "module.py", "path": "module.py", "type": "file",
             "language": "python", "size": 5, "git_status": None},
        ]
