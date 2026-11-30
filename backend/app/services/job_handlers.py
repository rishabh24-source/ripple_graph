"""Application job handlers kept separate from generic queue mechanics."""

from app.graph.graph_service import build_and_save_graph
from app.indexing.indexing_service import index_repository
from app.services.jobs import JobContext, job_handler
from app.services.test_runner import run_impacted_tests
from app.telemetry import trace_span


@job_handler("index")
def index_handler(context: JobContext, params: dict) -> dict:
    context.progress(5, "Discovering and indexing repository")
    with trace_span("indexing", {"project_id": params["project_id"]}):
        result = index_repository(params["project_id"])
    context.progress(95, "Index saved")
    return {"summary": result["summary"], "errors": result["errors"]}


@job_handler("graph")
def graph_handler(context: JobContext, params: dict) -> dict:
    context.progress(10, "Loading index")
    with trace_span("graph_build", {"project_id": params["project_id"]}):
        result = build_and_save_graph(params["project_id"])
    context.progress(95, "Graph saved")
    return result


@job_handler("run_tests")
def run_tests_handler(context: JobContext, params: dict) -> dict:
    """Execute impacted pytest targets in an isolated subprocess."""
    context.progress(10, "Resolving impacted tests")
    with trace_span("test_runner", {"project_id": params["project_id"]}):
        context.progress(30, "Running pytest in isolated subprocess")
        result = run_impacted_tests(params["project_id"], params["tests"])
    context.progress(95, f"Tests {result['status']}")
    return result
