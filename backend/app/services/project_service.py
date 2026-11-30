import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database import database
from app.database.models import Project, Revision
from app.database.repositories import find_project, find_projects, save_project, save_revision
from app.ingestion.git_handler import clone_repository
from app.ingestion.repository_loader import validate_python_repository
from app.ingestion.zip_handler import extract_zip
from app.services.working_copy import ensure_working_copy, tree_fingerprint
from app.storage.layout import get_storage_layout


def initialise_storage():
    layout = get_storage_layout()
    layout.projects.mkdir(parents=True, exist_ok=True)
    layout.uploads.mkdir(parents=True, exist_ok=True)


def save_metadata(project: dict):
    save_project(project)


def get_project(project_id: str):
    return find_project(project_id)


def list_projects():
    return find_projects()


def import_legacy_metadata():
    layout = get_storage_layout()
    with database.SessionLocal.begin() as session:
        dialect = session.get_bind().dialect.name
        insert = postgres_insert if dialect == "postgresql" else sqlite_insert

        for path in layout.legacy_metadata_paths():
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
    layout = get_storage_layout()
    return ensure_working_copy(
        Path(project["repository_path"]),
        layout.existing_working(project["id"]),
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
        "created_at": datetime.now(UTC).isoformat(),
        "statistics": details["inventory"]
    }

    save_metadata(project)
    working = get_working_copy(project)
    fingerprint = tree_fingerprint(working)
    for kind in ("baseline", "working"):
        save_revision(Revision(
            id=f"{project_id}:{kind}",
            project_id=project_id,
            kind=kind,
            fingerprint=fingerprint,
        ))

    return project


def import_zip(archive_path: Path):
    initialise_storage()

    project_id = str(uuid.uuid4())

    layout = get_storage_layout()
    project_dir = layout.project(project_id)
    extraction_dir = layout.source(project_id)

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

    layout = get_storage_layout()
    project_dir = layout.project(project_id)
    repository_path = layout.source(project_id)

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
