"""Кэш PDF-отчётов на диске — скачивание без ожидания генерации."""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)

PDF_KINDS = ("plagiarism", "ai", "flagged")
# bump при смене формата цифр/дат/подписей — старый кэш не отдаём
PDF_CACHE_VERSION = "5"
_TICKET_TTL = 180


def normalize_pdf_kind(kind: str) -> str:
    if kind == "full":
        return "plagiarism"
    return kind if kind in PDF_KINDS else "plagiarism"


def report_pdf_path(check_id: uuid.UUID | str, kind: str) -> Path:
    return (
        Path(settings.UPLOAD_DIR)
        / str(check_id)
        / f"report-v{PDF_CACHE_VERSION}-{normalize_pdf_kind(kind)}.pdf"
    )


def get_cached_pdf(check_id: uuid.UUID | str, kind: str) -> Path | None:
    path = report_pdf_path(check_id, kind)
    if path.is_file() and path.stat().st_size > 100:
        return path
    return None


def save_cached_pdf(check_id: uuid.UUID | str, kind: str, data: bytes) -> Path:
    path = report_pdf_path(check_id, kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".pdf.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


def make_pdf_ticket(check_id: uuid.UUID | str, kind: str) -> str:
    exp = int(time.time()) + _TICKET_TTL
    payload = f"{check_id}|{normalize_pdf_kind(kind)}|{exp}"
    sig = hmac.new(
        settings.SECRET_KEY.encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]
    raw = f"{payload}|{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def parse_pdf_ticket(token: str) -> tuple[uuid.UUID, str]:
    pad = "=" * (-len(token) % 4)
    try:
        raw = base64.urlsafe_b64decode(token + pad).decode()
        check_id_s, kind, exp_s, sig = raw.split("|")
    except Exception as exc:
        raise ValueError("bad ticket") from exc
    payload = f"{check_id_s}|{kind}|{exp_s}"
    expect = hmac.new(
        settings.SECRET_KEY.encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]
    if not hmac.compare_digest(sig, expect):
        raise ValueError("bad ticket")
    if int(exp_s) < int(time.time()):
        raise ValueError("expired ticket")
    return uuid.UUID(check_id_s), normalize_pdf_kind(kind)


@contextmanager
def _pdf_lock(check_id: uuid.UUID | str, kind: str):
    path = report_pdf_path(check_id, kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(".lock")
    fh = open(lock_path, "a+", encoding="utf-8")
    try:
        try:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        except ImportError:
            pass
        yield
    finally:
        try:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except Exception:  # noqa: BLE001
            pass
        fh.close()


def _highlight_spans(kind: str, check, matches, text: str):
    from app.services.ai_detector import ai_spans
    from app.services.report_sources import AI_HL, exclusive_highlight_spans

    if kind == "ai":
        spans = [
            (s, e, AI_HL, "Похоже на ИИ", None)
            for s, e in ai_spans(
                text, check.language or "unknown", check_id=getattr(check, "id", None)
            )
        ]
        return spans, [(AI_HL, "Похоже на ИИ")] if spans else []

    spans = exclusive_highlight_spans(text, matches)
    legend = []
    seen = set()
    for s in spans:
        if s[2] not in seen:
            seen.add(s[2])
            legend.append((s[2], s[3]))
    return spans, legend


def _segmentize(text: str, spans: list[tuple]):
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


def render_and_cache_pdf(
    check_id: uuid.UUID | str,
    kind: str,
    check,
    flags,
    matches,
    mt_segments,
    full_text: Optional[str],
) -> bytes:
    """Сгенерировать PDF и сохранить в кэш. Возвращает bytes."""
    from app.services.html_pdf import render_pdf_report

    k = normalize_pdf_kind(kind)
    with _pdf_lock(check_id, k):
        hit = get_cached_pdf(check_id, k)
        if hit:
            return hit.read_bytes()
        pdf = render_pdf_report(
            check,
            flags,
            matches,
            mt_segments,
            full_text,
            k,
            highlight_spans_fn=_highlight_spans,
            segmentize_fn=_segmentize,
        )
        save_cached_pdf(check_id, k, pdf)
        return pdf


async def _load_pdf_bundle(check_id: uuid.UUID):
    """Загрузка данных для PDF в текущем event loop (не из to_thread)."""
    from sqlalchemy import select

    from app.database import AsyncSessionLocal
    from app.models.check import Check, CheckDocument, CheckFlag
    from app.models.match import CheckMatch
    from app.models.mt_segment import MTSegment
    from app.schemas.check import FlagOut, MTSegmentOut
    from app.schemas.match import MatchOut

    async with AsyncSessionLocal() as db:
        check = (
            await db.execute(select(Check).where(Check.id == check_id))
        ).scalar_one_or_none()
        if not check or check.status != "done":
            return None
        flags = [
            FlagOut.model_validate(f)
            for f in (
                await db.execute(select(CheckFlag).where(CheckFlag.check_id == check_id))
            ).scalars().all()
        ]
        matches = [
            MatchOut.model_validate(m)
            for m in (
                await db.execute(select(CheckMatch).where(CheckMatch.check_id == check_id))
            ).scalars().all()
        ]
        mt_segments = [
            MTSegmentOut.model_validate(s)
            for s in (
                await db.execute(select(MTSegment).where(MTSegment.check_id == check_id))
            ).scalars().all()
        ]
        doc = (
            await db.execute(select(CheckDocument).where(CheckDocument.check_id == check_id))
        ).scalar_one_or_none()
        full_text = doc.normalized_text if doc else None
        for attr in (
            "id", "status", "language", "work_title", "filename",
            "similarity_percent", "ai_percent", "student_name", "group_name",
            "student_id", "word_count", "created_at", "completed_at",
            "mt_flag", "mt_percent", "stylometry_score",
        ):
            getattr(check, attr, None)
        prev_n = 0
        if check.student_name:
            from sqlalchemy import func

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
        return check, flags, matches, mt_segments, full_text


def _render_missing_pdfs(check_id: uuid.UUID, bundle) -> None:
    check, flags, matches, mt_segments, full_text = bundle
    for kind in PDF_KINDS:
        if get_cached_pdf(check_id, kind):
            continue
        try:
            render_and_cache_pdf(
                check_id, kind, check, flags, matches, mt_segments, full_text
            )
            logger.info("PDF cached %s/%s", check_id, kind)
        except Exception as exc:  # noqa: BLE001
            logger.warning("PDF cache failed %s/%s: %s", check_id, kind, exc)


def pregenerate_check_pdfs(check_id: uuid.UUID) -> None:
    """Синхронно: только если нет активного loop (CLI). Иначе — ensure_pdfs_cached."""
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        loaded = asyncio.run(_load_pdf_bundle(check_id))
        if loaded:
            _render_missing_pdfs(check_id, loaded)
        return
    # Уже в async-контексте — нельзя asyncio.run; вызывающий должен ensure_pdfs_cached
    logger.warning("pregenerate_check_pdfs called under running loop; skip %s", check_id)


async def ensure_pdfs_cached(check_id: uuid.UUID) -> None:
    """Фон: данные в async loop, рендер Playwright в thread."""
    import asyncio

    missing = [k for k in PDF_KINDS if not get_cached_pdf(check_id, k)]
    if not missing:
        return
    loaded = await _load_pdf_bundle(check_id)
    if not loaded:
        return
    await asyncio.to_thread(_render_missing_pdfs, check_id, loaded)
