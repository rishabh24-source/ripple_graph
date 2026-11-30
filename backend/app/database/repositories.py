"""Typed persistence helpers that keep SQLAlchemy sessions out of API and service code."""

from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import database
from app.database.models import Project, Revision


def _sessions() -> Callable[..., Session]:
    return database.SessionLocal


def save_project(metadata: dict[str, Any]) -> None:
    with _sessions().begin() as session:
        session.merge(Project(**metadata))


def find_project(project_id: str) -> dict[str, Any] | None:
    with _sessions()() as session:
        project = session.get(Project, project_id)
        return project.as_metadata() if project else None


def find_projects() -> list[dict[str, Any]]:
    with _sessions()() as session:
        projects = session.scalars(select(Project).order_by(Project.created_at.desc()))
        return [project.as_metadata() for project in projects]


def save_revision(revision: Revision) -> None:
    with _sessions().begin() as session:
        session.merge(revision)

