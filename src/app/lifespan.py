import asyncio
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from sqlalchemy import text

from app.core.db.engine import build_engine
from app.core.db.session import build_sessionmaker
from app.core.db import tenancy_hook  # noqa: F401  registers event listeners
from app.core.logging.setup import configure_logging
from app.core.mediator.pipeline import HandlerRegistry, Mediator
from app.core.ratelimit.bucket import TokenBucketLimiter
from app.core.security.jwks import ensure_signing_key_row
from app.core.security.keys import load_signing_key
from app.core.tenancy.resolver import TenantResolver
from app.features.auth.application.commands.issue_token import IssueTokenCommand
from app.features.auth.application.grants.client_credentials import ClientCredentialsGrant
from app.features.auth.application.grants.password import PasswordGrant
from app.features.auth.application.grants.refresh import RefreshGrant
from app.features.auth.application.grants.ticket_exchange import TicketExchangeGrant
from app.features.auth.application.handlers.issue_token_handler import IssueTokenHandler
from app.features.sso.application.generate_ticket import GenerateTicketService
from app.features.tenants.infrastructure.seeder import maybe_seed
from app.settings import get_settings

log = structlog.get_logger()


async def _purge_loop(sm) -> None:
    while True:
        await asyncio.sleep(300)
        try:
            async with sm() as s, s.begin():
                await s.execute(
                    text(
                        "DELETE FROM refresh_tokens WHERE expires_at < now() - interval '7 days'"
                    )
                )
                await s.execute(
                    text(
                        "DELETE FROM sso_tickets WHERE expires_at < now() - interval '7 days'"
                    )
                )
        except Exception:
            log.exception("purge_failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings)

    engine = build_engine(settings)
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    sm = build_sessionmaker(engine)

    key = load_signing_key(settings)
    await ensure_signing_key_row(sm, key)
    await maybe_seed(sm, settings)

    registry = HandlerRegistry()
    registry.register(IssueTokenCommand, IssueTokenHandler(settings, key, sm))
    mediator = Mediator(registry)

    grants = {
        "password": PasswordGrant(sm, mediator),
        "client_credentials": ClientCredentialsGrant(sm, mediator),
        "refresh_token": RefreshGrant(sm, mediator),
        "ticket_exchange": TicketExchangeGrant(sm, mediator),
    }

    app.state.engine = engine
    app.state.sessionmaker = sm
    app.state.signing_key = key
    app.state.mediator = mediator
    app.state.grants = grants
    app.state.rate_limiter = TokenBucketLimiter(sm)
    app.state.tenant_resolver = TenantResolver(sm)
    app.state.generate_ticket_service = GenerateTicketService(settings, sm)

    purge_task = asyncio.create_task(_purge_loop(sm))
    log.info("startup_complete", env=settings.env)
    try:
        yield
    finally:
        purge_task.cancel()
        try:
            await purge_task
        except asyncio.CancelledError:
            pass
        await engine.dispose()
        log.info("shutdown_complete")
