import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.security.password import hash_password
from app.core.tenancy.context import reset_tenant_id, set_tenant_id
from app.features.clients.infrastructure.models import OAuthClientModel
from app.features.scopes.infrastructure.models import ScopeModel
from app.features.tenants.infrastructure.models import TenantModel
from app.features.users.infrastructure.models import UserModel
from app.settings import Settings

log = structlog.get_logger()

_DEFAULT_SCOPES = [
    ("openid", "OpenID Connect"),
    ("offline_access", "Issue refresh tokens"),
    ("protected-api", "Access protected API"),
    ("cms:manage", "Manage CMS"),
    ("isq:manage", "Manage ISQ"),
]


async def maybe_seed(sm: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    if not settings.seed_enabled:
        return
    async with sm() as s:
        res = await s.execute(select(TenantModel))
        if res.first() is not None:
            return

    if not settings.seed_admin_email or not settings.seed_admin_password or not settings.seed_client_secret:
        log.warning("seed_skipped", reason="missing admin/client env")
        return

    async with sm() as s, s.begin():
        tenant = TenantModel(
            slug=settings.seed_tenant_slug,
            name=settings.seed_tenant_name,
            is_active=True,
        )
        s.add(tenant)
        await s.flush()

        ctx_tok = set_tenant_id(tenant.id)
        try:
            for name, desc in _DEFAULT_SCOPES:
                s.add(ScopeModel(name=name, description=desc))

            user = UserModel(
                email=settings.seed_admin_email,
                password_hash=hash_password(settings.seed_admin_password.get_secret_value()),
                is_active=True,
            )
            s.add(user)

            client = OAuthClientModel(
                client_id=settings.seed_client_id,
                client_secret_hash=hash_password(settings.seed_client_secret.get_secret_value()),
                client_name="Default Client",
                grant_types=["password", "client_credentials", "refresh_token", "ticket_exchange"],
                allowed_scopes=[s[0] for s in _DEFAULT_SCOPES],
                token_endpoint_auth_method="client_secret_post",
            )
            s.add(client)
        finally:
            reset_tenant_id(ctx_tok)

    log.info(
        "seed_complete",
        tenant_slug=settings.seed_tenant_slug,
        admin_email=settings.seed_admin_email,
        client_id=settings.seed_client_id,
    )
