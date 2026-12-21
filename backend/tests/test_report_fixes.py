"""По одному тесту на каждый баг отчёта (поток report-fixes)."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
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
    raw = (
        "В cтaтьe пpoaнaлизиpoвaны тeндeнции paзвития кoнцeпции "
        "образования Узбекистана и международной практики."
    )
    flag = _check_homoglyphs(raw)
    assert flag is not None
    assert flag.type == "homoglyph"
    assert flag.severity == "high"
    assert flag.details["word_count"] >= 5
    assert "латинские буквы внутри кириллических слов" in flag.details["note"]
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
    r2 = compute_stylometry("Длинный текст работы студента " * 40, ["a " * 40, "b " * 40])
    assert r2.score is None
    txt, cap = stylometry_caption(None, "ru")
    assert txt == "нет работ для сравнения"
    assert "нет работ для сравнения" in cap
    hidden, hidden_cap = stylometry_caption(0.8, "ru", prev_count=2)
    assert "нет работ" in hidden or "нет работ" in hidden_cap
    shown, cap = stylometry_caption(0.41, "ru", prev_count=4)
    assert shown != "—"
    assert "нет работ" not in shown
    assert "4 предыдущих работ" in cap
    assert "Это не доказательство" in cap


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
    # апостроф и дефис не режут слово: счёт совпадает со split()
    assert n == len(text.split())
    from app.services.html_pdf import _meta

    meta = dict(_meta(check, text, "ru"))
    words_label = meta.get("Слов") or meta.get("Words")
    assert words_label is not None
    digits = "".join(ch for ch in words_label if ch.isdigit())
    assert int(digits) == n


def _c654_pdf() -> Path | None:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "reports/diag/c654aed4_document.pdf",
        Path("/Users/nazirov/Desktop/antiplagiat/reports/diag/c654aed4_document.pdf"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _c654_ai_pdf() -> Path | None:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "reports/diag/c654aed4_ai_markly.pdf",
        Path("/Users/nazirov/Downloads/Markly-ИИ-C654AED4.pdf"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _cyr_block(text: str) -> str:
    lines = [ln for ln in text.splitlines() if any("\u0400" <= c <= "\u04FF" for c in ln)]
    return "\n".join(lines)


def test_c654aed4_homoglyph_real_work():
    """Реальная работа C654AED4: оригинал без Unicode-подмены; выгрузка ИИ-PDF — смешанные слова."""
    from app.services.flagged import _mixed_script_hit, _HOMO_WORD_RE
    from app.services.parser import parse_file

    orig = _c654_pdf()
    assert orig is not None, "нет PDF C654AED4"
    pr = parse_file(str(orig), "c654aed4_document.pdf")
    block = _cyr_block(pr.raw_text)
    mixed = [m.group() for m in _HOMO_WORD_RE.finditer(block) if _mixed_script_hit(m.group())]
    words = count_words(block)
    assert 300 <= words <= 360, words
    assert mixed == [], mixed[:8]
    assert _check_homoglyphs(pr.raw_text) is None

    ai = _c654_ai_pdf()
    if ai is None:
        return
    pr_ai = parse_file(str(ai), "c654aed4_ai.pdf")
    block_ai = _cyr_block(pr_ai.raw_text)
    mixed_ai = [m.group() for m in _HOMO_WORD_RE.finditer(block_ai) if _mixed_script_hit(m.group())]
    words_ai = count_words(block_ai)
    # артефакт шрифта ИИ-отчёта той же работы: ~224–250 смешанных из ~330
    assert 300 <= words_ai <= 370, words_ai
    assert 200 <= len(mixed_ai) <= 270, len(mixed_ai)
    flag = _check_homoglyphs(pr_ai.raw_text)
    assert flag is not None
    assert flag.severity == "high"
    assert flag.details["word_count"] >= 200


def test_homoglyph_threshold_and_exceptions():
    one = "В cтатье проанализированы тенденции развития концепции образования Узбекистана."
    assert _check_homoglyphs(one) is None  # 1 слово < 5

    uz = (
        "Oʻzbekiston taʼlim tizimida COVID-19 davrida 4K kompetensiyalari "
        "(critical thinking, creativity, communication, collaboration) va OECD Framework "
        "dasturi qoʻllanildi. gʻoya, maʼno, o‘zbek tili, o'qituvchi malakasi oshirildi. "
        "Bu yerda lotin atamalar aralash, lekin kirill soʻzlar yoʻq."
    )
    assert _check_homoglyphs(uz) is None

    science = (
        "Энергия покоя задаётся формулой E = mc^2, вода записывается как H2O, "
        "углекислый газ как CO2. Показатель pH раствора и температура 25C измерены в лаборатории. "
        "В расчёте использованы COVID-19 и обозначение 4K как коды, без подмены букв. "
        "Метод PCR, анализ DNA, коэффициент Pearson и пакет SPSS указаны латиницей целиком. "
        "Научная статья описывает реакцию, выборку и метод измерения без смешения алфавитов."
    )
    assert _check_homoglyphs(science) is None

    mixed5 = (
        "В cтaтьe пpoaнaлизиpoвaны тeндeнции paзвития кoнцeпции "
        "образования Узбекистана. Текст дальше обычный русский без подмены, "
        "чтобы доля смешанных слов была выше двух процентов."
    )
    flag = _check_homoglyphs(mixed5)
    assert flag is not None
    assert flag.details["word_count"] >= 5
    assert flag.details["word_percent"] >= 2.0


def test_word_counter_apostrophes_and_hyphens():
    samples = [
        "o‘zbek",
        "o'zbek",
        "oʻzbek",
        "oʼzbek",
        "o’zbek",
        "g‘oya",
        "ma’no",
        "научно-методический",
        "COVID-19",
    ]
    for s in samples:
        assert count_words(s) == 1, (s, count_words(s))
    assert count_words("o‘zbek g‘oya ma’no научно-методический") == 4


def test_pdf_checked_shows_date_and_time():
    check = SimpleNamespace(
        id="00000000-0000-0000-0000-00000000abcd",
        language="ru",
        work_title="Обход",
        filename="a.docx",
        similarity_percent=10.0,
        similarity_sources_count=0,
        ai_percent=0.0,
        student_name="Иван",
        group_name="Г1",
        student_id=None,
        word_count=20,
        created_at=datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc),
        completed_at=datetime(2026, 12, 21, 14, 40, tzinfo=timezone.utc),
        mt_flag=False,
        mt_percent=None,
        stylometry_score=None,
        flagged_percent=None,
        report_version=1,
        report_updated_at=None,
    )
    pdf = render_pdf_report(check, [], [], [], "обычный текст работы студента.", "flagged")
    from pypdf import PdfReader

    extracted = "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(pdf)).pages)
    # 14:40 UTC → 19:40 Asia/Tashkent
    assert "19:40" in extracted, extracted[:800]
    assert "2026" in extracted
    assert "Проверено" in extracted or "проверено" in extracted.lower()


def test_flagged_pdf_homoglyph_wording_and_examples():
    raw = (
        "В cтaтьe пpoaнaлизиpoвaны тeндeнции paзвития кoнцeпции "
        "образования Узбекистана и международной практики."
    )
    flag_res = _check_homoglyphs(raw)
    assert flag_res is not None
    flag = SimpleNamespace(
        type=flag_res.type,
        severity=flag_res.severity,
        count=flag_res.count,
        details=flag_res.details,
    )
    check = SimpleNamespace(
        id="00000000-0000-0000-0000-00000000abcd",
        language="ru",
        work_title="Обход",
        filename="a.docx",
        similarity_percent=10.0,
        similarity_sources_count=0,
        ai_percent=0.0,
        student_name="Иван",
        group_name="Г1",
        student_id=None,
        word_count=20,
        created_at=datetime(2026, 12, 21, 14, 40, tzinfo=timezone.utc),
        completed_at=datetime(2026, 12, 21, 14, 40, tzinfo=timezone.utc),
        mt_flag=False,
        mt_percent=None,
        stylometry_score=None,
        flagged_percent=None,
        report_version=1,
        report_updated_at=None,
    )
    pdf = render_pdf_report(check, [flag], [], [], raw, "flagged")
    from pypdf import PdfReader

    extracted = "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(pdf)).pages)
    assert "Текст не чистый" not in extracted
    assert "Подмена букв" in extracted
    assert "латинские буквы внутри кириллических слов" in extracted
    from app.services.report_view import homoglyph_caption, homoglyph_highlight_html

    tpl = Path(__file__).resolve().parents[1] / "app/templates/report/flagged.html"
    html = tpl.read_text(encoding="utf-8")
    assert "Текст не чистый" not in html
    assert "homoglyph_summary" in html
    cap = homoglyph_caption(flag) or ""
    assert "латинские буквы внутри кириллических слов" in cap
    marked = homoglyph_highlight_html(flag_res.details["examples"][0]["word"])
    assert "<mark" in marked


def _pdf_check(**extra):
    base = dict(
        id="00000000-0000-0000-0000-00000000c654",
        language="ru",
        work_title="Тенденции развития концепции",
        filename="c654.pdf",
        similarity_percent=14.0,
        similarity_sources_count=1,
        ai_percent=12.0,
        student_name="Иван",
        group_name="Г1",
        student_id=None,
        word_count=40,
        created_at=datetime(2026, 12, 21, 14, 40, tzinfo=timezone.utc),
        completed_at=datetime(2026, 12, 21, 14, 40, tzinfo=timezone.utc),
        mt_flag=False,
        mt_percent=None,
        stylometry_score=None,
        stylometry_prev_count=0,
        flagged_percent=None,
        report_version=1,
        report_updated_at=None,
        ai_model_version="xlmr-onnx-v6-int8",
        excluded_sources=[],
    )
    base.update(extra)
    return SimpleNamespace(**base)


def _mixed_count(text: str) -> int:
    from app.services.flagged import _HOMO_WORD_RE, _mixed_script_hit

    return sum(1 for m in _HOMO_WORD_RE.finditer(text) if _mixed_script_hit(m.group()))


def test_report_pdf_cyrillic_extracts_without_homoglyphs():
    """Наш PDF не должен превращать кириллицу в латиницу при извлечении текста."""
    from app.services.parser import parse_file
    from app.services.pdf_report import render_pdf_report as rl_render

    orig = _c654_pdf()
    if orig is not None:
        raw = parse_file(str(orig), "c654aed4_document.pdf").raw_text
    else:
        raw = (
            "В статье проанализированы тенденции развития концепции образования "
            "в международной практике и возможности применения в Узбекистане."
        )
    assert _mixed_count(raw) == 0
    # Для рендера достаточно кириллического фрагмента оригинала: баг был в ToUnicode шрифта.
    sample = raw
    if len(sample) > 1800:
        sample = sample[:1800]
    check = _pdf_check(work_title="Тенденции развития концепции")
    renderers = [("reportlab", rl_render)]
    try:
        import jinja2  # noqa: F401
        import playwright  # noqa: F401
        from app.services.html_pdf import render_html_pdf

        renderers.insert(0, ("html", render_html_pdf))
    except Exception:
        pass

    from pypdf import PdfReader

    for name, render in renderers:
        for kind in ("plagiarism", "ai", "flagged"):
            pdf = render(check, [], [], [], sample, kind)
            extracted = "\n".join(
                (p.extract_text() or "") for p in PdfReader(BytesIO(pdf)).pages
            )
            assert _mixed_count(extracted) == 0, (name, kind, extracted[:400])
            assert "стать" in extracted.lower() or "Тенденции" in extracted or "тенденц" in extracted.lower()
            assert "xlmr" not in extracted.lower()
            assert "stub-v0" not in extracted.lower()
    try:
        from app.services.html_pdf import close_html_pdf_browser

        close_html_pdf_browser()
    except Exception:
        pass


def test_mt_signal_does_not_change_ai_percent():
    from app.services.mt_detector import ai_floor_from_mt
    from app.services.report_view import report_ai_percent

    model = 12.0
    assert ai_floor_from_mt(40.0, 0.55) == 0.0
    assert report_ai_percent(model, mt_percent=0.0, wash=0.0) == model
    assert report_ai_percent(model, mt_percent=40.0, wash=0.55) == model
    assert report_ai_percent(model, 40.0, 0.55) == report_ai_percent(model, 0.0, 0.0)


def test_similarity_split_internet_and_repo():
    from app.services.report_view import similarity_split

    text = "Первый фрагмент работы про образование. Второй фрагмент работы про методику преподавания."
    web = SimpleNamespace(
        start_char=0,
        end_char=20,
        source_title="kwpublications.com",
        source_url="https://kwpublications.com/x",
        match_kind="web",
        score=0.6,
    )
    inet, repo = similarity_split(text, [web])
    assert inet > 0
    assert repo == 0

