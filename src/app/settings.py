from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, EmailStr, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime
    env: Literal["dev", "staging", "prod"] = "dev"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    # Server
    host: str = "0.0.0.0"
    port: int = 5001
    issuer_url: AnyHttpUrl
    cors_allow_origins: list[str] = []
    cors_allow_credentials: bool = True

    # Database
    database_url: PostgresDsn
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # OAuth
    oauth_private_key: SecretStr
    oauth_active_kid: str
    access_token_ttl_seconds: int = 5400
    refresh_token_ttl_seconds: int = 129600
    ticket_ttl_seconds: int = 60
    oauth_scopes_supported: list[str] = [
        "openid",
        "offline_access",
        "protected-api",
        "cms:manage",
        "isq:manage",
    ]
    default_audience: str = "protected-api"

    # Rate limit
    rl_token_capacity: int = 10
    rl_token_refill_per_sec: float = 10 / 60
    rl_general_capacity: int = 100
    rl_general_refill_per_sec: float = 100 / 60

    # Seed
    seed_enabled: bool = True
    seed_tenant_slug: str = "default"
    seed_tenant_name: str = "Default Tenant"
    seed_admin_email: EmailStr | None = None
    seed_admin_password: SecretStr | None = None
    seed_client_id: str = "default-client"
    seed_client_secret: SecretStr | None = None

    @field_validator("cors_allow_origins", "oauth_scopes_supported", mode="before")
    @classmethod
    def split_csv(cls, v: object) -> object:
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
