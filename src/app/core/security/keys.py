from dataclasses import dataclass
from typing import Any

from authlib.jose import JsonWebKey, RSAKey
from cryptography.hazmat.primitives import serialization

from app.settings import Settings


@dataclass(frozen=True)
class SigningKey:
    kid: str
    private_pem: bytes
    public_jwk: dict[str, Any]


def load_signing_key(settings: Settings) -> SigningKey:
    pem = settings.oauth_private_key.get_secret_value().encode("utf-8")
    # Tolerate "\n"-escaped single-line PEM stored in env.
    if b"\\n" in pem and b"-----BEGIN" in pem:
        pem = pem.replace(b"\\n", b"\n")
    private = serialization.load_pem_private_key(pem, password=None)
    rsa_key: RSAKey = JsonWebKey.import_key(pem, {"alg": "RS256"})  # type: ignore[assignment]
    jwk = rsa_key.as_dict(is_private=False)
    jwk["kid"] = settings.oauth_active_kid
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return SigningKey(kid=settings.oauth_active_kid, private_pem=pem, public_jwk=jwk)
