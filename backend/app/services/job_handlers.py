"""Application job handlers kept separate from generic queue mechanics."""

from app.graph.graph_service import build_and_save_graph
from app.indexing.indexing_service import index_repository
from app.services.jobs import JobContext, job_handler


@job_handler("index")
def index_handler(context: JobContext, params: dict) -> dict:
    context.progress(5, "Discovering and indexing repository")
    result = index_repository(params["project_id"])
    context.progress(95, "Index saved")
    return {"summary": result["summary"], "errors": result["errors"]}


@job_handler("graph")
def graph_handler(context: JobContext, params: dict) -> dict:
    context.progress(10, "Loading index")
    result = build_and_save_graph(params["project_id"])
    context.progress(95, "Graph saved")
    return result
