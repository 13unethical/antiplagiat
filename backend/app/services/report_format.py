"""Единое форматирование цифр/дат для API, UI и PDF-отчётов."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo

from app.config import settings

_MONTHS_RU = (
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)
_MONTHS_UZ = (
    "", "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
)
_MONTHS_EN = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def org_timezone_name(tz_name: str | None = None) -> str:
    return (tz_name or getattr(settings, "DEFAULT_ORG_TIMEZONE", None) or "Asia/Tashkent").strip()


def format_percent(value: float | int | None, lang: str = "ru", *, digits: int = 1) -> str:
    """ru/uz → «0,1»; en → «0.1»."""
    n = 0.0 if value is None else float(value)
    raw = f"{n:.{digits}f}"
    if lang != "en":
        raw = raw.replace(".", ",")
    return raw


def format_percent_headline(value: float | int | None, lang: str = "ru") -> str:
    """
    Крупные % в UI/PDF: 0 → «0»; (0, 1) → «<1»; ≥1 → обычное округление до целого
    (half-up, без ceil). Без символа «%».
    """
    del lang  # локаль не влияет на целые / «<1»
    n = 0.0 if value is None else float(value)
    if n <= 0:
        return "0"
    if n < 1:
        return "<1"
    return str(int(n + 0.5))


def format_int(n: int | float | None, lang: str = "ru") -> str:
    """12 060 (ru/uz) / 12,060 (en)."""
    v = 0 if n is None else int(n)
    raw = f"{v:,}"
    if lang == "en":
        return raw
    return raw.replace(",", " ")


def format_report_dt(
    dt: datetime | None,
    lang: str = "ru",
    *,
    tz_name: str | None = None,
) -> str:
    """Дата/время в таймзоне организации (по умолчанию Asia/Tashkent)."""
    if dt is None:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    try:
        local = dt.astimezone(ZoneInfo(org_timezone_name(tz_name)))
    except Exception:
        local = dt.astimezone(ZoneInfo("Asia/Tashkent"))
    months = {"uz": _MONTHS_UZ, "en": _MONTHS_EN}.get(lang, _MONTHS_RU)
    if lang == "en":
        return f"{months[local.month]} {local.day}, {local.year}, {local.strftime('%H:%M')}"
    return f"{local.day} {months[local.month]} {local.year}, {local.strftime('%H:%M')}"


def count_unique_sources(matches: Iterable[Any]) -> int:
    """Число источников = группировка PDF (url или title)."""
    from app.services.report_sources import source_group_key

    keys: set[str] = set()
    for m in matches:
        url = getattr(m, "source_url", None)
        title = getattr(m, "source_title", None)
        if not (url or title):
            continue
        keys.add(source_group_key(url, title))
    return len(keys)


def sources_count_for_report(text: str | None, matches: Iterable[Any]) -> int:
    """Сколько источников попадёт в список отчёта (как в PDF)."""
    from app.services.report_sources import build_source_rows

    rows = build_source_rows(text or "", list(matches))
    if rows:
        return len(rows)
    return count_unique_sources(matches)


def similarity_headline(
    check: Any,
    *,
    filtered_matches: Optional[list[Any]] = None,
    full_text: str | None = None,
    recalculated_sim: float | None = None,
) -> tuple[float, int]:
    """
    Единые цифры для API / UI / PDF:
      - % совпадений из check.similarity_percent (или пересчёт при исключениях)
      - число источников = список в отчёте (build_source_rows)
    """
    if recalculated_sim is not None:
        sim = float(recalculated_sim)
    elif getattr(check, "similarity_percent", None) is not None:
        sim = float(check.similarity_percent)
    else:
        sim = 0.0

    matches = list(filtered_matches) if filtered_matches is not None else []
    if matches or full_text:
        srcs = sources_count_for_report(full_text, matches)
    else:
        srcs = int(getattr(check, "similarity_sources_count", None) or 0)
    return sim, srcs
