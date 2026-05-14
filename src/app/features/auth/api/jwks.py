from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.features.auth.infrastructure.models import SigningKeyModel

router = APIRouter()


@router.get("/.well-known/jwks")
async def jwks(request: Request) -> JSONResponse:
    sm = request.app.state.sessionmaker
    async with sm() as s:
        res = await s.execute(select(SigningKeyModel).where(SigningKeyModel.is_active.is_(True)))
        keys = [row.public_jwk for row in res.scalars().all()]
    return JSONResponse(
        {"keys": keys}, headers={"Cache-Control": "public, max-age=300"}
    )
