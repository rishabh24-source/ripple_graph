"""Application adapter between git-backed revisions and the pure engine."""

from __future__ import annotations

import io
import json
import tarfile
import tokenize
from pathlib import Path

from app.engine.indexer import index_sources
from app.engine.models import RevisionIndex
from app.ingestion.file_discovery import discover_files
from app.services.working_copy import BASELINE_REF, run_git
from app.storage.layout import get_storage_layout


def _engine_path(project_id: str, revision_id: str) -> Path:
    return get_storage_layout().revision(project_id, revision_id) / "engine-index.json"


def load_revision_index(project_id: str, revision_id: str) -> RevisionIndex | None:
    """Load an engine artifact independently of the legacy index contract."""
    path = _engine_path(project_id, revision_id)
    return RevisionIndex.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


def _baseline_sources(root: Path) -> dict[str, str]:
    """Read the baseline in one git invocation; per-file `show` is prohibitive at scale."""
    archive = run_git(root, "archive", "--format=tar", BASELINE_REF)
    result: dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as contents:
        for member in contents:
            if not member.isfile() or not member.name.endswith(".py"):
                continue
            stream = contents.extractfile(member)
            if stream is not None:
                result[member.name] = stream.read().decode("utf-8", errors="replace")
    return result


def _working_sources(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for file_info in discover_files(root)["python_files"]:
        path = str(file_info["path"])
        file = root / path
        try:
            with tokenize.open(file) as handle:
                result[path] = handle.read()
        except (OSError, UnicodeError, SyntaxError):
            # The engine will represent syntactically invalid source; unreadable files remain excluded.
            continue
    return result


def index_revision(project_id: str, root: Path, revision_id: str) -> RevisionIndex:
    """Index immutable baseline or working files without executing repository code."""
    sources = _baseline_sources(root) if revision_id == "baseline" else _working_sources(root)
    previous = load_revision_index(project_id, revision_id)
    index = index_sources(sources, previous)
    path = _engine_path(project_id, revision_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(index.model_dump(mode="json"), sort_keys=True), encoding="utf-8")
    temporary.replace(path)
    return index
