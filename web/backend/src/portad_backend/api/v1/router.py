from fastapi import APIRouter

from portad_backend.api.v1.capabilities import router as capabilities_router
from portad_backend.api.v1.jobs import router as jobs_router
from portad_backend.api.v1.me import router as me_router

api_router = APIRouter()

api_router.include_router(me_router, tags=["Authentication"])
api_router.include_router(capabilities_router, tags=["Capabilities"])
api_router.include_router(jobs_router, tags=["Jobs"])
