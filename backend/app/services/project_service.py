import json
import shutil
import uuid

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from app.ingestion.zip_handler import extract_zip
from app.ingestion.git_handler import clone_repository
from app.ingestion.repository_loader import validate_python_repository


PROJECT_ROOT = Path(__file__).resolve().parents[3]

STORAGE_ROOT = PROJECT_ROOT / "storage"
REPOSITORY_ROOT = STORAGE_ROOT / "repositories"
UPLOAD_ROOT = STORAGE_ROOT / "uploads"


def initialise_storage():
    REPOSITORY_ROOT.mkdir(parents=True, exist_ok=True)
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)


def save_metadata(project: dict):
    project_dir = REPOSITORY_ROOT / project["id"]

    metadata_path = project_dir / "project.json"
    temporary_path = project_dir / "project.json.tmp"

    temporary_path.write_text(
        json.dumps(project, indent=4),
        encoding="utf-8"
    )

    temporary_path.replace(metadata_path)


def get_project(project_id: str):
    metadata_path = (
        REPOSITORY_ROOT / project_id / "project.json"
    )

    if not metadata_path.exists():
        return None

    return json.loads(metadata_path.read_text(encoding="utf-8"))


def list_projects():
    projects = []

    if not REPOSITORY_ROOT.exists():
        return projects

    for project_dir in REPOSITORY_ROOT.iterdir():

        metadata_path = project_dir / "project.json"

        if metadata_path.exists():
            projects.append(
                json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )
            )

    return sorted(
        projects,
        key=lambda item: item["created_at"],
        reverse=True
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
