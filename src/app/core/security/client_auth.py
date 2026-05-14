import base64
from dataclasses import dataclass

from authlib.jose import jwt
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors.exceptions import InvalidClient
from app.core.security.password import verify_password
from app.features.clients.infrastructure.models import OAuthClientModel
from app.features.clients.infrastructure.repository import OAuthClientRepository


@dataclass
class AuthenticatedClient:
    model: OAuthClientModel


def _decode_basic(header: str) -> tuple[str, str] | None:
    if not header.lower().startswith("basic "):
        return None
    try:
        raw = base64.b64decode(header[6:]).decode()
        cid, _, secret = raw.partition(":")
        return cid, secret
    except Exception:
        return None


async def authenticate_client(
    request: Request, form: dict[str, str], session: AsyncSession
) -> AuthenticatedClient:
    repo = OAuthClientRepository(session)
    client_id = form.get("client_id")
    secret = form.get("client_secret")
    assertion = form.get("client_assertion")

    if not client_id:
        basic = _decode_basic(request.headers.get("authorization", ""))
        if basic:
            client_id, secret = basic

    if not client_id:
        raise InvalidClient("client_id required")

    client = await repo.get_by_client_id(client_id)
    if client is None or not client.is_active:
        raise InvalidClient("Unknown or inactive client")

    method = client.token_endpoint_auth_method
    if method in ("client_secret_post", "client_secret_basic"):
        if not secret or not client.client_secret_hash or not verify_password(
            secret, client.client_secret_hash
        ):
            raise InvalidClient("Invalid client secret")
    elif method == "private_key_jwt":
        if not assertion or not client.jwks:
            raise InvalidClient("client_assertion required")
        try:
            jwt.decode(assertion, key=client.jwks).validate()  # type: ignore[union-attr]
        except Exception as exc:
            raise InvalidClient(f"Invalid client_assertion: {exc}") from exc
    else:
        raise InvalidClient(f"Unsupported auth method: {method}")

    return AuthenticatedClient(model=client)
