
import json
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.indexing.python_parser import PythonParser
from app.indexing.symbol_extractor import extract_symbols
from app.ingestion.file_discovery import discover_files
from app.services.project_service import get_project, get_working_copy, save_metadata
from app.services.revision_engine import index_revision
from app.storage.layout import get_storage_layout


def save_index(project_id: str, index_data: dict):

    index_path = get_storage_layout().index(project_id)
    index_dir = index_path.parent
    index_dir.mkdir(parents=True, exist_ok=True)

    temporary_path = index_path.with_suffix(".json.tmp")

    temporary_path.write_text(
        json.dumps(index_data, indent=2),
        encoding="utf-8"
    )

    temporary_path.replace(index_path)
    _load_index_cached.cache_clear()


def load_index(project_id: str):

    index_path = get_storage_layout().existing_index(project_id)

    if not index_path.exists():
        return None

    fingerprint = (index_path.stat().st_mtime_ns, index_path.stat().st_size)
    return _load_index_cached(project_id, str(index_path), fingerprint)


@lru_cache(maxsize=settings.artifact_cache_size)
def _load_index_cached(project_id: str, path: str, fingerprint: tuple[int, int]):
    """Cache immutable parsed artifacts and invalidate when their fingerprint changes."""
    del project_id, fingerprint
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_index_for_directory(repository_root: Path, project_id: str = "local") -> dict:
    """Parse all Python files under repository_root into an in-memory index dict."""
    repository_root = repository_root.resolve()
    inventory = discover_files(repository_root)

    indexed_files = []
    all_symbols = []
    all_imports = []
    all_calls = []
    errors = []

    for file_info in inventory["python_files"]:
        relative_path = file_info["path"]
        file_path = (repository_root / relative_path).resolve()

        if not file_path.is_relative_to(repository_root):
            continue

        parsed = PythonParser.parse_file(file_path, repository_root)

        if parsed["status"] == "error":
            errors.append({
                "file": relative_path,
                "error": parsed["error"],
            })
            continue

        extracted = extract_symbols(
            parsed["tree"],
            relative_path,
            parsed["source"],
        )

        indexed_files.append({
            "path": relative_path,
            "module": extracted["module"],
            "symbol_count": len(extracted["symbols"]),
            "import_count": len(extracted["imports"]),
            "call_count": len(extracted["calls"]),
        })

        all_symbols.extend(extracted["symbols"])
        all_imports.extend(extracted["imports"])
        all_calls.extend(extracted["calls"])

    return {
        "project_id": project_id,
        "indexed_at": datetime.now(UTC).isoformat(),
        "summary": {
            "total_files": inventory["total_files"],
            "python_files": inventory["python_files_count"],
            "indexed_files": len(indexed_files),
            "failed_files": len(errors),
            "total_symbols": len(all_symbols),
            "total_imports": len(all_imports),
            "total_calls": len(all_calls),
        },
        "files": indexed_files,
        "symbols": all_symbols,
        "imports": all_imports,
        "calls": all_calls,
        "errors": errors,
    }


def index_repository(project_id: str):

    project = get_project(project_id)

    if not project:
        raise ValueError("Project not found")

    try:
        repository_root = get_working_copy(project)
    except OSError as error:
        raise ValueError("Repository directory is unavailable") from error

    index_data = build_index_for_directory(repository_root, project_id=project_id)
    errors = index_data["errors"]

    save_index(project_id, index_data)
    # P05's versioned, pure-engine artifacts coexist with this legacy index so existing
    # graph/API clients keep their established JSON shape.
    index_revision(project_id, repository_root, "baseline")
    index_revision(project_id, repository_root, "working")

    project["indexing_status"] = ("completed" if not errors else "partial")
    project["indexed_at"] = index_data["indexed_at"]
    project["index_summary"] = index_data["summary"]

    save_metadata(project)

    return index_data
