"""ИИ по разделам работы: введение, главы, заключение — % ИИ в каждом.

Заголовки ищем по началу короткого абзаца (ru / uz-Latn / uz-Cyrl / en).
Нет заголовков → делим текст на равные части. Список литературы и
приложения в разделы с % не входят.
"""
from __future__ import annotations

import re

from app.config import settings
from app.services.match_rules import span_coverage_percent

_INTRO = re.compile(r"^(введение|kirish|кириш|introduction)\b", re.I)
_CONCL = re.compile(r"^(заключение|выводы|xulosa|хулоса|xulosalar|хулосалар|conclusions?)\b", re.I)
_CHAPTER = re.compile(
    r"^(?:(?:глава|bob|боб|chapter)\s*([0-9ivx]+)|([0-9ivx]+)\s*[-–.]?\s*(?:bob|боб|глава))\b",
    re.I,
)
_REFS = re.compile(
    r"^(список\s+(использованн\w+\s+)?литературы|библиограф\w*|литература|"
    r"foydalanilgan\s+adabiyotlar|фойдаланилган\s+адабиётлар|adabiyotlar\s+roʻyxati|"
    r"references|bibliography|приложени[ея]|ilova(lar)?|иловалар?|appendix)\b",
    re.I,
)
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}


def _paragraphs(text: str) -> list[tuple[int, int, str]]:
    from app.services.text_structure import paragraphs_with_spans

    return paragraphs_with_spans(text)


def _heading(para: str) -> tuple[str, int | None] | None:
    if len(para.split()) > 14:
        return None
    if _INTRO.match(para):
        return ("intro", None)
    if _CONCL.match(para):
        return ("conclusion", None)
    if _REFS.match(para):
        return ("refs", None)
    m = _CHAPTER.match(para)
    if m:
        raw = (m.group(1) or m.group(2) or "").lower()
        n = int(raw) if raw.isdigit() else _ROMAN.get(raw)
        return ("chapter", n)
    return None


def ai_sections(text: str, spans: list[tuple[int, int]]) -> list[dict]:
    if not text.strip():
        return []
    paras = _paragraphs(text)
    marks: list[tuple[int, str, int | None, str]] = []
    for start, _end, para in paras:
        h = _heading(para)
        if h:
            marks.append((start, h[0], h[1], para[:120]))

    sections: list[tuple[int, int, str, int | None, str]] = []
    if len({m[1] for m in marks} - {"refs"}) >= 2:
        first = marks[0][0]
        if first > 0 and len(text[:first].split()) >= 80:
            sections.append((0, first, "front", None, ""))
        for i, (start, kind, n, title) in enumerate(marks):
            end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
            sections.append((start, end, kind, n, title))
    else:
        # Нет явных заголовков — окна ≥ 90 слов (не каждая строка PDF)
        from app.services.text_structure import windows_for_ai

        wins = windows_for_ai(text, min_words=90)
        if wins:
            for k, (s, e, _t) in enumerate(wins, start=1):
                sections.append((s, e, "part", k, ""))
        else:
            words = len(text.split())
            parts = max(1, min(5, words // 1500))
            cut_points = [0]
            for k in range(1, parts):
                target = len(text) * k // parts
                nxt = next((s for s, _e, _p in paras if s >= target), len(text))
                cut_points.append(nxt)
            cut_points.append(len(text))
            for k in range(parts):
                sections.append((cut_points[k], cut_points[k + 1], "part", k + 1, ""))

    out = []
    # Отдельная строка: аннотации / ключевые слова (часто машинный перевод) — не в общий %
    from app.services.text_structure import annotation_ai_spans

    ann_spans = annotation_ai_spans(text)
    if ann_spans:
        ann_start = min(s for s, _ in ann_spans)
        ann_end = max(e for _, e in ann_spans)
        ann_chunk = text[ann_start:ann_end]
        ann_wc = len(ann_chunk.split())
        if ann_wc > 0:
            local_ann = [
                (max(s, ann_start) - ann_start, min(e, ann_end) - ann_start)
                for s, e in spans
                if e > ann_start and s < ann_end
            ]
            out.append({
                "kind": "annotation",
                "n": None,
                "title": "",
                "words": ann_wc,
                "ai_percent": round(span_coverage_percent(ann_chunk, local_ann), 1),
                "note": "annotations_often_mt",
            })

    for start, end, kind, n, title in sections:
        chunk = text[start:end]
        wc = len(chunk.split())
        if wc == 0:
            continue
        local = [(max(s, start) - start, min(e, end) - start) for s, e in spans if e > start and s < end]
        out.append({
            "kind": kind,
            "n": n,
            "title": title,
            "words": wc,
            "ai_percent": None if kind in ("refs", "annotation") else round(span_coverage_percent(chunk, local), 1),
        })
    return out


def ai_highlight_allowed(check) -> bool:
    """Подсветка ИИ по предложениям: преподаватели и вузы — да; самопроверка/API — нет;
    партнёрский безлимит (billing=api_partner_free, напр. researcher.uz) — да.
    """
    if getattr(check, "billing", None) == "api_partner_free":
        return True
    return getattr(check, "origin", "org") not in ("self", "api") or settings.REPORT_AI_SENTENCE_HIGHLIGHT_PUBLIC


async def partner_unlimited_owner(db, user_id) -> bool:
    """Активный API-ключ с free_checks_left < 0 (researcher.uz и др. партнёры)."""
    if not user_id:
        return False
    from sqlalchemy import select

    from app.models.api_key import ApiKey

    row = (
        await db.execute(
            select(ApiKey.id)
            .where(
                ApiKey.user_id == user_id,
                ApiKey.is_active.is_(True),
                ApiKey.free_checks_left < 0,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    return row is not None


async def ai_pdf_allowed(db, check) -> bool:
    """Можно ли отдавать PDF ИИ / full с подсветкой (включая старые проверки партнёра)."""
    if ai_highlight_allowed(check):
        return True
    if getattr(check, "origin", "org") not in ("self", "api"):
        return True
    return await partner_unlimited_owner(db, getattr(check, "submitted_by", None))
