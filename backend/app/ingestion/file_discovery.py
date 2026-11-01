
from pathlib import Path

EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "site-packages",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "htmlcov",
}

EXCLUDED_FILES = {
    ".DS_Store",
}

SUPPORTED_EXTENSION = ".py"


def discover_files(repository_path: Path) -> dict:
    """
    Discover Python source files and basic repository statistics.
    """

    repository_path = repository_path.resolve()

    if not repository_path.exists() or not repository_path.is_dir():
        raise ValueError("Invalid repository directory")

    python_files = []
    total_files = 0
    total_size = 0

    for file_path in repository_path.rglob("*"):

        if file_path.is_symlink():
            continue

        if not file_path.is_file():
            continue

        relative_path = file_path.relative_to(repository_path)

        # Ignore files inside excluded directories.
        if any(part in EXCLUDED_DIRECTORIES for part in relative_path.parts):
            continue

        if file_path.name in EXCLUDED_FILES:
            continue

        total_files += 1

        try:
            file_size = file_path.stat().st_size
        except OSError:
            continue

        total_size += file_size

        if file_path.suffix.lower() == SUPPORTED_EXTENSION:
            python_files.append({
                "path": relative_path.as_posix(),
                "name": file_path.name,
                "size": file_size,
            })

    python_files.sort(key=lambda item: item["path"])

    return {
        "total_files": total_files,
        "python_files_count": len(python_files),
        "total_size_bytes": total_size,
        "python_files": python_files,
    }
