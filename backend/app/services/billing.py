"""Баланс проверок пользователя: пакеты, FIFO-списание по сроку, возврат при сбое."""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import CreditLot, CreditUsage, Payment
from app.models.organization import Organization


@dataclass(frozen=True)
class Package:
    code: str
    credits: int
    price: int


def packages() -> list[Package]:
    out: list[Package] = []
    for item in settings.PACKAGES.split(","):
        code, credits, price = item.strip().split(":")
        out.append(Package(code=code, credits=int(credits), price=int(price)))
    return out


def find_package(code: str) -> Package | None:
    return next((p for p in packages() if p.code == code), None)


def limits_public() -> dict:
    return {
        "words_per_credit": settings.WORDS_PER_CREDIT,
        "max_credits_per_check": settings.MAX_CREDITS_PER_CHECK,
        "credits_valid_days": settings.CREDITS_VALID_DAYS,
        "teacher_free_weekly": settings.TEACHER_FREE_WEEKLY,
        "teacher_invites_limit": settings.TEACHER_INVITES_LIMIT,
        "api_test_free_checks": settings.API_TEST_FREE_CHECKS,
        "api_price_per_check": settings.API_PRICE_PER_CHECK_SUM,
    }


def credits_for_words(words: int) -> int:
    if words <= settings.WORDS_PER_CREDIT:
        return 1
    return min(settings.MAX_CREDITS_PER_CHECK, math.ceil(words / settings.WORDS_PER_CREDIT))


def estimate_words(path: str, filename: str) -> int:
    """Быстрая оценка слов до очереди: без OCR. Скан PDF → 0 (= одна проверка)."""
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".txt":
            return len(Path(path).read_text(encoding="utf-8", errors="replace").split())
        if suffix == ".docx":
            from docx import Document

            doc = Document(path)
            n = sum(len(p.text.split()) for p in doc.paragraphs)
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        n += len(cell.text.split())
            return n
        if suffix == ".pdf":
            from pypdf import PdfReader

            return sum(len((page.extract_text() or "").split()) for page in PdfReader(path).pages)
    except Exception:  # noqa: BLE001
        return 0
    return 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def balance(db: AsyncSession, user_id: uuid.UUID) -> int:
    q = select(func.coalesce(func.sum(CreditLot.credits_left), 0)).where(
        CreditLot.user_id == user_id, CreditLot.expires_at > _now()
    )
    return int((await db.execute(q)).scalar() or 0)


async def active_lots(db: AsyncSession, user_id: uuid.UUID) -> list[CreditLot]:
    q = (
        select(CreditLot)
        .where(CreditLot.user_id == user_id, CreditLot.expires_at > _now(), CreditLot.credits_left > 0)
        .order_by(CreditLot.expires_at)
    )
    return list((await db.execute(q)).scalars().all())


class InsufficientCredits(Exception):
    def __init__(self, need: int, have: int):
        super().__init__(f"need {need}, have {have}")
        self.need = need
        self.have = have


async def charge(db: AsyncSession, user_id: uuid.UUID, check_id: uuid.UUID, credits: int) -> None:
    """Списывает credits FIFO (сначала те, что раньше сгорают). Без commit."""
    lots = await active_lots(db, user_id)
    have = sum(l.credits_left for l in lots)
    if have < credits:
        raise InsufficientCredits(credits, have)
    left = credits
    for lot in lots:
        if left == 0:
            break
        take = min(lot.credits_left, left)
        lot.credits_left -= take
        left -= take
        db.add(CreditUsage(user_id=user_id, check_id=check_id, lot_id=lot.id, credits=take))


async def refund(db: AsyncSession, check_id: uuid.UUID) -> int:
    """Возвращает проверки, списанные под check_id (при сбое обработки). Без commit."""
    usages = (await db.execute(
        select(CreditUsage).where(CreditUsage.check_id == check_id, CreditUsage.status == "charged")
    )).scalars().all()
    returned = 0
    for u in usages:
        lot = await db.get(CreditLot, u.lot_id)
        if lot:
            lot.credits_left += u.credits
        u.status = "refunded"
        returned += u.credits
    return returned


async def grant_payment(db: AsyncSession, payment: Payment) -> None:
    """Оплата прошла: статус paid, номер чека, партия проверок на CREDITS_VALID_DAYS. Без commit."""
    if payment.status == "paid":
        return
    now = _now()
    payment.status = "paid"
    payment.paid_at = now
    if not payment.receipt_no:
        payment.receipt_no = f"MK-{now:%Y%m%d}-{str(payment.id)[:8].upper()}"
    db.add(CreditLot(
        user_id=payment.user_id,
        payment_id=payment.id,
        source="purchase",
        credits_total=payment.credits,
        credits_left=payment.credits,
        expires_at=now + timedelta(days=settings.CREDITS_VALID_DAYS),
    ))


async def grant_bonus(db: AsyncSession, user_id: uuid.UUID, credits: int) -> None:
    db.add(CreditLot(
        user_id=user_id,
        source="bonus",
        credits_total=credits,
        credits_left=credits,
        expires_at=_now() + timedelta(days=settings.CREDITS_VALID_DAYS),
    ))


SYSTEM_ORGS = {
    "public": "Markly · частные пользователи",
    "teachers": "Markly · преподаватели",
    "api": "Markly · API-разработчики",
}


async def system_org(db: AsyncSession, key: str) -> Organization:
    """Служебная организация для проверок без вуза (Check.org_id обязателен)."""
    name = SYSTEM_ORGS[key]
    org = (await db.execute(
        select(Organization).where(Organization.kind == "system", Organization.name == name)
    )).scalar_one_or_none()
    if org:
        return org
    org = Organization(
        name=name,
        kind="system",
        seats_limit=1_000_000,
        monthly_quota=1_000_000_000,
        plan="system",
        default_save_to_repository=False,
    )
    db.add(org)
    await db.flush()
    return org
