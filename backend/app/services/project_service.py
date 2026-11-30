import json
import shutil
import uuid

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.config import settings
from app.database.database import SessionLocal
from app.database.models import Project
from app.ingestion.zip_handler import extract_zip
from app.ingestion.git_handler import clone_repository
from app.ingestion.repository_loader import validate_python_repository
from app.services.working_copy import ensure_working_copy


STORAGE_ROOT = settings.storage_path.resolve()
REPOSITORY_ROOT = STORAGE_ROOT / "repositories"
UPLOAD_ROOT = STORAGE_ROOT / "uploads"


def initialise_storage():
    REPOSITORY_ROOT.mkdir(parents=True, exist_ok=True)
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)


def save_metadata(project: dict):
    with SessionLocal.begin() as session:
        session.merge(Project(**project))


def get_project(project_id: str):
    with SessionLocal() as session:
        project = session.get(Project, project_id)
        return project.as_metadata() if project else None


def list_projects():
    with SessionLocal() as session:
        projects = session.scalars(select(Project).order_by(Project.created_at.desc()))
        return [project.as_metadata() for project in projects]


def import_legacy_metadata():
    with SessionLocal.begin() as session:
        dialect = session.get_bind().dialect.name
        insert = postgres_insert if dialect == "postgresql" else sqlite_insert

        for path in REPOSITORY_ROOT.glob("*/project.json"):
            if session.get(Project, path.parent.name) is not None:
                continue

            metadata = json.loads(path.read_text(encoding="utf-8"))
            if metadata["id"] != path.parent.name:
                raise ValueError(f"Legacy project ID does not match its directory: {path}")

            statement = insert(Project).values(**metadata).on_conflict_do_nothing(
                index_elements=[Project.id]
            )
            session.execute(statement)


def get_working_copy(project: dict) -> Path:
    return ensure_working_copy(
        Path(project["repository_path"]),
        REPOSITORY_ROOT / project["id"] / "working",
    )


def register_project(
    project_id: str,
    repository_path: Path,
    source: str,
    project_name: str | None = None
):
    details = validate_python_repository(repository_path)

    project = {
        "id": project_id,
        "name": project_name or repository_path.name,
        "source": source,
        "language": details["language"],
        "project_type": details["project_type"],
        "status": "imported",
        "indexing_status": "pending",
        "repository_path": str(repository_path),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "statistics": details["inventory"]
    }

    get_working_copy(project)
    save_metadata(project)

    return project


def import_zip(archive_path: Path):
    initialise_storage()

    project_id = str(uuid.uuid4())

    project_dir = REPOSITORY_ROOT / project_id
    extraction_dir = project_dir / "extracted"

    project_dir.mkdir(parents=True)

    try:
        repository_path = extract_zip(
            archive_path,
            extraction_dir
        )

        project = register_project(
            project_id,
            repository_path,
            "zip"
        )

        return project

    except Exception:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise


def import_git(repository_url: str):
    initialise_storage()

    project_id = str(uuid.uuid4())

    project_dir = REPOSITORY_ROOT / project_id
    repository_path = project_dir / "repository"

    project_dir.mkdir(parents=True)

    try:
        clone_repository(
            repository_url,
            repository_path
        )

        parsed = urlparse(repository_url)

        project_name = Path(parsed.path).name.removesuffix(".git")

        project = register_project(
            project_id,
            repository_path,
            "git",
            project_name=project_name
        )

        return project

    except Exception:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise
