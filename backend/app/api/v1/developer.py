"""
Разработчик API (account_type=developer):
  GET  /api/v1/developer/api-key           — статус заявки и ключи
  POST /api/v1/developer/api-key/request   — заявка на тестовый ключ (нужен ИНН организации; суперадмин одобряет)
  POST /api/v1/developer/api-key           — выпустить ключ после одобрения (показывается один раз)
"""
from __future__ import annotations

import re
import secrets
from hashlib import sha256
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.config import settings
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.public import Lead
from app.models.user import User
from app.services import api_pricing
from app.services.billing import system_org

router = APIRouter(prefix="/developer", tags=["developer"])

user_only = require_role("user", "teacher")


async def _request(db: AsyncSession, user: User) -> Lead | None:
    return (await db.execute(
        select(Lead).where(Lead.kind == "api", Lead.user_id == user.id).order_by(Lead.created_at.desc()).limit(1)
    )).scalar_one_or_none()


@router.get("/api-key")
async def api_key_status(db: AsyncSession = Depends(get_db), user: User = Depends(user_only)):
    lead = await _request(db, user)
    keys = (await db.execute(
        select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at.desc())
    )).scalars().all()
    return {
        "request": None if not lead else {"status": lead.status, "note": lead.note, "created_at": lead.created_at.isoformat()},
        "keys": [
            {
                "id": str(k.id),
                "prefix": k.key_prefix,
                "active": k.is_active,
                "free_checks_left": k.free_checks_left,
                "unlimited_free": k.free_checks_left < 0,
                "created_at": k.created_at.isoformat(),
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            }
            for k in keys
        ],
        "test_checks": settings.API_TEST_FREE_CHECKS,
        "api_balance_sum": user.api_balance_sum,
        "pricing": api_pricing.public(),
    }


class KeyRequestIn(BaseModel):
    company: str = Field("", max_length=255)
    message: str = Field("", max_length=4000)
    phone: Optional[str] = Field(None, max_length=50)
    inn: str = Field("", max_length=14)


@router.post("/api-key/request", status_code=201)
async def request_key(data: KeyRequestIn, db: AsyncSession = Depends(get_db), user: User = Depends(user_only)):
    # Анти-арбитраж: ключ только организациям с ИНН (9 цифр), не физлицам
    inn = re.sub(r"\s+", "", data.inn)
    if not re.fullmatch(r"\d{9}", inn):
        raise HTTPException(status_code=422, detail="inn_required")
    lead = await _request(db, user)
    if lead and lead.status in ("new", "in_progress", "done"):
        raise HTTPException(status_code=409, detail="request_exists")
    db.add(Lead(
        kind="api",
        org_name=data.company.strip(),
        inn=inn,
        contact_name=user.full_name,
        phone=(data.phone or user.phone or "").strip(),
        email=user.email or "",
        message=data.message.strip(),
        user_id=user.id,
    ))
    await db.commit()
    return {"status": "new"}


@router.post("/api-key", status_code=201)
async def issue_key(db: AsyncSession = Depends(get_db), user: User = Depends(user_only)):
    lead = await _request(db, user)
    if not lead or lead.status != "done" or not lead.inn:
        raise HTTPException(status_code=403, detail="request_not_approved")
    active = (await db.execute(
        select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.is_active == True)  # noqa: E712
    )).scalars().all()
    had_any = (await db.execute(select(func.count()).where(ApiKey.user_id == user.id))).scalar() or 0
    # Перевыпуск: старый ключ гасим, остаток тестовых / безлимит переносим
    if any(k.free_checks_left < 0 for k in active):
        carry = -1
    else:
        carry = sum(k.free_checks_left for k in active)
    for k in active:
        k.is_active = False
        k.free_checks_left = 0
    raw = "mk_test_" + secrets.token_urlsafe(32)
    key = ApiKey(
        org_id=(await system_org(db, "api")).id,
        key_prefix=raw[:14],
        key_hash=sha256(raw.encode()).hexdigest(),
        created_by=user.id,
        user_id=user.id,
        free_checks_left=carry if had_any else settings.API_TEST_FREE_CHECKS,
    )
    db.add(key)
    await db.commit()
    return {"key": raw, "prefix": key.key_prefix, "free_checks_left": key.free_checks_left}
