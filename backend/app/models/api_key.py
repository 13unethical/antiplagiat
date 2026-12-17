import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    # Первые ~10 символов ключа для отображения (не секретные)
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False)
    # SHA-256(raw_key) — храним только хэш
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    # Ключ разработчика API (не школы): запросы идут от его имени, origin=api
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    # Остаток бесплатных тестовых проверок (API_TEST_FREE_CHECKS при выдаче).
    # Значение < 0 (обычно -1) — безлимитный партнёрский ключ, баланс не трогаем.
    free_checks_left: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
