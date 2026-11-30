"""Canonical and legacy-compatible storage paths.

Keeping all path knowledge here prevents later services from silently inventing incompatible
layouts and lets existing installations migrate without moving user data eagerly.
"""

from dataclasses import dataclass
from pathlib import Path

from app.config import settings


@dataclass(frozen=True)
class StorageLayout:
    root: Path

    @property
    def projects(self) -> Path:
        return self.root / "projects"

    @property
    def uploads(self) -> Path:
        return self.root / "uploads"

    @property
    def legacy_repositories(self) -> Path:
        return self.root / "repositories"

    @property
    def legacy_indexes(self) -> Path:
        return self.root / "indexes"

    def project(self, project_id: str) -> Path:
        return self.projects / project_id

    def source(self, project_id: str) -> Path:
        return self.project(project_id) / "source"

    def working(self, project_id: str) -> Path:
        return self.project(project_id) / "working"

    def revision(self, project_id: str, revision_id: str) -> Path:
        return self.project(project_id) / "revisions" / revision_id

    def index(self, project_id: str, revision_id: str = "working") -> Path:
        return self.revision(project_id, revision_id) / "index.json"

    def graph(self, project_id: str, revision_id: str = "working") -> Path:
        return self.revision(project_id, revision_id) / "graph.json"

    def vectors(self, project_id: str, revision_id: str) -> Path:
        return self.project(project_id) / "vectors" / revision_id

    def run(self, project_id: str, run_id: str) -> Path:
        return self.project(project_id) / "runs" / run_id

    def existing_project(self, project_id: str) -> Path:
        canonical = self.project(project_id)
        legacy = self.legacy_repositories / project_id
        return canonical if canonical.exists() or not legacy.exists() else legacy

    def legacy_metadata_paths(self) -> list[Path]:
        return sorted(self.legacy_repositories.glob("*/project.json"))

    def existing_working(self, project_id: str) -> Path:
        project = self.existing_project(project_id)
        return project / "working"

    def existing_index(self, project_id: str, revision_id: str = "working") -> Path:
        canonical = self.index(project_id, revision_id)
        legacy = self.legacy_indexes / project_id / "index.json"
        return canonical if canonical.exists() or not legacy.exists() else legacy

    def existing_graph(self, project_id: str, revision_id: str = "working") -> Path:
        canonical = self.graph(project_id, revision_id)
        legacy = self.legacy_indexes / project_id / "graph.json"
        return canonical if canonical.exists() or not legacy.exists() else legacy


def get_storage_layout() -> StorageLayout:
    """Resolve settings at call time so tests and commands can safely override storage."""
    return StorageLayout(settings.storage_path.resolve())

