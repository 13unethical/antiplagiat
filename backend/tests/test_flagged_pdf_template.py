"""PDF «Отчёт по обходу» должен использовать flagged.html, не plagiarism.html."""
from __future__ import annotations

from types import SimpleNamespace

from app.services import html_pdf


def test_template_name_flagged_not_plagiarism():
    assert html_pdf._template_name("flagged") == "flagged.html"
    assert html_pdf._template_name("plagiarism") == "plagiarism.html"
    assert html_pdf._template_name("ai") == "ai.html"


def test_flag_rows_includes_invisible_char():
    flags = [
        SimpleNamespace(type="invisible_char", severity="medium", count=2),
    ]
    rows = html_pdf._flag_rows(flags, "ru", only_found=True)
    assert len(rows) == 1
    assert rows[0]["found"] is True
    assert "Невидимые" in rows[0]["label"]
    assert rows[0]["sev"] == "средний риск"


def test_flagged_template_file_exists_and_has_no_similarity_score():
    """Regression: раньше kind=flagged рендерил plagiarism.html с блоком % совпадений."""
    from pathlib import Path

    flagged = Path(html_pdf._TEMPLATES) / "flagged.html"
    plag = Path(html_pdf._TEMPLATES) / "plagiarism.html"
    assert flagged.is_file()
    body = flagged.read_text(encoding="utf-8")
    assert "found_flags" in body or "bypass" in body.lower()
    assert "score-row" not in body
    assert "{{ sim }}" not in body
    # plagiarism template still has similarity score (for plagiarism reports)
    assert "{{ sim }}" in plag.read_text(encoding="utf-8")


def test_drop_insignificant_zenodo_short_match():
    from app.services.match_rules import drop_insignificant_matches

    text = "x" * 20000 + "Guidance for Generative AI in Education and Research." + "y" * 100
    start = text.index("Guidance")
    end = start + len("Guidance for Generative AI in Education and Research.")
    m = SimpleNamespace(start_char=start, end_char=end)
    kept = drop_insignificant_matches(text, [m])
    assert kept == []
