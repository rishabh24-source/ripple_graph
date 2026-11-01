
import json

from datetime import datetime, timezone
from pathlib import Path

from app.services.project_service import (
    PROJECT_ROOT,
    get_project,
    save_metadata,
)

from app.ingestion.file_discovery import discover_files

from app.indexing.python_parser import PythonParser
from app.indexing.symbol_extractor import extract_symbols


INDEX_ROOT = PROJECT_ROOT / "storage" / "indexes"


def save_index(project_id: str, index_data: dict):

    index_dir = INDEX_ROOT / project_id
    index_dir.mkdir(parents=True, exist_ok=True)

    index_path = index_dir / "index.json"
    temporary_path = index_dir / "index.json.tmp"

    temporary_path.write_text(
        json.dumps(index_data, indent=2),
        encoding="utf-8"
    )

    temporary_path.replace(index_path)


def load_index(project_id: str):

    index_path = INDEX_ROOT / project_id / "index.json"

    if not index_path.exists():
        return None

    return json.loads(
        index_path.read_text(encoding="utf-8")
    )


def index_repository(project_id: str):

    project = get_project(project_id)

    if not project:
        raise ValueError("Project not found")

    repository_root = Path(
        project["repository_path"]
    ).resolve()

    if not repository_root.is_dir():
        raise ValueError("Repository directory is unavailable")

    inventory = discover_files(repository_root)

    indexed_files = []
    all_symbols = []
    all_imports = []
    all_calls = []
    errors = []

    for file_info in inventory["python_files"]:

        relative_path = file_info["path"]

        file_path = (
            repository_root / relative_path
        ).resolve()

        if not file_path.is_relative_to(repository_root):
            continue

        parsed = PythonParser.parse_file(
            file_path,
            repository_root
        )

        if parsed["status"] == "error":

            errors.append({
                "file": relative_path,
                "error": parsed["error"]
            })

            continue

        extracted = extract_symbols(
            parsed["tree"],
            relative_path,
            parsed["source"]
        )

        indexed_files.append({
            "path": relative_path,
            "module": extracted["module"],
            "symbol_count": len(extracted["symbols"]),
            "import_count": len(extracted["imports"]),
            "call_count": len(extracted["calls"])
        })

        all_symbols.extend(extracted["symbols"])
        all_imports.extend(extracted["imports"])
        all_calls.extend(extracted["calls"])

    index_data = {
        "project_id": project_id,
        "indexed_at": datetime.now(timezone.utc).isoformat(),

        "summary": {
            "total_files": inventory["total_files"],
            "python_files": inventory["python_files_count"],
            "indexed_files": len(indexed_files),
            "failed_files": len(errors),
            "total_symbols": len(all_symbols),
            "total_imports": len(all_imports),
            "total_calls": len(all_calls)
        },

        "files": indexed_files,
        "symbols": all_symbols,
        "imports": all_imports,
        "calls": all_calls,
        "errors": errors
    }

    save_index(project_id, index_data)

    project["indexing_status"] = ("completed" if not errors else "partial")
    project["indexed_at"] = index_data["indexed_at"]
    project["index_summary"] = index_data["summary"]

    save_metadata(project)

    return index_data
