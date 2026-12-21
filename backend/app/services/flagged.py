"""
Flagged-модуль: проверки на попытки обхода на СЫРОМ тексте (до нормализации).

Реализованные проверки (раздел 6 ТЗ):
1. homoglyph       — смешение латиницы и кириллицы внутри одного слова
2. invisible_char  — невидимые символы (U+200B, U+200C, U+00AD и др.)
3. hidden_text     — скрытый текст в DOCX (передаётся из парсера)
4. spaced_text     — разрядка (р а з р я д к а)
5. quote_abuse     — злоупотребление кавычками (> 25% текста в кавычках)
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.parser import ParseResult


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------

def _char_script(c: str) -> str:
    """Возвращает 'latin', 'cyrillic' или 'other'."""
    cp = ord(c)
    if (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A) or (0x00C0 <= cp <= 0x024F):
        return "latin"
    if 0x0400 <= cp <= 0x04FF:
        return "cyrillic"
    return "other"


# Невидимые и необычные пробельные символы
INVISIBLE_CHARS: dict[str, str] = {
    "\u200B": "ZERO WIDTH SPACE",
    "\u200C": "ZERO WIDTH NON-JOINER",
    "\u200D": "ZERO WIDTH JOINER",
    "\u2060": "WORD JOINER",
    "\uFEFF": "ZERO WIDTH NO-BREAK SPACE (BOM)",
    "\u00AD": "SOFT HYPHEN",
    "\u2028": "LINE SEPARATOR",
    "\u2029": "PARAGRAPH SEPARATOR",
    "\u00A0": "NON-BREAKING SPACE",
    "\u2007": "FIGURE SPACE",
    "\u202F": "NARROW NO-BREAK SPACE",
}

# Символы узбекских апострофов — не являются смешением письменностей
UZ_APOSTROPHES = {"\u02BB", "\u02BC", "\u2018", "\u2019", "\u0027", "\u0060"}

# Узорные кавычки для поиска цитат
QUOTE_OPEN = "«\u201C\u2018\""
QUOTE_CLOSE = "»\u201D\u2019\""


# ---------------------------------------------------------------------------
# DataClass результата
# ---------------------------------------------------------------------------

@dataclass
class FlagResult:
    type: str
    severity: str
    count: int
    details: dict


# ---------------------------------------------------------------------------
# Проверки
# ---------------------------------------------------------------------------

# Латиница, которую подставляют вместо кириллицы (визуальные близнецы)
_CONFUSABLE_LATIN = set("aAeEoOpPcCyYxXbBhHkKmMtT")
_CONFUSABLE_MAP = str.maketrans(
    {
        "a": "а",
        "A": "А",
        "e": "е",
        "E": "Е",
        "o": "о",
        "O": "О",
        "p": "р",
        "P": "Р",
        "c": "с",
        "C": "С",
        "y": "у",
        "Y": "У",
        "x": "х",
        "X": "Х",
        "B": "В",
        "H": "Н",
        "K": "К",
        "M": "М",
        "T": "Т",
    }
)
# Буквы, которых нет среди кириллических омографов → обычный английский (OECD, Framework)
_LATIN_NON_CONFUSABLE = set("DdFfGgIiJjLlNnQqRrSsUuVvWwZz")


def _paragraph_script_ratio(para: str) -> tuple[int, int]:
    lat = cyr = 0
    for c in para:
        s = _char_script(c)
        if s == "latin":
            lat += 1
        elif s == "cyrillic":
            cyr += 1
    return lat, cyr


def _check_homoglyphs(text: str) -> FlagResult | None:
    """
    Флаг: подмена букв латиница↔кириллица.
    1) Смешение письменностей внутри одного слова.
    2) В кириллическом абзаце — латинские слова из confusable-букв
       (o/e/a/c/p/y/x/… вместо кириллических омографов).
    """
    word_re = re.compile(r"[a-zA-Z\u00C0-\u024F\u0400-\u04FF\u02BB\u02BC]+")
    flagged: list[dict] = []
    seen_pos: set[int] = set()

    def add(word: str, pos: int, reason: str, chars: list[dict] | None = None) -> None:
        if pos in seen_pos:
            return
        seen_pos.add(pos)
        if chars is None:
            chars = [
                {"char": c, "cp": f"U+{ord(c):04X}", "script": _char_script(c)}
                for c in word
                if _char_script(c) in ("latin", "cyrillic")
            ]
        flagged.append(
            {"word": word, "position": pos, "reason": reason, "chars": chars}
        )

    # (1) смешанные слова — по всему тексту
    for match in word_re.finditer(text):
        word = match.group()
        chars = [c for c in word if c not in UZ_APOSTROPHES]
        has_latin = any(_char_script(c) == "latin" for c in chars)
        has_cyrillic = any(_char_script(c) == "cyrillic" for c in chars)
        if has_latin and has_cyrillic:
            details_chars = [
                {"char": c, "cp": f"U+{ord(c):04X}", "script": _char_script(c)}
                for c in chars
                if _char_script(c) in ("latin", "cyrillic")
            ]
            add(word, match.start(), "mixed_script", details_chars)

    # (2) confusable Latin в кириллическом контексте: абзац или окно соседних слов
    windows: list[tuple[int, str]] = []
    offset = 0
    for para in re.split(r"(\n+)", text):
        if para and not para.startswith("\n") and para.strip():
            windows.append((offset, para))
        offset += len(para)
    # скользящее окно ~240 символов — ловит латиницу внутри кириллицы после склейки строк
    step = 120
    win = 240
    if len(text) >= 20:
        for i in range(0, max(1, len(text) - 19), step):
            windows.append((i, text[i : i + win]))

    seen_windows: set[tuple[int, int]] = set()
    for para_start, para in windows:
        key = (para_start, para_start + len(para))
        if key in seen_windows:
            continue
        seen_windows.add(key)
        lat_n, cyr_n = _paragraph_script_ratio(para)
        total = lat_n + cyr_n
        if total < 20 or cyr_n / total < 0.55:
            continue
        for match in word_re.finditer(para):
            word = match.group()
            letters = [c for c in word if c.isalpha() and c not in UZ_APOSTROPHES]
            if len(letters) < 3:
                continue
            if any(_char_script(c) == "cyrillic" for c in letters):
                # уже покрыто mixed, если есть латиница
                continue
            if not all(_char_script(c) == "latin" for c in letters):
                continue
            # Есть «настоящая» латиница (D, F, R…) — это EN/аббревиатура, не подмена
            if any(c in _LATIN_NON_CONFUSABLE for c in letters):
                continue
            conf = sum(1 for c in letters if c in _CONFUSABLE_LATIN)
            # все буквы — визуальные двойники кириллицы
            if conf == len(letters) and conf >= 4:
                mapped = word.translate(_CONFUSABLE_MAP)
                add(
                    word,
                    para_start + match.start(),
                    "latin_confusable_in_cyrillic",
                    [
                        {
                            "char": c,
                            "cp": f"U+{ord(c):04X}",
                            "script": "latin",
                            "maps_to": mapped[i] if i < len(mapped) else None,
                        }
                        for i, c in enumerate(word)
                        if c.isalpha()
                    ],
                )

    # (3) латинская буква-двойник внутри кириллического окружения (даже одна-две)
    for match in word_re.finditer(text):
        word = match.group()
        chars = [c for c in word if c not in UZ_APOSTROPHES]
        has_latin = any(_char_script(c) == "latin" for c in chars)
        has_cyrillic = any(_char_script(c) == "cyrillic" for c in chars)
        if has_latin and has_cyrillic:
            add(word, match.start(), "mixed_script")

    if not flagged:
        return None

    total_suspicious = sum(max(1, len(w.get("chars") or [])) for w in flagged)
    examples = sorted(flagged, key=lambda x: x["position"])[:25]
    return FlagResult(
        type="homoglyph",
        severity="high",
        count=total_suspicious,
        details={
            "word_count": len(flagged),
            "examples": examples,
            "note": (
                f"Подмена букв: {len(flagged)} слов "
                f"(смешение письменностей / латинские двойники в кириллическом тексте)."
            ),
        },
    )


def _check_invisible_chars(text: str) -> FlagResult | None:
    """Флаг: в тексте есть невидимые символы."""
    found: dict[str, int] = {}
    for char, name in INVISIBLE_CHARS.items():
        cnt = text.count(char)
        if cnt:
            found[name] = cnt

    if not found:
        return None

    total = sum(found.values())
    # Строгость зависит от количества: единицы — medium, много — high
    severity = "high" if total > 5 else "medium" if total > 1 else "low"
    return FlagResult(
        type="invisible_char",
        severity=severity,
        count=total,
        details={"by_type": found},
    )


def _check_spaced_text(text: str) -> FlagResult | None:
    """
    Флаг: разрядка — слова, разбитые пробелами на отдельные буквы.
    Пример: «р а з р я д к а» или «s p a c e d».
    Ищем 3+ одиночных буквы подряд, разделённых пробелами.
    """
    # Одиночная буква (Latin или Cyrillic), за ней пробел, снова буква
    pattern = re.compile(
        r"(?<![^\s])[а-яёА-ЯЁa-zA-Z\u00C0-\u024F]"
        r"(?:\s[а-яёА-ЯЁa-zA-Z\u00C0-\u024F]){2,}(?![^\s])"
    )
    found = list(pattern.finditer(text))
    if not found:
        return None

    return FlagResult(
        type="spaced_text",
        severity="medium",
        count=len(found),
        details={
            "examples": [m.group() for m in found[:10]],
            "spans": [{"start": m.start(), "end": m.end(), "text": m.group()} for m in found[:200]],
        },
    )


def _check_quote_abuse(text: str) -> FlagResult | None:
    """
    Флаг: в кавычках находится более 25% текста документа.
    В этом случае исключение цитат отключается.
    """
    # Находим всё содержимое в кавычках
    pattern = re.compile(r"[«\u201C\u2018\"][^»\u201D\u2019\"]{5,}[»\u201D\u2019\"]")
    found = list(pattern.finditer(text))
    quoted_len = sum(m.end() - m.start() for m in found)
    text_len = len(text.strip())

    if text_len == 0 or quoted_len == 0:
        return None

    ratio = quoted_len / text_len
    if ratio <= 0.25:
        return None

    quoted_pct = round(ratio * 100, 1)
    from app.services.match_rules import quote_abuse_report_note

    return FlagResult(
        type="quote_abuse",
        severity="medium",
        count=len(found),
        details={
            "quoted_percent": quoted_pct,
            "note": quote_abuse_report_note(quoted_pct),
            "exclude_quotes_disabled": True,
            "spans": [{"start": m.start(), "end": m.end()} for m in found[:500]],
        },
    )


def _check_hidden_text(hidden_paragraphs: list[str]) -> FlagResult | None:
    """Флаг из скрытых параграфов, найденных парсером DOCX."""
    if not hidden_paragraphs:
        return None
    total_chars = sum(len(p) for p in hidden_paragraphs)
    return FlagResult(
        type="hidden_text",
        severity="high",
        count=len(hidden_paragraphs),
        details={
            "paragraph_count": len(hidden_paragraphs),
            "total_chars": total_chars,
            "examples": [p[:100] for p in hidden_paragraphs[:5]],
        },
    )


# ---------------------------------------------------------------------------
# Главная функция
# ---------------------------------------------------------------------------

def run_flagged_checks(raw_text: str, parse_result: "ParseResult") -> list[FlagResult]:
    """
    Запускает все Flagged-проверки на сыром тексте.
    Возвращает список найденных флагов (пустой список = чисто).
    """
    flags: list[FlagResult] = []

    for check_fn in [
        lambda: _check_homoglyphs(raw_text),
        lambda: _check_invisible_chars(raw_text),
        lambda: _check_spaced_text(raw_text),
        lambda: _check_quote_abuse(raw_text),
        lambda: _check_hidden_text(parse_result.hidden_paragraphs),
    ]:
        result = check_fn()
        if result is not None:
            flags.append(result)

    return flags


def flagged_spans(raw_text: str, flags: list[FlagResult]) -> list[tuple[int, int]]:
    """Диапазоны сырого текста, затронутые попытками обхода."""
    spans: list[tuple[int, int]] = []
    for f in flags:
        details = f.details or {}
        if f.type == "homoglyph":
            for ex in details.get("examples") or []:
                start = int(ex.get("position") or 0)
                word = ex.get("word") or ""
                if word:
                    spans.append((start, start + len(word)))
        elif f.type in ("spaced_text", "quote_abuse"):
            for s in details.get("spans") or []:
                a, b = int(s.get("start") or 0), int(s.get("end") or 0)
                if b > a:
                    spans.append((a, b))
        elif f.type == "invisible_char":
            for ch in INVISIBLE_CHARS:
                start = 0
                while True:
                    i = raw_text.find(ch, start)
                    if i < 0:
                        break
                    spans.append((i, i + len(ch)))
                    start = i + len(ch)
        elif f.type == "hidden_text":
            # скрытый текст не в raw — учитываем как хвост покрытия по объёму
            total = int(details.get("total_chars") or 0)
            if total > 0 and raw_text:
                # синтетический диапазон в конце, пропорциональный доле скрытого
                n = min(len(raw_text), max(1, int(len(raw_text) * total / max(len(raw_text) + total, 1))))
                spans.append((max(0, len(raw_text) - n), len(raw_text)))
    return spans


def flagged_coverage_percent(raw_text: str, flags: list[FlagResult]) -> float:
    """Доля слов, затронутых обходом (0..100) — как подсветка/отчёт."""
    if not flags:
        return 0.0
    from app.services.match_rules import span_coverage_percent

    spans = flagged_spans(raw_text, flags)
    if not spans:
        # fallback: quote_abuse уже даёт quoted_percent
        for f in flags:
            if f.type == "quote_abuse":
                return float((f.details or {}).get("quoted_percent") or 0.0)
        return 0.0
    return span_coverage_percent(raw_text, spans)
