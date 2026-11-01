
from pydantic import BaseModel, HttpUrl, Field


class GitImportRequest(BaseModel):
    repository_url: HttpUrl


class ProjectResponse(BaseModel):
    id: str
    name: str
    source: str
    language: str
    project_type: str
    status: str
    indexing_status: str
    created_at: str
    statistics: dict


class ProjectFile(BaseModel):
    path: str
    name: str
    size: int
