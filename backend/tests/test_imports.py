"""Smoke tests for the importability of every application module."""

import importlib
from pathlib import Path


def test_every_app_module_imports() -> None:
    """Catch placeholder and implementation modules with broken import-time dependencies."""
    app_root = Path(__file__).parents[1] / "app"
    modules = sorted(
        ".".join(path.relative_to(app_root.parent).with_suffix("").parts)
        for path in app_root.rglob("*.py")
        if "__pycache__" not in path.parts
    )

    for module in modules:
        importlib.import_module(module)

