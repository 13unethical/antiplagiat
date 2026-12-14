"""
Публичные эндпоинты сайта (без входа):
  GET  /api/v1/public/config        — лимиты демо, капча
  GET  /api/v1/public/demo/quota    — сколько демо-проверок осталось сегодня
  POST /api/v1/public/demo          — бесплатная проверка: только общий % ИИ
  POST /api/v1/public/leads         — заявка вуза / школы / API / контакт
"""
from __future__ import annotations

import asyncio
import hashlib
import tempfile
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.public import DemoCheck, Lead
from app.services.captcha import captcha_public_config, verify_captcha

router = APIRouter(prefix="/public", tags=["public"])

DEMO_EXTENSIONS = {".docx", ".pdf", ".txt"}
DEMO_MAX_FILE = 20 * 1024 * 1024


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def _ip_hash(ip: str) -> str:
    return hashlib.sha256(f"{settings.SECRET_KEY}:{ip}".encode()).hexdigest()


def _day_start_utc() -> datetime:
    tz = ZoneInfo(settings.DEMO_TZ)
    local_midnight = datetime.combine(datetime.now(tz).date(), time.min, tzinfo=tz)
    return local_midnight.astimezone(timezone.utc)


async def _used_today(db: AsyncSession, device_id: str, ip_hash: str) -> int:
    """Лимит общий на устройство ИЛИ IP: берём максимум из двух счётчиков."""
    since = _day_start_utc()
    by_device = (await db.execute(
        select(func.count()).where(DemoCheck.device_id == device_id, DemoCheck.created_at >= since)
    )).scalar() or 0
    by_ip = (await db.execute(
        select(func.count()).where(DemoCheck.ip_hash == ip_hash, DemoCheck.created_at >= since)
    )).scalar() or 0
    return max(by_device, by_ip)


def _clean_device(device_id: str | None) -> str:
    d = (device_id or "").strip()[:64]
    if len(d) < 8:
        raise HTTPException(status_code=400, detail="device_id required")
    return d


@router.get("/config")
async def public_config():
    from app.services.billing import limits_public, packages
    from app.services.teachers import quick_limits_public

    return {
        "demo": {"max_words": settings.DEMO_MAX_WORDS, "daily_limit": settings.DEMO_DAILY_LIMIT},
        "quick": quick_limits_public(),
        "captcha": captcha_public_config(),
        "packages": [p.__dict__ for p in packages()],
        "limits": limits_public(),
    }


@router.get("/demo/quota")
async def demo_quota(request: Request, device_id: str, db: AsyncSession = Depends(get_db)):
    used = await _used_today(db, _clean_device(device_id), _ip_hash(client_ip(request)))
    return {"limit": settings.DEMO_DAILY_LIMIT, "remaining": max(0, settings.DEMO_DAILY_LIMIT - used)}


def _extract_text(content: bytes, filename: str) -> str:
    from app.services.parser import parse_file

    suffix = Path(filename).suffix.lower()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"upload{suffix}"
        path.write_bytes(content)
        return parse_file(str(path), path.name).raw_text


def _score_ai(text: str, language: str) -> tuple[float, str, list[list[int]]]:
    """Тот же расчёт, что шапка полного отчёта: доля слов в отмеченных абзацах."""
    from app.services.ai_detector import ai_spans, detect_ai
    from app.services.match_rules import span_coverage_percent
    from app.services.report_sources import expand_spans_to_paragraphs

    result = detect_ai(text, language, score_document=False)
    spans = result.spans if result.spans is not None else ai_spans(text, language)
    spans = expand_spans_to_paragraphs(text, spans or [])
    packed = [[int(s), int(e)] for s, e in spans if e > s]
    return round(span_coverage_percent(text, spans), 1), str(result.model_version or ""), packed


async def prepare_input(
    file: Optional[UploadFile], text: Optional[str], max_words: int
) -> tuple[str, int, bool, str]:
    """Файл или текст → (нормализованный текст ≤ max_words, всего слов, обрезан ли, язык)."""
    if file and file.filename:
        suffix = Path(file.filename).suffix.lower()
        if suffix not in DEMO_EXTENSIONS:
            raise HTTPException(status_code=400, detail="unsupported_file")
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="empty_file")
        if len(content) > DEMO_MAX_FILE:
            raise HTTPException(status_code=400, detail="file_too_large")
        try:
            raw = await asyncio.to_thread(_extract_text, content, file.filename)
        except Exception:
            raise HTTPException(status_code=400, detail="parse_failed")
    else:
        raw = text or ""

    from app.services.language import detect_language
    from app.services.normalizer import normalize_text

    normalized = await asyncio.to_thread(normalize_text, raw)
    total_words = len(normalized.split())
    if total_words < 40:
        raise HTTPException(status_code=400, detail="too_short")

    truncated = total_words > max_words
    if truncated:
        count, cut = 0, len(normalized)
        for i, ch in enumerate(normalized):
            if not ch.isspace() and (i == 0 or normalized[i - 1].isspace()):
                count += 1
                if count > max_words:
                    cut = i
                    break
        normalized = normalized[:cut].rstrip()

    return normalized, total_words, truncated, detect_language(normalized)


@router.post("/demo")
async def demo_check(
    request: Request,
    device_id: str = Form(...),
    captcha_token: str = Form(""),
    text: Optional[str] = Form(None),
    page: str = Form("landing"),
    file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
):
    device = _clean_device(device_id)
    ip = client_ip(request)
    ip_h = _ip_hash(ip)

    if not await verify_captcha(captcha_token, ip):
        raise HTTPException(status_code=400, detail="captcha_failed")

    used = await _used_today(db, device, ip_h)
    if used >= settings.DEMO_DAILY_LIMIT:
        raise HTTPException(status_code=429, detail="demo_limit")

    normalized, total_words, truncated, language = await prepare_input(
        file, text, settings.DEMO_MAX_WORDS
    )
    ai_percent, _version, _spans = await asyncio.to_thread(_score_ai, normalized, language)

    db.add(DemoCheck(
        device_id=device,
        ip_hash=ip_h,
        language=language,
        word_count=min(total_words, settings.DEMO_MAX_WORDS),
        ai_percent=ai_percent,
        page=page if page in ("landing", "antiplagiat") else "landing",
    ))
    await db.commit()

    return {
        "ai_percent": ai_percent,
        "language": language,
        "total_words": total_words,
        "analyzed_words": min(total_words, settings.DEMO_MAX_WORDS),
        "truncated": truncated,
        "remaining": max(0, settings.DEMO_DAILY_LIMIT - used - 1),
    }


class LeadIn(BaseModel):
    kind: str = Field(pattern="^(university|school|business|api|contact)$")
    org_name: str = Field("", max_length=255)
    contact_name: str = Field(min_length=2, max_length=255)
    phone: str = Field("", max_length=50)
    email: str = Field("", max_length=255)
    message: str = Field("", max_length=4000)
    telegram: str = Field("", max_length=100)
    teachers_count: Optional[int] = Field(None, ge=0, le=1_000_000)
    students_count: Optional[int] = Field(None, ge=0, le=10_000_000)
    works_per_month: Optional[int] = Field(None, ge=0, le=10_000_000)
    captcha_token: str = ""


@router.post("/leads", status_code=201)
async def create_lead(data: LeadIn, request: Request, db: AsyncSession = Depends(get_db)):
    if not await verify_captcha(data.captcha_token, client_ip(request)):
        raise HTTPException(status_code=400, detail="captcha_failed")
    if not (data.phone.strip() or data.email.strip() or data.telegram.strip()):
        raise HTTPException(status_code=400, detail="contact_required")
    lead = Lead(
        kind=data.kind,
        org_name=data.org_name.strip(),
        contact_name=data.contact_name.strip(),
        phone=data.phone.strip(),
        email=data.email.strip(),
        message=data.message.strip(),
        telegram=data.telegram.strip().lstrip("@"),
        teachers_count=data.teachers_count,
        students_count=data.students_count,
        works_per_month=data.works_per_month,
    )
    db.add(lead)
    await db.commit()
    return {"id": str(lead.id)}
