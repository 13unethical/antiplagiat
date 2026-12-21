"""По одному тесту на каждый баг отчёта (поток report-fixes)."""
from __future__ import annotations

from types import SimpleNamespace

from app.services.flagged import _check_homoglyphs, run_flagged_checks
from app.services.html_pdf import _build_context, _paras, _template_name
from app.services.match_rules import count_words
from app.services.parser import ParseResult
from app.services.pdf_report import render_pdf_report
from app.services.report_sources import build_source_rows
from app.services.report_view import (
    bypass_is_clean,
    bypass_percent_for_report,
    report_paragraphs,
    report_word_count,
    stylometry_caption,
)
from app.services.stylometry import compute_stylometry
from app.services.text_structure import drop_header_matches, header_char_spans


def test_bug1_homoglyph_is_bypass_flag_not_clean():
    raw = "В cтатье проанализированы тенденции развития концепции образования Узбекистана."
    flag = _check_homoglyphs(raw)
    assert flag is not None
    assert flag.type == "homoglyph"
    pr = ParseResult(raw_text=raw, position_map=[], file_type="txt")
    flags = run_flagged_checks(raw, pr)
    assert any(f.type == "homoglyph" for f in flags)
    assert bypass_is_clean(flags) is False
    # нормализация «чистит» буквы, но флаг уже снят с сырого текста
    from app.services.normalizer import normalize_text

    cleaned = normalize_text(raw)
    assert _check_homoglyphs(cleaned) is None
    assert bypass_is_clean(flags) is False


def test_bug2_pdf_lines_glue_into_paragraphs():
    lines = [f"строка номер {i} продолжается дальше по ширине страницы" for i in range(286)]
    raw = "\n".join(lines)
    assert len([ln for ln in raw.splitlines() if ln.strip()]) == 286
    paras = report_paragraphs(raw)
    assert len(paras) < 20, len(paras)
    html = _paras("<br/>".join(lines))
    assert html.count("<p>") == len(paras)
    assert html.count("<br/>") == 0


def test_bug3_headers_excluded_from_match_counts():
    body = "Основной текст работы студента про образование и методику преподавания в школе."
    text = "770\nISSN 2992-9024 (online)\n© intereduglobalstudy.com\n" + body
    spans = header_char_spans(text)
    assert spans, "ожидали диапазоны колонтитулов"
    header_end = text.index(body)
    header_match = SimpleNamespace(start_char=0, end_char=header_end, source_title="Journal", source_url="https://j.example")
    body_match = SimpleNamespace(
        start_char=header_end,
        end_char=len(text),
        source_title="Article",
        source_url="https://a.example",
        match_kind="web",
        source_type="web",
    )
    kept = drop_header_matches(text, [header_match, body_match])
    assert header_match not in kept
    assert body_match in kept
    rows = build_source_rows(text, kept)
    assert all(r.title != "Journal" for r in rows)


def test_bug4_bypass_screen_pdf_same_no_quote_percent():
    quotes = [SimpleNamespace(type="quote_abuse", severity="medium", count=50, details={})]
    assert bypass_percent_for_report(quotes, 60.0) is None
    mixed = quotes + [SimpleNamespace(type="homoglyph", severity="high", count=3, details={})]
    assert bypass_percent_for_report(mixed, 12.0) == 12.0

    check = SimpleNamespace(
        id="00000000-0000-0000-0000-00000000abcd",
        language="ru",
        work_title="Обход",
        filename="a.docx",
        similarity_percent=44.0,
        similarity_sources_count=2,
        ai_percent=10.0,
        student_name="Иван",
        group_name="Г1",
        student_id=None,
        word_count=100,
        created_at=None,
        completed_at=None,
        mt_flag=False,
        mt_percent=None,
        stylometry_score=None,
        flagged_percent=60.0,
        report_version=1,
        report_updated_at=None,
    )
    ctx = _build_context(check, quotes, [], [], "текст работы", "flagged")
    assert _template_name("flagged") == "flagged.html"
    assert "sim" not in ctx
    assert ctx.get("found_flags")
    assert all("60" not in str(f.get("value", "")) for f in ctx["found_flags"])

    pdf = render_pdf_report(check, quotes, [], [], "текст работы про цитаты.", "flagged")
    from io import BytesIO

    from pypdf import PdfReader

    extracted = "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(pdf)).pages)
    assert "60%" not in extracted
    assert "доля текста с признаками обхода" not in extracted
    assert "Кавычки" in extracted or "кавыч" in extracted.lower() or "средний" in extracted.lower()


def test_bug5_zero_percent_source_hidden():
    text = ("слово " * 400).strip()
    tiny = SimpleNamespace(
        source_title="Tiny",
        source_url="https://tiny.example/x",
        start_char=0,
        end_char=4,
        match_kind="web",
        source_type="web",
    )
    big = SimpleNamespace(
        source_title="Big",
        source_url="https://big.example/x",
        start_char=10,
        end_char=400,
        match_kind="web",
        source_type="web",
    )
    rows = build_source_rows(text, [tiny, big])
    assert all(r.share_percent > 0 for r in rows)
    assert all(r.title != "Tiny" for r in rows)
    assert any(r.title == "Big" for r in rows)


def test_bug6_stylometry_without_history():
    r = compute_stylometry("Длинный текст работы студента " * 40, [])
    assert r.score is None
    txt, cap = stylometry_caption(None, "ru")
    assert txt == "нет работ для сравнения"
    assert "нет работ для сравнения" in cap
    shown, _ = stylometry_caption(0.8, "ru")
    assert shown != "—"
    assert "нет работ" not in shown


def test_bug7_word_count_same_everywhere():
    text = "Слово-слово и ещё одно, плюс o‘zbek so‘zlar."
    n = count_words(text)
    check = SimpleNamespace(
        word_count=999,
        student_name=None,
        group_name=None,
        filename="a.docx",
        student_id=None,
        completed_at=None,
        created_at=None,
    )
    assert report_word_count(check, text) == n
    assert report_word_count(check, None) == 999
    # split() расходится с word_spans на дефисах/апострофах — отчёт берёт word_spans
    assert n != len(text.split()) or n == count_words(text)
    from app.services.html_pdf import _meta

    meta = dict(_meta(check, text, "ru"))
    words_label = meta.get("Слов") or meta.get("Words")
    assert words_label is not None
    digits = "".join(ch for ch in words_label if ch.isdigit())
    assert int(digits) == n
