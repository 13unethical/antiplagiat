"""
Суперадмин — публичный сайт и продажи:
  GET  /api/v1/admin/verifications                 — очередь подтверждения преподавателей
  GET  /api/v1/admin/verifications/{id}/document   — документ преподавателя
  POST /api/v1/admin/verifications/{id}/approve|reject
  GET  /api/v1/admin/payments                      — платежи + продажи по пакетам
  GET  /api/v1/admin/leads                         — заявки вузов/школ/API/контакты
  PATCH /api/v1/admin/leads/{id}                   — статус/заметка (API: done = ключ одобрен)
  POST /api/v1/admin/developers/{id}/api-balance   — пополнение баланса API
  POST /api/v1/admin/developers/{id}/api-partner-free — безлимит бесплатных проверок (−1)
  GET  /api/v1/admin/analytics                     — воронка и удержание
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import superadmin_only
from app.config import settings
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.billing import Payment
from app.models.check import Check
from app.models.public import DemoCheck, Lead
from app.models.user import User
from app.services.email import send_notice_email
from app.services.teachers import mark_verified

router = APIRouter(prefix="/admin", tags=["admin-growth"])


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _contact(u: User) -> str | None:
    return u.email or u.verification_email


# ── Подтверждение преподавателей ─────────────────────────────────────────────

@router.get("/verifications")
async def list_verifications(
    status: str = Query("pending", pattern="^(pending|verified|rejected|all)$"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(superadmin_only),
):
    q = select(User).where(User.account_type == "teacher")
    if status != "all":
        q = q.where(User.verification_status == status)
    q = q.order_by(User.verification_submitted_at.asc().nulls_last() if status == "pending" else User.created_at.desc()).limit(300)
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": str(u.id),
            "full_name": u.full_name,
            "email": u.email,
            "phone": u.phone,
            "status": u.verification_status,
            "method": u.verification_method,
            "verification_email": u.verification_email,
            "note": u.verification_note,
            "has_document": bool(u.verification_doc_path),
            "submitted_at": _iso(u.verification_submitted_at),
            "verified_at": _iso(u.verified_at),
            "created_at": _iso(u.created_at),
        }
        for u in rows
    ]


@router.get("/verifications/{user_id}/document")
async def verification_document(user_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(superadmin_only)):
    u = await db.get(User, user_id)
    if not u or not u.verification_doc_path:
        raise HTTPException(status_code=404, detail="Document not found")
    root = (Path(settings.UPLOAD_DIR) / "verification").resolve()
    path = Path(u.verification_doc_path).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=404, detail="Document not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Document not found")
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


class DecisionIn(BaseModel):
    reason: str = Field("", max_length=1000)


async def _decide(db: AsyncSession, admin: User, user_id: uuid.UUID, approve: bool, reason: str) -> User:
    u = await db.get(User, user_id)
    if not u or u.account_type != "teacher":
        raise HTTPException(status_code=404, detail="Teacher not found")
    if approve:
        method = u.verification_method if u.verification_method in ("document", "email") else "admin"
        mark_verified(u, method)
    else:
        if not reason.strip():
            raise HTTPException(status_code=400, detail="reason_required")
        u.verification_status = "rejected"
        u.verification_note = reason.strip()
    db.add(AuditLog(
        user_id=admin.id,
        action="teacher_verify_approve" if approve else "teacher_verify_reject",
        resource_type="user",
        resource_id=u.id,
        details={"reason": reason.strip()} if reason.strip() else {},
    ))
    await db.commit()
    to = _contact(u)
    if to:
        if approve:
            await send_notice_email(
                to, "Статус преподавателя подтверждён",
                [f"Здравствуйте, {u.full_name}!",
                 f"Ваш статус преподавателя в Markly подтверждён. Доступно {settings.TEACHER_FREE_WEEKLY} полных проверок в неделю."],
                f"{settings.FRONTEND_URL}/check",
            )
        else:
            await send_notice_email(
                to, "Статус преподавателя не подтверждён",
                [f"Здравствуйте, {u.full_name}!", f"Причина: {reason.strip()}",
                 "Вы можете отправить другой документ или подтвердить статус через почту вуза."],
                f"{settings.FRONTEND_URL}/teacher",
            )
    else:
        print(f"[NOTIFY] {u.phone or u.id}: verification {'approved' if approve else 'rejected: ' + reason}")
    return u


@router.post("/verifications/{user_id}/approve")
async def approve(user_id: uuid.UUID, db: AsyncSession = Depends(get_db), admin: User = Depends(superadmin_only)):
    u = await _decide(db, admin, user_id, True, "")
    return {"status": u.verification_status}


@router.post("/verifications/{user_id}/reject")
async def reject(user_id: uuid.UUID, data: DecisionIn, db: AsyncSession = Depends(get_db), admin: User = Depends(superadmin_only)):
    u = await _decide(db, admin, user_id, False, data.reason)
    return {"status": u.verification_status}


# ── Платежи и продажи ────────────────────────────────────────────────────────

@router.get("/payments")
async def payments(
    status: Optional[str] = Query(None, pattern="^(pending|paid|failed|cancelled)$"),
    days: int = Query(30, ge=1, le=3650),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(superadmin_only),
):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = (
        select(Payment, User)
        .join(User, User.id == Payment.user_id)
        .where(Payment.created_at >= since)
        .order_by(Payment.created_at.desc())
        .limit(500)
    )
    if status:
        q = q.where(Payment.status == status)
    rows = (await db.execute(q)).all()
    by_pkg = (await db.execute(
        select(Payment.package_code, func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == "paid", Payment.paid_at >= since)
        .group_by(Payment.package_code)
    )).all()
    by_provider = (await db.execute(
        select(Payment.provider, func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == "paid", Payment.paid_at >= since)
        .group_by(Payment.provider)
    )).all()
    return {
        "days": days,
        "totals": {
            "paid_count": sum(r[1] for r in by_pkg),
            "revenue": int(sum(r[2] for r in by_pkg)),
        },
        "by_package": [{"package_code": r[0], "count": r[1], "revenue": int(r[2])} for r in by_pkg],
        "by_provider": [{"provider": r[0], "count": r[1], "revenue": int(r[2])} for r in by_provider],
        "items": [
            {
                "id": str(p.id),
                "user": u.full_name or u.email or u.phone,
                "user_contact": u.email or u.phone,
                "package_code": p.package_code,
                "credits": p.credits,
                "amount": p.amount,
                "provider": p.provider,
                "status": p.status,
                "receipt_no": p.receipt_no,
                "mode": (p.meta or {}).get("mode"),
                "created_at": _iso(p.created_at),
                "paid_at": _iso(p.paid_at),
            }
            for p, u in rows
        ],
    }


# ── Заявки ───────────────────────────────────────────────────────────────────

@router.get("/leads")
async def leads(
    kind: Optional[str] = Query(None, pattern="^(university|school|business|api|contact|org)$"),
    status: Optional[str] = Query(None, pattern="^(new|in_progress|done|rejected)$"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(superadmin_only),
):
    q = select(Lead).order_by(Lead.created_at.desc()).limit(500)
    if kind == "org":
        q = q.where(Lead.kind.in_(("university", "school", "business")))
    elif kind:
        q = q.where(Lead.kind == kind)
    if status:
        q = q.where(Lead.status == status)
    rows = (await db.execute(q)).scalars().all()
    counts = dict((await db.execute(
        select(Lead.kind, func.count()).where(Lead.status == "new").group_by(Lead.kind)
    )).all())
    return {
        "new_counts": counts,
        "items": [
            {
                "id": str(l.id),
                "kind": l.kind,
                "org_name": l.org_name,
                "contact_name": l.contact_name,
                "phone": l.phone,
                "email": l.email,
                "message": l.message,
                "telegram": l.telegram,
                "inn": l.inn,
                "user_id": str(l.user_id) if l.user_id else None,
                "teachers_count": l.teachers_count,
                "students_count": l.students_count,
                "works_per_month": l.works_per_month,
                "status": l.status,
                "note": l.note,
                "has_account": l.user_id is not None,
                "created_at": _iso(l.created_at),
            }
            for l in rows
        ],
    }


class LeadPatch(BaseModel):
    status: Optional[str] = Field(None, pattern="^(new|in_progress|done|rejected)$")
    note: Optional[str] = Field(None, max_length=4000)


@router.patch("/leads/{lead_id}")
async def patch_lead(lead_id: uuid.UUID, data: LeadPatch, db: AsyncSession = Depends(get_db), admin: User = Depends(superadmin_only)):
    lead = await db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    old = lead.status
    if data.status:
        lead.status = data.status
    if data.note is not None:
        lead.note = data.note
    db.add(AuditLog(user_id=admin.id, action="lead_update", resource_type="lead", resource_id=lead.id,
                    details={"from": old, "to": lead.status}))
    await db.commit()
    if lead.kind == "api" and old != "done" and lead.status == "done" and lead.user_id:
        dev = await db.get(User, lead.user_id)
        if dev and dev.email:
            await send_notice_email(dev.email, "Тестовый API-ключ одобрен",
                                    ["Заявка одобрена — выпустите ключ в кабинете Markly.",
                                     f"Первые {settings.API_TEST_FREE_CHECKS} проверок бесплатно."],
                                    f"{settings.FRONTEND_URL}/developer")
    return {"id": str(lead.id), "status": lead.status, "note": lead.note}


class ApiTopup(BaseModel):
    amount_sum: int = Field(ge=-100_000_000, le=1_000_000_000)
    note: str = Field("", max_length=500)


@router.post("/developers/{user_id}/api-balance")
async def api_topup(user_id: uuid.UUID, data: ApiTopup, db: AsyncSession = Depends(get_db), admin: User = Depends(superadmin_only)):
    """Пополнение (или корректировка) денежного баланса API-разработчика по счёту, сум."""
    dev = await db.get(User, user_id)
    if not dev:
        raise HTTPException(status_code=404, detail="User not found")
    if dev.api_balance_sum + data.amount_sum < 0:
        raise HTTPException(status_code=400, detail="balance_negative")
    dev.api_balance_sum += data.amount_sum
    db.add(AuditLog(user_id=admin.id, action="api_balance_topup", resource_type="user", resource_id=dev.id,
                    details={"amount_sum": data.amount_sum, "note": data.note, "balance": dev.api_balance_sum}))
    await db.commit()
    return {"user_id": str(dev.id), "api_balance_sum": dev.api_balance_sum}


class PartnerFreeIn(BaseModel):
    note: str = Field("", max_length=500)
    # -1 = безлимит; >0 = конечный пул бесплатных; 0 = снять бесплатность (только баланс)
    free_checks_left: int = Field(-1, ge=-1, le=10_000_000)


@router.post("/developers/{user_id}/api-partner-free")
async def api_partner_free(
    user_id: uuid.UUID,
    data: PartnerFreeIn,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(superadmin_only),
):
    """Партнёрский режим: free_checks_left=-1 → все проверки API бесплатны (researcher.uz и т.п.)."""
    from app.models.api_key import ApiKey

    dev = await db.get(User, user_id)
    if not dev:
        raise HTTPException(status_code=404, detail="User not found")
    keys = (await db.execute(
        select(ApiKey).where(ApiKey.user_id == user_id, ApiKey.is_active == True)  # noqa: E712
    )).scalars().all()
    if not keys:
        raise HTTPException(status_code=404, detail="no_active_api_key")
    for k in keys:
        k.free_checks_left = data.free_checks_left
    db.add(AuditLog(
        user_id=admin.id,
        action="api_partner_free",
        resource_type="user",
        resource_id=dev.id,
        details={
            "free_checks_left": data.free_checks_left,
            "note": data.note,
            "keys": [str(k.id) for k in keys],
        },
    ))
    await db.commit()
    return {
        "user_id": str(dev.id),
        "free_checks_left": data.free_checks_left,
        "unlimited_free": data.free_checks_left < 0,
        "keys_updated": len(keys),
    }


# ── Аналитика ────────────────────────────────────────────────────────────────

@router.get("/analytics")
async def analytics(days: int = Query(30, ge=1, le=365), db: AsyncSession = Depends(get_db), _: User = Depends(superadmin_only)):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)

    demo_total = (await db.execute(select(func.count()).where(DemoCheck.created_at >= since))).scalar() or 0
    demo_devices_q = select(DemoCheck.device_id).where(DemoCheck.created_at >= since).distinct()
    demo_devices = (await db.execute(select(func.count()).select_from(demo_devices_q.subquery()))).scalar() or 0
    demo_by_day = (await db.execute(
        select(func.date_trunc("day", DemoCheck.created_at).label("d"), func.count())
        .where(DemoCheck.created_at >= since).group_by("d").order_by("d")
    )).all()
    demo_by_lang = (await db.execute(
        select(DemoCheck.language, func.count()).where(DemoCheck.created_at >= since).group_by(DemoCheck.language)
    )).all()

    regs = (await db.execute(
        select(User.account_type, func.count())
        .where(User.created_at >= since, User.account_type != "staff")
        .group_by(User.account_type)
    )).all()

    teachers_verified = (await db.execute(
        select(func.count()).where(User.account_type == "teacher", User.verification_status == "verified")
    )).scalar() or 0
    teachers_verified_new = (await db.execute(
        select(func.count()).where(User.account_type == "teacher", User.verified_at >= since)
    )).scalar() or 0
    teachers_pending = (await db.execute(
        select(func.count()).where(User.account_type == "teacher", User.verification_status == "pending")
    )).scalar() or 0
    verified_by_method = (await db.execute(
        select(User.verification_method, func.count())
        .where(User.account_type == "teacher", User.verification_status == "verified")
        .group_by(User.verification_method)
    )).all()

    purchases = (await db.execute(
        select(Payment.package_code, func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == "paid", Payment.paid_at >= since)
        .group_by(Payment.package_code)
    )).all()

    # Демо → регистрация / оплата: устройство из демо совпало с device_id пользователя
    reg_devices = (await db.execute(
        select(func.count(func.distinct(User.device_id)))
        .where(User.device_id.in_(demo_devices_q))
    )).scalar() or 0
    paid_devices = (await db.execute(
        select(func.count(func.distinct(User.device_id)))
        .join(Payment, and_(Payment.user_id == User.id, Payment.status == "paid"))
        .where(User.device_id.in_(demo_devices_q))
    )).scalar() or 0

    # Удержание преподавателей: проверка в окне [7,14) и [21,28) дней после регистрации
    async def retention(day_from: int, day_to: int) -> dict:
        cohort_until = now - timedelta(days=day_to)
        cohort_from = now - timedelta(days=180)
        cohort = (await db.execute(
            select(User.id, User.created_at).where(
                User.account_type == "teacher",
                User.created_at <= cohort_until,
                User.created_at >= cohort_from,
            )
        )).all()
        if not cohort:
            return {"cohort": 0, "retained": 0, "rate": None}
        retained = 0
        for uid, created in cohort:
            hit = (await db.execute(
                select(Check.id).where(
                    Check.submitted_by == uid,
                    Check.created_at >= created + timedelta(days=day_from),
                    Check.created_at < created + timedelta(days=day_to),
                ).limit(1)
            )).scalar_one_or_none()
            retained += 1 if hit else 0
        return {"cohort": len(cohort), "retained": retained, "rate": round(retained / len(cohort) * 100, 1)}

    def pct(a: int, b: int):
        return round(a / b * 100, 1) if b else None

    return {
        "days": days,
        "demo": {
            "checks": demo_total,
            "devices": demo_devices,
            "by_day": [{"date": d.date().isoformat(), "count": c} for d, c in demo_by_day],
            "by_language": [{"language": l or "other", "count": c} for l, c in demo_by_lang],
        },
        "registrations": {t: c for t, c in regs},
        "teachers": {
            "verified_total": teachers_verified,
            "verified_in_period": teachers_verified_new,
            "pending": teachers_pending,
            "by_method": {(m or "—"): c for m, c in verified_by_method},
        },
        "purchases": [{"package_code": p, "count": c, "revenue": int(s)} for p, c, s in purchases],
        "conversion": {
            "demo_devices": demo_devices,
            "registered_devices": reg_devices,
            "paid_devices": paid_devices,
            "demo_to_registration": pct(reg_devices, demo_devices),
            "demo_to_payment": pct(paid_devices, demo_devices),
        },
        "teacher_retention": {
            "week2": await retention(7, 14),
            "week4": await retention(21, 28),
        },
    }
