"""Единые цифры API / PDF-контекста: % совпадений, число источников, локаль, TZ."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.services.html_pdf import _build_context
from app.services.report_format import (
    format_int,
    format_percent,
    format_percent_headline,
    format_report_dt,
    similarity_headline,
    sources_count_for_report,
)
from app.services.report_sources import build_source_rows, count_ai_words, source_group_key


class _Match:
    def __init__(self, title, url, start, end, text="word " * 20):
        self.source_title = title
        self.source_url = url
        self.start_char = start
        self.end_char = end
        self.matched_text = text
        self.match_kind = "web"
        self.source_type = "web"
        self.score = 0.9


def test_format_percent_locale():
    assert format_percent(0.1, "ru", digits=1) == "0,1"
    assert format_percent(0.1, "uz", digits=1) == "0,1"
    assert format_percent(0.1, "en", digits=1) == "0.1"
    assert format_percent(12.0, "ru", digits=0) == "12"


def test_format_percent_headline():
    assert format_percent_headline(0) == "0"
    assert format_percent_headline(0.0) == "0"
    assert format_percent_headline(0.1) == "<1"
    assert format_percent_headline(0.9) == "<1"
    assert format_percent_headline(1.0) == "1"
    assert format_percent_headline(1.4) == "1"
    assert format_percent_headline(1.5) == "2"
    assert format_percent_headline(81.2) == "81"
    assert format_percent_headline(None) == "0"


def test_format_int_locale():
    assert format_int(12060, "ru") == "12 060"
    assert format_int(12060, "en") == "12,060"


def test_format_report_dt_asia_tashkent():
    # 19:40 UTC → 00:40 следующего дня в Asia/Tashkent (UTC+5)
    dt = datetime(2026, 12, 1, 19, 40, tzinfo=timezone.utc)
    ru = format_report_dt(dt, "ru", tz_name="Asia/Tashkent")
    assert "2 декабря 2026" in ru
    assert "00:40" in ru
    en = format_report_dt(dt, "en", tz_name="Asia/Tashkent")
    assert "December 2, 2026" in en
    assert "00:40" in en


def test_sources_count_matches_pdf_rows():
    text = ("alpha " * 40) + ("beta " * 40) + ("gamma " * 40)
    # два URL + один только title → 3 группы; два совпадения с одним URL → 1 группа
    matches = [
        _Match("A", "https://example.com/a", 0, 40),
        _Match("A copy", "https://example.com/a", 10, 50),  # тот же URL
        _Match("B", "https://other.org/b", 120, 160),
        _Match("C only title", None, 200, 240),
    ]
    rows = build_source_rows(text, matches)
    assert sources_count_for_report(text, matches) == len(rows) == 3
    assert source_group_key("https://example.com/a", "A") == "https://example.com/a"


def test_api_and_pdf_context_same_similarity_and_sources():
    text = ("слово " * 100) + ("другой " * 100)
    matches = [
        _Match("Src1", "https://a.uz/1", 0, 60),
        _Match("Src2", "https://b.uz/2", 200, 260),
        _Match("Src1 again", "https://a.uz/1", 20, 80),
    ]
    check = SimpleNamespace(
        id=uuid4(),
        language="ru",
        work_title="Тест",
        filename="t.docx",
        similarity_percent=0.1,
        similarity_sources_count=99,  # устаревшее — PDF/контекст берут из matches
        ai_percent=81.0,
        student_name="Иван",
        group_name="Г1",
        student_id=None,
        word_count=200,
        created_at=datetime(2026, 12, 1, 19, 40, tzinfo=timezone.utc),
        completed_at=datetime(2026, 12, 1, 19, 40, tzinfo=timezone.utc),
        mt_flag=False,
        mt_percent=None,
        stylometry_score=None,
        ai_model_version="test-v1",
    )
    sim, srcs = similarity_headline(check, filtered_matches=matches, full_text=text)
    assert sim == 0.1
    assert srcs == 2  # два уникальных URL

    ctx = _build_context(check, [], matches, [], text, "plagiarism")
    assert ctx["sim"] == format_percent_headline(0.1, "ru") == "<1"
    assert ctx["sim_value"] == 0.1
    assert ctx["sources_count"] == srcs == len(ctx["rows"])
    # время в TZ организации, не UTC
    meta_vals = [v for _, v in ctx["meta"]]
    assert any("00:40" in v for v in meta_vals)
    assert any("2 декабря 2026" in v for v in meta_vals)


def test_ai_caption_uses_words_not_paragraphs():
    text = "Первый абзац.\n\nВторой абзац длиннее обычного текста.\n\nТретий."
    spans = [(0, len("Первый абзац."))]
    ai_n, total_n = count_ai_words(text, spans)
    assert total_n > 0
    assert 0 < ai_n <= total_n

    from app.services.report_i18n import t as tr

    cap = tr(
        "ai_paras",
        "ru",
        pct="81",
        n=format_int(12060, "ru"),
        total=format_int(14886, "ru"),
    )
    assert "81% текста" in cap
    assert "12 060 из 14 886 слов" in cap
    assert "абзац" not in cap
    detail = tr("ai_paras_detail", "ru", n="192", total="417")
    assert "192 из 417 абзацев" in detail


def test_version_from_calib_uses_model_version():
    from app.services.ai_model import _version_from_calib

    assert _version_from_calib({"model_version": "distilbert-onnx-v5"}) == "distilbert-onnx-v5"
    # без явной версии — не зашивать -v3
    assert _version_from_calib({"backbone": "distilbert-base-multilingual-cased"}) == "distilbert-onnx"
