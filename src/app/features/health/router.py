from fastapi import APIRouter, Request
from sqlalchemy import text

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    sm = request.app.state.sessionmaker
    async with sm() as s:
        await s.execute(text("SELECT 1"))
    return {"status": "ready"}
