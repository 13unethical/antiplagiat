"""HTML→PDF отчёты Markly (Chromium) — вёрстка 1:1 с образцами."""
from __future__ import annotations

import base64
import html as html_lib
import logging
import threading
from pathlib import Path
from typing import Optional

from app.config import settings
from app.services.report_format import (
    format_int,
    format_percent,
    format_percent_headline,
    format_report_dt,
    similarity_headline,
)
from app.services.report_i18n import report_lang, source_type_label, t as tr
from app.services.report_sources import (
    AI_HL,
    SOURCE_BADGE,
    SOURCE_TYPE_PUB,
    SOURCE_TYPE_REPO,
    SOURCE_TYPE_WEB,
    build_source_rows,
    count_ai_paragraphs,
    count_ai_words,
    estimate_pages,
    exclusive_highlight_spans,
    type_breakdown,
)

log = logging.getLogger(__name__)

_ASSETS = Path(__file__).resolve().parents[1] / "assets"
_TEMPLATES = Path(__file__).resolve().parents[1] / "templates" / "report"
_LOGO = _ASSETS / "markly-pdf" / "markly-logo.png"
_ICONS = _ASSETS / "markly-pdf" / "icons-png"
def _embedded_font_css() -> str:
    """Локальный DejaVu с кириллицей: без Google Fonts и без Liberation ToUnicode."""
    faces = []
    for weight, name in ((400, "DejaVuSans.ttf"), (700, "DejaVuSans-Bold.ttf")):
        raw = (_ASSETS / name).read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        faces.append(
            "@font-face{"
            "font-family:'DejaVu Sans';"
            f"src:url(data:font/ttf;base64,{b64}) format('truetype');"
            f"font-weight:{weight};font-style:normal;font-display:block;"
            "}"
        )
    faces.append(
        "html,body,.hg-word{font-family:'DejaVu Sans',sans-serif !important;}"
    )
    return "\n".join(faces)


_CSS = (_TEMPLATES / "base.css").read_text(encoding="utf-8") + "\n" + _embedded_font_css()

_browser_lock = threading.Lock()
_browser = None


def _fmt_dt(dt, lang: str = "ru") -> str:
    return format_report_dt(dt, lang)


def _sid(check) -> str:
    return f"MK-{str(check.id).replace('-', '')[:8].upper()}"


def _verify(check) -> str:
    host = (settings.FRONTEND_URL or "https://markly.study").rstrip("/")
    host = host.replace("https://", "").replace("http://", "") or "markly.study"
    version = int(getattr(check, "report_version", 1) or 1)
    return f"{host}/verify/{str(check.id).replace('-', '')[:8].lower()}?v={version}"


def _updated_banner(check, lang: str) -> str:
    """Плашка «Отчёт обновлён …» для PDF (пустая строка для v1)."""
    version = int(getattr(check, "report_version", 1) or 1)
    updated_at = getattr(check, "report_updated_at", None)
    if version <= 1 or updated_at is None:
        return ""
    date = updated_at.strftime("%d.%m.%Y")
    return (
        f"{tr('report_updated_web', lang, date=date)} · "
        f"{tr('report_version_label', lang, v=version)}"
    )


def _data_uri(path: Path, mime: str = "image/png") -> str:
    if not path.is_file():
        return ""
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _icon_uri(name: str) -> str:
    return _data_uri(_ICONS / f"{name}.png")


def _meta(check, full_text: Optional[str], lang: str):
    from app.services.report_view import report_word_count

    words = report_word_count(check, full_text)
    chars = len(full_text) if full_text else 0
    pages = estimate_pages(chars)
    checked = _fmt_dt(check.completed_at or check.created_at, lang)
    nbsp = "\u00a0" if lang != "en" else ","
    return [
        (tr("student", lang), check.student_name or "—"),
        (tr("group", lang), check.group_name or "—"),
        (tr("file", lang), check.filename or "—"),
        (tr("checked", lang), checked),
        (tr("student_id", lang), check.student_id or "—"),
        (tr("pages", lang), str(pages)),
        (tr("words", lang), f"{words:,}".replace(",", nbsp)),
        (tr("chars", lang), f"{chars:,}".replace(",", nbsp) if chars else "—"),
    ]


def _flag_defs() -> list[tuple[str, str, str]]:
    return [
        ("quote_abuse", "chat-square-quote", "flag_quotes"),
        ("homoglyph", "text-square", "flag_homoglyph"),
        ("hidden_text", "eye-closed", "flag_hidden"),
        ("invisible_char", "eye-closed", "flag_invisible"),
        ("spaced_text", "text-square", "flag_spaced"),
    ]


def _flag_rows(flags, lang: str, *, only_found: bool = False) -> list[dict]:
    """Строки признаков обхода. only_found=True — только сработавшие (PDF обхода)."""
    sev_map = {
        "high": tr("sev_high", lang),
        "medium": tr("sev_medium", lang),
        "low": tr("sev_low", lang),
    }
    by_type = {f.type: f for f in (flags or [])}
    out = []
    for ftype, icon, label_key in _flag_defs():
        found = by_type.get(ftype)
        if only_found and not found:
            continue
        label = tr(label_key, lang)
        if found:
            out.append({
                "icon": _icon_uri(icon),
                "label": label,
                "value": f"{label}: {sev_map.get(found.severity, found.severity)}",
                "sev": sev_map.get(found.severity, found.severity),
                "found": True,
            })
        elif not only_found:
            out.append({
                "icon": _icon_uri(icon),
                "label": label,
                "value": tr("none", lang),
                "sev": None,
                "found": False,
            })
    return out


def _type_rows(rows, lang: str, *, web_search_status: str | None = None) -> list[dict]:
    types = type_breakdown(rows)
    mapping = [
        (SOURCE_TYPE_WEB, "global"),
        (SOURCE_TYPE_PUB, "notebook-bookmark"),
        (SOURCE_TYPE_REPO, "square-academic-cap-2"),
    ]
    web_failed = (web_search_status or "") in (
        "unavailable", "quota", "disabled", "skipped",
    )
    out = []
    for key, icon in mapping:
        pct = int(round(types.get(key, 0)))
        if key == SOURCE_TYPE_WEB and web_failed and pct == 0:
            pct_display = "н/в"
        else:
            pct_display = f"{pct}%"
        out.append({
            "icon": _icon_uri(icon),
            "label": source_type_label(key, lang, plural=True),
            "pct": pct,
            "pct_display": pct_display,
        })
    return out


def _source_icon(source_type: str) -> str:
    from app.services.report_sources import SOURCE_TYPE_OWN_INDEX

    return _icon_uri({
        SOURCE_TYPE_WEB: "global",
        SOURCE_TYPE_PUB: "notebook-bookmark",
        SOURCE_TYPE_REPO: "square-academic-cap-2",
        SOURCE_TYPE_OWN_INDEX: "global",
    }.get(source_type, "global"))


def _highlight_plagiarism_html(text: str, matches) -> str:
    spans = exclusive_highlight_spans(text, matches)
    if not text:
        return ""
    parts: list[str] = []
    pos = 0
    for start, end, color, _label, num in sorted(spans, key=lambda x: x[0]):
        if start < pos:
            continue
        if start > pos:
            parts.append(_escape_preserve_nl(text[pos:start]))
        chunk = html_lib.escape(text[start:end])
        badge = SOURCE_BADGE[(int(num) - 1) % len(SOURCE_BADGE)] if num else color
        num_html = (
            f'<span class="hl-num" style="background:#{badge}">{int(num)}</span>'
            if num else ""
        )
        parts.append(
            f'{num_html}<span class="hl" style="background:#{color}">{chunk}</span>'
        )
        pos = end
    if pos < len(text):
        parts.append(_escape_preserve_nl(text[pos:]))
    return _paras("".join(parts))


def _escape_preserve_nl(s: str) -> str:
    return html_lib.escape(s).replace("\n", "<br/>")


def _paras(inner: str) -> str:
    from app.services.report_view import glue_report_lines

    blocks = inner.split("<br/>")
    glued = glue_report_lines(blocks)
    if not glued:
        return f"<p>{inner}</p>"
    return "".join(f"<p>{p}</p>" for p in glued)


def _highlight_ai_html(text: str, spans: list[tuple[int, int]]) -> str:
    # spans уже абзацные (processor); если старые проверки — расширим
    from app.services.report_sources import expand_spans_to_paragraphs

    ranges = spans if spans else []
    # эвристика: если спаны короче типичного абзаца и их много — уже предложения
    if ranges and text and max(e - s for s, e in ranges) < 400:
        expanded = expand_spans_to_paragraphs(text, ranges)
        if expanded:
            ranges = expanded
    if not text:
        return ""
    parts: list[str] = []
    pos = 0
    for start, end in ranges:
        if start < pos:
            continue
        if start > pos:
            parts.append(_escape_preserve_nl(text[pos:start]))
        chunk = html_lib.escape(text[start:end])
        parts.append(f'<span class="hl" style="background:#{AI_HL}">{chunk}</span>')
        pos = end
    if pos < len(text):
        parts.append(_escape_preserve_nl(text[pos:]))
    return _paras("".join(parts))


def _labels(lang: str, kind: str) -> dict:
    kind_key = {
        "ai": "kind_ai",
        "flagged": "kind_flagged",
    }.get(kind, "kind_plagiarism")
    return {
        "kind": tr(kind_key, lang),
        "check_id": tr("check_id", lang, sid="{sid}"),
        "similarity_label": tr("similarity_label", lang),
        "similarity_hint": tr("similarity_hint", lang),
        "by_source_type": tr("by_source_type", lang),
        "bypass_signs": tr("bypass_signs", lang),
        "bypass_hint": tr("bypass_hint", lang),
        "sources_heading": tr("sources_heading", lang),
        "no_matches": tr("no_matches", lang),
        "verify": tr("verify", lang, url="{url}"),
        "work_text": tr("work_text", lang),
        "plagiarism_body_hint": tr("plagiarism_body_hint", lang),
        "ai_label": tr("ai_label", lang),
        "ai_hint": tr("ai_hint", lang),
        "ai_paras": tr("ai_paras", lang),
        "warn_title": tr("warn_title", lang),
        "warn_body": tr("warn_body", lang),
        "ai_body_hint": tr("ai_body_hint", lang),
        "ai_prob_disclaimer": tr("ai_prob_disclaimer", lang),
        "none": tr("none", lang),
    }


def _build_context(check, flags, matches, mt_segments, full_text, kind: str) -> dict:
    lang = report_lang(getattr(check, "language", None))
    title = check.work_title or check.filename or tr("doc_fallback", lang)
    logo = _data_uri(_LOGO)
    sid = _sid(check)
    verify = _verify(check)
    labels = _labels(lang, kind)
    base = {
        "css": _CSS,
        "logo_data_uri": logo,
        "title": title,
        "sid": sid,
        "verify": verify,
        "lang": lang,
        "L": labels,
        "kind_title": labels["kind"],
        "check_id_label": tr("check_id", lang, sid=sid),
        "verify_label": tr("verify", lang, url=verify),
        "meta": _meta(check, full_text, lang),
        "report_version": int(getattr(check, "report_version", 1) or 1),
        "updated_banner": _updated_banner(check, lang),
    }

    if kind == "ai":
        from app.services.ai_detector import ai_spans

        ai_pct = float(check.ai_percent) if check.ai_percent is not None else 0.0
        spans = (
            ai_spans(full_text, check.language or "unknown", check_id=check.id)
            if full_text else []
        )
        ai_words, total_words = count_ai_words(full_text or "", spans)
        ai_paras_n, total_paras = count_ai_paragraphs(full_text or "", spans)
        from app.services.report_view import stylometry_caption

        sty = check.stylometry_score
        sty_txt, sty_cap = stylometry_caption(
            sty, lang, getattr(check, "stylometry_prev_count", None)
        )
        if check.mt_flag:
            mt_txt, mt_cap = tr("mt_yes", lang), tr("mt_cap_yes", lang)
            if check.mt_percent is not None:
                mt_cap += f" · {format_percent_headline(check.mt_percent, lang)}%"
        else:
            mt_txt, mt_cap = tr("mt_no", lang), tr("mt_cap_no", lang)
        body = _highlight_ai_html(full_text, spans) if full_text else ""
        ai_pct_disp = format_percent_headline(ai_pct, lang)
        n_fmt, total_fmt = format_int(ai_words, lang), format_int(total_words, lang)
        ai_caption = tr(
            "ai_paras",
            lang,
            pct=ai_pct_disp,
            n=n_fmt,
            total=total_fmt,
        )
        base.update({
            "ai_pct": ai_pct_disp,
            "ai_pct_bar": max(0.0, min(100.0, ai_pct)),
            "ai_disclaimer": tr("ai_prob_disclaimer", lang),
            "ai_n": ai_words,
            "total_n": total_words,
            "ai_paras_of": tr("ai_paras_of", lang, n=n_fmt, total=total_fmt),
            "ai_paras_cap": ai_caption,
            "ai_paras_detail": tr(
                "ai_paras_detail",
                lang,
                n=format_int(ai_paras_n, lang),
                total=format_int(total_paras, lang),
            ),
            "sty_txt": sty_txt,
            "sty_cap": sty_cap,
            "mt_txt": mt_txt,
            "mt_cap": mt_cap,
            "body_html": body,
        })
        return base

    if kind == "flagged":
        found = _flag_rows(flags, lang, only_found=True)
        base.update({
            "found_flags": found,
            "flags": found,
            "body_html": "",
        })
        return base

    from app.services.text_structure import drop_header_matches

    matches = drop_header_matches(full_text or "", list(matches or []))
    rows = build_source_rows(full_text or "", matches)
    total_share = sum(r.share_percent for r in rows) or 1
    sim_val, sources_count = similarity_headline(
        check, filtered_matches=matches, full_text=full_text
    )
    # при exclusions check.similarity_percent уже пересчитан в _serve_pdf_report
    sim_display = format_percent_headline(sim_val, lang)
    src_rows = []
    for r in rows:
        share_disp = format_percent_headline(r.share_percent, lang)
        title = (r.title or "")[:80]
        src_rows.append({
            "num": r.num,
            "badge": r.badge,
            "domain": r.domain,
            "url": r.url,
            "title": title,
            "type_label": source_type_label(r.source_type, lang),
            "share": share_disp,
            "bar_pct": max(1.5, 100.0 * max(r.share_percent, 0.5) / total_share) if rows else 0,
            "icon": _source_icon(r.source_type),
            "fragment": r.fragment,
        })
    body = _highlight_plagiarism_html(full_text, matches) if full_text else ""
    from app.services.report_view import similarity_split, similarity_split_lines

    inet, repo = similarity_split(full_text, matches)
    inet_line, repo_line = similarity_split_lines(inet, repo, lang)
    base.update({
        "sim": sim_display,
        "sim_value": sim_val,
        "inet_line": inet_line,
        "repo_line": repo_line,
        "sources_count": sources_count,
        "rows": src_rows,
        "types": _type_rows(
            rows, lang, web_search_status=getattr(check, "web_search_status", None)
        ),
        "flags": _flag_rows(flags, lang),
        "body_html": body,
        "web_search_note": getattr(check, "web_search_note", None),
    })
    return base


def _template_name(kind: str) -> str:
    if kind == "ai":
        return "ai.html"
    if kind == "flagged":
        return "flagged.html"
    return "plagiarism.html"


def _render_html(kind: str, ctx: dict) -> str:
    from jinja2 import Environment, FileSystemLoader, select_autoescape

    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES)),
        autoescape=select_autoescape(["html"]),
    )
    return env.get_template(_template_name(kind)).render(**ctx)


def close_html_pdf_browser() -> None:
    global _browser
    with _browser_lock:
        if _browser is None:
            return
        pw = getattr(_browser, "_pw", None)
        try:
            _browser.close()
        except Exception:
            pass
        if pw is not None:
            try:
                pw.stop()
            except Exception:
                pass
        _browser = None


def _get_browser():
    global _browser
    from playwright.sync_api import sync_playwright

    with _browser_lock:
        if _browser is not None:
            return _browser
        pw = sync_playwright().start()
        try:
            _browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--disable-dev-shm-usage", "--no-sandbox"],
            )
        except Exception:
            _browser = pw.chromium.launch(
                headless=True,
                args=["--disable-dev-shm-usage", "--no-sandbox"],
            )
        _browser._pw = pw  # type: ignore[attr-defined]
        return _browser


def html_to_pdf_bytes(
    html: str,
    *,
    kind_title: str,
    sid: str,
    verify: str,
    logo_data_uri: str,
    check_id_label: str,
    verify_label: str,
) -> bytes:
    browser = _get_browser()
    page = browser.new_page()
    try:
        # load, не networkidle — Google Fonts иначе может висеть минутами
        page.set_content(html, wait_until="load", timeout=45_000)
        page.evaluate("() => document.fonts.ready")
        font_css = _embedded_font_css()
        header = f"""
        <style>{font_css}</style>
        <div style="width:100%;font-family:'DejaVu Sans',sans-serif;padding:0 18mm;display:flex;justify-content:space-between;align-items:flex-end;border-bottom:0.6px solid #E5E7EB;padding-bottom:6px;">
          <img src="{logo_data_uri}" style="height:22px;"/>
          <div style="text-align:right;font-size:8.5pt;line-height:1.3;">
            <div style="color:#111827;">{html_lib.escape(kind_title)}</div>
            <div style="color:#6B7280;font-size:8pt;">{html_lib.escape(check_id_label)}</div>
          </div>
        </div>
        """
        footer = f"""
        <style>{font_css}</style>
        <div style="box-sizing:border-box;width:100%;font-family:'DejaVu Sans',sans-serif;padding:4px 18mm 0;font-size:7.5pt;line-height:1.35;color:#6B7280;border-top:0.6px solid #E5E7EB;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
            <div style="min-width:0;flex:1;overflow-wrap:anywhere;">{html_lib.escape(verify_label)}</div>
            <div style="flex:none;white-space:nowrap;">{html_lib.escape(sid)} · <span class="pageNumber"></span></div>
          </div>
        </div>
        """
        pdf = page.pdf(
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template=header,
            footer_template=footer,
            margin={"top": "22mm", "right": "18mm", "bottom": "20mm", "left": "18mm"},
        )
        return pdf
    finally:
        page.close()


def render_html_pdf(
    check,
    flags,
    matches,
    mt_segments,
    full_text: Optional[str],
    kind: str,
) -> bytes:
    k = "ai" if kind == "ai" else ("flagged" if kind == "flagged" else "plagiarism")
    lang = report_lang(getattr(check, "language", None))
    kind_title = tr(
        {"ai": "kind_ai", "flagged": "kind_flagged"}.get(k, "kind_plagiarism"),
        lang,
    )

    if k == "flagged":
        ctx = _build_context(check, flags, [], mt_segments, full_text, "flagged")
        ctx["kind_title"] = kind_title
        ctx["found_flags"] = _flag_rows(flags, lang, only_found=True)
        ctx["flags"] = ctx["found_flags"]
        hg = next((f for f in (flags or []) if getattr(f, "type", None) == "homoglyph"), None)
        from app.services.report_view import homoglyph_caption, homoglyph_highlight_html

        ctx["homoglyph_found"] = hg is not None
        ctx["homoglyph_summary"] = homoglyph_caption(hg) if hg else None
        examples = ((getattr(hg, "details", None) or {}).get("examples") or [])[:5] if hg else []
        ctx["homoglyph_examples"] = [
            homoglyph_highlight_html(str(ex.get("word") or ""))
            for ex in examples
            if isinstance(ex, dict) and ex.get("word")
        ]
        html = _render_html("flagged", ctx)
    else:
        ctx = _build_context(check, flags, matches, mt_segments, full_text, k)
        html = _render_html(k, ctx)

    # убрать дубли шапки/подвала из HTML — их рисует Playwright на каждой стр.
    html = html.replace('class="running-header"', 'class="running-header" style="display:none"')
    html = html.replace('class="footer-line"', 'class="footer-line" style="display:none"')

    return html_to_pdf_bytes(
        html,
        kind_title=kind_title,
        sid=ctx["sid"],
        verify=ctx["verify"],
        logo_data_uri=ctx["logo_data_uri"],
        check_id_label=ctx["check_id_label"],
        verify_label=ctx["verify_label"],
    )


def render_pdf_report(
    check,
    flags,
    matches,
    mt_segments,
    full_text: Optional[str],
    kind: str,
    *,
    highlight_spans_fn=None,
    segmentize_fn=None,
) -> bytes:
    """Публичная точка: HTML→PDF, fallback на reportlab."""
    try:
        return render_html_pdf(check, flags, matches, mt_segments, full_text, kind)
    except Exception as exc:  # noqa: BLE001
        log.warning("HTML PDF failed (%s), fallback reportlab: %s", kind, exc)
        from app.services import pdf_report as rl

        return rl.render_pdf_report(
            check, flags, matches, mt_segments, full_text, kind,
            highlight_spans_fn=highlight_spans_fn,
            segmentize_fn=segmentize_fn,
        )
