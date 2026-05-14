from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from starlette.requests import Request

from app.core.errors.exceptions import InvalidClient, InvalidGrant
from app.core.security.client_auth import authenticate_client
from app.core.tenancy.context import TenantContext, reset_tenant_id, set_tenant_id
from app.core.logging.context import tenant_id_var, tenant_slug_var
from app.features.auth.application.commands.issue_token import IssueTokenCommand
from app.features.clients.infrastructure.models import OAuthClientModel
from app.features.sso.infrastructure.models import SsoTicketModel
from app.features.tenants.infrastructure.models import TenantModel


@dataclass
class TicketExchangeGrant:
    sessionmaker: async_sessionmaker[AsyncSession]
    mediator: object

    async def handle(self, request: Request, form: dict[str, str]):
        ticket_value = form.get("ticket")
        if not ticket_value:
            raise InvalidGrant("ticket required")

        async with self.sessionmaker() as session, session.begin():
            res = await session.execute(
                select(SsoTicketModel)
                .where(SsoTicketModel.ticket == ticket_value)
                .with_for_update()
            )
            ticket = res.scalar_one_or_none()
            if ticket is None:
                raise InvalidGrant("Unknown ticket")
            if ticket.consumed_at is not None:
                raise InvalidGrant("Ticket already consumed")
            if ticket.expires_at < datetime.now(timezone.utc):
                raise InvalidGrant("Ticket expired")

            tenant_row = await session.get(TenantModel, ticket.tenant_id)
            if tenant_row is None or not tenant_row.is_active:
                raise InvalidGrant("Tenant inactive")

            ctx_tok = set_tenant_id(ticket.tenant_id)
            rid_tok = tenant_id_var.set(str(ticket.tenant_id))
            slug_tok = tenant_slug_var.set(tenant_row.slug)
            request.state.tenant = TenantContext(id=ticket.tenant_id, slug=tenant_row.slug)
            try:
                ac = await authenticate_client(request, form, session)
                client: OAuthClientModel = ac.model
                if "ticket_exchange" not in client.grant_types:
                    raise InvalidClient("Client not allowed to exchange tickets")

                # atomic consume
                from sqlalchemy import update
                await session.execute(
                    update(SsoTicketModel)
                    .where(SsoTicketModel.id == ticket.id, SsoTicketModel.consumed_at.is_(None))
                    .values(consumed_at=datetime.now(timezone.utc))
                )

                requested = form.get("scope", "").split() or list(client.allowed_scopes)
                if not set(requested).issubset(set(client.allowed_scopes)):
                    raise InvalidGrant("Requested scope not allowed")

                cmd = IssueTokenCommand(
                    tenant_id=ticket.tenant_id,
                    client_db_id=client.id,
                    client_id=client.client_id,
                    user_id=ticket.user_id,
                    scopes=requested,
                    issue_refresh="offline_access" in requested,
                )
                return await self.mediator.send(cmd)  # type: ignore[attr-defined]
            finally:
                tenant_slug_var.reset(slug_tok)
                tenant_id_var.reset(rid_tok)
                reset_tenant_id(ctx_tok)
