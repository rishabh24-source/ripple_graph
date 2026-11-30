from datetime import UTC, datetime

from sqlalchemy import JSON, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat()


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)
    language: Mapped[str] = mapped_column(String)
    project_type: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    indexing_status: Mapped[str] = mapped_column(String)
    repository_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String, index=True, default=utc_timestamp)
    statistics: Mapped[dict] = mapped_column(JSON)
    indexed_at: Mapped[str | None] = mapped_column(String)
    index_summary: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))

    def as_metadata(self) -> dict:
        metadata = {
            column.key: getattr(self, column.key) for column in self.__table__.columns
        }
        return {key: value for key, value in metadata.items() if value is not None}


class IndexRun(Base):
    __tablename__ = "index_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    status: Mapped[str] = mapped_column(String)
    created_at: Mapped[str] = mapped_column(String, default=utc_timestamp)
    summary: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    errors: Mapped[list] = mapped_column(JSON, default=list)


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    created_at: Mapped[str] = mapped_column(String, default=utc_timestamp)
    result: Mapped[dict] = mapped_column(JSON)


class Suggestion(Base):
    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), index=True)
    created_at: Mapped[str] = mapped_column(String, default=utc_timestamp)
    content: Mapped[str] = mapped_column(Text)


class Revision(Base):
    __tablename__ = "revisions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(
        Enum("baseline", "working", name="revision_kind", native_enum=False, create_constraint=True)
    )
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[str] = mapped_column(String, index=True, default=utc_timestamp)


class Job(Base):
    """Durable unit of work; leases make process crashes recoverable."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("project_id", "kind", "idempotency_key", name="uq_job_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(50), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    progress: Mapped[int] = mapped_column(default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    result_ref: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    error: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    lease_expires_at: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    heartbeat_at: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, index=True, default=utc_timestamp)
    started_at: Mapped[str | None] = mapped_column(String, nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
