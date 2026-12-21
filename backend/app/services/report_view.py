"""Единые цифры и подписи отчёта: слова, обход, стилометрия, абзацы PDF."""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

_PAGE_NUM = re.compile(r"^\s*\d{1,4}\s*$")
_SENT_END = re.compile(r"[.!?…»”\"]\s*$")
_TAG = re.compile(r"<[^>]+>")


def report_word_count(check: Any = None, full_text: Optional[str] = None) -> int:
    """Один счётчик слов для экрана, PDF, DOCX и API: word_spans, иначе сохранённый word_count."""
    from app.services.match_rules import count_words

    if full_text:
        return count_words(full_text)
    stored = getattr(check, "word_count", None) if check is not None else None
    if stored:
        return int(stored)
    return 0


def stylometry_caption(score: Optional[float], lang: str = "ru") -> tuple[str, str]:
    """(крупный текст, подпись). Без прошлых работ — «нет работ для сравнения»."""
    from app.services.report_format import format_percent
    from app.services.report_i18n import t as tr

    if score is None:
        return tr("sty_none", lang), tr("sty_cap_none", lang)
    return format_percent(score, lang, digits=2), tr("sty_cap_diff", lang)


def _flag_type(flag: Any) -> str:
    return str(getattr(flag, "type", "") or "")


def _flag_sev(flag: Any) -> str:
    return str(getattr(flag, "severity", "") or "")


def bypass_only_medium_quotes(flags: Iterable[Any] | None) -> bool:
    items = list(flags or [])
    if not items:
        return False
    return all(_flag_type(f) == "quote_abuse" and _flag_sev(f) == "medium" for f in items)


def bypass_percent_for_report(flags: Iterable[Any] | None, flagged_percent: Optional[float]) -> Optional[float]:
    """Процент обхода для экрана и PDF. None — не показывать (в т.ч. если только средний риск цитат)."""
    items = list(flags or [])
    if not items:
        return None
    if bypass_only_medium_quotes(items):
        return None
    if flagged_percent is None:
        return None
    return float(flagged_percent)


def bypass_is_clean(flags: Iterable[Any] | None) -> bool:
    """Чистый текст только если нет ни одного флага обхода, включая гомоглифы."""
    return not list(flags or [])


def _plain(line: str) -> str:
    return _TAG.sub("", line or "").replace("&nbsp;", " ").strip()


def is_report_header_line(line: str) -> bool:
    plain = _plain(line)
    if not plain:
        return False
    if _PAGE_NUM.match(plain):
        return True
    key = " ".join(plain.split()).casefold()
    if "issn" in key:
        return True
    if key.startswith("©") or "©" in plain:
        return True
    if re.search(r"volume\s+\d", key) and re.search(r"issue\s+\d", key):
        return True
    return False


def _starts_new_paragraph(prev: str, line: str) -> bool:
    if not prev:
        return False
    if re.match(r"^(\d+[.)]|[•\-–])\s+\S", line):
        return True
    if _SENT_END.search(prev) and line[:1].isupper() and len(line.split()) >= 4 and len(prev.split()) >= 5:
        return True
    return False


def glue_report_lines(lines: list[str]) -> list[str]:
    """Склеивает переносы PDF-строк в абзацы; колонтитулы и номера страниц выкидывает."""
    paras: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            paras.append(" ".join(buf))
            buf.clear()

    for raw in lines:
        line = (raw or "").strip()
        if not line:
            flush()
            continue
        if is_report_header_line(line):
            flush()
            continue
        if not buf:
            buf.append(line)
            continue
        prev_plain = _plain(buf[-1])
        cur_plain = _plain(line)
        if _starts_new_paragraph(prev_plain, cur_plain):
            flush()
            buf.append(line)
        else:
            buf.append(line)
    flush()
    return paras


def report_paragraphs(text: str) -> list[str]:
    if not text:
        return []
    return glue_report_lines(text.splitlines())
