"""Очистка PDF-текста: колонтитулы, склейка строк в абзацы, языковые блоки.

Используется до нормализации/ИИ/флагов (на raw после извлечения страниц).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from app.services.language import detect_language

_SENT_END = re.compile(r"[.!?…»”\"]\s*$")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)", re.UNICODE)
_PAGE_NUM = re.compile(r"^\s*\d{1,4}\s*$")
_ISSN = re.compile(r"issn\s*\d", re.I)
_COPY = re.compile(r"(©|@\w+|volume\s+\d|issue\s+\d|original\s+paper)", re.I)

_ANN_HEAD = re.compile(
    r"^(annotatsiya|аннотация|annotation|abstract)\b",
    re.I,
)
_KEYWORDS_HEAD = re.compile(
    r"^(kalit\s+so[ʻ']?zlar|ключевые\s+слова|key\s*words?|keywords)\b",
    re.I,
)
_REFS_HEAD = re.compile(
    r"^(adabiyotlar(\s+ro[ʻ']?yxati)?|список\s+(использованн\w+\s+)?литературы|"
    r"библиограф\w*|литература|references|bibliography|"
    r"adabiyotlar\s+roʻyxati\s*\|\s*cпиcok|references\b)",
    re.I,
)
_AUTHOR_LINE = re.compile(
    r"(orcid\.org|/orcid|@[\w.-]+\.\w{2,}|"
    r"\b(doi|e-?mail|электронн\w*\s+почт)\b|"
    r"^[A-ZА-ЯЁ][a-zа-яё]+(?:\s+[A-ZА-ЯЁ][a-zа-яё]+){1,4}\s*,\s*[A-ZА-ЯЁ])",
    re.I,
)


def strip_page_number_lines(page_texts: list[str]) -> list[str]:
    """Убрать одиночные номера страниц. Только при AI_PDF_STRUCTURE (иначе текст ИИ не трогаем)."""
    out: list[str] = []
    for page in page_texts:
        kept = [ln for ln in page.splitlines() if not _PAGE_NUM.match(ln)]
        out.append("\n".join(kept))
    return out


def header_char_spans(text: str) -> list[tuple[int, int]]:
    """Диапазоны колонтитулов и номеров страниц в уже сохранённом тексте (для подсчёта совпадений)."""
    if not text:
        return []
    spans: list[tuple[int, int]] = []
    pos = 0
    for line in text.splitlines(keepends=True):
        raw = line.rstrip("\r\n")
        if raw.strip() and (
            _PAGE_NUM.match(raw)
            or _ISSN.search(raw)
            or _COPY.search(raw)
        ):
            start = pos + (len(raw) - len(raw.lstrip()))
            end = pos + len(raw.rstrip())
            if end > start:
                spans.append((start, end))
        pos += len(line)
    return spans


def drop_header_matches(text: str, matches: list) -> list:
    """Убрать совпадения, которые целиком лежат в колонтитуле / номере страницы / шапке журнала."""
    headers = header_char_spans(text or "")
    if not headers or not matches:
        return matches
    kept = []
    for m in matches:
        start = int(getattr(m, "start_char", 0) or 0)
        end = int(getattr(m, "end_char", 0) or 0)
        if end <= start:
            continue
        length = end - start
        covered = 0
        for hs, he in headers:
            a, b = max(start, hs), min(end, he)
            if b > a:
                covered += b - a
        if covered * 2 >= length:
            continue
        kept.append(m)
    return kept


def strip_repeating_headers(page_texts: list[str], *, min_pages: int = 2) -> list[str]:
    """Удаляет строки, повторяющиеся на ≥2 страницах (колонтитулы, ISSN, ©, номер)."""
    if len(page_texts) < min_pages:
        return page_texts

    norm_lines_per_page: list[list[str]] = []
    raw_lines_per_page: list[list[str]] = []
    counts: Counter[str] = Counter()
    for page in page_texts:
        lines = page.splitlines()
        raw_lines_per_page.append(lines)
        norms = []
        seen: set[str] = set()
        for line in lines:
            key = " ".join(line.split()).casefold()
            norms.append(key)
            if key and key not in seen:
                seen.add(key)
                counts[key] += 1
        norm_lines_per_page.append(norms)

    drop_keys = {
        k
        for k, n in counts.items()
        if k
        and n >= min(min_pages, len(page_texts))
        and (
            len(k) <= 120
            or _ISSN.search(k)
            or _COPY.search(k)
            or _PAGE_NUM.match(k)
        )
    }
    # Короткие «служебные» строки на большинстве страниц
    drop_keys |= {
        k
        for k, n in counts.items()
        if k and n >= max(2, (len(page_texts) + 1) // 2) and len(k.split()) <= 12
    }

    out: list[str] = []
    for lines, norms in zip(raw_lines_per_page, norm_lines_per_page):
        kept = [ln for ln, key in zip(lines, norms) if key not in drop_keys]
        out.append("\n".join(kept))
    return out


def merge_pdf_lines(text: str) -> str:
    """Склеивает переносы строк в абзацы; пустая строка = граница абзаца."""
    if not text:
        return text
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    lines = text.splitlines()
    paras: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if not buf:
            return
        paras.append(" ".join(buf))
        buf.clear()

    for raw in lines:
        line = raw.strip()
        if not line:
            flush()
            continue
        if not buf:
            buf.append(line)
            continue
        prev = buf[-1]
        # Новый абзац: предыдущий закончился предложением и новая строка с заглавной
        # длиннее короткого заголовка, или отступ/номер списка.
        starts_new = bool(
            _SENT_END.search(prev)
            and line[:1].isupper()
            and len(line.split()) >= 4
        ) or bool(re.match(r"^(\d+[.)]|[•\-–])\s+\S", line))
        if starts_new and len(prev.split()) >= 5:
            flush()
            buf.append(line)
        else:
            buf.append(line)
    flush()
    return "\n\n".join(paras)


def paragraphs_with_spans(text: str) -> list[tuple[int, int, str]]:
    """Абзацы по пустым строкам (после merge — двойной \\n)."""
    out: list[tuple[int, int, str]] = []
    if not text:
        return out
    # split на \n\n+, сохраняя offsets
    parts = re.split(r"\n\s*\n", text)
    pos = 0
    for part in parts:
        # найти part в text начиная с pos (учитывая возможные лишние \n)
        while pos < len(text) and text[pos] in "\n\r":
            pos += 1
        start = text.find(part, pos) if part else pos
        if start < 0:
            start = pos
        end = start + len(part)
        pos = end
        stripped = part.strip()
        if stripped:
            # сдвиг к strip
            lead = len(part) - len(part.lstrip())
            trail = len(part) - len(part.rstrip())
            out.append((start + lead, end - trail, stripped))
    return out


@dataclass
class TextBlock:
    start: int
    end: int
    text: str
    language: str
    kind: str  # body | annotation | annotation_translation | keywords | refs | authors | other


def _dominant_lang(text: str) -> str:
    return detect_language(text)


def analyze_blocks(text: str) -> list[TextBlock]:
    """Язык по абзацам + метки аннотаций/переводов/ключевых слов/литературы/авторов."""
    paras = paragraphs_with_spans(text)
    if not paras:
        return []
    body_lang = _dominant_lang(text)
    blocks: list[TextBlock] = []
    mode = "body"
    for start, end, para in paras:
        head = para.split("\n", 1)[0].strip()
        if _REFS_HEAD.match(head) or _REFS_HEAD.match(para[:80]):
            mode = "refs"
        elif _KEYWORDS_HEAD.match(head):
            mode = "keywords"
        elif _ANN_HEAD.match(head):
            mode = "annotation"
        elif (
            mode == "body"
            and len(para.split()) <= 40
            and _AUTHOR_LINE.search(para)
        ):
            lang = detect_language(para)
            blocks.append(
                TextBlock(start=start, end=end, text=para, language=lang, kind="authors")
            )
            continue
        lang = detect_language(para)
        kind = mode
        if mode == "annotation" and lang not in (body_lang, "mixed", "other") and body_lang not in (
            "mixed",
            "other",
        ):
            kind = "annotation_translation"
        elif mode == "annotation" and lang == body_lang:
            kind = "annotation"
        elif mode == "keywords":
            kind = "keywords"
        blocks.append(TextBlock(start=start, end=end, text=para, language=lang, kind=kind))
        if mode in ("annotation", "keywords") and re.match(
            r"^(kirish|введение|introduction|maqsad|цель|aim)\b", head, re.I
        ):
            mode = "body"
        if mode == "keywords" and not _KEYWORDS_HEAD.match(head) and len(para.split()) > 25:
            mode = "body"
        if mode != "refs" and not _ANN_HEAD.match(head) and not _REFS_HEAD.match(head):
            if mode == "annotation" and lang == body_lang and len(para.split()) > 80:
                mode = "body"
    return blocks


_AI_EXCLUDE_KINDS = frozenset({
    "annotation",
    "annotation_translation",
    "keywords",
    "refs",
    "authors",
})


def ai_exclude_spans(text: str) -> list[tuple[int, int]]:
    """Диапазоны вне общего % ИИ: аннотации/переводы, ключ. слова, литература, авторы."""
    return [
        (b.start, b.end)
        for b in analyze_blocks(text)
        if b.kind in _AI_EXCLUDE_KINDS
    ]


def annotation_ai_spans(text: str) -> list[tuple[int, int]]:
    """Только блоки аннотаций и их переводов (для отдельной строки в отчёте)."""
    return [
        (b.start, b.end)
        for b in analyze_blocks(text)
        if b.kind in ("annotation", "annotation_translation", "keywords")
    ]


def mask_spans(
    spans: list[tuple[int, int]], exclude: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    if not spans or not exclude:
        return spans
    out: list[tuple[int, int]] = []
    for s, e in spans:
        pieces = [(s, e)]
        for xs, xe in exclude:
            nxt: list[tuple[int, int]] = []
            for a, b in pieces:
                if xe <= a or xs >= b:
                    nxt.append((a, b))
                    continue
                if a < xs:
                    nxt.append((a, xs))
                if xe < b:
                    nxt.append((xe, b))
            pieces = nxt
        out.extend(p for p in pieces if p[1] > p[0])
    return out


def windows_for_ai(text: str, *, min_words: int = 90) -> list[tuple[int, int, str]]:
    """Окна ≥ min_words слов для оценки ИИ (склеенные абзацы)."""
    paras = paragraphs_with_spans(text)
    exclude = set()
    for b in analyze_blocks(text):
        if b.kind in _AI_EXCLUDE_KINDS:
            exclude.add((b.start, b.end))
    usable = [(s, e, t) for s, e, t in paras if (s, e) not in exclude]
    if not usable:
        return []
    windows: list[tuple[int, int, str]] = []
    buf_s = buf_e = None
    buf_parts: list[str] = []
    buf_words = 0

    def flush() -> None:
        nonlocal buf_s, buf_e, buf_parts, buf_words
        if buf_s is None or not buf_parts:
            return
        windows.append((buf_s, buf_e or buf_s, "\n\n".join(buf_parts)))
        buf_s = buf_e = None
        buf_parts = []
        buf_words = 0

    for s, e, t in usable:
        wc = len(t.split())
        if buf_s is None:
            buf_s, buf_e, buf_parts, buf_words = s, e, [t], wc
        else:
            buf_parts.append(t)
            buf_e = e
            buf_words += wc
        if buf_words >= min_words:
            flush()
    flush()
    return windows
