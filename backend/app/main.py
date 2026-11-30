from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.api.changes import router as changes_router
from app.api.jobs import router as jobs_router
from app.api.projects import router as projects_router
from app.config import settings
from app.database.database import check_database, engine, initialise_database
from app.services import job_handlers  # noqa: F401
from app.services.jobs import WorkerThread
from app.services.project_service import import_legacy_metadata, initialise_storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = None
    try:
        initialise_storage()
        initialise_database()
        import_legacy_metadata()
        if settings.worker_mode == "inline":
            worker = WorkerThread()
            worker.start()
        yield
    finally:
        if worker is not None:
            worker.stop()
        engine.dispose()


app = FastAPI(
    title="RippleGraph API",
    description="AI-assisted Code Change Impact Prediction",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects_router)
app.include_router(jobs_router)
app.include_router(changes_router)


@app.get("/")
def root():
    return {"application": "RippleGraph", "status": "running"}


@app.get("/api/v1/health")
def health():
    return {"status": "healthy", "service": "RippleGraph Backend"}


@app.get("/api/v1/health/ready")
def readiness():
    try:
        check_database()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error

    return {"status": "ready"}
