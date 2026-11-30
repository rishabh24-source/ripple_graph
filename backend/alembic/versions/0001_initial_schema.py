"""Create the existing schema and revision records."""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("project_type", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("indexing_status", sa.String(), nullable=False),
        sa.Column("repository_path", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("statistics", sa.JSON(), nullable=False),
        sa.Column("indexed_at", sa.String(), nullable=True),
        sa.Column("index_summary", sa.JSON(none_as_null=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_projects_created_at", "projects", ["created_at"])
    op.create_table(
        "analyses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analyses_project_id", "analyses", ["project_id"])
    op.create_table(
        "index_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("summary", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_index_runs_project_id", "index_runs", ["project_id"])
    op.create_table(
        "revisions",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "baseline", "working", name="revision_kind", native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_revisions_created_at", "revisions", ["created_at"])
    op.create_index("ix_revisions_fingerprint", "revisions", ["fingerprint"])
    op.create_index("ix_revisions_project_id", "revisions", ["project_id"])
    op.create_table(
        "suggestions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_suggestions_analysis_id", "suggestions", ["analysis_id"])


def downgrade() -> None:
    op.drop_index("ix_suggestions_analysis_id", table_name="suggestions")
    op.drop_table("suggestions")
    op.drop_index("ix_revisions_project_id", table_name="revisions")
    op.drop_index("ix_revisions_fingerprint", table_name="revisions")
    op.drop_index("ix_revisions_created_at", table_name="revisions")
    op.drop_table("revisions")
    op.drop_index("ix_index_runs_project_id", table_name="index_runs")
    op.drop_table("index_runs")
    op.drop_index("ix_analyses_project_id", table_name="analyses")
    op.drop_table("analyses")
    op.drop_index("ix_projects_created_at", table_name="projects")
    op.drop_table("projects")

