from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.errors.exceptions import InvalidRequest, UnsupportedGrantType
from app.core.ratelimit.dependency import enforce_token_rl
from app.features.auth.domain.tokens import IssuedTokens

router = APIRouter()


@router.post("/connect/token", dependencies=[Depends(enforce_token_rl)])
async def token_endpoint(request: Request) -> JSONResponse:
    form = dict((await request.form()).multi_items())
    form = {k: str(v) for k, v in form.items()}
    grant_type = form.get("grant_type")
    if not grant_type:
        raise InvalidRequest("grant_type required")

    grants = request.app.state.grants
    grant = grants.get(grant_type)
    if grant is None:
        raise UnsupportedGrantType(grant_type)

    issued: IssuedTokens = await grant.handle(request, form)
    body: dict[str, object] = {
        "access_token": issued.access_token,
        "token_type": "Bearer",
        "expires_in": issued.expires_in,
        "scope": issued.scope,
    }
    if issued.refresh_token:
        body["refresh_token"] = issued.refresh_token
        body["refresh_expires_in"] = issued.refresh_expires_in
    return JSONResponse(body)
