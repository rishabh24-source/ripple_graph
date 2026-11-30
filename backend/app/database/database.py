from sqlalchemy import URL, create_engine, event, make_url, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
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
    Base.metadata.create_all(engine)


def check_database():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
