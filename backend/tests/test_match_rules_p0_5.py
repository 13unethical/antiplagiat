"""AUDIT P0-5: % по словам, exclude_* в детекторе, quote_abuse, библиография, ru/uz."""
from __future__ import annotations

from dataclasses import dataclass

from app.services.match_rules import (
    MatchOptions,
    count_words,
    is_bibliography_entry,
    is_quoted_sentence,
    quote_abuse_report_note,
    should_exclude_sentence,
    similarity_percent_by_words,
)
from app.services.web_search import select_rare_fragments


@dataclass
class _M:
    start_char: int
    end_char: int


# ─── 1. Процент по словам без двойного счёта ─────────────────────────────────

def test_similarity_by_words_ru_no_double_count():
    # 10 слов
    text = "один два три четыре пять шесть семь восемь девять десять"
    # два перекрывающихся фрагмента на «один…пять»
    m1 = _M(0, len("один два три четыре пять"))
    m2 = _M(0, len("один два три"))
    pct = similarity_percent_by_words(text, [m1, m2])
    assert pct == 50.0  # 5 из 10 слов, не 8


def test_similarity_by_words_uz_latn():
    text = "bir ikki uch tort besh olti yetti sakkiz toqqiz on"
    # «bir…besh» = 5 слов
    frag = "bir ikki uch tort besh"
    m = _M(0, len(frag))
    assert similarity_percent_by_words(text, [m]) == 50.0


def test_similarity_empty_and_full():
    text = "alpha beta gamma"
    assert similarity_percent_by_words(text, []) == 0.0
    full = _M(0, len(text))
    assert similarity_percent_by_words(text, [full]) == 100.0


# ─── 2. exclude_quotes / bibliography / min_match_words реально исключают ─────

def test_exclude_quotes_ru():
    q = "«Это достаточно длинная цитата из учебника про экономику региона и рынок»"
    assert is_quoted_sentence(q)
    opts_on = MatchOptions(exclude_quotes=True, min_match_words=5)
    opts_off = MatchOptions(exclude_quotes=False, min_match_words=5)
    assert should_exclude_sentence(q, opts_on) is True
    assert should_exclude_sentence(q, opts_off) is False


def test_exclude_quotes_uz():
    q = '"Ushbu matn yetarlicha uzun iqtisodiyot bo\'yicha kitobdan olingan iqtibosdir"'
    assert is_quoted_sentence(q)
    opts = MatchOptions(exclude_quotes=True, min_match_words=5)
    assert should_exclude_sentence(q, opts) is True


def test_min_match_words_filters_short_ru_uz():
    short_ru = "Короткое предложение из шести слов здесь"
    short_uz = "Qisqa gap olti sozdan iborat bu"
    assert count_words(short_ru) == 6
    assert count_words(short_uz) == 6
    opts = MatchOptions(min_match_words=8, exclude_quotes=False, exclude_bibliography=False)
    assert should_exclude_sentence(short_ru, opts) is True
    assert should_exclude_sentence(short_uz, opts) is True
    long_ru = "Это уже достаточно длинное предложение из девяти разных слов подряд"
    assert count_words(long_ru) >= 8
    assert should_exclude_sentence(long_ru, opts) is False


def test_web_select_respects_exclude_quotes():
    text = (
        "Обычное предложение про экономику региона и развитие промышленности страны. "
        "«Это достаточно длинная цитата из учебника про экономику региона и рынок труда»."
    )
    with_ex = select_rare_fragments(
        text, max_fragments=10, options=MatchOptions(exclude_quotes=True, min_match_words=5)
    )
    without = select_rare_fragments(
        text, max_fragments=10, options=MatchOptions(exclude_quotes=False, min_match_words=5)
    )
    assert any("цитата" in s for s in without)
    assert not any("цитата" in s for s in with_ex)


def test_detect_plagiarism_passes_exclude_quotes(monkeypatch):
    """exclude_quotes реально влияет на detect_plagiarism, а не только на UI."""
    from app.services import plagiarism as plag

    inner = (
        "Машинное обучение применяется для анализа больших объёмов данных "
        "в современной экономике региона и промышленности"
    )
    quoted = f"«{inner}»"
    filler = (
        "Дополнительное предложение увеличивает объём текста документа "
        "для прохождения минимального порога по словам"
    )
    doc_quoted = f"{quoted}. {filler}."
    corpus_body = f"{inner}. {filler}. Корпусный хвост про статистику рынок и промышленность."

    def fake_candidates(query_text, top_k=10):
        return [{
            "doc_id": "11111111-1111-1111-1111-111111111111",
            "title": "src",
            "url": "https://example.edu/x",
            "language": "ru",
            "content": corpus_body,
            "score": 5,
        }]

    # detect_plagiarism ищет кандидатов одним запросом (search_candidates)
    monkeypatch.setattr(plag.corpus_service, "search_candidates", fake_candidates)

    excluded = plag.detect_plagiarism(
        doc_quoted, language="ru", options=MatchOptions(exclude_quotes=True, min_match_words=5)
    )
    included = plag.detect_plagiarism(
        doc_quoted, language="ru", options=MatchOptions(exclude_quotes=False, min_match_words=5)
    )

    def has_quoted_hit(result) -> bool:
        return any("Машинное обучение" in (m.matched_text or "") for m in result.matches)

    assert has_quoted_hit(excluded) is False
    assert has_quoted_hit(included) is True
    assert included.similarity_percent > excluded.similarity_percent


# ─── 3. quote_abuse отключает исключение цитат + note в отчёте ────────────────

def test_quote_abuse_disables_quote_exclusion():
    q = "«Чужая фраза про историю Узбекистана и развитие экономики в регионе»"
    opts = MatchOptions(exclude_quotes=True, quote_abuse=True, min_match_words=5)
    assert opts.effective_exclude_quotes() is False
    assert should_exclude_sentence(q, opts) is False


def test_quote_abuse_report_note_ru():
    note = quote_abuse_report_note(32.5)
    assert "отключено" in note.lower() or "Отключено" in note or "отключено" in note
    assert "32" in note
    assert "25%" in note


# ─── 4. Библиография: только bib-like строки; абзац после заголовка — нет ─────

def test_bibliography_entry_ru_numbered():
    entry = "1. Иванов И.И. История экономики. М.: Наука, 2020. С. 45–67."
    assert is_bibliography_entry(entry) is True
    opts = MatchOptions(exclude_bibliography=True, min_match_words=5)
    assert should_exclude_sentence(entry, opts) is True
    opts_off = MatchOptions(exclude_bibliography=False, min_match_words=5)
    assert should_exclude_sentence(entry, opts_off) is False


def test_bibliography_entry_uz_numbered():
    entry = "2. Karimov A. Iqtisodiyot asoslari. Toshkent, 2019. 120 bet."
    # год + нумерация → bib-like
    assert is_bibliography_entry(entry) is True


def test_bibliography_heading_does_not_exclude_following_paragraph_ru():
    heading = "Список литературы"
    paragraph = (
        "В этом абзаце после заголовка автор продолжает рассуждать о методах "
        "исследования и приводит собственные выводы без нумерации источников."
    )
    assert is_bibliography_entry(heading) is False
    assert is_bibliography_entry(paragraph) is False
    opts = MatchOptions(exclude_bibliography=True, exclude_quotes=False, min_match_words=8)
    assert should_exclude_sentence(paragraph, opts) is False


def test_bibliography_heading_adabiyotlar_uz_paragraph_checked():
    heading = "Adabiyotlar"
    paragraph = (
        "Ushbu bobda muallif o'z tadqiqot usullarini batafsil bayon qiladi "
        "va mustaqil xulosalar chiqaradi bibliografiya yozuvi emas."
    )
    assert is_bibliography_entry(heading) is False
    assert is_bibliography_entry(paragraph) is False
    opts = MatchOptions(exclude_bibliography=True, min_match_words=8)
    assert should_exclude_sentence(paragraph, opts) is False


def test_references_heading_en_paragraph_checked():
    paragraph = (
        "After the references heading the author still discusses methodology "
        "and personal conclusions in a normal paragraph without citation numbers."
    )
    assert is_bibliography_entry(paragraph) is False
    opts = MatchOptions(exclude_bibliography=True, min_match_words=8)
    assert should_exclude_sentence(paragraph, opts) is False
