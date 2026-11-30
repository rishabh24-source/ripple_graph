from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.api.analysis import router as analysis_router
from app.api.approvals import router as approvals_router
from app.api.changes import router as changes_router
from app.api.jobs import router as jobs_router
from app.api.notifications import router as notifications_router
from app.api.projects import router as projects_router
from app.api.watchdog import router as watchdog_router
from app.config import settings
from app.database.database import check_database, engine, initialise_database
from app.services import job_handlers  # noqa: F401
from app.services.jobs import WorkerThread
from app.services.project_service import import_legacy_metadata, initialise_storage
from app.telemetry import (
    get_telemetry_summary,
    render_prometheus_metrics,
    telemetry_middleware,
)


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
app.middleware("http")(telemetry_middleware)

app.include_router(projects_router)
app.include_router(jobs_router)
app.include_router(changes_router)
app.include_router(notifications_router)
app.include_router(analysis_router)
app.include_router(watchdog_router)
app.include_router(approvals_router)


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


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(content=render_prometheus_metrics(), media_type="text/plain; version=0.0.4; charset=utf-8")


@app.get("/api/v1/telemetry/summary", tags=["Telemetry"])
def telemetry_summary():
    """Return recent trace spans and metric totals."""
    return get_telemetry_summary()
