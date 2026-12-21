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


HOMOGLYPH_MIN_WORDS = 5
HOMOGLYPH_MIN_PERCENT = 2.0

_HOMO_WORD_RE = re.compile(
    r"[0-9A-Za-z\u00C0-\u024F\u0400-\u04FF\u02BB\u02BC'’‘\-]+"
)
_FORMULA_MARK = re.compile(r"[=<>^_{}\\]|\\frac")


def _latin_letters(word: str) -> list[str]:
    return [c for c in word if _char_script(c) == "latin"]


def _cyr_letters(word: str) -> list[str]:
    return [c for c in word if _char_script(c) == "cyrillic"]


def _is_homoglyph_exception(word: str) -> bool:
    """Исключения: числа+латиница, формулы, слова целиком на латинице, аббревиатуры."""
    letters = [c for c in word if c.isalpha() and c not in UZ_APOSTROPHES]
    if not letters:
        return True
    lat = _latin_letters(word)
    cyr = _cyr_letters(word)
    if not lat or not cyr:
        return True
    if _FORMULA_MARK.search(word):
        return True
    # 4K / COVID-19: латиница только рядом с цифрой
    if re.search(r"\d", word):
        latin_only_with_digits = True
        for i, c in enumerate(word):
            if _char_script(c) != "latin":
                continue
            prev_d = i > 0 and word[i - 1].isdigit()
            next_d = i + 1 < len(word) and word[i + 1].isdigit()
            if not (prev_d or next_d):
                latin_only_with_digits = False
                break
        if latin_only_with_digits:
            return True
    # аббревиатура: короткое слово из заглавных, латиница не «двойники» внутри кириллицы
    if (
        len(letters) <= 5
        and all(c.isupper() for c in letters)
        and any(c in _LATIN_NON_CONFUSABLE for c in lat)
    ):
        return True
    return False


def _mixed_script_hit(word: str) -> bool:
    if _is_homoglyph_exception(word):
        return False
    chars = [c for c in word if c not in UZ_APOSTROPHES]
    has_latin = any(_char_script(c) == "latin" for c in chars)
    has_cyrillic = any(_char_script(c) == "cyrillic" for c in chars)
    return has_latin and has_cyrillic


def homoglyph_report_sentence(word_count: int, word_percent: float) -> str:
    pct = f"{word_percent:.1f}".rstrip("0").rstrip(".")
    return (
        f"Подмена букв: {word_count} слов ({pct}%) содержат латинские буквы "
        f"внутри кириллических слов"
    )


def _check_homoglyphs(text: str) -> FlagResult | None:
    """
    Флаг: латинские буквы внутри кириллических слов.
    Высокий риск только если ≥5 таких слов и ≥2% слов документа.
    """
    from app.services.match_rules import count_words

    flagged: list[dict] = []
    seen_pos: set[int] = set()
    for match in _HOMO_WORD_RE.finditer(text):
        word = match.group()
        if not _mixed_script_hit(word):
            continue
        pos = match.start()
        if pos in seen_pos:
            continue
        seen_pos.add(pos)
        flagged.append(
            {
                "word": word,
                "position": pos,
                "reason": "mixed_script",
                "chars": [
                    {"char": c, "cp": f"U+{ord(c):04X}", "script": _char_script(c)}
                    for c in word
                    if _char_script(c) in ("latin", "cyrillic")
                ],
            }
        )

    if not flagged:
        return None

    mixed_n = len(flagged)
    total_words = max(count_words(text), 1)
    percent = 100.0 * mixed_n / total_words
    if mixed_n < HOMOGLYPH_MIN_WORDS or percent < HOMOGLYPH_MIN_PERCENT:
        return None

    examples = sorted(flagged, key=lambda x: x["position"])
    note = homoglyph_report_sentence(mixed_n, percent)
    return FlagResult(
        type="homoglyph",
        severity="high",
        count=mixed_n,
        details={
            "word_count": mixed_n,
            "word_percent": round(percent, 1),
            "total_words": total_words,
            "examples": examples,
            "note": note,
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
