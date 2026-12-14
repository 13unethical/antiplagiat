"""Free Teacher: подтверждение статуса, недельная квота, приглашения коллег."""
from __future__ import annotations

import secrets
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import TeacherInvite
from app.models.check import Check
from app.models.user import User


def is_pro_user(user: User) -> bool:
    """Подтверждённый преподаватель или сотрудник организации — видят подсветку ИИ по предложениям."""
    if user.role in ("superadmin", "school_admin"):
        return True
    return user.role == "teacher" and (bool(user.org_id) or user.verification_status == "verified")


def quick_limits(user: User | None) -> dict:
    """Лимиты бесплатной быстрой проверки: гость | пользователь | подтверждённый преподаватель."""
    if user is None:
        return {"tier": "guest", "words": settings.DEMO_MAX_WORDS, "per_day": settings.DEMO_DAILY_LIMIT, "highlight": False}
    if is_pro_user(user):
        return {"tier": "teacher", "words": settings.FREE_TEACHER_WORDS, "per_day": settings.FREE_TEACHER_PER_DAY, "highlight": True}
    return {"tier": "user", "words": settings.FREE_USER_WORDS, "per_day": settings.FREE_USER_PER_DAY, "highlight": False}


def quick_limits_public() -> dict:
    return {
        "guest": quick_limits(None),
        "user": {"tier": "user", "words": settings.FREE_USER_WORDS, "per_day": settings.FREE_USER_PER_DAY, "highlight": False},
        "teacher": {"tier": "teacher", "words": settings.FREE_TEACHER_WORDS, "per_day": settings.FREE_TEACHER_PER_DAY, "highlight": True},
    }


def email_domains() -> list[str]:
    return [d.strip().lower() for d in settings.TEACHER_EMAIL_DOMAINS.split(",") if d.strip()]


def is_university_email(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1].lower()
    return any(domain == d or domain.endswith("." + d) for d in email_domains())


def week_bounds() -> tuple[datetime, datetime]:
    """Неделя с понедельника 00:00 по Ташкенту → [start, end) в UTC."""
    tz = ZoneInfo(settings.DEMO_TZ)
    today = datetime.now(tz).date()
    monday = today - timedelta(days=today.weekday())
    start = datetime.combine(monday, time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), (start + timedelta(days=7)).astimezone(timezone.utc)


async def weekly_used(db: AsyncSession, user_id) -> int:
    start, _ = week_bounds()
    q = select(func.count()).where(
        Check.submitted_by == user_id,
        Check.billing == "teacher_free",
        Check.created_at >= start,
        Check.status != "failed",
    )
    return int((await db.execute(q)).scalar() or 0)


async def weekly_usage(db: AsyncSession, user: User) -> dict:
    _, end = week_bounds()
    return {
        "verification_status": user.verification_status,
        "week_used": await weekly_used(db, user.id),
        "week_limit": settings.TEACHER_FREE_WEEKLY,
        "week_resets_at": end.isoformat(),
    }


async def charge_teacher_check(db: AsyncSession, check: Check, user: User, file_path: Path) -> None:
    """Подтверждённый преподаватель: сначала бесплатная квота недели, затем купленные проверки."""
    if user.verification_status != "verified":
        raise HTTPException(status_code=403, detail="teacher_not_verified")
    if await weekly_used(db, user.id) < settings.TEACHER_FREE_WEEKLY:
        check.billing = "teacher_free"
        return
    from app.api.v1.checks import _charge_credits

    await _charge_credits(db, check, user, file_path)


def mark_verified(user: User, method: str) -> None:
    user.verification_status = "verified"
    user.verification_method = method
    user.verification_note = None
    user.verified_at = datetime.now(timezone.utc)
    if user.role == "user":
        user.role = "teacher"
        user.account_type = "teacher"


async def apply_invite(db: AsyncSession, user: User, code: str) -> None:
    invite = (await db.execute(
        select(TeacherInvite).where(TeacherInvite.code == code.strip(), TeacherInvite.used_by.is_(None))
    )).scalar_one_or_none()
    if not invite:
        raise HTTPException(status_code=400, detail="invite_invalid")
    inviter = await db.get(User, invite.inviter_id)
    if not inviter or inviter.verification_status != "verified":
        raise HTTPException(status_code=400, detail="invite_invalid")
    invite.used_by = user.id
    invite.used_at = datetime.now(timezone.utc)
    user.invited_by = inviter.id
    mark_verified(user, "invite")


async def create_invite(db: AsyncSession, inviter: User, email: str | None) -> TeacherInvite:
    if inviter.verification_status != "verified":
        raise HTTPException(status_code=403, detail="teacher_not_verified")
    count = (await db.execute(
        select(func.count()).where(TeacherInvite.inviter_id == inviter.id)
    )).scalar() or 0
    if count >= settings.TEACHER_INVITES_LIMIT:
        raise HTTPException(status_code=429, detail="invites_limit")
    invite = TeacherInvite(code=secrets.token_urlsafe(12), inviter_id=inviter.id, email=(email or None))
    db.add(invite)
    await db.flush()
    return invite


def invite_url(code: str) -> str:
    return f"{settings.FRONTEND_URL}/register?invite={code}"
