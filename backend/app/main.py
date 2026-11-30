from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.api.projects import router as projects_router
from app.config import settings
from app.database.database import check_database, engine, initialise_database
from app.services.project_service import import_legacy_metadata, initialise_storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialise_storage()
        initialise_database()
        import_legacy_metadata()
        yield
    finally:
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


@app.get("/")
def root():
    return {
        "application": "RippleGraph",
        "status": "running"
    }


@app.get("/api/v1/health")
def health():
    return {
        "status": "healthy",
        "service": "RippleGraph Backend"
    }


@app.get("/api/v1/health/ready")
def readiness():
    try:
        check_database()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error

    return {"status": "ready"}
