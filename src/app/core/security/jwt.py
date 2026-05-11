import time
from typing import Any
from uuid import uuid4

from authlib.jose import jwt

from app.core.security.keys import SigningKey


def encode_access_token(
    *,
    key: SigningKey,
    issuer: str,
    subject: str,
    audience: str,
    tenant_id: str,
    client_id: str,
    scopes: list[str],
    ttl_seconds: int,
) -> str:
    now = int(time.time())
    header = {"alg": "RS256", "kid": key.kid, "typ": "JWT"}
    payload: dict[str, Any] = {
        "iss": issuer,
        "sub": subject,
        "aud": audience,
        "exp": now + ttl_seconds,
        "iat": now,
        "nbf": now,
        "jti": str(uuid4()),
        "tenant_id": tenant_id,
        "scope": " ".join(scopes),
        "client_id": client_id,
        "token_use": "access",
    }
    token = jwt.encode(header, payload, key.private_pem)
    return token.decode() if isinstance(token, bytes) else token


def decode_access_token(token: str, public_jwk: dict[str, Any]) -> dict[str, Any]:
    claims = jwt.decode(token, key=public_jwk)
    claims.validate()  # type: ignore[attr-defined]
    return dict(claims)
