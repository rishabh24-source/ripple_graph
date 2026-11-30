"""Safe working-copy editing and baseline comparison endpoints."""

import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.database.models import Revision
from app.database.repositories import save_revision
from app.ingestion.zip_handler import extract_zip
from app.services.project_service import get_project, get_working_copy
from app.services.working_copy import (
    changes,
    delete_file,
    project_lock,
    reset_baseline,
    revert_file,
    tree_fingerprint,
    working_diff,
    write_file,
)

router = APIRouter(prefix="/api/v1/projects", tags=["Changes"])


class FileWriteRequest(BaseModel):
    """UTF-8 text is deliberately required so binary blobs cannot enter an edit route."""

    content: str = Field(examples=["print('updated')\n"])
    base_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class FileMutationResponse(BaseModel):
    path: str
    status: str
    sha256: str | None = None
    fingerprint: str


class ChangeFileResponse(BaseModel):
    """A single file entry in a deterministic working-tree change summary."""

    path: str
    status: str
    added: int
    deleted: int
    binary: bool


class ChangeSummaryResponse(BaseModel):
    files: int
    added: int
    deleted: int


class ChangesResponse(BaseModel):
    """The public response contract for baseline-versus-working-tree changes."""

    files: list[ChangeFileResponse]
    summary: ChangeSummaryResponse
    fingerprint: str
    truncated: bool


class WorkingDiffResponse(BaseModel):
    """Unified git diff between the project baseline and current working copy."""

    diff: str
    has_changes: bool


def _root(project_id: str) -> Path:
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return get_working_copy(project)


def _bump(project_id: str, root: Path) -> str:
    fingerprint = tree_fingerprint(root)
    save_revision(
        Revision(
            id=f"{project_id}:working",
            project_id=project_id,
            kind="working",
            fingerprint=fingerprint,
        )
    )
    return fingerprint


def _error(error: Exception) -> HTTPException:
    if isinstance(error, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, OverflowError):
        return HTTPException(status_code=413, detail=str(error))
    if isinstance(error, UnicodeError):
        return HTTPException(status_code=400, detail=str(error))
    return HTTPException(status_code=400, detail=str(error))


@router.put("/{project_id}/file", response_model=FileMutationResponse)
def put_file(
    project_id: str, request: FileWriteRequest, path: str = Query(..., examples=["src/example.py"])
):
    root = _root(project_id)
    with project_lock(project_id):
        try:
            digest = write_file(root, path, request.content, request.base_sha256)
            return {
                "path": path,
                "status": "saved",
                "sha256": digest,
                "fingerprint": _bump(project_id, root),
            }
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail={"current_sha256": str(error)}) from error
        except (ValueError, OSError, OverflowError, UnicodeError) as error:
            raise _error(error) from error


@router.delete("/{project_id}/file", response_model=FileMutationResponse)
def remove_file(project_id: str, path: str = Query(..., examples=["src/example.py"])):
    root = _root(project_id)
    with project_lock(project_id):
        try:
            delete_file(root, path)
            return {"path": path, "status": "deleted", "fingerprint": _bump(project_id, root)}
        except (ValueError, OSError) as error:
            raise _error(error) from error


@router.post("/{project_id}/file/revert", response_model=FileMutationResponse)
def restore_file(project_id: str, path: str = Query(..., examples=["src/example.py"])):
    root = _root(project_id)
    with project_lock(project_id):
        try:
            status = revert_file(root, path)
            return {"path": path, "status": status, "fingerprint": _bump(project_id, root)}
        except (ValueError, OSError) as error:
            raise _error(error) from error


@router.get("/{project_id}/changes", response_model=ChangesResponse)
def get_changes(project_id: str):
    root = _root(project_id)
    with project_lock(project_id):
        return changes(root)


@router.get("/{project_id}/diff", response_model=WorkingDiffResponse)
def get_working_diff(project_id: str):
    """Return the unified git diff for all unsaved/edited changes in the working copy."""
    root = _root(project_id)
    with project_lock(project_id):
        diff_text = working_diff(root)
        return {"diff": diff_text, "has_changes": bool(diff_text.strip())}


@router.post("/{project_id}/baseline/reset")
def baseline_reset(project_id: str):
    root = _root(project_id)
    with project_lock(project_id):
        try:
            commit = reset_baseline(root)
            fingerprint = _bump(project_id, root)
            save_revision(
                Revision(
                    id=f"{project_id}:baseline",
                    project_id=project_id,
                    kind="baseline",
                    fingerprint=fingerprint,
                )
            )
            return {"status": "reset", "baseline": commit, "fingerprint": fingerprint}
        except (ValueError, OSError) as error:
            raise _error(error) from error


@router.post("/{project_id}/compare")
async def compare_zip(project_id: str, file: UploadFile = File(...)):
    """Compare an untrusted archive in a disposable copy, never mutating project data."""
    root = _root(project_id)
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a ZIP file")
    with (
        project_lock(project_id),
        tempfile.TemporaryDirectory(prefix="ripple-compare-") as temporary,
    ):
        temporary_root = Path(temporary)
        archive = temporary_root / f"{uuid.uuid4()}.zip"
        try:
            data = await file.read()
            archive.write_bytes(data)
            extracted = extract_zip(archive, temporary_root / "extracted")
            # A byte-preserving copy of the baseline makes git's normal diff the source of truth.
            # Use git archive through Python's tar reader without invoking a shell.
            import io
            import tarfile

            from app.services.working_copy import run_git

            payload = run_git(root, "archive", "--format=tar", "refs/ripplegraph/baseline")
            with tarfile.open(fileobj=io.BytesIO(payload)) as tar:
                tar.extractall(temporary_root / "repo", filter="data")
            repo = temporary_root / "repo"
            run_git(repo, "init", "--quiet", "--template=")
            run_git(repo, "add", "--all")
            run_git(
                repo,
                "-c",
                "user.name=RippleGraph",
                "-c",
                "user.email=ripplegraph@localhost",
                "commit",
                "--quiet",
                "-m",
                "baseline",
            )
            import shutil

            for child in repo.iterdir():
                if child.name == ".git":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
            shutil.copytree(extracted, repo, dirs_exist_ok=True)
            return changes(repo)
        except (ValueError, OSError, EOFError) as error:
            raise _error(error) from error
        finally:
            await file.close()
