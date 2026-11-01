from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.projects import router as projects_router
from app.services.project_service import initialise_storage

app = FastAPI(
    title="RippleGraph API",
    description="AI-assisted Code Change Impact Prediction",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects_router)


@app.on_event("startup")
def startup():
    initialise_storage()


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
