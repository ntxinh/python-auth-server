from fastapi import APIRouter, Depends, Request

from app.core.ratelimit.dependency import enforce_general_rl
from app.core.security.jwt_auth_dep import Principal, require_access_token

router = APIRouter(prefix="/sso", tags=["sso"])


@router.post(
    "/generate-ticket",
    dependencies=[Depends(enforce_general_rl)],
)
async def generate_ticket(
    request: Request,
    principal: Principal = Depends(require_access_token()),
) -> dict[str, str]:
    service = request.app.state.generate_ticket_service
    ticket = await service.execute(principal)
    return {"ticket": ticket}
