from dataclasses import dataclass

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.security.jwt import encode_access_token
from app.core.security.keys import SigningKey
from app.features.auth.application.commands.issue_token import IssueTokenCommand
from app.features.auth.domain.tokens import (
    IssuedTokens,
    generate_refresh_token,
    hash_refresh_token,
)
from app.features.auth.infrastructure.refresh_repository import RefreshTokenRepository
from app.settings import Settings


@dataclass
class IssueTokenHandler:
    settings: Settings
    signing_key: SigningKey
    sessionmaker: async_sessionmaker[AsyncSession]

    async def __call__(self, cmd: IssueTokenCommand) -> IssuedTokens:
        s = self.settings
        audience = (
            s.default_audience
            if "protected-api" in cmd.scopes
            else cmd.client_id
        )
        access = encode_access_token(
            key=self.signing_key,
            issuer=str(s.issuer_url),
            subject=str(cmd.user_id or cmd.client_id),
            audience=audience,
            tenant_id=str(cmd.tenant_id),
            client_id=cmd.client_id,
            scopes=cmd.scopes,
            ttl_seconds=s.access_token_ttl_seconds,
        )

        refresh_token: str | None = None
        refresh_exp: int | None = None
        if cmd.issue_refresh:
            refresh_token = generate_refresh_token()
            async with self.sessionmaker() as sess, sess.begin():
                repo = RefreshTokenRepository(sess)
                await repo.create(
                    client_id=cmd.client_db_id,
                    user_id=cmd.user_id,
                    token_hash=hash_refresh_token(refresh_token),
                    scopes=cmd.scopes,
                    ttl_seconds=s.refresh_token_ttl_seconds,
                    parent_id=cmd.parent_refresh_id,
                )
            refresh_exp = s.refresh_token_ttl_seconds

        return IssuedTokens(
            access_token=access,
            expires_in=s.access_token_ttl_seconds,
            refresh_token=refresh_token,
            refresh_expires_in=refresh_exp,
            scope=" ".join(cmd.scopes),
        )
