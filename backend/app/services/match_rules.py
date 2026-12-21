"""
Правила исключений и подсчёт % совпадений по словам (SPEC §5.4 / AUDIT P0-5).

% = доля слов документа, попавших хотя бы в один засчитанный фрагмент
(без двойного счёта).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Protocol

from app.services.stop_phrases import contains_stop_phrase


# Слова как в MS Word: узбекские апострофы и дефисы внутри слова не режут токен.
_APOSTROPHES = "'\u2018\u2019\u02BB\u02BC\u0060\u02B9"
_INWORD_HYPHEN = "-\u2010\u2011"
_WORD_CORE = rf"\w+(?:[{re.escape(_APOSTROPHES)}]\w+)*"
_WORD_RE = re.compile(
    rf"{_WORD_CORE}(?:[{re.escape(_INWORD_HYPHEN)}]{_WORD_CORE})*",
    re.UNICODE,
)

# Только строки, похожие на библиографическую запись
_BIB_NUMBERED = re.compile(
    r"^\s*(\d+[\.\)]\s+|\[\d+\]\s*|[•\-\*]\s+)",
    re.UNICODE,
)
_BIB_AUTHOR_YEAR = re.compile(
    r"\(\s*(19|20)\d{2}\s*\)"  # (1999) / (2021)
    r"|\b(19|20)\d{2}\s*[\.\,\;]"  # 2020. or 2020,
    r"|\bdoi\s*:\s*10\.\d+",
    re.IGNORECASE | re.UNICODE,
)
_BIB_MARKERS = re.compile(
    r"\b(стр\.|с\.\s*\d+|pp?\.\s*\d+|том\s+\d+|vol\.?\s*\d+|ed(s)?\.|ред\.)\b",
    re.IGNORECASE,
)

_QUOTE_START = re.compile(r'^\s*[«»\u201C\u201D\u2018\u2019"\']')
_QUOTE_WRAP = re.compile(
    r'^\s*[«\u201C\u2018"][^»\u201D\u2019"]{3,}[»\u201D\u2019"]\s*$'
)

# Заголовки списка литературы — сами по себе короткие; обычные абзацы после них проверяем
_BIB_HEADING = re.compile(
    r"^\s*(список\s+(использованной\s+)?литературы|список\s+использованных\s+источников|"
    r"библиографический\s+список|adabiyotlar(\s+roʻyxati|\s+royxati)?|"
    r"foydalanilgan\s+adabiyotlar|references|bibliography|works?\s+cited)\s*\.?\s*$",
    re.IGNORECASE,
)


@dataclass
class MatchOptions:
    exclude_quotes: bool = False
    exclude_bibliography: bool = True
    min_match_words: int = 8
    quote_abuse: bool = False

    def effective_exclude_quotes(self) -> bool:
        """При quote_abuse исключение цитат отключается."""
        return bool(self.exclude_quotes) and not bool(self.quote_abuse)


class _HasSpan(Protocol):
    start_char: int
    end_char: int


def word_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _WORD_RE.finditer(text)]


def count_words(text: str) -> int:
    return len(_WORD_RE.findall(text))


def span_word_count(text: str, start: int, end: int) -> int:
    if end <= start or not text:
        return 0
    return count_words(text[start:end])


def covered_word_indices(text: str, matches: Iterable[_HasSpan]) -> set[int]:
    """Индексы слов, пересекающихся хотя бы с одним матчем (без двойного счёта)."""
    words = word_spans(text)
    if not words:
        return set()
    covered: set[int] = set()
    for m in matches:
        a, b = int(m.start_char), int(m.end_char)
        if b <= a:
            continue
        for i, (ws, we) in enumerate(words):
            if we > a and ws < b:
                covered.add(i)
    return covered


def similarity_percent_by_words(text: str, matches: Iterable[_HasSpan]) -> float:
    words = word_spans(text)
    if not words:
        return 0.0
    covered = covered_word_indices(text, matches)
    return round(min(100.0, 100.0 * len(covered) / len(words)), 2)


class _CharSpan:
    __slots__ = ("start_char", "end_char")

    def __init__(self, start: int, end: int):
        self.start_char = int(start)
        self.end_char = int(end)


def span_coverage_percent(text: str, spans: Iterable[tuple[int, int]]) -> float:
    """Доля слов документа, пересекающихся с отмеченными диапазонами (0..100)."""
    return similarity_percent_by_words(text, [_CharSpan(s, e) for s, e in spans])


def is_quoted_sentence(sentence: str) -> bool:
    s = sentence.strip()
    if not s:
        return False
    if _QUOTE_WRAP.match(s):
        return True
    return bool(_QUOTE_START.match(s))


def is_bibliography_entry(sentence: str) -> bool:
    """True только для строк, похожих на библиографическую запись."""
    s = sentence.strip()
    if not s or len(s) < 12:
        return False
    if _BIB_HEADING.match(s):
        # сам заголовок не считаем «записью» и не выкидываем как шаблон контента —
        # он короткий и отфильтруется min_match_words
        return False
    if _BIB_NUMBERED.match(s) and (count_words(s) <= 40 or _BIB_MARKERS.search(s) or _BIB_AUTHOR_YEAR.search(s)):
        return True
    # Автор. Название. Год. без нумерации, но с маркерами библио
    if _BIB_AUTHOR_YEAR.search(s) and _BIB_MARKERS.search(s):
        return True
    if re.match(r"^[A-ZА-ЯЁЎҚҒҲ][\w\-ʼʻ']+\s+[A-ZА-ЯЁ]\.\s*[A-ZА-ЯЁ]\.", s) and _BIB_AUTHOR_YEAR.search(s):
        return True
    return False


def is_template_phrase(sentence: str) -> bool:
    s = sentence.strip()
    if not s:
        return False
    if _BIB_HEADING.match(s):
        return False
    return contains_stop_phrase(s)


def _is_content_excluded(sentence: str, opts: MatchOptions) -> bool:
    """Шаблон/цитата/библиография — без проверки минимальной длины."""
    s = sentence.strip()
    if not s:
        return True
    if opts.effective_exclude_quotes() and is_quoted_sentence(s):
        return True
    if opts.exclude_bibliography and is_bibliography_entry(s):
        return True
    if is_template_phrase(s):
        return True
    return False


def should_exclude_sentence(sentence: str, opts: MatchOptions) -> bool:
    s = sentence.strip()
    if not s:
        return True
    if count_words(s) < max(1, opts.min_match_words):
        return True
    return _is_content_excluded(s, opts)


def should_exclude_span(text: str, start: int, end: int, opts: MatchOptions) -> bool:
    """Исключение для произвольного span (семантика / web)."""
    if end <= start or not text:
        return True
    frag = text[start:end]
    if count_words(frag) < max(1, opts.min_match_words):
        return True
    from app.services.shingles import split_sentences

    sentences = [s for s in split_sentences(frag) if s.strip()]
    if len(sentences) <= 1:
        return should_exclude_sentence(frag.strip(), opts)
    # Многопредложенческий фрагмент нельзя исключать из-за одной шаблонной
    # связки («таким образом», «shunday qilib») внутри: исключаем, только
    # если шаблонны ВСЕ предложения фрагмента.
    return all(_is_content_excluded(s, opts) for s in sentences)


def filter_matches_by_options(
    text: str,
    matches: list,
    opts: MatchOptions,
) -> list:
    """Отфильтровать MatchResult / объекты с start_char/end_char/matched_text."""
    kept = []
    for m in matches:
        frag = getattr(m, "matched_text", None) or text[m.start_char : m.end_char]
        if should_exclude_sentence(frag, opts) or should_exclude_span(
            text, m.start_char, m.end_char, opts
        ):
            continue
        kept.append(m)
    return kept


def drop_mostly_covered(matches: list, covered: set[int]) -> list:
    """Убрать совпадения, больше чем наполовину перекрытые уже найденными."""
    kept = []
    for m in matches:
        span = m.end_char - m.start_char
        if span > 0 and covered:
            overlap = sum(
                1 for j in range(m.start_char, min(m.end_char, m.start_char + 300))
                if j in covered
            )
            if overlap > span * 0.5:
                continue
        kept.append(m)
    return kept


def drop_boilerplate_matches(text: str, matches: list) -> list:
    """Убрать короткие совпадения из общих фраз (часты во многих документах корпуса)."""
    from app.config import settings
    from app.services.corpus import common_shingle_hashes, shingle_hashes

    min_docs = int(settings.BOILERPLATE_MIN_DOCS)
    if min_docs <= 0 or not matches:
        return matches
    short: list[tuple[object, list[int]]] = []
    for m in matches:
        frag = text[m.start_char : m.end_char]
        if count_words(frag) <= settings.BOILERPLATE_MAX_WORDS:
            hashes = shingle_hashes(frag)
            if hashes:
                short.append((m, hashes))
    if not short:
        return matches
    try:
        common = common_shingle_hashes(
            sorted({h for _, hs in short for h in hs}), min_docs
        )
    except Exception:  # noqa: BLE001
        return matches
    if not common:
        return matches
    drop = {
        id(m) for m, hs in short
        if sum(1 for h in hs if h in common) * 2 >= len(hs)
    }
    return [m for m in matches if id(m) not in drop]


# Короткие «совпадения» (название источника в списке литературы и т.п.)
# не показываем и не считаем в % — иначе источник с 0% в списке.
_MIN_REPORT_MATCH_CHARS = 80
_MIN_REPORT_MATCH_WORDS = 12


def drop_insignificant_matches(text: str, matches: list) -> list:
    """Убрать слишком короткие матчи, которые дают 0% доли в отчёте."""
    if not matches:
        return matches
    kept = []
    for m in matches:
        start = max(0, int(getattr(m, "start_char", 0) or 0))
        end = min(len(text or ""), int(getattr(m, "end_char", 0) or 0))
        if end <= start:
            continue
        frag = (text or "")[start:end]
        if len(frag) < _MIN_REPORT_MATCH_CHARS and count_words(frag) < _MIN_REPORT_MATCH_WORDS:
            continue
        kept.append(m)
    return kept


def quote_abuse_report_note(quoted_percent: float) -> str:
    return (
        f"Исключение цитат отключено: в кавычках около {quoted_percent:.0f}% текста "
        f"(порог 25%). Совпадения внутри кавычек учитываются в проценте."
    )
