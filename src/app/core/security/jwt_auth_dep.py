from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Request

from app.core.errors.exceptions import AuthenticationError, AuthorizationError
from app.core.security.jwt import decode_access_token
from app.core.security.keys import SigningKey
from app.settings import Settings, get_settings


@dataclass
class Principal:
    user_id: UUID | None
    client_id: str
    scopes: set[str]
    tenant_id: UUID


def require_access_token(*required_scopes: str):
    async def dep(
        request: Request,
        settings: Settings = Depends(get_settings),
    ) -> Principal:
        authz = request.headers.get("authorization", "")
        if not authz.lower().startswith("bearer "):
            raise AuthenticationError("Bearer token required")
        token = authz[7:]
        key: SigningKey = request.app.state.signing_key
        try:
            claims = decode_access_token(token, key.public_jwk)
        except Exception as exc:
            raise AuthenticationError(f"Invalid token: {exc}") from exc

        scopes = set(str(claims.get("scope", "")).split())
        missing = set(required_scopes) - scopes
        if missing:
            raise AuthorizationError(f"Missing scopes: {' '.join(missing)}")
        tenant = getattr(request.state, "tenant", None)
        token_tid = UUID(str(claims["tenant_id"]))
        if tenant is None or tenant.id != token_tid:
            raise AuthorizationError("Token tenant mismatch")
        return Principal(
            user_id=UUID(str(claims["sub"])) if claims.get("token_use") == "access" and claims.get("sub") else None,
            client_id=str(claims["client_id"]),
            scopes=scopes,
            tenant_id=token_tid,
        )

    return dep
