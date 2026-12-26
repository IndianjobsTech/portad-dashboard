from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from portad_backend.api.v1.router import api_router
from portad_backend.config.settings import settings
from portad_backend.database import check_database_connection
from portad_backend.errors.handlers import register_exception_handlers
from portad_backend.health import check_core_api, check_firebase_configuration
from portad_backend.middleware.request_id import RequestIDMiddleware
from portad_backend.services.job_runner import JobWorker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    worker = JobWorker()
    worker.start()
    try:
        yield
    finally:
        worker.stop()


app = FastAPI(
    title=settings.app_name,
    description="Backend API for the PortaD Dashboard",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=settings.cors_allow_origin_regex,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.add_middleware(RequestIDMiddleware)
register_exception_handlers(app)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/healthz", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "portad-backend",
        "version": "0.1.0",
    }


@app.get("/readyz", tags=["Health"])
def readiness_check():
    check_database_connection()
    check_firebase_configuration()
    check_core_api()
    return {
        "status": "ready",
        "service": "portad-backend",
        "checks": {
            "database": "ok",
            "firebase": "ok",
            "core_api": "ok",
        },
    }
