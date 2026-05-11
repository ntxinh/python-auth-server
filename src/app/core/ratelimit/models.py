from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Float, Integer, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base


class RateLimitBucketModel(Base):
    __tablename__ = "rate_limit_buckets"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    bucket_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    tokens: Mapped[float] = mapped_column(Float, nullable=False)
    last_refill: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    refill_per_sec: Mapped[float] = mapped_column(Float, nullable=False)
