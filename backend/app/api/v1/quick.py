"""
Быстрая проверка ИИ в кабинете (для вошедших):
  GET  /api/v1/quick/ai/quota — сколько быстрых проверок осталось сегодня
  POST /api/v1/quick/ai       — текст или файл → % ИИ (подсветка — только подтверждённым преподавателям/организациям); без капчи, кредиты не списываются
"""
from __future__ import annotations

import asyncio
from datetime import datetime, time, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_authenticated
from app.api.v1.public import _score_ai, prepare_input
from app.config import settings
from app.database import get_db
from app.models.public import DemoCheck
from app.models.user import User
from app.services.teachers import quick_limits

router = APIRouter(prefix="/quick", tags=["quick"])


def _day_start_utc() -> datetime:
    tz = ZoneInfo(settings.DEMO_TZ)
    return datetime.combine(datetime.now(tz).date(), time.min, tzinfo=tz).astimezone(timezone.utc)


async def _used_today(db: AsyncSession, user: User) -> int:
    return int((await db.execute(
        select(func.count()).where(
            DemoCheck.device_id == f"u:{user.id}",
            DemoCheck.page == "cabinet",
            DemoCheck.created_at >= _day_start_utc(),
        )
    )).scalar() or 0)


@router.get("/ai/quota")
async def quick_quota(db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    lim = quick_limits(user)
    used = await _used_today(db, user)
    return {
        "limit": lim["per_day"],
        "remaining": max(0, lim["per_day"] - used),
        "max_words": lim["words"],
        "highlight": lim["highlight"],
        "tier": lim["tier"],
    }


@router.post("/ai")
async def quick_ai(
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(any_authenticated),
):
    lim = quick_limits(user)
    used = await _used_today(db, user)
    if used >= lim["per_day"]:
        raise HTTPException(status_code=429, detail="quick_limit")

    normalized, total_words, truncated, language = await prepare_input(file, text, lim["words"])
    ai_percent, _version, spans = await asyncio.to_thread(_score_ai, normalized, language)

    analyzed = min(total_words, lim["words"])
    db.add(DemoCheck(
        device_id=f"u:{user.id}",
        ip_hash="-",
        language=language,
        word_count=analyzed,
        ai_percent=ai_percent,
        status="done",
        total_words=total_words,
        truncated=truncated,
        page="cabinet",
    ))
    await db.commit()

    out = {
        "ai_percent": ai_percent,
        "language": language,
        "total_words": total_words,
        "analyzed_words": analyzed,
        "truncated": truncated,
        "remaining": max(0, lim["per_day"] - used - 1),
        "highlight": lim["highlight"],
    }
    if lim["highlight"]:
        out["text"] = normalized
        out["ai_spans"] = spans
    return out
