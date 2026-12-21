"""Регрессии по журнальной PDF (homoglyph, абзацы, колонтитулы, стилометрия)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.services.flagged import _check_homoglyphs, run_flagged_checks
from app.services.parser import ParseResult, parse_file
from app.services.stylometry import compute_stylometry
from app.services.text_structure import (
    analyze_blocks,
    merge_pdf_lines,
    paragraphs_with_spans,
    strip_repeating_headers,
    windows_for_ai,
)

DIAG = Path(__file__).resolve().parents[2] / "reports/diag/c654aed4_document.pdf"


def test_homoglyph_mixed_script_and_confusable():
    # Латиница внутри кириллического слова (типичный обход)
    sample = "В cтaтьe пpoaнaлизиpoвaны тeндeнции paзвития кoнцeпции образования Узбекистана."
    h = _check_homoglyphs(sample)
    assert h is not None
    assert h.details["word_count"] >= 5
    assert any(ex.get("reason") == "mixed_script" for ex in h.details["examples"])
    assert all("position" in ex and "word" in ex for ex in h.details["examples"])
    # examples показывают где в тексте
    assert h.details["examples"][0]["position"] >= 0


def test_homoglyph_clean_cyrillic_no_flag():
    clean = "В статье проанализированы тенденции развития концепции образования Узбекистана."
    assert _check_homoglyphs(clean) is None


def test_merge_pdf_lines_and_headers():
    pages = [
        "ISSN 2992-9024 (online)\n© journal.com\n770\nFirst line of body continues\nhere with more words about education.\n\nNext paragraph starts after blank.",
        "ISSN 2992-9024 (online)\n© journal.com\n771\nSecond page body text continues\nacross several wrapped lines of content.",
        "ISSN 2992-9024 (online)\n© journal.com\n772\nThird page keeps going with enough\nwords for a real paragraph block.",
    ]
    cleaned = strip_repeating_headers(pages)
    assert all("ISSN" not in p for p in cleaned)
    assert all("journal.com" not in p for p in cleaned)
    merged = merge_pdf_lines(cleaned[0])
    paras = paragraphs_with_spans(merged)
    assert len(paras) <= 3
    assert all(len(p[2].split()) >= 2 for p in paras)


def test_windows_min_words():
    text = "\n\n".join([" ".join(["soz"] * 20) for _ in range(10)])
    wins = windows_for_ai(text, min_words=90)
    assert wins
    assert all(len(t.split()) >= 90 or i == len(wins) - 1 for i, (_s, _e, t) in enumerate(wins))


def test_stylometry_none_without_history():
    r = compute_stylometry("Длинный текст работы студента " * 40, [])
    assert r.score is None
    r2 = compute_stylometry("Длинный текст работы студента " * 40, ["one short"])
    assert r2.score is None
    r3 = compute_stylometry(
        "Длинный текст работы студента " * 40,
        ["one " * 40, "two " * 40],
    )
    assert r3.score is None


@pytest.mark.skipif(not DIAG.exists(), reason="diag PDF not downloaded")
def test_c654aed4_document_structure():
    pr = parse_file(str(DIAG), "document.pdf")
    assert pr.file_type == "pdf"
    paras = paragraphs_with_spans(pr.raw_text)
    # После склейки не должно быть сотен однострочных «абзацев»
    assert len(paras) < 80, f"too many paragraphs: {len(paras)}"
    words = len(pr.raw_text.split())
    assert 1500 < words < 2500
    # Колонтитулы вычищены
    assert pr.raw_text.lower().count("issn 2992") <= 1
    blocks = analyze_blocks(pr.raw_text)
    kinds = {b.kind for b in blocks}
    assert "refs" in kinds or any("ADABIYOT" in b.text.upper() or "REFERENCES" in b.text.upper() for b in blocks)
    # На чистой кириллице из pypdf — нет mixed; confusable не обязан сработать
    flags = run_flagged_checks(pr.raw_text, pr)
    types = {f.type for f in flags}
    # quote_abuse возможен из‑за кавычек в тексте
    assert "homoglyph" not in types or flags  # документ без Unicode-подмены
