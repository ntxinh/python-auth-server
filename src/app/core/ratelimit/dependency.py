from fastapi import Depends, Request

from app.core.ratelimit.bucket import BucketPolicy, TokenBucketLimiter
from app.settings import Settings, get_settings


def _client_ip(request: Request) -> str:
    if request.client:
        return request.client.host
    return "unknown"


def _tenant_part(request: Request) -> str:
    tenant = getattr(request.state, "tenant", None)
    return str(tenant.id) if tenant else "none"


def token_endpoint_rl(
    request: Request,
    settings: Settings = Depends(get_settings),
):
    async def _enforce() -> None:
        limiter: TokenBucketLimiter = request.app.state.rate_limiter
        key = f"token:t={_tenant_part(request)}:ip={_client_ip(request)}"
        await limiter.take(
            key,
            BucketPolicy(settings.rl_token_capacity, settings.rl_token_refill_per_sec),
        )

    return _enforce


def general_rl(
    request: Request,
    settings: Settings = Depends(get_settings),
):
    async def _enforce() -> None:
        limiter: TokenBucketLimiter = request.app.state.rate_limiter
        key = f"general:t={_tenant_part(request)}:ip={_client_ip(request)}"
        await limiter.take(
            key,
            BucketPolicy(settings.rl_general_capacity, settings.rl_general_refill_per_sec),
        )

    return _enforce


async def enforce_token_rl(
    enforce=Depends(token_endpoint_rl),
) -> None:
    await enforce()


async def enforce_general_rl(
    enforce=Depends(general_rl),
) -> None:
    await enforce()
