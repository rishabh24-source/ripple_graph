"""Pure, deterministic analysis primitives.

This package deliberately has no dependency on HTTP, persistence, or settings so it can be
used by the CLI and evaluation harnesses as well as the application adapters.
"""

from .changes import extract_changes, minimal_affecting_changes
from .indexer import index_sources
from .mapping import map_diff_lines
from .models import AnalysisConfig, AtomicChange, RevisionIndex

__all__ = ["AnalysisConfig", "AtomicChange", "RevisionIndex", "extract_changes", "index_sources", "map_diff_lines", "minimal_affecting_changes"]
