
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    File,
    Header,
    HTTPException,
    Query,
    UploadFile,
)
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.graph.graph_service import load_graph
from app.impact.change_impact_service import analyze_code_change
from app.impact.impact_analyzer import analyze_symbol_impact
from app.indexing.indexing_service import load_index
from app.schemas.job import JobAccepted
from app.schemas.project import GitImportRequest
from app.services.jobs import enqueue
from app.services.project_service import (
    get_project,
    get_working_copy,
    import_git,
    import_zip,
    initialise_storage,
    list_projects,
)
from app.services.test_runner import resolve_test_targets
from app.services.working_copy import preview_file, project_tree
from app.storage.layout import get_storage_layout


class AnalyzeDiffRequest(BaseModel):
    diff: str = Field(min_length=1)
    max_depth: int = Field(default=3, ge=1, le=10)


class RunTestsRequest(BaseModel):
    """Validated test names or pytest node IDs to execute in the project's working copy."""

    tests: list[str] = Field(min_length=1, examples=[["test_create_order", "test_quote"]])

router = APIRouter(
    prefix="/api/v1/projects",
    tags=["Projects"]
)

@router.post("/upload")
async def upload_project(file: UploadFile = File(...)):

    initialise_storage()

    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP file"
        )

    temporary_path = get_storage_layout().uploads / f"{uuid.uuid4()}.zip"

    try:
        size = 0

        with temporary_path.open("wb") as output:

            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                size += len(chunk)

                if size > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Upload exceeds {settings.max_upload_mb} MB limit"
                    )

                output.write(chunk)

        if not zipfile_is_valid(temporary_path):
            raise HTTPException(
                status_code=400,
                detail="Invalid ZIP archive"
            )

        project = await run_in_threadpool(import_zip, temporary_path)

        return project

    except HTTPException:
        raise

    except (ValueError, RuntimeError, OSError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    finally:
        temporary_path.unlink(missing_ok=True)
        await file.close()


def zipfile_is_valid(path: Path):
    import zipfile
    return zipfile.is_zipfile(path)


@router.post("/git")
def import_git_repository(request: GitImportRequest):

    try:
        return import_git(str(request.repository_url))

    except (ValueError, RuntimeError, OSError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error


@router.get("")
def get_projects():
    return list_projects()


@router.get("/{project_id}")
def get_project_details(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return {
        key: value
        for key, value in project.items()
        if key != "repository_path"
    }


@router.get("/{project_id}/files")
def get_project_files(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    files = project["statistics"]["python_files"]

    return {
        "project_id": project_id,
        "files": files
    }


@router.post("/{project_id}/index", status_code=202, response_model=JobAccepted)
def start_project_indexing(
    project_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    job = enqueue(project_id, "index", {"project_id": project_id}, idempotency_key)
    return {"job_id": job.id, "status_url": f"/api/v1/jobs/{job.id}"}


@router.get("/{project_id}/index")
def get_index_status(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    index = load_index(project_id)

    return {
        "project_id": project_id,
        "indexing_status": project["indexing_status"],
        "summary": index["summary"] if index else None,
        "indexed_at": project.get("indexed_at")
    }


@router.get("/{project_id}/symbols")
def get_project_symbols(
    project_id: str,
    file: str | None = Query(default=None)
):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    index = load_index(project_id)

    if index is None:
        raise HTTPException(
            status_code=409,
            detail="Repository has not been indexed yet"
        )

    symbols = index["symbols"]

    if file:
        symbols = [
            symbol for symbol in symbols
            if symbol["file"] == file
        ]

    return {
        "project_id": project_id,
        "total": len(symbols),
        "symbols": symbols
    }


def working_copy_for(project_id: str) -> Path:
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        return get_working_copy(project)
    except (ValueError, OSError) as error:
        raise HTTPException(status_code=409, detail="Working copy is unavailable") from error


@router.get("/{project_id}/tree")
def get_project_tree(project_id: str):
    root = working_copy_for(project_id)
    try:
        return {"project_id": project_id, "tree": project_tree(root)}
    except (ValueError, OSError) as error:
        raise HTTPException(status_code=409, detail="Unable to read the working tree") from error


@router.get("/{project_id}/file")
def get_project_file(project_id: str, path: str = Query(...)):
    root = working_copy_for(project_id)

    try:
        content = preview_file(root, path)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except OverflowError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except (ValueError, OSError, SyntaxError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail=f"Unable to read file: {error}") from error

    return {
        "path": path,
        "content": content,
        "line_count": len(content.splitlines())
    }


@router.post("/{project_id}/graph", status_code=202, response_model=JobAccepted)
def create_project_graph(
    project_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if not get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    job = enqueue(project_id, "graph", {"project_id": project_id}, idempotency_key)
    return {"job_id": job.id, "status_url": f"/api/v1/jobs/{job.id}"}


@router.get("/{project_id}/graph")
def get_project_graph(project_id: str):
    try:
        get_project(project_id)
        graph = load_graph(project_id)

        return {
            "nodes": [
                {
                    "id": node_id,
                    **attributes,
                }
                for node_id, attributes in graph.nodes(data=True)
            ],
            "edges": [
                {
                    "source": source,
                    "target": target,
                    **attributes,
                }
                for source, target, attributes in graph.edges(data=True)
            ],
            "summary": {
                "nodes": graph.number_of_nodes(),
                "edges": graph.number_of_edges(),
            },
        }

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error


@router.get("/{project_id}/impact-neighborhood")
def get_impact_neighborhood(
    project_id: str,
    symbol_id: str,
    max_depth: int = Query(default=3, ge=1, le=10),
):
    try:
        get_project(project_id)

        graph = load_graph(project_id)

        result = analyze_symbol_impact(
            graph=graph,
            symbol_id=symbol_id,
            max_depth=max_depth,
        )

        return {
            "project_id": project_id,
            "status": "completed",
            **result,
        }

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error


@router.post("/{project_id}/analyze-diff", deprecated=True)
def analyze_project_diff(
    project_id: str,
    request: AnalyzeDiffRequest,
):
    try:
        get_project(project_id)

        result = analyze_code_change(
            project_id=project_id,
            diff_text=request.diff,
            max_depth=request.max_depth,
        )

        return result

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error


@router.post("/{project_id}/tests/run", status_code=202, response_model=JobAccepted)
def run_project_tests(
    project_id: str,
    request: RunTestsRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue isolated pytest execution for the selected impacted tests."""
    if not settings.enable_test_runner:
        raise HTTPException(status_code=403, detail="Test runner is disabled by configuration")
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        root = get_working_copy(project)
        resolve_test_targets(project_id, root, request.tests)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    job = enqueue(
        project_id,
        "run_tests",
        {"project_id": project_id, "tests": request.tests},
        idempotency_key,
    )
    return {"job_id": job.id, "status_url": f"/api/v1/jobs/{job.id}"}



