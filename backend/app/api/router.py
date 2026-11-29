# No substantial AI-generated code

from fastapi import APIRouter

from app.api.v1.router import router as v1_router
from app.api.v2.router import router as v2_router
from app.api.versions import APIVersion, api_prefix

api_router = APIRouter()

api_router.include_router(
    v1_router,
    prefix=api_prefix(APIVersion.V1),
)

api_router.include_router(
    v2_router,
    prefix=api_prefix(APIVersion.V2),
)
