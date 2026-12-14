import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, String, Integer, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), unique=True, nullable=True)
    telegram_id: Mapped[Optional[str]] = mapped_column(String(40), unique=True, nullable=True)
    google_sub: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # superadmin | school_admin | teacher | user (самопроверка, организация-заявитель, API-разработчик)
    role: Mapped[str] = mapped_column(String(50), nullable=False)
    # individual | teacher | org | developer | staff (созданы админкой)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False, default="staff")
    # Преподаватель без вуза: none | pending | verified | rejected
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    # email | document | invite | admin
    verification_method: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    verification_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verification_doc_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    verification_note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    verification_submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    invited_by: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    # Устройство, с которого пришёл (для конверсии демо → оплата)
    device_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True
    )
    # active | inactive
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="active")
    personal_quota: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Денежный баланс API-разработчика (сум); пополняет суперадмин по счёту
    api_balance_sum: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
