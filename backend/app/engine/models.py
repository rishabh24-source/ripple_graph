"""Typed value objects shared by the pure analysis engine."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, Field


class AnalysisConfig(BaseModel):
    """Analysis switches are explicit so an output can always be reproduced."""

    map_deleted_lines: bool = True
    map_module_level_changes: bool = True
    detect_renames: bool = True
    rename_similarity_threshold: float = Field(default=0.85, ge=0, le=1)
    include_cosmetic_changes: bool = True
    max_depth: int = Field(default=3, ge=0)
    include_import_edges: bool = True
    include_inheritance_edges: bool = True

    def stable_hash(self) -> str:
        """Hash canonical JSON rather than object repr, whose ordering is not a contract."""
        raw = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()


class Parameter(BaseModel):
    name: str
    kind: str
    annotation: str | None = None
    default: str | None = None


class Symbol(BaseModel):
    id: str
    name: str
    qualified_name: str
    kind: str
    file: str
    start_line: int
    end_line: int
    parameters: list[Parameter] = Field(default_factory=list)
    return_annotation: str | None = None
    decorators: list[str] = Field(default_factory=list)
    bases: list[str] = Field(default_factory=list)
    class_statements: list[str] = Field(default_factory=list)
    docstring: str | None = None
    body_hash: str
    full_hash: str


class FileRecord(BaseModel):
    path: str
    content_hash: str
    symbols: list[Symbol] = Field(default_factory=list)
    parse_error: str | None = None


class RevisionIndex(BaseModel):
    version: Literal[2] = 2
    files: list[FileRecord]


class AtomicChange(BaseModel):
    kind: Literal["added", "deleted", "body_changed", "signature_changed", "bases_changed", "docstring_only", "cosmetic", "renamed", "moved"]
    before: Symbol | None = None
    after: Symbol | None = None
    details: dict[str, object] = Field(default_factory=dict)
