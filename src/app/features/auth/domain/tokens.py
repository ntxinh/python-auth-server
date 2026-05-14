import hashlib
import secrets
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    access_token: str
    expires_in: int
    refresh_token: str | None
    refresh_expires_in: int | None
    scope: str


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_ticket() -> str:
    return secrets.token_hex(32)
