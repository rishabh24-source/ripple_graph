
from pathlib import Path

from app.ingestion.file_discovery import discover_files


def validate_python_repository(repository_path: Path) -> dict:
    """
    Validate and inspect an imported Python repository.
    """

    if not repository_path.exists():
        raise ValueError("Repository does not exist")

    if not repository_path.is_dir():
        raise ValueError("Repository path must be a directory")

    inventory = discover_files(repository_path)

    if inventory["python_files_count"] == 0:
        raise ValueError(
            "No Python source files were found in this repository"
        )

    return {
        "project_type": "Python",
        "language": "Python",
        "status": "imported",
        "inventory": inventory
    }
