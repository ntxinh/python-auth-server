from uuid import UUID, uuid4

from sqlalchemy import Index, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TenantScoped, TimestampMixin


class ScopeModel(Base, TenantScoped, TimestampMixin):
    __tablename__ = "scopes"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("uq_scopes_tenant_name", "tenant_id", "name", unique=True),)
