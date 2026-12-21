import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class DemoCheck(Base):
    """Бесплатная проверка ИИ без входа. Текст работы НЕ хранится."""

    __tablename__ = "demo_checks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # pending | processing | done | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="done")
    error: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    total_words: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # landing | antiplagiat — с какой страницы пришла проверка
    page: Mapped[str] = mapped_column(String(30), nullable=False, default="landing")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class Lead(Base):
    """Заявка с сайта: вуз / школа / API / контакт."""

    __tablename__ = "leads"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # university | school | business | api | contact
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    org_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    contact_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    telegram: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    # ИНН организации (9 цифр) — обязателен для заявки на API-ключ
    inn: Mapped[str] = mapped_column(String(14), nullable=False, default="")
    teachers_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    students_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    works_per_month: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    # new | in_progress | done | rejected
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="new")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
