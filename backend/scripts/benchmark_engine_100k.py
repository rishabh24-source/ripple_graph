"""Measured, reproducible 100k-LOC pure-engine indexing benchmark."""

from __future__ import annotations

import json
import time
import tracemalloc

from app.engine.indexer import index_sources


def main() -> None:
    lines_per_file = 100
    files = 1_000
    sources = {
        f"package/module_{number:04d}.py": "".join(
            f"def function_{number}_{line}():\n    return {line}\n" for line in range(lines_per_file // 2)
        )
        for number in range(files)
    }
    loc = sum(source.count("\n") for source in sources.values())
    tracemalloc.start()
    started = time.perf_counter()
    index = index_sources(sources)
    elapsed = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(json.dumps({"loc": loc, "files": files, "symbols": sum(len(item.symbols) for item in index.files), "runtime_seconds": round(elapsed, 3), "peak_memory_bytes": peak}, sort_keys=True))


if __name__ == "__main__":
    main()
