from alembic.config import Config
from sqlalchemy import URL, create_engine, event, make_url, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from alembic import command
from app.config import BACKEND_ROOT, settings
from app.database.models import Base


def create_database_engine(database_url: str | URL):
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")

    options = {}
    if url.get_backend_name() == "sqlite" and url.database in {None, "", ":memory:"}:
        options.update(poolclass=StaticPool, connect_args={"check_same_thread": False})

    database_engine = create_engine(url, pool_pre_ping=True, **options)
    if url.get_backend_name() == "sqlite":
        @event.listens_for(database_engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    return database_engine


engine = create_database_engine(
    settings.database_url
    or URL.create("sqlite", database=str((settings.storage_path / "ripplegraph.db").resolve()))
)
SessionLocal = sessionmaker(bind=engine)


def initialise_database():
    if settings.db_auto_migrate:
        command.upgrade(alembic_config(), "head")
    else:
        Base.metadata.create_all(engine)


def alembic_config(database_url: str | None = None) -> Config:
    """Build Alembic configuration independent of the process working directory."""
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    url = database_url or engine.url.render_as_string(hide_password=False)
    config.set_main_option("sqlalchemy.url", url)
    return config


def check_database():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
