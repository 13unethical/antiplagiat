import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class CheckCost(Base):
    __tablename__ = "check_costs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    check_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("checks.id"), nullable=False, unique=True, index=True
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )
    brave_queries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    serper_queries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    brave_cache_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    docmaxxing_windows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    search_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
