"""Lightweight Prometheus metrics exporter and OpenTelemetry-compatible span tracer."""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager
from typing import Any

from fastapi import Request, Response

logger = logging.getLogger("ripplegraph.telemetry")

_LOCK = threading.Lock()
_COUNTERS: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
_SUMMARIES: dict[tuple[str, tuple[tuple[str, str], ...]], list[float]] = {}  # [count, sum]
_RECENT_SPANS: list[dict[str, Any]] = []
_MAX_RECENT_SPANS = 50


def inc_counter(name: str, labels: dict[str, str] | None = None, value: float = 1.0) -> None:
    """Increment a Prometheus counter in a thread-safe manner."""
    key_labels = tuple(sorted((labels or {}).items()))
    with _LOCK:
        _COUNTERS[(name, key_labels)] += value


def observe_duration(name: str, seconds: float, labels: dict[str, str] | None = None) -> None:
    """Record a duration observation in seconds for Prometheus summary metrics."""
    key_labels = tuple(sorted((labels or {}).items()))
    with _LOCK:
        bucket = _SUMMARIES.setdefault((name, key_labels), [0.0, 0.0])
        bucket[0] += 1.0
        bucket[1] += max(0.0, seconds)


@contextmanager
def trace_span(operation: str, attributes: dict[str, Any] | None = None):
    """Context manager that records an OpenTelemetry-style span and duration metric."""
    trace_id = uuid.uuid4().hex
    span_id = uuid.uuid4().hex[:16]
    start = time.perf_counter()
    status = "ok"
    try:
        yield {"trace_id": trace_id, "span_id": span_id, "operation": operation}
    except Exception:
        status = "error"
        raise
    finally:
        elapsed = time.perf_counter() - start
        observe_duration(f"ripplegraph_{operation}_duration_seconds", elapsed)
        span = {
            "trace_id": trace_id,
            "span_id": span_id,
            "operation": operation,
            "duration_ms": round(elapsed * 1000, 2),
            "status": status,
            "attributes": attributes or {},
        }
        with _LOCK:
            _RECENT_SPANS.append(span)
            if len(_RECENT_SPANS) > _MAX_RECENT_SPANS:
                _RECENT_SPANS.pop(0)
        logger.info("span=%s", json.dumps(span, default=str))


def _format_labels(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    parts = [f'{k}="{str(v).replace(chr(34), "")}"' for k, v in labels]
    return "{" + ",".join(parts) + "}"


def render_prometheus_metrics() -> str:
    """Render all collected counters and summaries in Prometheus text exposition format."""
    lines: list[str] = []
    with _LOCK:
        counters = dict(_COUNTERS)
        summaries = {k: list(v) for k, v in _SUMMARIES.items()}

    emitted_headers: set[str] = set()
    for (name, labels), val in sorted(counters.items()):
        if name not in emitted_headers:
            lines.append(f"# TYPE {name} counter")
            emitted_headers.add(name)
        lines.append(f"{name}{_format_labels(labels)} {val}")

    for (name, labels), (count, total) in sorted(summaries.items()):
        if name not in emitted_headers:
            lines.append(f"# TYPE {name} summary")
            emitted_headers.add(name)
        lbl = _format_labels(labels)
        lines.append(f"{name}_count{lbl} {int(count)}")
        lines.append(f"{name}_sum{lbl} {total:.6f}")

    return "\n".join(lines) + ("\n" if lines else "")


def get_telemetry_summary() -> dict[str, Any]:
    """Return JSON snapshot of recent traces and metric totals."""
    with _LOCK:
        return {
            "counters": {
                f"{name}{_format_labels(labels)}": val
                for (name, labels), val in sorted(_COUNTERS.items())
            },
            "timings": {
                f"{name}{_format_labels(labels)}": {
                    "count": int(vals[0]),
                    "total_seconds": round(vals[1], 4),
                    "avg_ms": round((vals[1] / vals[0]) * 1000, 2) if vals[0] > 0 else 0.0,
                }
                for (name, labels), vals in sorted(_SUMMARIES.items())
            },
            "recent_spans": list(reversed(_RECENT_SPANS[-10:])),
        }


async def telemetry_middleware(request: Request, call_next) -> Response:
    """FastAPI HTTP middleware recording request count and latency."""
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        elapsed = time.perf_counter() - start
        path = request.url.path
        if path != "/metrics":
            inc_counter(
                "ripplegraph_http_requests_total",
                {"method": request.method, "path": path, "status": str(status_code)},
            )
            observe_duration(
                "ripplegraph_http_request_duration_seconds",
                elapsed,
                {"method": request.method},
            )
