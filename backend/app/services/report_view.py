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


def homoglyph_caption(flag: Any) -> Optional[str]:
    if flag is None:
        return None
    ftype = flag.get("type") if isinstance(flag, dict) else getattr(flag, "type", None)
    if ftype != "homoglyph":
        return None
    details = flag.get("details") if isinstance(flag, dict) else getattr(flag, "details", None)
    details = details or {}
    note = details.get("note")
    if note:
        return str(note)
    n = int(details.get("word_count") or getattr(flag, "count", 0) or 0)
    pct = float(details.get("word_percent") or 0)
    from app.services.flagged import homoglyph_report_sentence

    return homoglyph_report_sentence(n, pct)


def homoglyph_highlight_html(word: str) -> str:
    import html as html_lib

    from app.services.flagged import _char_script

    parts: list[str] = []
    for c in word:
        esc = html_lib.escape(c)
        if _char_script(c) == "latin":
            parts.append(f'<mark class="hg">{esc}</mark>')
        else:
            parts.append(esc)
    return "".join(parts)


def homoglyph_highlight_rl(word: str, esc) -> str:
    from app.services.flagged import _char_script

    parts: list[str] = []
    for c in word:
        piece = esc(c)
        if _char_script(c) == "latin":
            parts.append(f'<font color="#B91C1C"><b>{piece}</b></font>')
        else:
            parts.append(piece)
    return "".join(parts)


def stylometry_caption(
    score: Optional[float],
    lang: str = "ru",
    prev_count: Optional[int] = None,
) -> tuple[str, str]:
    """(крупный текст, подпись). Меньше 3 прошлых работ — «нет работ для сравнения»."""
    from app.services.report_format import format_percent
    from app.services.report_i18n import t as tr

    if score is None or prev_count is None or prev_count < 3:
        return tr("sty_none", lang), tr("sty_cap_none", lang)
    alert = stylometry_alert_text(score, prev_count)
    if alert:
        return format_percent(score, lang, digits=2), alert
    return format_percent(score, lang, digits=2), tr("sty_cap_diff", lang)


def stylometry_alert_text(score: Optional[float], prev_count: Optional[int]) -> Optional[str]:
    if score is None or prev_count is None or prev_count < 3 or score >= 0.45:
        return None
    pct = int(round(float(score) * 100))
    return (
        f"Стиль заметно отличается от {prev_count} предыдущих работ студента "
        f"(сходство {pct}%). Это не доказательство — сравните сами и поговорите со студентом"
    )


def report_ai_percent(model_percent: Optional[float], mt_percent: float = 0.0, wash: float = 0.0) -> Optional[float]:
    """Процент ИИ — только откалиброванный выход модели. MT/wash его не меняют."""
    _ = (mt_percent, wash)
    if model_percent is None:
        return None
    return float(model_percent)


def similarity_split(full_text: Optional[str], matches: Iterable[Any]) -> tuple[float, float]:
    """(интернет %, база работ %). Интернет = web/own_index/http; база = repo и корпус без URL."""
    from app.services.report_sources import (
        SOURCE_TYPE_OWN_INDEX,
        SOURCE_TYPE_REPO,
        SOURCE_TYPE_WEB,
        build_source_rows,
    )

    if not full_text:
        return 0.0, 0.0
    internet = repo = 0.0
    for row in build_source_rows(full_text, list(matches)):
        url = (row.url or "").lower()
        if row.source_type in (SOURCE_TYPE_WEB, SOURCE_TYPE_OWN_INDEX) or url.startswith("http"):
            internet += float(row.share_percent or 0)
        else:
            repo += float(row.share_percent or 0)
    return round(internet, 1), round(repo, 1)


def similarity_split_lines(internet: float, repo: float, lang: str = "ru") -> tuple[str, str]:
    from app.services.report_format import format_percent_headline
    from app.services.report_i18n import t as tr

    inet = tr("inet_sources", lang, pct=format_percent_headline(internet, lang))
    if repo > 0:
        repo_line = tr("repo_sources", lang, pct=format_percent_headline(repo, lang))
    else:
        repo_line = tr("repo_none", lang)
    return inet, repo_line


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
