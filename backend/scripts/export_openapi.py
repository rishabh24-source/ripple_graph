"""Write the FastAPI-generated OpenAPI schema for frontend contract validation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app


def main() -> None:
    """Serialize the application schema deterministically to the requested file."""
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/export_openapi.py <output-path>")
    destination = Path(sys.argv[1])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
