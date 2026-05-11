from uuid import UUID, uuid4

from sqlalchemy import ARRAY, Boolean, Index, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TenantScoped, TimestampMixin


class OAuthClientModel(Base, TenantScoped, TimestampMixin):
    __tablename__ = "oauth_clients"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[str] = mapped_column(Text, nullable=False)
    client_secret_hash: Mapped[str | None] = mapped_column(Text)
    client_name: Mapped[str] = mapped_column(Text, nullable=False)
    grant_types: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    allowed_scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    token_endpoint_auth_method: Mapped[str] = mapped_column(Text, nullable=False)
    jwks: Mapped[dict | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index("uq_oauth_clients_tenant_client_id", "tenant_id", "client_id", unique=True),
    )
