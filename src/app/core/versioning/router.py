from fastapi import APIRouter

from app.features.sso.api.router import router as sso_router


def build_v1_router() -> APIRouter:
    r = APIRouter(prefix="/api/v1")
    r.include_router(sso_router)
    return r
