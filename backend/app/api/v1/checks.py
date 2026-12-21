"""
Эндпоинты для работы с проверками:
  POST /api/v1/checks                      — загрузить файл, запустить обработку
  GET  /api/v1/checks                      — список проверок
  GET  /api/v1/checks/{id}                 — детали проверки
  GET  /api/v1/checks/{id}/report          — отчёт (format=html|json|text)
"""
import asyncio
import csv
import html as html_lib
import io
import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

import re

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_authenticated, get_current_user
from app.config import settings
from app.services.archive_ingest import parse_archive_url
from app.services.corpus import archive_display_title
from app.services.match_rules import count_words, similarity_percent_by_words
from app.services.repository import parse_repo_url
from app.database import get_db
from app.models.check import Check, CheckDocument, CheckFlag
from app.models.dispute import Dispute
from app.models.match import CheckMatch
from app.models.mt_segment import MTSegment
from app.models.organization import Organization
from app.models.user import User
from app.models.web_search_hit import WebSearchHit
from app.schemas.check import CheckDetailOut, CheckOut, FlagOut, MTSegmentOut, WebSearchHitOut
from app.schemas.match import MatchOut
from app.services.processor import process_check
from app.services.ai_detector import ai_spans, is_experimental_version
from app.services.source_colors import source_badge, source_highlight  # HTML-отчёт


def _updated_banner_ru(check: Check) -> str | None:
    from app.services.report_updates import updated_banner_text

    return updated_banner_text(check)


_AI_DISCLAIMER = "ИИ-оценка — вероятность, не доказательство"


def _check_out_dict(check: Check) -> dict:
    from app.services.ai_model import detector_version_for_display, is_experimental_lang

    out = CheckOut.model_validate(check).model_dump()
    stored = check.ai_model_version
    ver = detector_version_for_display(stored)
    out["ai_model_version"] = ver
    out["ai_experimental"] = bool(
        is_experimental_version(stored) or is_experimental_lang(check.language)
    )
    if check.ai_percent is not None:
        out["ai_disclaimer"] = _AI_DISCLAIMER
    return out

router = APIRouter(prefix="/checks", tags=["checks"])

ALLOWED_EXTENSIONS = {".docx", ".pdf", ".txt"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


@router.post("", status_code=201)
async def create_check(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(None),
    text_content: Optional[str] = Form(None),
    work_title: Optional[str] = Form(None),
    student_name: Optional[str] = Form(None),
    student_id: Optional[str] = Form(None),
    group_name: Optional[str] = Form(None),
    webhook_url: Optional[str] = Form(None),
    save_to_repository: bool = Form(False),
    exclude_quotes: bool = Form(False),
    exclude_bibliography: bool = Form(True),
    min_match_words: int = Form(8),
    language: Optional[str] = Form("auto"),
    services: Optional[str] = Form(None),
    bundle: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Загрузить файл (.docx или .pdf) ИЛИ вставить текст и запустить обработку в фоне.

    language: auto | ru | uz | en — подсказка для детектора (по умолчанию авто).
    services / bundle — только для API-ключа: `services=ai,bypass,plagiarism,pdf`
    или `bundle=essay|antiplagiat|full`; цена — сумма услуг, списывается с баланса в сумах.
    """
    from app.services import billing as bl

    # Кто платит за проверку:
    #   user (самопроверка) — баланс проверок, работа НИКОГДА не в базу сравнения;
    #   teacher без вуза — бесплатная недельная квота, затем баланс;
    #   сотрудник вуза/школы — лимиты организации.
    api_key_id = getattr(current_user, "api_key_id", None)
    if current_user.role == "user" and api_key_id:
        origin, check_org_id = "api", (await bl.system_org(db, "api")).id
        save_to_repository = False
    elif current_user.role == "user":
        origin, check_org_id = "self", (await bl.system_org(db, "public")).id
        save_to_repository = False
    elif current_user.role == "teacher" and not current_user.org_id:
        if current_user.verification_status == "verified":
            origin, check_org_id = "teacher", (await bl.system_org(db, "teachers")).id
        else:
            # До одобрения суперадмином — обычный бесплатный/платный режим самопроверки
            origin, check_org_id = "self", (await bl.system_org(db, "public")).id
            save_to_repository = False
    else:
        origin = "teacher" if current_user.role == "teacher" else "org"
        # Если у пользователя нет организации (например, дефолтный суперадмин),
        # привязываем его к демо-школе, чтобы проверка работала в демо-режиме.
        if not current_user.org_id:
            demo_result = await db.execute(
                select(Organization).where(Organization.name == "Демо-школа")
            )
            demo = demo_result.scalar_one_or_none()
            if not demo:
                demo = Organization(name="Демо-школа")
                db.add(demo)
                await db.flush()
            await db.execute(
                update(User).where(User.id == current_user.id).values(org_id=demo.id)
            )
            await db.commit()
            current_user.org_id = demo.id
        check_org_id = current_user.org_id

    if not file and not text_content:
        raise HTTPException(status_code=400, detail="Provide either 'file' or 'text_content'")
    if file and text_content:
        raise HTTPException(status_code=400, detail="Provide either 'file' or 'text_content', not both")

    # ── Определяем контент ───────────────────────────────────────────────────
    if file:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{suffix}'. Allowed: .docx, .pdf, .txt",
            )
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail="File too large (max 50 MB)")
        if len(content) == 0:
            raise HTTPException(status_code=400, detail="File is empty")
        filename = file.filename or f"file{suffix}"
    else:
        # Text input path
        text_stripped = (text_content or "").strip()
        if len(text_stripped) < 50:
            raise HTTPException(status_code=400, detail="Text is too short (minimum 50 characters)")
        if len(text_stripped) > 500_000:
            raise HTTPException(status_code=400, detail="Text is too long (max 500,000 characters)")
        content = text_stripped.encode("utf-8")
        if not (work_title and work_title.strip()):
            # Название из первых слов вставленного текста, а не «text_input.txt»
            words = text_stripped.split()[:7]
            title = " ".join(words).strip(" ,.;:—-")[:60]
            work_title = (title + "…") if len(text_stripped.split()) > 7 else title
        filename = work_title.strip()[:60] + ".txt"

    api_codes: list[str] = []
    if origin == "api":
        from app.services import api_pricing as ap

        try:
            api_codes = ap.resolve(services, bundle)
        except ap.BadServices as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix) as tmp:
            tmp.write(content)
            tmp.flush()
            words_est = await asyncio.to_thread(bl.estimate_words, tmp.name, filename)
        if words_est > ap.word_limit(api_codes):
            raise HTTPException(
                status_code=413,
                detail=f"too_many_words:{words_est}:{ap.word_limit(api_codes)}",
            )

    # ── Проверяем лимиты ─────────────────────────────────────────────────────
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    org = None
    if origin in ("org", "teacher") and current_user.org_id:
        org = (await db.execute(select(Organization).where(Organization.id == current_user.org_id))).scalar_one_or_none()
    if org:
        # P1-2: срок тарифа
        if org.valid_until is not None and org.valid_until < date.today():
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Срок подписки истёк {org.valid_until.isoformat()}. "
                    "Новые проверки недоступны. Обратитесь к администратору Markly."
                ),
            )
        org_checks_q = await db.execute(
            select(func.count()).where(
                Check.org_id == current_user.org_id,
                Check.created_at >= month_start,
            )
        )
        if (org_checks_q.scalar() or 0) >= org.monthly_quota:
            raise HTTPException(
                status_code=429,
                detail=f"Monthly quota exceeded ({org.monthly_quota} checks/month). Contact your administrator.",
            )

    # Личный лимит учителя
    if current_user.role == "teacher" and current_user.org_id and current_user.personal_quota:
        teacher_checks_q = await db.execute(
            select(func.count()).where(
                Check.submitted_by == current_user.id,
                Check.created_at >= month_start,
            )
        )
        if (teacher_checks_q.scalar() or 0) >= current_user.personal_quota:
            raise HTTPException(
                status_code=429,
                detail=f"Personal quota exceeded ({current_user.personal_quota} checks/month).",
            )

    check_id = uuid.uuid4()
    upload_dir = Path(settings.UPLOAD_DIR) / str(check_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_path = upload_dir / filename
    file_path.write_bytes(content)

    lang_hint = (language or "auto").strip().lower()
    if lang_hint not in {"auto", "ru", "uz", "en"}:
        lang_hint = "auto"

    check = Check(
        id=check_id,
        org_id=check_org_id,
        submitted_by=current_user.id,
        origin=origin,
        filename=filename,
        file_size=len(content),
        file_path=str(file_path),
        status="processing",
        # До обработки хранит hint (auto→None); processor пишет итоговый код языка
        language=None if lang_hint == "auto" else lang_hint,
        work_title=work_title,
        student_name=student_name,
        student_id=student_id,
        group_name=group_name,
        webhook_url=webhook_url,
        save_to_repository=save_to_repository,
        exclude_quotes=exclude_quotes,
        exclude_bibliography=exclude_bibliography,
        min_match_words=max(1, min(50, min_match_words)),
        api_services=",".join(api_codes) if api_codes else None,
    )
    db.add(check)
    await db.flush()

    try:
        if origin == "self":
            from app.services.ai_sections import partner_unlimited_owner

            # Партнёр с безлимитным ключом (researcher.uz): кабинет тоже бесплатно + ИИ-PDF
            if await partner_unlimited_owner(db, current_user.id):
                check.billing = "api_partner_free"
            else:
                await _charge_credits(db, check, current_user, file_path)
        elif origin == "api":
            from app.models.api_key import ApiKey

            key = await db.get(ApiKey, api_key_id)
            # free_checks_left < 0 — партнёрский безлимит (не списываем баланс)
            if key and key.free_checks_left < 0:
                check.billing = "api_partner_free"
            elif key and key.free_checks_left > 0:
                key.free_checks_left -= 1
                check.billing = "api_test"
            else:
                from app.services import api_pricing as ap

                cost = ap.price(api_codes)
                paid = await db.execute(
                    update(User)
                    .where(User.id == current_user.id, User.api_balance_sum >= cost)
                    .values(api_balance_sum=User.api_balance_sum - cost)
                )
                if paid.rowcount == 0:
                    have = (await db.execute(
                        select(User.api_balance_sum).where(User.id == current_user.id)
                    )).scalar() or 0
                    raise HTTPException(status_code=402, detail=f"insufficient_balance:{cost}:{have}")
                check.billing = "api_balance"
                check.api_cost_sum = cost
        elif origin == "teacher" and not current_user.org_id:
            from app.services.teachers import charge_teacher_check

            await charge_teacher_check(db, check, current_user, file_path)
        else:
            check.billing = "org"
    except bl.InsufficientCredits as exc:
        await db.rollback()
        import shutil

        shutil.rmtree(upload_dir, ignore_errors=True)
        raise HTTPException(status_code=402, detail=f"insufficient_credits:{exc.need}:{exc.have}")
    except HTTPException:
        await db.rollback()
        import shutil

        shutil.rmtree(upload_dir, ignore_errors=True)
        raise
    await db.commit()

    from app.services.check_queue import enqueue_check

    if not enqueue_check(check_id):
        if settings.ENV.lower() == "production":
            check.status = "failed"
            check.error_message = "Redis queue unavailable"
            await db.commit()
            raise HTTPException(
                status_code=503,
                detail="Queue unavailable. Try again later.",
            )
        import logging

        logging.getLogger(__name__).warning(
            "DEV: Redis unavailable — running check %s via BackgroundTasks",
            check_id,
        )
        background_tasks.add_task(process_check, check_id)

    return {"id": str(check_id), "status": "processing", "filename": check.filename}


async def _charge_credits(db: AsyncSession, check: Check, user: User, file_path: Path) -> None:
    """Самопроверка: до WORDS_PER_CREDIT слов — 1 проверка, больше — MAX_CREDITS_PER_CHECK."""
    import asyncio

    from app.services import billing as bl

    words = await asyncio.to_thread(bl.estimate_words, str(file_path), check.filename)
    credits = bl.credits_for_words(words)
    await bl.charge(db, user.id, check.id, credits)
    check.billing = "credits"
    check.credits_charged = credits


@router.get("", response_model=list[CheckOut])
async def list_checks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    if current_user.role in ("teacher", "user"):
        q = select(Check).where(Check.submitted_by == current_user.id)
    else:
        q = select(Check).where(Check.org_id == current_user.org_id)

    result = await db.execute(q.order_by(Check.created_at.desc()))
    checks = result.scalars().all()

    if not checks:
        return []

    check_ids = [c.id for c in checks]
    flags_q = await db.execute(
        select(CheckFlag.check_id, func.count().label("cnt"))
        .where(CheckFlag.check_id.in_(check_ids))
        .group_by(CheckFlag.check_id)
    )
    flag_counts: dict = {row.check_id: row.cnt for row in flags_q.all()}
    queue = await _queue_positions(db, [c for c in checks if c.status in ("pending", "processing")])

    out = []
    for check in checks:
        co = CheckOut.model_validate(_check_out_dict(check))
        co.flag_count = flag_counts.get(check.id, 0)
        if check.id in queue:
            co.queue_position, co.eta_seconds = queue[check.id]
        out.append(co)
    return out


async def _queue_positions(db: AsyncSession, active: list[Check]) -> dict:
    """Место в общей очереди и примерное время до готовности.

    Все незавершённые проверки платформы по времени создания; первые N
    (слоты воркеров) уже обрабатываются: место 0, ETA = средняя длительность − прошедшее.
    """
    if not active:
        return {}
    from app.models.check_cost import CheckCost

    slots = max(1, int(settings.WORKER_PROCESSES or 1) * int(settings.CHECK_WORKER_CONCURRENCY or 1))
    recent_ms = (await db.execute(
        select(CheckCost.total_ms).order_by(CheckCost.created_at.desc()).limit(50)
    )).scalars().all()
    avg = (sum(recent_ms) / len(recent_ms) / 1000.0) if recent_ms else settings.QUEUE_ETA_DEFAULT_SEC
    order = (await db.execute(
        select(Check.id, Check.created_at)
        .where(Check.status.in_(("pending", "processing")))
        .order_by(Check.created_at)
    )).all()
    rank = {row.id: i for i, row in enumerate(order)}
    now = datetime.now(timezone.utc)
    out = {}
    for c in active:
        r = rank.get(c.id)
        if r is None:
            continue
        if r < slots:
            elapsed = (now - c.created_at).total_seconds()
            out[c.id] = (0, int(max(10.0, avg - elapsed)))
        else:
            ahead = r - slots + 1
            out[c.id] = (ahead, int(avg * (ahead // slots + 1) + avg * 0.5))
    return out


@router.get("/export")
async def export_checks_csv(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Экспорт проверок (status=done) в CSV, кодировка UTF-8 BOM (Excel-совместимая)."""
    if current_user.role in ("teacher", "user"):
        q = select(Check).where(Check.submitted_by == current_user.id, Check.status == "done")
    else:
        q = select(Check).where(Check.org_id == current_user.org_id, Check.status == "done")

    result = await db.execute(q.order_by(Check.created_at.desc()))
    checks = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Работа", "Студент", "ID студента", "Группа", "Совпадения %", "ИИ %", "Слов", "Язык", "Дата"])
    for c in checks:
        writer.writerow([
            str(c.id)[:8].upper(),
            c.work_title or c.filename,
            c.student_name or "",
            c.student_id or "",
            c.group_name or "",
            f"{c.similarity_percent:.1f}" if c.similarity_percent is not None else "",
            f"{c.ai_percent:.0f}" if c.ai_percent is not None else "",
            c.word_count or "",
            c.language or "",
            c.created_at.strftime("%d.%m.%Y"),
        ])

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=checks.csv"},
    )


@router.delete("/{check_id}", status_code=204)
async def delete_check(
    check_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Удалить проверку. Учитель — только свою; school_admin — любую в своей организации."""
    result = await db.execute(select(Check).where(Check.id == check_id))
    check = result.scalar_one_or_none()
    if not check:
        raise HTTPException(status_code=404, detail="Check not found")

    if current_user.role in ("teacher", "user"):
        if check.submitted_by != current_user.id:
            raise HTTPException(status_code=403, detail="Cannot delete another teacher's check")
    else:
        if check.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Check not in your organization")

    await db.delete(check)
    await db.commit()
    return Response(status_code=204)


@router.get("/{check_id}/file")
async def download_original_file(
    check_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Скачать исходный загруженный файл (docx/pdf)."""
    from urllib.parse import quote

    result = await db.execute(select(Check).where(Check.id == check_id))
    check = result.scalar_one_or_none()
    if not check:
        raise HTTPException(status_code=404, detail="Check not found")

    if current_user.role in ("teacher", "user"):
        if check.submitted_by != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied")
    elif current_user.role != "superadmin":
        if check.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Access denied")

    path = Path(check.file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found on disk")

    name = check.filename or path.name
    lower = name.lower()
    if lower.endswith(".pdf"):
        media = "application/pdf"
    elif lower.endswith(".docx"):
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        media = "application/octet-stream"

    ascii_name = "".join(ch if 32 <= ord(ch) < 127 and ch not in '\\"' else "_" for ch in name) or "file"
    return FileResponse(
        path,
        media_type=media,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_name}"; '
                f"filename*=UTF-8''{quote(name)}"
            )
        },
    )


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _apply_match_filters(
    matches: list[MatchOut],
    check_org_id,
    excluded_sources: list,
    min_match_words: int,
    full_text: str | None = None,
) -> tuple[list[MatchOut], float, int]:
    """
    Apply per-check filters:
      - Mask cross-org repo matches
      - Remove excluded sources
      - Remove matches shorter than min_match_words (по словам)
    Returns (filtered_matches, recalculated_similarity_percent по словам, sources_count).
    """
    filtered: list[MatchOut] = []

    for m in matches:
        # Mask / label repository matches
        if m.source_url and m.source_url.startswith("repo://"):
            parsed = parse_repo_url(m.source_url)
            if parsed:
                match_org_id, _ = parsed
                if match_org_id != str(check_org_id):
                    m = m.model_copy(update={
                        "source_title": "Работа из другой организации",
                        "source_url": None,
                    })

        # Archive of university works
        if m.source_url and m.source_url.startswith("archive://"):
            parsed = parse_archive_url(m.source_url)
            if parsed:
                match_org_id, _ = parsed
                if match_org_id != str(check_org_id):
                    m = m.model_copy(update={
                        "source_title": "Работа из другой организации",
                        "source_url": None,
                    })
                else:
                    # title уже выставлен в plagiarism; если сырое имя файла — общий ярлык
                    if not (m.source_title or "").startswith("Работа из архива"):
                        m = m.model_copy(update={
                            "source_title": archive_display_title(year=None, group_name=None),
                        })

        # Skip excluded sources
        if m.source_title in (excluded_sources or []):
            continue

        frag = m.matched_text or ""
        if full_text and 0 <= m.start_char < m.end_char <= len(full_text):
            frag = full_text[m.start_char:m.end_char]
        if count_words(frag) < max(1, int(min_match_words or 1)):
            continue

        filtered.append(m)

    if full_text:
        from app.services.report_sources import build_source_rows, source_group_key
        from app.services.text_structure import drop_header_matches

        filtered = drop_header_matches(full_text, filtered)
        visible = {
            r.key for r in build_source_rows(full_text, filtered)
        }
        filtered = [
            m for m in filtered
            if source_group_key(m.source_url, m.source_title) in visible
        ]

    if full_text:
        sim = similarity_percent_by_words(full_text, filtered)
    else:
        # без полного текста — доля покрытых символов относительно max end (fallback)
        total_text_len = max(1, max((m.end_char for m in matches), default=1))
        covered: set[int] = set()
        for m in filtered:
            covered.update(range(m.start_char, m.end_char))
        sim = round(len(covered) / total_text_len * 100, 2) if covered else 0.0
    from app.services.report_format import sources_count_for_report

    sources = sources_count_for_report(full_text, filtered)
    return filtered, sim, sources


# ─── общий загрузчик деталей ─────────────────────────────────────────────────

async def _assert_can_access_check(
    check_id: uuid.UUID, current_user: User, db: AsyncSession
) -> Check:
    result = await db.execute(select(Check).where(Check.id == check_id))
    check = result.scalar_one_or_none()
    if not check:
        raise HTTPException(status_code=404, detail="Check not found")
    if current_user.role in ("teacher", "user") and check.submitted_by != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    if current_user.role == "school_admin" and check.org_id != current_user.org_id:
        raise HTTPException(status_code=403, detail="Access denied")
    return check


async def _load_check_detail(
    check_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
    *,
    match_limit: int | None = 50,
):
    check = await _assert_can_access_check(check_id, current_user, db)

    flags_result = await db.execute(select(CheckFlag).where(CheckFlag.check_id == check_id))
    flags = [FlagOut.model_validate(f) for f in flags_result.scalars().all()]

    q = (
        select(CheckMatch)
        .where(CheckMatch.check_id == check_id)
        .order_by(CheckMatch.score.desc())
    )
    if match_limit is not None:
        q = q.limit(match_limit)
    matches_result = await db.execute(q)
    matches = [MatchOut.model_validate(m) for m in matches_result.scalars().all()]

    mt_segs_result = await db.execute(
        select(MTSegment)
        .where(MTSegment.check_id == check_id)
        .order_by(MTSegment.start_char)
    )
    mt_segments = [MTSegmentOut.model_validate(s) for s in mt_segs_result.scalars().all()]

    hits_result = await db.execute(
        select(WebSearchHit)
        .where(WebSearchHit.check_id == check_id)
        .order_by(WebSearchHit.score.desc())
        .limit(50)
    )
    web_hits = [WebSearchHitOut.model_validate(h) for h in hits_result.scalars().all()]

    text_preview = None
    full_text = None
    if check.status == "done":
        doc_result = await db.execute(select(CheckDocument).where(CheckDocument.check_id == check_id))
        doc = doc_result.scalar_one_or_none()
        if doc:
            text_preview = doc.normalized_text[:400]
            full_text = doc.normalized_text

    return check, flags, matches, mt_segments, text_preview, full_text, web_hits


async def _load_report_payload(check_id: uuid.UUID, db: AsyncSession):
    flags = [
        FlagOut.model_validate(f)
        for f in (await db.execute(select(CheckFlag).where(CheckFlag.check_id == check_id))).scalars().all()
    ]
    matches = [
        MatchOut.model_validate(m)
        for m in (
            await db.execute(
                select(CheckMatch)
                .where(CheckMatch.check_id == check_id)
                .order_by(CheckMatch.score.desc())
            )
        ).scalars().all()
    ]
    mt_segments = [
        MTSegmentOut.model_validate(s)
        for s in (
            await db.execute(
                select(MTSegment).where(MTSegment.check_id == check_id).order_by(MTSegment.start_char)
            )
        ).scalars().all()
    ]
    doc = (
        await db.execute(select(CheckDocument).where(CheckDocument.check_id == check_id))
    ).scalar_one_or_none()
    return flags, matches, mt_segments, doc.normalized_text if doc else None


def _pdf_file_response(check_id: uuid.UUID, kind: str, path: Path):
    from urllib.parse import quote
    from fastapi.responses import FileResponse

    filename = _pdf_download_name(check_id, kind)
    id_short = str(check_id).upper()[:8]
    return FileResponse(
        path=path,
        media_type="application/pdf",
        filename=filename,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"report-{id_short}.pdf\"; "
                f"filename*=UTF-8''{quote(filename)}"
            ),
            "Cache-Control": "private, max-age=86400",
        },
    )


@router.get("/{check_id}", response_model=CheckDetailOut)
async def get_check(
    check_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    check, flags, matches, mt_segments, text_preview, full_text, web_hits = await _load_check_detail(
        check_id, current_user, db
    )
    matches, sim, srcs = _apply_match_filters(
        matches, check.org_id, check.excluded_sources, check.min_match_words, full_text
    )
    out = _check_out_dict(check)
    out["flag_count"] = len(flags)
    from app.services.ai_sections import ai_pdf_allowed, ai_sections

    out["ai_highlight_allowed"] = await ai_pdf_allowed(db, check)
    if full_text:
        import asyncio

        spans = await asyncio.to_thread(
            ai_spans, full_text, check.language or "unknown", check.id
        )
        out["ai_sections"] = await asyncio.to_thread(ai_sections, full_text, spans)
        if out["ai_highlight_allowed"]:
            out["ai_spans"] = [[int(s), int(e)] for s, e in spans if e > s]
    # Источники — всегда как в PDF (build_source_rows); % — при исключениях пересчёт
    out["similarity_sources_count"] = srcs
    if check.excluded_sources:
        out["similarity_percent"] = sim
    if full_text:
        from app.services.report_view import (
            bypass_percent_for_report,
            report_word_count,
            similarity_split,
        )

        out["word_count"] = report_word_count(check, full_text)
        out["flagged_percent"] = bypass_percent_for_report(flags, check.flagged_percent)
        inet, repo = similarity_split(full_text, matches)
        out["internet_percent"] = inet
        out["repo_percent"] = repo
    if check.student_name:
        from sqlalchemy import func, select
        from app.models.check import Check as CheckModel

        prev_n = (
            await db.execute(
                select(func.count())
                .select_from(CheckModel)
                .where(
                    CheckModel.org_id == check.org_id,
                    CheckModel.student_name == check.student_name,
                    CheckModel.id != check.id,
                    CheckModel.status == "done",
                )
            )
        ).scalar_one()
        out["stylometry_prev_count"] = int(prev_n or 0)
    # PDF прогрев не запускаем здесь — Playwright на каждый GET /checks/{id}
    # вешает API. Кэш строится после проверки или при первом скачивании.
    return CheckDetailOut(
        **out,
        flags=flags,
        matches=matches,
        mt_segments=mt_segments,
        web_hits=web_hits,
        text_preview=text_preview,
        full_text=full_text,
        ocr_used=False,
    )


# ─── Отчёт ───────────────────────────────────────────────────────────────────

FLAG_LABELS = {
    "homoglyph": "Подмена букв (гомоглифы)",
    "invisible_char": "Невидимые символы",
    "hidden_text": "Скрытый текст",
    "spaced_text": "Разрядка",
    "quote_abuse": "Злоупотребление кавычками",
}

LANG_LABELS = {
    "uz-Latn": "узбекский (латиница)",
    "uz-Cyrl": "узбекский (кириллица)",
    "ru": "русский",
    "en": "английский",
    "mixed": "смешанный",
    "other": "другой",
}


def _build_highlighted_html(text: str, matches: list[MatchOut]) -> str:
    """HTML с подсветкой по источнику + номер в левом поле (как Turnitin)."""
    nums = _source_numbers(matches)
    ranges = sorted(
        [
            (
                m.start_char,
                min(m.end_char, len(text)),
                nums.get(_source_key(m)),
            )
            for m in matches
            if m.start_char < len(text) and m.end_char > m.start_char
        ],
        key=lambda x: x[0],
    )

    lines = text.split("\n")
    offset = 0
    rows: list[str] = []
    for line in lines:
        line_end = offset + len(line)
        badges = []
        seen: set[int] = set()
        for start, _end, num in ranges:
            if num and offset <= start < line_end and num not in seen:
                seen.add(num)
                bg = source_badge(num)
                badges.append(
                    f'<span style="display:inline-flex;align-items:center;justify-content:center;'
                    f"width:18px;height:18px;border-radius:999px;background:#{bg};color:#fff;"
                    f'font-size:10px;font-weight:700;margin:1px 0;">{num}</span>'
                )

        parts: list[str] = []
        pos = offset
        for start, end, num in ranges:
            if end <= offset or start >= line_end:
                continue
            cs, ce = max(start, offset), min(end, line_end)
            if cs < pos:
                continue
            if cs > pos:
                parts.append(html_lib.escape(text[pos:cs]))
            color = f"#{source_highlight(num)}" if num else "#fef08a"
            parts.append(
                f'<mark style="background:{color};padding:1px 2px;border-radius:2px;">'
                f"{html_lib.escape(text[cs:ce])}</mark>"
            )
            pos = ce
        if pos < line_end:
            parts.append(html_lib.escape(text[pos:line_end]))
        if not parts and not line:
            parts.append("&nbsp;")

        badge_col = "".join(badges) or "&nbsp;"
        rows.append(
            f'<div style="display:flex;gap:8px;align-items:flex-start;min-height:1.4em;">'
            f'<div style="width:22px;flex-shrink:0;display:flex;flex-direction:column;'
            f'align-items:center;padding-top:1px;">{badge_col}</div>'
            f'<div style="flex:1;min-width:0;">{"".join(parts)}</div></div>'
        )
        offset = line_end + 1

    return "".join(rows)


def _render_html_report(check: Check, flags: list[FlagOut], matches: list[MatchOut], full_text: Optional[str]) -> str:
    date_str = check.completed_at.strftime("%d.%m.%Y %H:%M") if check.completed_at else "—"
    created_str = check.created_at.strftime("%d.%m.%Y") if check.created_at else "—"
    from app.services.report_format import format_percent_headline

    sim_pct = (
        f"{format_percent_headline(check.similarity_percent)}%"
        if check.similarity_percent is not None
        else "—"
    )
    sim_color = (
        "#dc2626" if (check.similarity_percent or 0) >= 50
        else "#d97706" if (check.similarity_percent or 0) >= 20
        else "#16a34a"
    )
    ai_pct_disp = (
        f"{format_percent_headline(check.ai_percent)}%"
        if check.ai_percent is not None
        else "—"
    )
    check_id_short = str(check.id).upper()[:8]

    # Флаги
    flags_html = ""
    if flags:
        items = "".join(
            f'<div style="margin:6px 0;padding:8px 12px;border-radius:6px;border:1px solid #fca5a5;background:#fef2f2;">'
            f'<strong>{html_lib.escape(FLAG_LABELS.get(f.type, f.type))}</strong>'
            f' &mdash; {html_lib.escape(f.severity)} · {f.count} шт.</div>'
            for f in flags
        )
        flags_html = f"""
        <div style="margin-top:24px;">
          <h2 style="font-size:14px;font-weight:600;margin-bottom:10px;color:#111;">
            Flagged — попытки обхода ({len(flags)})
          </h2>
          {items}
        </div>"""

    # Источники
    matches_html = ""
    if matches:
        src_nums = _source_numbers(matches)
        rows = "".join(
            f"""<tr>
              <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;">
                <span style="display:inline-flex;width:18px;height:18px;border-radius:999px;
                  background:#{source_badge(src_nums.get(_source_key(m), i + 1))};color:#fff;
                  font-size:10px;font-weight:700;align-items:center;justify-content:center;">
                  {src_nums.get(_source_key(m), i + 1)}
                </span>
              </td>
              <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;">
                <mark style="background:#{source_highlight(src_nums.get(_source_key(m), i + 1))};padding:1px 4px;border-radius:2px;">
                  {html_lib.escape(m.source_title)}
                </mark>
              </td>
              <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;color:#6b7280;font-size:11px;">{html_lib.escape(m.source_url or "—")}</td>
              <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;">{'Точное' if m.match_kind in ('exact', 'web') else 'Перефраз'}</td>
              <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;font-weight:600;">{int(m.score * 100)}%</td>
            </tr>"""
            for i, m in enumerate(matches)
        )
        matches_html = f"""
        <div style="margin-top:24px;">
          <h2 style="font-size:14px;font-weight:600;margin-bottom:10px;color:#111;">
            Источники совпадений ({len(matches)})
          </h2>
          <table style="width:100%;border-collapse:collapse;font-size:12px;">
            <thead>
              <tr style="background:#f9fafb;">
                <th style="text-align:left;padding:6px 10px;color:#6b7280;">#</th>
                <th style="text-align:left;padding:6px 10px;color:#6b7280;">Источник</th>
                <th style="text-align:left;padding:6px 10px;color:#6b7280;">URL</th>
                <th style="text-align:left;padding:6px 10px;color:#6b7280;">Тип</th>
                <th style="text-align:left;padding:6px 10px;color:#6b7280;">Сходство</th>
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
        </div>"""

    # Текст с подсветкой
    text_html = ""
    if full_text:
        body = _build_highlighted_html(full_text, matches) if matches else html_lib.escape(full_text).replace("\n", "<br/>")
        legend = ""
        if matches:
            nums = _source_numbers(matches)
            seen_keys: set[tuple[str, str]] = set()
            chips: list[str] = []
            for m in matches:
                k = _source_key(m)
                if k in seen_keys or k not in nums:
                    continue
                seen_keys.add(k)
                n = nums[k]
                chips.append(
                    f'<span style="display:inline-flex;align-items:center;gap:6px;margin:2px 8px 2px 0;">'
                    f'<span style="display:inline-flex;width:16px;height:16px;border-radius:999px;'
                    f'background:#{source_badge(n)};color:#fff;font-size:9px;font-weight:700;'
                    f'align-items:center;justify-content:center;">{n}</span>'
                    f'<mark style="background:#{source_highlight(n)};padding:1px 4px;border-radius:2px;">'
                    f'{html_lib.escape(m.source_title or "Источник")}</mark></span>'
                )
            legend = (
                f'<div style="margin-bottom:10px;font-size:11px;color:#6b7280;'
                f'display:flex;flex-wrap:wrap;">{"".join(chips)}</div>'
            )
        text_html = f"""
        <div style="margin-top:24px;">
          <h2 style="font-size:14px;font-weight:600;margin-bottom:10px;color:#111;">Текст с подсветкой</h2>
          {legend}
          <div style="font-size:12px;line-height:1.7;padding:14px;background:#f9fafb;border:1px solid #e5e7eb;border-radius:6px;">
            {body}
          </div>
        </div>"""

    meta_parts = []
    if check.student_name:
        meta_parts.append(f"Студент: <strong>{html_lib.escape(check.student_name)}</strong>")
    if check.student_id:
        meta_parts.append(f"ID студента: <strong>{html_lib.escape(check.student_id)}</strong>")
    if check.group_name:
        meta_parts.append(f"Группа: <strong>{html_lib.escape(check.group_name)}</strong>")
    if check.language:
        meta_parts.append(f"Язык: {html_lib.escape(LANG_LABELS.get(check.language, check.language))}")
    from app.services.report_view import report_word_count

    _wc = report_word_count(check, full_text)
    if _wc:
        meta_parts.append(f"{_wc} слов")
    meta_line = " &nbsp;·&nbsp; ".join(meta_parts)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <title>Отчёт {check_id_short}</title>
  <style>
    @page {{ margin: 2cm; }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: Arial, Helvetica, sans-serif; font-size: 13px; color: #111; line-height: 1.5; }}
    @media screen {{ body {{ max-width: 860px; margin: 32px auto; padding: 0 24px; }} }}
  </style>
</head>
<body>
  <!-- Шапка -->
  <div style="border-bottom:2px solid #2563eb;padding-bottom:14px;margin-bottom:20px;">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;">
      <div>
        <div style="font-size:18px;font-weight:700;color:#1d4ed8;">Markly</div>
        <div style="font-size:11px;color:#6b7280;margin-top:2px;">
          Проверка {check_id_short} &nbsp;·&nbsp; {created_str}
        </div>
      </div>
      <div style="text-align:right;font-size:11px;color:#6b7280;">
        Завершено: {date_str}
      </div>
    </div>
    <div style="margin-top:10px;">
      <div style="font-size:15px;font-weight:600;">{html_lib.escape(check.work_title or check.filename)}</div>
      {f'<div style="font-size:11px;color:#6b7280;margin-top:3px;">{meta_line}</div>' if meta_line else ''}
    </div>
  </div>

  <!-- Статистика -->
  <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-bottom:20px;">
    <div style="border:1px solid #e5e7eb;border-radius:8px;padding:14px;text-align:center;">
      <div style="font-size:28px;font-weight:700;color:{sim_color};">{sim_pct}</div>
      <div style="font-size:11px;color:#6b7280;margin-top:4px;">Совпадения</div>
      {f'<div style="font-size:11px;color:#9ca3af;">{check.similarity_sources_count} источн.</div>' if check.similarity_sources_count else ''}
    </div>
    <div style="border:1px solid #e5e7eb;border-radius:8px;padding:14px;text-align:center;">
      {(
        ('<div style="font-size:28px;font-weight:700;color:' + ("#f97316" if (check.ai_percent or 0) >= 50 else "#d97706" if (check.ai_percent or 0) >= 25 else "#374151") + ';">' + ai_pct_disp + '</div>'
         if check.ai_percent is not None else '<div style="font-size:28px;font-weight:700;color:#d1d5db;">—</div>')
      )}
      <div style="font-size:11px;color:#6b7280;margin-top:4px;">Вероятный ИИ-текст · бета</div>
    </div>
    <div style="border:1px solid #e5e7eb;border-radius:8px;padding:14px;text-align:center;">
      <div style="font-size:28px;font-weight:700;color:{'#f97316' if flags else '#d1d5db'};">{len(flags)}</div>
      <div style="font-size:11px;color:#6b7280;margin-top:4px;">Flagged</div>
    </div>
  </div>

  <!-- Дисклеймер -->
  <div style="font-size:11px;color:#9ca3af;background:#f9fafb;border:1px solid #e5e7eb;border-radius:6px;padding:10px 14px;margin-bottom:4px;">
    ИИ-оценка — вероятность, а не доказательство. Перед выводами откройте подсвеченные фрагменты и поговорите со студентом.
  </div>

  {f'''<div style="font-size:12px;color:#92400e;background:#fffbeb;border:1px solid #fcd34d;border-radius:6px;padding:10px 14px;margin:10px 0 4px;">
    {html_lib.escape(check.web_search_note)}
  </div>''' if getattr(check, "web_search_note", None) else ""}

  {f'''<div style="font-size:12px;color:#1e3a8a;background:#eff6ff;border:1px solid #93c5fd;border-radius:6px;padding:10px 14px;margin:10px 0 4px;">
    {html_lib.escape(_updated_banner_ru(check))}
  </div>''' if _updated_banner_ru(check) else ""}

  {flags_html}
  {matches_html}
  {text_html}

  <!-- Подвал -->
  <div style="margin-top:32px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:10px;color:#9ca3af;display:flex;justify-content:space-between;align-items:center;">
    <div>
      <div>ID: {str(check.id)}</div>
      <div style="margin-top:3px;">
        Проверьте подлинность:
        <a href="{settings.FRONTEND_URL}/verify/{str(check.id)}?v={int(check.report_version or 1)}" style="color:#2563eb;">
          markly.study/verify/{check_id_short}
        </a>
        <span> · версия отчёта v{int(check.report_version or 1)}</span>
      </div>
    </div>
    <span>Сгенерировано автоматически · markly.study</span>
  </div>
</body>
</html>"""


def _render_text_report(
    check: Check,
    flags: list[FlagOut],
    matches: list[MatchOut],
    mt_segments: list[MTSegmentOut] = [],
    full_text: Optional[str] = None,
) -> str:
    from app.services.report_format import format_percent_headline
    from app.services.report_view import similarity_split, similarity_split_lines, stylometry_alert_text

    date_str = check.completed_at.strftime("%d.%m.%Y") if check.completed_at else "—"
    inet, repo = similarity_split(full_text, matches)
    inet_line, repo_line = similarity_split_lines(inet, repo, "ru")
    lines = [
        f"Проверка {str(check.id).upper()[:8]} · {date_str}",
        f"Работа: {check.work_title or check.filename}"
        + (f" · {LANG_LABELS.get(check.language, check.language)}" if check.language else "")
        + (f" · {check.word_count} слов" if check.word_count else ""),
    ]
    if check.stylometry_score is None:
        lines.append("Стилометрия: нет работ для сравнения")
    if check.student_name:
        lines.append(f"Студент: {check.student_name}" + (f" · {check.group_name}" if check.group_name else ""))
    lines += [
        (
            f"Совпадения: {format_percent_headline(check.similarity_percent)}%"
            if check.similarity_percent is not None
            else "Совпадения: —"
        )
        + (f" ({check.similarity_sources_count} источников)" if check.similarity_sources_count else ""),
        inet_line,
        repo_line,
        (
            f"Вероятный ИИ-текст: упрощённая оценка (эвристика) — процент не является основным результатом"
            if (check.ai_model_version or "").startswith("heuristic")
            else (
                "Вероятный ИИ-текст: экспериментальная оценка — для языка нет замера FPR≤1%, "
                "процент не является основным результатом"
                if ("experimental" in (check.ai_model_version or "").lower()
                    or (check.language or "") in ("uz-Cyrl", "en"))
                else (
                    f"Вероятный ИИ-текст: {format_percent_headline(check.ai_percent)}%"
                    if check.ai_percent is not None
                    else "Вероятный ИИ-текст: —"
                )
            )
        ),
        (f"Машинный перевод: вероятно, {len(mt_segments)} фрагментов"
         if check.mt_flag else ""),
        (stylometry_alert_text(
            check.stylometry_score, getattr(check, "stylometry_prev_count", None)
        ) or ""),
        f"Flagged: {len(flags)}"
        + ((" — " + ", ".join(FLAG_LABELS.get(f.type, f.type) for f in flags)) if flags else ""),
    ]
    if getattr(check, "web_search_note", None):
        lines.append(str(check.web_search_note))
    _banner = _updated_banner_ru(check)
    if _banner:
        lines.append(f"{_banner} · версия отчёта v{int(check.report_version or 1)}")
    lines += [
        "",
        "ИИ-оценка — вероятность, а не доказательство.",
        f"Полный отчёт: {settings.FRONTEND_URL}/checks/{check.id}",
        f"Верификация: {settings.FRONTEND_URL}/verify/{check.id}?v={int(check.report_version or 1)}",
    ]
    return "\n".join(filter(None, lines))


def _shade_cell(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tcPr.append(shd)


def _no_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "none")
        borders.append(e)
    tblPr.append(borders)


def _small(p, color="808080", size=9, bold=False):
    for r in p.runs:
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = RGBColor.from_string(color)
    return p


MATCH_KIND_LABELS = {
    "exact": "Дословные совпадения",
    "paraphrase": "Перефразирование",
    "crosslingual": "Межъязыковые совпадения",
    "web": "Веб-источники",
    "web_paraphrase": "Веб-источники (пересказ)",
}

FLAG_HOW = {
    "homoglyph": "Буквы заменены на похожие из другого алфавита (кириллица ↔ латиница): слово выглядит прежним, но не совпадает при поиске.",
    "invisible_char": "В текст вставлены невидимые символы нулевой ширины, разбивающие слова, чтобы обойти поиск совпадений.",
    "hidden_text": "В документе есть скрытый текст (белый цвет, крошечный кегль, w:vanish): не виден при чтении, но влияет на объём.",
    "spaced_text": "Буквы в словах разделены пробелами («р а з р я д к а»), чтобы слово не распознавалось целиком.",
    "quote_abuse": "Слишком большая доля текста заключена в кавычки, чтобы исключить её из проверки как цитаты.",
}


def _flag_where(f: FlagOut) -> str:
    d = f.details or {}
    if f.type == "homoglyph":
        from app.services.report_view import homoglyph_caption

        cap = homoglyph_caption(f) or ""
        exs = d.get("examples") or []
        parts = [f"«{e.get('word')}»" for e in exs[:5] if isinstance(e, dict)]
        extra = "; ".join(parts)
        return f"{cap}. {extra}".strip() if extra else cap
    if f.type == "invisible_char":
        bt = d.get("by_type") or {}
        return ", ".join(f"{k}: {v}×" for k, v in bt.items())
    if f.type in ("spaced_text",):
        exs = d.get("examples") or []
        return "; ".join(f"«{e}»" for e in exs[:5])
    if f.type == "hidden_text":
        exs = d.get("examples") or []
        return " / ".join(str(e)[:80] for e in exs[:3])
    if f.type == "quote_abuse":
        return f"В кавычках {d.get('quoted_percent', '—')}% текста (порог 25%)"
    return ""


def _add_flags_section(doc, flags: list[FlagOut]) -> None:
    doc.add_heading(f"Flagged — попытки обхода ({len(flags)})", level=1)
    if not flags:
        _small(doc.add_paragraph("Подозрительных приёмов не обнаружено."), size=10)
        return
    for f in flags:
        p = doc.add_paragraph()
        run = p.add_run(f"● {FLAG_LABELS.get(f.type, f.type)}")
        run.bold = True
        run.font.size = Pt(11)
        sev = p.add_run(f"   {f.severity} · {f.count} шт.")
        sev.font.size = Pt(9)
        sev.font.color.rgb = RGBColor.from_string("B45309")
        where = _flag_where(f)
        if where:
            w = doc.add_paragraph(f"Где: {where}")
            _small(w, color="374151", size=10)
        how = FLAG_HOW.get(f.type)
        if how:
            h = doc.add_paragraph(f"Почему это важно: {how}")
            _small(h, color="6B7280", size=9)
    doc.add_paragraph()


def _add_cover(doc, check: Check, kind_title: str) -> None:
    now_str = datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M")
    date_str = (check.completed_at or check.created_at).strftime("%d.%m.%Y %H:%M")

    head = doc.add_paragraph()
    r = head.add_run("Markly")
    r.bold = True
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor.from_string("2563EB")
    head.add_run(f"    ·    {kind_title}")
    _small(doc.add_paragraph(f"ID проверки: {str(check.id).upper()[:8]}"), size=9)

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_heading(check.work_title or check.filename or "Документ", 0)
    _small(doc.add_paragraph("Markly · отчёт о проверке"), size=10)

    doc.add_paragraph()
    doc.add_heading("Детали документа", level=1)

    tbl = doc.add_table(rows=1, cols=2)
    _no_borders(tbl)
    left, right = tbl.rows[0].cells

    def field(label: str, value: str):
        lp = left.add_paragraph()
        lr = lp.add_run(label)
        lr.font.size = Pt(9)
        lr.font.color.rgb = RGBColor.from_string("808080")
        vp = left.add_paragraph()
        vr = vp.add_run(value)
        vr.font.size = Pt(10)
        vr.bold = True

    field("ID проверки", str(check.id).upper()[:8])
    field("Дата проверки", date_str)
    field("Дата скачивания", now_str)
    field("Имя файла", check.filename or "—")
    field("Размер файла", f"{(check.file_size or 0) / 1024:.1f} KB")

    _shade_cell(right, "F3F4F6")
    stats = [
        (str(check.word_count), "слов") if check.word_count else None,
        (LANG_LABELS.get(check.language or "", check.language or "—"), "язык"),
    ]
    if check.student_name:
        stats.insert(0, (check.student_name, "студент"))
    if check.student_id:
        stats.insert(1, (check.student_id, "ID студента"))
    for val, cap in [s for s in stats if s]:
        sp = right.add_paragraph()
        sr = sp.add_run(str(val))
        sr.bold = True
        sr.font.size = Pt(11)
        cr = sp.add_run(f"  {cap}")
        cr.font.size = Pt(9)
        cr.font.color.rgb = RGBColor.from_string("6B7280")


def _add_blue_box(doc, title: str, body: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    _no_borders(tbl)
    cell = tbl.rows[0].cells[0]
    _shade_cell(cell, "DBEAFE")
    tp = cell.paragraphs[0]
    tr = tp.add_run(title)
    tr.bold = True
    tr.font.size = Pt(10)
    bp = cell.add_paragraph()
    br = bp.add_run(body)
    br.font.size = Pt(9)
    br.font.color.rgb = RGBColor.from_string("1E3A8A")


# ── Подсветка полного текста ─────────────────────────────────────────────────

from app.services.report_format import format_int, format_percent_headline
from app.services.report_sources import (
    AI_HL,
    SOURCE_TYPE_LABEL,
    SOURCE_TYPE_LABEL_PLURAL,
    SOURCE_TYPE_PUB,
    SOURCE_TYPE_REPO,
    SOURCE_TYPE_WEB,
    build_source_rows,
    count_ai_paragraphs,
    count_ai_words,
    estimate_pages,
    source_badge_color,
    source_group_key,
    source_num_map,
    type_breakdown,
)


def _source_key(m: MatchOut) -> tuple[str, str]:
    return ((m.source_url or "").strip(), (m.source_title or "").strip())


def _source_numbers(matches: list[MatchOut]) -> dict[tuple[str, str], int]:
    """Совместимость со старым HTML: номер по порядку появления."""
    order: dict[tuple[str, str], int] = {}
    for m in matches:
        k = _source_key(m)
        if k not in order and (k[0] or k[1]):
            order[k] = len(order) + 1
    return order


def _highlight_spans(
    kind: str, check: Check, matches: list[MatchOut], text: str
) -> tuple[list[tuple[int, int, str, str, int | None]], list[tuple[str, str]]]:
    """Спаны [start,end,hex,label,source_num|None] + легенда [(hex,label)]."""
    from app.services.report_sources import exclusive_highlight_spans

    if kind == "ai":
        spans = [
            (s, e, AI_HL, "Похоже на ИИ", None)
            for s, e in ai_spans(
                text, check.language or "unknown", check_id=getattr(check, "id", None)
            )
        ]
        return spans, ([(AI_HL, "Похоже на ИИ")] if spans else [])

    spans = exclusive_highlight_spans(text, matches)
    legend = []
    seen: set[str] = set()
    for s in spans:
        if s[2] not in seen:
            seen.add(s[2])
            legend.append((s[2], s[3]))
    return spans, legend


def _segmentize(
    text: str, spans: list[tuple]
) -> list[tuple[str, str | None, int | None]]:
    """Сегменты (кусок, hex|None, source_num|None)."""
    ordered = sorted(spans, key=lambda x: x[0])
    segs: list[tuple[str, str | None, int | None]] = []
    pos = 0
    for span in ordered:
        start, end, color = span[0], span[1], span[2]
        num = span[4] if len(span) > 4 else None
        if start < pos or start >= len(text):
            continue
        if start > pos:
            segs.append((text[pos:start], None, None))
        segs.append((text[start:min(end, len(text))], color, num))
        pos = min(end, len(text))
    if pos < len(text):
        segs.append((text[pos:], None, None))
    return segs


def _add_highlighted_text_docx(doc, text: str, spans, legend, title: str) -> None:
    doc.add_page_break()
    doc.add_heading(title, level=1)
    if legend:
        lp = doc.add_paragraph()
        for color, label in legend:
            run = lp.add_run(f"  {label}  ")
            run.font.size = Pt(9)
            _shade_run(run, color)
            lp.add_run("  ")

    # Номер источника в начале совпадения (не суперскрипт в конце)
    para = doc.add_paragraph()
    for seg_text, color, num in _segmentize(text, spans):
        parts = seg_text.split("\n")
        show_badge = bool(num)
        for i, part in enumerate(parts):
            if i > 0:
                para = doc.add_paragraph()
            if part:
                if show_badge and num:
                    badge = para.add_run(f"{num} ")
                    badge.font.size = Pt(8)
                    badge.font.bold = True
                    badge.font.color.rgb = RGBColor.from_string(source_badge_color(num))
                    show_badge = False
                run = para.add_run(part)
                run.font.size = Pt(10)
                if color:
                    _shade_run(run, color)


def _shade_run(run, fill_hex: str) -> None:
    rPr = run._element.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    rPr.append(shd)


def _docx_meta_lines(doc, check: Check, full_text: Optional[str]) -> None:
    from app.services.report_view import report_word_count

    words = report_word_count(check, full_text)
    chars = len(full_text) if full_text else 0
    pages = estimate_pages(chars)
    checked = (
        (check.completed_at or check.created_at).astimezone().strftime("%d.%m.%Y %H:%M")
        if (check.completed_at or check.created_at) else "—"
    )
    rows = [
        ("Студент", check.student_name or "—", "Группа", check.group_name or "—"),
        ("Файл", check.filename or "—", "Проверено", checked),
        ("ID студента", check.student_id or "—", "Страниц", str(pages)),
        ("Слов", f"{words}", "Символов", f"{chars}"),
    ]
    for a, av, b, bv in rows:
        p = doc.add_paragraph()
        r = p.add_run(f"{a}: ")
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor.from_string("9CA3AF")
        v = p.add_run(f"{av}    ")
        v.font.size = Pt(9)
        r2 = p.add_run(f"{b}: ")
        r2.font.size = Pt(8)
        r2.font.color.rgb = RGBColor.from_string("9CA3AF")
        v2 = p.add_run(bv)
        v2.font.size = Pt(9)


def _render_docx_report(
    check: Check,
    flags: list[FlagOut],
    matches: list[MatchOut],
    mt_segments: list[MTSegmentOut],
    kind: str = "full",
    full_text: Optional[str] = None,
) -> bytes:
    doc = DocxDocument()
    kind_title = {
        "plagiarism": "Отчёт о совпадениях",
        "ai": "Отчёт по ИИ",
        "flagged": "Отчёт по обходу",
    }.get(kind, "Отчёт о проверке")
    sid = f"MK-{str(check.id).replace('-', '')[:8].upper()}"

    head = doc.add_paragraph()
    hr = head.add_run("Markly")
    hr.bold = True
    hr.font.size = Pt(12)
    head.add_run(f"    {kind_title}    ID проверки {sid}")
    _small(head, size=9)

    doc.add_heading(check.work_title or check.filename or "Документ", level=1)
    _docx_meta_lines(doc, check, full_text)
    doc.add_paragraph()

    if kind == "ai":
        ai_pct = check.ai_percent if check.ai_percent is not None else 0
        ai_pct_txt = format_percent_headline(ai_pct)
        h = doc.add_paragraph()
        r = h.add_run(f"{ai_pct_txt}% ")
        r.bold = True
        r.font.size = Pt(28)
        h.add_run("похоже на текст ИИ").font.size = Pt(14)
        _small(doc.add_paragraph(
            "Насколько текст по стилю похож на написанный нейросетью. "
            "Это оценка вероятности, а не доказательство"
        ), size=9)

        spans_ai = (
            ai_spans(full_text or "", check.language or "unknown", check_id=check.id)
            if full_text else []
        )
        ai_words, total_words = count_ai_words(full_text or "", spans_ai)
        ai_paras_n, total_paras = count_ai_paragraphs(full_text or "", spans_ai)
        from app.services.report_view import stylometry_caption

        sty = check.stylometry_score
        sty_txt, _sty_cap = stylometry_caption(
            sty, "ru", getattr(check, "stylometry_prev_count", None)
        )
        mt_txt = "да" if check.mt_flag else "нет"
        p = doc.add_paragraph()
        p.add_run(
            f"{ai_pct_txt}% текста · {format_int(ai_words)} из {format_int(total_words)} слов  ·  "
        ).font.size = Pt(10)
        p.add_run(f"стилометрия {sty_txt}  ·  ").font.size = Pt(10)
        p.add_run(f"{mt_txt} перевода через онлайн-переводчик").font.size = Pt(10)
        _small(doc.add_paragraph(
            f"{format_int(ai_paras_n)} из {format_int(total_paras)} абзацев"
        ), size=8)

        _add_blue_box(
            doc,
            "Нужна проверка учителем",
            "Оценка ИИ вероятностная и может ошибаться, особенно на коротких и шаблонных текстах. "
            "Не используйте её как единственное основание для решения о работе студента.",
        )

    elif kind == "flagged":
        doc.add_heading(f"{len(flags)} признаков обхода", level=1)
        _add_flags_section(doc, flags)

    else:
        from app.services.text_structure import drop_header_matches

        matches = drop_header_matches(full_text or "", list(matches or []))
        rows = build_source_rows(full_text or "", matches)
        types = type_breakdown(rows)
        sim = check.similarity_percent if check.similarity_percent is not None else sum(
            r.share_percent for r in rows
        )
        h = doc.add_paragraph()
        r = h.add_run(f"{format_percent_headline(sim)}% ")
        r.bold = True
        r.font.size = Pt(28)
        h.add_run("совпадений").font.size = Pt(14)
        _small(doc.add_paragraph(
            "Такая часть работы совпадает с другими текстами, повторы засчитаны один раз"
        ), size=9)

        p = doc.add_paragraph()
        pr = p.add_run("По типу источника: ")
        pr.bold = True
        for key in (SOURCE_TYPE_WEB, SOURCE_TYPE_PUB, SOURCE_TYPE_REPO):
            p.add_run(f"{SOURCE_TYPE_LABEL_PLURAL[key]} {int(types.get(key, 0))}%  ")

        doc.add_paragraph()
        fh = doc.add_paragraph()
        fh.add_run("Признаки обхода").bold = True
        for ftype, label in [
            ("quote_abuse", "Цитаты в кавычках"),
            ("homoglyph", "Подмена букв"),
            ("hidden_text", "Скрытый текст"),
        ]:
            found = next((f for f in flags if f.type == ftype), None)
            line = doc.add_paragraph()
            line.add_run(f"{label}: ")
            if found:
                line.add_run(f"{found.severity} · {found.count}")
            else:
                line.add_run("нет")

        doc.add_heading("Источники · процент — доля текста работы", level=2)
        for row in rows:
            sp = doc.add_paragraph()
            nr = sp.add_run(f"{row.num}  ")
            nr.bold = True
            nr.font.color.rgb = RGBColor.from_string(row.badge)
            dom = sp.add_run(row.domain)
            dom.bold = True
            sp.add_run(f"    {int(row.share_percent)}%")
            meta = doc.add_paragraph()
            meta.add_run(
                f"{SOURCE_TYPE_LABEL.get(row.source_type, row.source_type)}  {row.title[:80]}"
            )
            _small(meta, size=8)

    if full_text and kind != "flagged":
        spans, legend = _highlight_spans(kind if kind != "full" else "plagiarism", check, matches, full_text)
        title = "Текст работы" if kind != "ai" else "Текст работы"
        _add_highlighted_text_docx(doc, full_text, spans, legend, title)

    doc.add_paragraph()
    _banner = _updated_banner_ru(check)
    if _banner:
        bp = doc.add_paragraph()
        br = bp.add_run(f"{_banner} · версия отчёта v{int(check.report_version or 1)}")
        br.bold = True
    vp = doc.add_paragraph()
    vp.add_run("Проверить подлинность отчёта: ").bold = True
    host = (settings.FRONTEND_URL or "https://markly.study").replace("https://", "").replace("http://", "").rstrip("/")
    short = str(check.id).replace("-", "")[:8].lower()
    vp.add_run(f"{host}/verify/{short}?v={int(check.report_version or 1)}")
    _small(vp, color="6B7280", size=9)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()


def _render_pdf_report(
    check: Check,
    flags: list[FlagOut],
    matches: list[MatchOut],
    mt_segments: list[MTSegmentOut],
    full_text: Optional[str],
    kind: str,
) -> bytes:
    from app.services.html_pdf import render_pdf_report

    return render_pdf_report(
        check,
        flags,
        matches,
        mt_segments,
        full_text,
        kind,
        highlight_spans_fn=_highlight_spans,
        segmentize_fn=_segmentize,
    )


def _pdf_download_name(check_id: uuid.UUID, kind: str) -> str:
    id_short = str(check_id).upper()[:8]
    kind_label = {
        "plagiarism": "совпадения",
        "ai": "ИИ",
        "flagged": "обход",
    }.get(kind, "отчёт")
    return f"Markly-{kind_label}-{id_short}.pdf"


async def _serve_pdf_report(
    check_id: uuid.UUID,
    kind: str,
    current_user: User | None,
    db: AsyncSession,
):
    import asyncio

    from app.services.report_cache import (
        get_cached_pdf,
        normalize_pdf_kind,
        render_and_cache_pdf,
    )

    if current_user is not None:
        check = await _assert_can_access_check(check_id, current_user, db)
    else:
        check = (await db.execute(select(Check).where(Check.id == check_id))).scalar_one_or_none()
        if not check:
            raise HTTPException(status_code=404, detail="Check not found")
    if check.status != "done":
        raise HTTPException(status_code=400, detail="Check is not done yet")

    pdf_kind = normalize_pdf_kind(kind)
    await _assert_ai_highlight(db, check, pdf_kind)
    cached = get_cached_pdf(check_id, pdf_kind)
    if cached:
        return _pdf_file_response(check_id, pdf_kind, cached)

    flags, matches, mt_segments, full_text = await _load_report_payload(check_id, db)
    matches, sim, srcs = _apply_match_filters(
        matches, check.org_id, check.excluded_sources, check.min_match_words, full_text
    )
    if check.excluded_sources:
        check.similarity_percent = sim
        check.similarity_sources_count = srcs
    else:
        # число источников в PDF = тот же расчёт, что в API/UI
        check.similarity_sources_count = srcs
    for attr in (
        "id", "status", "language", "work_title", "filename",
        "similarity_percent", "similarity_sources_count", "ai_percent",
        "student_name", "group_name",
        "student_id", "word_count", "created_at", "completed_at",
        "mt_flag", "mt_percent", "stylometry_score", "excluded_sources",
        "min_match_words", "ai_model_version",
    ):
        getattr(check, attr, None)
    prev_n = 0
    if check.student_name:
        prev_n = (
            await db.execute(
                select(func.count())
                .select_from(Check)
                .where(
                    Check.org_id == check.org_id,
                    Check.student_name == check.student_name,
                    Check.id != check.id,
                    Check.status == "done",
                )
            )
        ).scalar_one()
    db.expunge(check)
    check.stylometry_prev_count = int(prev_n or 0)
    try:
        await asyncio.to_thread(
            render_and_cache_pdf,
            check_id,
            pdf_kind,
            check,
            flags,
            matches,
            mt_segments,
            full_text,
        )
    except ModuleNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="PDF-движок не установлен. Выполните: pip install reportlab",
        )
    cached = get_cached_pdf(check_id, pdf_kind)
    if cached:
        return _pdf_file_response(check_id, pdf_kind, cached)
    raise HTTPException(status_code=500, detail="Не удалось собрать PDF")


async def _assert_ai_highlight(db: AsyncSession, check: Check, kind: str) -> None:
    """Самопроверка: ИИ-PDF закрыт; партнёр с безлимитным ключом (researcher.uz) — открыт."""
    from app.services.ai_sections import ai_pdf_allowed

    if kind in ("ai", "full") and not await ai_pdf_allowed(db, check):
        raise HTTPException(status_code=403, detail="ai_highlight_not_available")
    # API: PDF — отдельная услуга (+5 сум); тестовые и партнёрский безлимит — бесплатно целиком
    if (
        check.origin == "api"
        and check.billing not in ("api_test", "api_partner_free")
        and "pdf" not in (check.api_services or "").split(",")
    ):
        raise HTTPException(status_code=402, detail="pdf_not_ordered")


@router.get("/{check_id}/pdf-ticket")
async def pdf_ticket(
    check_id: uuid.UUID,
    kind: str = Query("plagiarism", pattern="^(full|plagiarism|ai|flagged)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Короткий билет: браузер качает файл сам, без ожидания blob в JS."""
    from app.services.report_cache import make_pdf_ticket, normalize_pdf_kind

    check = await _assert_can_access_check(check_id, current_user, db)
    if check.status != "done":
        raise HTTPException(status_code=400, detail="Check is not done yet")
    pdf_kind = normalize_pdf_kind(kind)
    await _assert_ai_highlight(db, check, pdf_kind)
    return {
        "token": make_pdf_ticket(check_id, pdf_kind),
        "filename": _pdf_download_name(check_id, pdf_kind),
    }


@router.get("/pdf-file/{ticket}")
async def pdf_file(
    ticket: str,
    db: AsyncSession = Depends(get_db),
):
    from app.services.report_cache import parse_pdf_ticket

    try:
        check_id, kind = parse_pdf_ticket(ticket)
    except ValueError:
        raise HTTPException(status_code=403, detail="Ссылка на скачивание недействительна")
    return await _serve_pdf_report(check_id, kind, None, db)


@router.get("/{check_id}/report")
async def get_report(
    check_id: uuid.UUID,
    format: str = Query("html", pattern="^(html|json|text|pdf)$"),
    kind: str = Query("full", pattern="^(full|plagiarism|ai|flagged)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Скачать отчёт в формате html, json, text или pdf.

    Параметр kind выбирает вид отчёта:
    full — полный, plagiarism — только антиплагиат, ai — только ИИ-детектор.
    pdf включает обложку с метриками на 1-й странице и полный текст с пометками.
    """
    if format == "pdf":
        return await _serve_pdf_report(check_id, kind, current_user, db)

    check, flags, matches, mt_segments, _, full_text, web_hits = await _load_check_detail(
        check_id, current_user, db
    )

    if check.status != "done":
        raise HTTPException(status_code=400, detail="Check is not done yet")

    id_short = str(check_id).upper()[:8]

    if format == "text":
        prev_n = 0
        if check.student_name:
            prev_n = (
                await db.execute(
                    select(func.count())
                    .select_from(Check)
                    .where(
                        Check.org_id == check.org_id,
                        Check.student_name == check.student_name,
                        Check.id != check.id,
                        Check.status == "done",
                    )
                )
            ).scalar_one()
        check.stylometry_prev_count = int(prev_n or 0)
        return PlainTextResponse(
            _render_text_report(check, flags, matches, mt_segments, full_text),
            headers={"Content-Disposition": f'attachment; filename="report-{id_short}.txt"'},
        )

    if format == "json":
        payload = CheckDetailOut(
            **_check_out_dict(check),
            flags=flags,
            matches=matches,
            mt_segments=mt_segments,
            web_hits=web_hits,
            full_text=full_text,
            ocr_used=False,
        )
        return JSONResponse(
            content=json.loads(payload.model_dump_json()),
            headers={"Content-Disposition": f'attachment; filename="report-{id_short}.json"'},
        )

    # HTML (default)
    html_content = _render_html_report(check, flags, matches, full_text)
    return HTMLResponse(
        content=html_content,
        headers={"Content-Disposition": f'inline; filename="report-{id_short}.html"'},
    )


# ─── Исключение источника ────────────────────────────────────────────────────

class ExcludeSourceIn(BaseModel):
    source_title: str


class ExcludeSourceOut(BaseModel):
    similarity_percent: float
    similarity_sources_count: int
    excluded_sources: list


@router.post("/{check_id}/exclude-source", response_model=ExcludeSourceOut)
async def exclude_source(
    check_id: uuid.UUID,
    data: ExcludeSourceIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """
    Добавить источник в список исключённых и пересчитать similarity_percent.
    Учитель может вызывать на своих проверках.
    """
    result = await db.execute(select(Check).where(Check.id == check_id))
    check = result.scalar_one_or_none()
    if not check:
        raise HTTPException(status_code=404, detail="Check not found")
    if current_user.role in ("teacher", "user") and check.submitted_by != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    if check.status != "done":
        raise HTTPException(status_code=400, detail="Check is not done yet")

    # Update excluded list
    excluded = list(check.excluded_sources or [])
    if data.source_title not in excluded:
        excluded.append(data.source_title)
        check.excluded_sources = excluded

    # Recalculate with all matches
    matches_q = await db.execute(
        select(CheckMatch).where(CheckMatch.check_id == check_id)
    )
    all_matches = [MatchOut.model_validate(m) for m in matches_q.scalars().all()]
    doc_q = await db.execute(
        select(CheckDocument.normalized_text).where(CheckDocument.check_id == check_id)
    )
    full_text = doc_q.scalar_one_or_none()
    filtered, sim, srcs = _apply_match_filters(
        all_matches, check.org_id, excluded, check.min_match_words, full_text
    )

    check.similarity_percent = sim
    check.similarity_sources_count = srcs
    await db.commit()

    return ExcludeSourceOut(
        similarity_percent=sim,
        similarity_sources_count=srcs,
        excluded_sources=excluded,
    )


# ─── Публичная верификация ────────────────────────────────────────────────────

@router.get("/{check_id}/verify")
async def verify_check(
    check_id: str,
    v: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Публичный endpoint для проверки подлинности отчёта.
    Не требует авторизации — встраивается в QR-код PDF.

    Принимает полный UUID или короткий ID из PDF (?v=N — версия отчёта
    в PDF; если N < текущей — у отчёта есть более новая версия).
    """
    from app.services.report_updates import has_newer_version

    check: Check | None = None
    try:
        uid = uuid.UUID(check_id)
        result = await db.execute(select(Check).where(Check.id == uid))
        check = result.scalar_one_or_none()
    except (ValueError, AttributeError):
        short = check_id.replace("-", "").lower()
        if len(short) >= 6:
            from sqlalchemy import String, cast, func as sa_func

            hexid = sa_func.replace(cast(Check.id, String), "-", "")
            result = await db.execute(
                select(Check).where(hexid.startswith(short)).limit(2)
            )
            rows = result.scalars().all()
            if len(rows) == 1:
                check = rows[0]
    if not check or check.status != "done":
        raise HTTPException(status_code=404, detail="Report not found")

    current_version = int(check.report_version or 1)
    return {
        "id": str(check.id),
        "id_short": str(check.id).upper()[:8],
        "is_authentic": True,
        "status": check.status,
        "work_title": check.work_title or check.filename,
        "similarity_percent": check.similarity_percent,
        "ai_percent": check.ai_percent,
        "word_count": check.word_count,
        "language": check.language,
        "completed_at": check.completed_at.isoformat() if check.completed_at else None,
        "report_version": current_version,
        "requested_version": v if v is not None else 1,
        "has_newer_version": has_newer_version(current_version, v),
        "report_updated_at": check.report_updated_at.isoformat() if check.report_updated_at else None,
        "report_update_note": check.report_update_note,
    }


# ─── Споры (disputes) ────────────────────────────────────────────────────────

class DisputeCreate(BaseModel):
    comment: str


class DisputeOut(BaseModel):
    id: uuid.UUID
    check_id: uuid.UUID
    comment: str
    status: str
    verdict: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


@router.post("/{check_id}/dispute", response_model=DisputeOut, status_code=201)
async def create_dispute(
    check_id: uuid.UUID,
    data: DisputeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(any_authenticated),
):
    """Оспорить результат проверки."""
    if not data.comment.strip():
        raise HTTPException(status_code=400, detail="Comment cannot be empty")

    result = await db.execute(select(Check).where(Check.id == check_id))
    check = result.scalar_one_or_none()
    if not check:
        raise HTTPException(status_code=404, detail="Check not found")
    if current_user.role in ("teacher", "user") and check.submitted_by != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    if current_user.role == "school_admin" and check.org_id != current_user.org_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Не позволяем спамить одинаковыми спорами
    existing = await db.execute(
        select(Dispute).where(
            Dispute.check_id == check_id,
            Dispute.submitted_by == current_user.id,
            Dispute.status == "pending",
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="You already have a pending dispute for this check")

    dispute = Dispute(
        check_id=check_id,
        submitted_by=current_user.id,
        comment=data.comment.strip(),
    )
    db.add(dispute)
    await db.commit()
    await db.refresh(dispute)
    return dispute
