"""PDF-отчёты Markly — вёрстка 1:1 с образцами markly-pdf."""
from __future__ import annotations

import io
import xml.sax.saxutils as sx
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.config import settings
from app.models.check import Check
from app.schemas.check import FlagOut, MTSegmentOut
from app.schemas.match import MatchOut
from app.services.report_format import (
    format_int,
    format_percent,
    format_percent_headline,
    format_report_dt,
    similarity_headline,
)
from app.services.report_sources import (
    AI_HL,
    SOURCE_BADGE,
    SOURCE_HL,
    SOURCE_TYPE_LABEL,
    SOURCE_TYPE_LABEL_PLURAL,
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

INK = "#111827"
MUTED = "#6B7280"
LABEL = "#9CA3AF"
LINE = "#E5E7EB"
SOFT = "#F3F4F6"
BLUE = "#2459C9"
WARN_BG = "#EFF6FF"
WARN_BORDER = "#BFDBFE"
AI_BAR = "#60A5FA"
CONTENT_W_MM = 174.0

_MONTHS_RU = (
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)

_PDF_FONTS_READY = False
_ASSETS = Path(__file__).resolve().parents[1] / "assets"
_LOGO = _ASSETS / "markly-pdf" / "markly-logo.png"
_ICONS = _ASSETS / "markly-pdf" / "icons-png"
_BADGES = _ASSETS / "markly-pdf" / "badges"


def _ensure_pdf_fonts() -> None:
    global _PDF_FONTS_READY
    if _PDF_FONTS_READY:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import registerFontFamily

    pdfmetrics.registerFont(TTFont("DejaVu", str(_ASSETS / "DejaVuSans.ttf")))
    bold = _ASSETS / "DejaVuSans-Bold.ttf"
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(bold if bold.exists() else _ASSETS / "DejaVuSans.ttf")))
    registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")
    _PDF_FONTS_READY = True


def _fmt_dt(dt: datetime) -> str:
    return format_report_dt(dt, "ru")


def _submission_id(check: Check) -> str:
    return f"MK-{str(check.id).replace('-', '')[:8].upper()}"


def _verify_short(check: Check) -> str:
    """Как в образце: markly.study/verify/624a2717 — короткий ID, не полный UUID."""
    host = (settings.FRONTEND_URL or "https://markly.study").rstrip("/")
    host = host.replace("https://", "").replace("http://", "") or "markly.study"
    short = str(check.id).replace("-", "")[:8].lower()
    version = int(getattr(check, "report_version", 1) or 1)
    return f"{host}/verify/{short}?v={version}"


def _updated_banner_flowables(check: Check, st, esc) -> list:
    """Плашка «Отчёт обновлён …» первой страницей (пусто для v1)."""
    from app.services.report_updates import updated_banner_text

    text = updated_banner_text(check)
    if not text:
        return []
    from reportlab.platypus import Paragraph, Spacer

    return [
        Spacer(1, 8),
        Paragraph(
            f'<font color="#1e3a8a">{esc(text)} · версия отчёта '
            f'v{int(getattr(check, "report_version", 1) or 1)}</font>',
            st["body"],
        ),
    ]


def _kind_title(kind: str) -> str:
    return {
        "ai": "Отчёт по ИИ",
        "flagged": "Отчёт по обходу",
    }.get(kind, "Отчёт о совпадениях")


def _badge_png(num: int, hex_color: str, size: int = 28) -> Path:
    """Цветной кружок с белым номером — как в образце у подсвеченных фрагментов."""
    _BADGES.mkdir(parents=True, exist_ok=True)
    path = _BADGES / f"n{num}-{hex_color}-{size}.png"
    if path.is_file():
        return path
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    rgb = tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    draw.ellipse((0, 0, size - 1, size - 1), fill=rgb + (255,))
    text = str(num)
    try:
        font = ImageFont.truetype(str(_ASSETS / "DejaVuSans-Bold.ttf"), 14 if num < 10 else 11)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2 - bbox[0], (size - th) / 2 - bbox[1] - 0.5), text, fill=(255, 255, 255, 255), font=font)
    img.save(path)
    return path


def _styles():
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT

    return {
        "title": ParagraphStyle(
            "r_title", fontName="DejaVu-Bold", fontSize=16, leading=20,
            textColor=HexColor(INK), spaceAfter=10, spaceBefore=0,
        ),
        "meta_label": ParagraphStyle(
            "r_ml", fontName="DejaVu", fontSize=7, leading=9,
            textColor=HexColor(LABEL), spaceAfter=0,
        ),
        "meta_value": ParagraphStyle(
            "r_mv", fontName="DejaVu", fontSize=9, leading=11,
            textColor=HexColor(INK), spaceAfter=0,
        ),
        "big_pct": ParagraphStyle(
            "r_big", fontName="DejaVu-Bold", fontSize=40, leading=44,
            textColor=HexColor(INK), spaceAfter=0,
        ),
        "big_label": ParagraphStyle(
            "r_bl", fontName="DejaVu", fontSize=13, leading=16,
            textColor=HexColor(INK), spaceAfter=0,
        ),
        "hint": ParagraphStyle(
            "r_hint", fontName="DejaVu", fontSize=8, leading=11,
            textColor=HexColor(MUTED), spaceAfter=6, spaceBefore=2,
        ),
        "h2": ParagraphStyle(
            "r_h2", fontName="DejaVu-Bold", fontSize=11, leading=14,
            textColor=HexColor(INK), spaceBefore=2, spaceAfter=8,
        ),
        "section": ParagraphStyle(
            "r_sec", fontName="DejaVu-Bold", fontSize=14, leading=18,
            textColor=HexColor(INK), spaceBefore=0, spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "r_body", fontName="DejaVu", fontSize=9, leading=12,
            textColor=HexColor(INK), spaceAfter=2, alignment=TA_LEFT,
        ),
        "body_text": ParagraphStyle(
            "r_bt", fontName="DejaVu", fontSize=9.5, leading=14.5,
            textColor=HexColor(INK), spaceAfter=7, alignment=TA_LEFT,
        ),
        "src_domain": ParagraphStyle(
            "r_sd", fontName="DejaVu-Bold", fontSize=9.5, leading=12,
            textColor=HexColor(INK),
        ),
        "src_meta": ParagraphStyle(
            "r_smeta", fontName="DejaVu", fontSize=8, leading=10,
            textColor=HexColor(MUTED),
        ),
        "src_pct": ParagraphStyle(
            "r_sp", fontName="DejaVu-Bold", fontSize=12, leading=14,
            textColor=HexColor(INK), alignment=TA_RIGHT,
        ),
        "warn_title": ParagraphStyle(
            "r_wt", fontName="DejaVu-Bold", fontSize=10, leading=13,
            textColor=HexColor(BLUE), spaceAfter=3,
        ),
        "warn_body": ParagraphStyle(
            "r_wb", fontName="DejaVu", fontSize=8.5, leading=12,
            textColor=HexColor("#1E3A5F"),
        ),
        "stat_big": ParagraphStyle(
            "r_sb", fontName="DejaVu-Bold", fontSize=15, leading=18,
            textColor=HexColor(INK),
        ),
        "stat_cap": ParagraphStyle(
            "r_sc", fontName="DejaVu", fontSize=7.5, leading=10,
            textColor=HexColor(MUTED),
        ),
        "sev": ParagraphStyle(
            "r_sev", fontName="DejaVu", fontSize=8, leading=10,
            textColor=HexColor("#B45309"), alignment=TA_RIGHT,
        ),
    }


class _MarklyDocTemplate:
    def __init__(self, buf, *, title: str, submission_id: str, kind: str, verify_path: str):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate

        self.submission_id = submission_id
        self.kind = kind
        self.verify_path = verify_path
        self._doc = BaseDocTemplate(
            buf, pagesize=A4,
            leftMargin=18 * mm, rightMargin=18 * mm,
            topMargin=22 * mm, bottomMargin=16 * mm,
            title=title, author="Markly",
        )
        frame = Frame(
            self._doc.leftMargin, self._doc.bottomMargin,
            self._doc.width, self._doc.height - 2 * mm, id="normal", showBoundary=0,
        )
        self._doc.addPageTemplates([PageTemplate(id="markly", frames=frame, onPage=self._on_page)])

    def _on_page(self, canvas, doc):
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm

        page = canvas.getPageNumber()
        w, h = A4
        if _LOGO.exists():
            canvas.drawImage(
                str(_LOGO), 18 * mm, h - 15 * mm,
                width=24 * mm, height=9.5 * mm,
                mask="auto", preserveAspectRatio=True, anchor="sw",
            )
        else:
            canvas.setFillColor(HexColor(INK))
            canvas.setFont("DejaVu-Bold", 12)
            canvas.drawString(18 * mm, h - 12 * mm, "Markly")

        canvas.setFillColor(HexColor(INK))
        canvas.setFont("DejaVu", 8.5)
        canvas.drawRightString(w - 18 * mm, h - 10 * mm, _kind_title(self.kind))
        canvas.setFillColor(HexColor(MUTED))
        canvas.setFont("DejaVu", 8)
        canvas.drawRightString(w - 18 * mm, h - 14.2 * mm, f"ID проверки {self.submission_id}")

        canvas.setStrokeColor(HexColor(LINE))
        canvas.setLineWidth(0.6)
        canvas.line(18 * mm, h - 17.5 * mm, w - 18 * mm, h - 17.5 * mm)

        canvas.line(18 * mm, 11 * mm, w - 18 * mm, 11 * mm)
        canvas.setFillColor(HexColor(MUTED))
        canvas.setFont("DejaVu", 7)
        left = f"Проверить подлинность отчёта: {self.verify_path}"
        canvas.drawString(18 * mm, 6.2 * mm, left)
        canvas.drawRightString(w - 18 * mm, 6.2 * mm, f"{self.submission_id}  ·  {page}")

    def build(self, story):
        self._doc.build(story)


def _icon(name: str, w: float = 10, h: float = 10):
    from reportlab.platypus import Image, Spacer
    path = _ICONS / f"{name}.png"
    if path.exists():
        return Image(str(path), width=w, height=h)
    return Spacer(w, h)


def _meta_grid(check: Check, full_text: Optional[str], st, esc):
    from reportlab.platypus import Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.units import mm

    words = check.word_count or (len((full_text or "").split()) if full_text else 0)
    chars = len(full_text) if full_text else 0
    pages = estimate_pages(chars)
    checked = _fmt_dt(check.completed_at or check.created_at)
    col_w = CONTENT_W_MM / 4

    cells = [
        ("Студент", check.student_name or "—"),
        ("Группа", check.group_name or "—"),
        ("Файл", check.filename or "—"),
        ("Проверено", checked),
        ("ID студента", check.student_id or "—"),
        ("Страниц", f"{pages}"),
        ("Слов", f"{words:,}".replace(",", " ")),
        ("Символов", f"{chars:,}".replace(",", " ") if chars else "—"),
    ]

    def _cell(lab: str, val: str):
        t = Table([
            [Paragraph(esc(lab), st["meta_label"])],
            [Paragraph(esc(val), st["meta_value"])],
        ], colWidths=[(col_w - 2) * mm])
        t.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    row1 = [_cell(*c) for c in cells[:4]]
    row2 = [_cell(*c) for c in cells[4:]]
    widths = [col_w * mm] * 4

    def _row(blocks):
        tbl = Table([blocks], colWidths=widths)
        tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        return tbl

    return [_row(row1), Spacer(1, 6), _row(row2)]


def _color_bar(rows, width_mm: float = CONTENT_W_MM):
    from reportlab.platypus import Table, TableStyle, Spacer, Flowable
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm

    if not rows:
        return Spacer(1, 8)

    class Bar(Flowable):
        def __init__(self):
            Flowable.__init__(self)
            self.width = width_mm * mm
            self.height = 7

        def draw(self):
            total = sum(r.share_percent for r in rows) or 1
            x = 0.0
            for r in rows:
                w = max(1.5, self.width * r.share_percent / total)
                self.canv.setFillColor(HexColor(f"#{r.badge}"))
                self.canv.rect(x, 0, w, self.height, fill=1, stroke=0)
                x += w

    return Bar()


def _badge_flowable(num: int, hex_color: str, size: float = 13):
    from reportlab.platypus import Flowable
    from reportlab.lib.colors import HexColor, white

    class Badge(Flowable):
        def __init__(self):
            Flowable.__init__(self)
            self.width = size
            self.height = size

        def draw(self):
            r = size / 2
            self.canv.setFillColor(HexColor(f"#{hex_color}"))
            self.canv.circle(r, r * 0.15 + r * 0.7, r * 0.92, fill=1, stroke=0)
            # vertically center in flowable box
            self.canv.setFillColor(HexColor(f"#{hex_color}"))
            self.canv.circle(r, r, r, fill=1, stroke=0)
            self.canv.setFillColor(white)
            self.canv.setFont("DejaVu-Bold", 7 if num < 10 else 5.5)
            self.canv.drawCentredString(r, r - 2.5, str(num))

    return Badge()


def _flag_status(flags: list[FlagOut], flag_type: str) -> tuple[str, str | None]:
    for f in flags:
        if f.type == flag_type:
            sev = {"high": "высокий риск", "medium": "средний риск", "low": "низкий риск"}.get(
                f.severity, f.severity
            )
            return str(f.count), sev
    return "нет", None


def _plagiarism_page1(check, matches, flags, full_text, st, esc) -> list:
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm

    rows = build_source_rows(full_text or "", matches)
    types = type_breakdown(rows)
    sim, sources_count = similarity_headline(
        check, filtered_matches=matches, full_text=full_text
    )
    sim_txt = format_percent_headline(sim, "ru")

    items: list = []
    title = check.work_title or check.filename or "Документ"
    items.append(Paragraph(esc(title), st["title"]))
    items.extend(_updated_banner_flowables(check, st, esc))
    items.extend(_meta_grid(check, full_text, st, esc))
    items.append(Spacer(1, 16))

    pct_tbl = Table([[
        Paragraph(f"{sim_txt}%", st["big_pct"]),
        Paragraph("совпадений", st["big_label"]),
    ]], colWidths=[32 * mm, 100 * mm])
    pct_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("BOTTOMPADDING", (1, 0), (1, 0), 8),
    ]))
    items.append(pct_tbl)
    if sources_count:
        items.append(Paragraph(f"{sources_count} источников", st["hint"]))
    items.append(Paragraph(
        "Такая часть работы совпадает с другими текстами, повторы засчитаны один раз",
        st["hint"],
    ))
    items.append(Spacer(1, 4))
    items.append(_color_bar(rows))
    items.append(Spacer(1, 14))

    note = getattr(check, "web_search_note", None)
    if note:
        items.append(Paragraph(esc(str(note)), st["hint"]))
        items.append(Spacer(1, 8))

    web_failed = (getattr(check, "web_search_status", None) or "") in (
        "unavailable", "quota", "disabled", "skipped",
    )
    left_bits = []
    for key, icon in [
        (SOURCE_TYPE_WEB, "global"),
        (SOURCE_TYPE_PUB, "notebook-bookmark"),
        (SOURCE_TYPE_REPO, "square-academic-cap-2"),
    ]:
        pct = int(round(types.get(key, 0)))
        pct_txt = "н/в" if (key == SOURCE_TYPE_WEB and web_failed and pct == 0) else f"{pct}%"
        left_bits.append([
            _icon(icon, 11, 11),
            Paragraph(esc(SOURCE_TYPE_LABEL_PLURAL[key]), st["body"]),
            Paragraph(pct_txt, st["body"]),
        ])
    left = Table(left_bits, colWidths=[6 * mm, 52 * mm, 14 * mm])
    left.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    flag_defs = [
        ("quote_abuse", "chat-square-quote", "Цитаты в кавычках"),
        ("homoglyph", "text-square", "Подмена букв"),
        ("hidden_text", "eye-closed", "Скрытый текст"),
    ]
    right_bits = []
    for ftype, icon, label in flag_defs:
        val, sev = _flag_status(flags, ftype)
        if sev and val != "нет":
            right_val = Paragraph(
                f'<font color="#B45309">{esc(sev)}</font>&nbsp;&nbsp;<b>{esc(val)}</b>',
                st["body"],
            )
        else:
            right_val = Paragraph(esc(val), st["body"])
        right_bits.append([
            _icon(icon, 11, 11),
            Paragraph(esc(label), st["body"]),
            right_val,
        ])
    right = Table(right_bits, colWidths=[6 * mm, 46 * mm, 36 * mm])
    right.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
    ]))

    heads = Table([[
        Paragraph("По типу источника", st["h2"]),
        Paragraph("Признаки обхода", st["h2"]),
    ]], colWidths=[78 * mm, 96 * mm])
    heads.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    split = Table([[left, right]], colWidths=[78 * mm, 96 * mm])
    split.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    items.append(heads)
    items.append(split)
    items.append(Spacer(1, 14))

    items.append(Paragraph("Источники · процент — доля текста работы", st["h2"]))
    for r in rows:
        domain_html = esc(r.domain)
        if r.url:
            domain_html = f'<link href="{esc(r.url)}"><u>{domain_html}</u></link>'
        type_label = SOURCE_TYPE_LABEL.get(r.source_type, r.source_type)
        icon_name = {
            SOURCE_TYPE_WEB: "global",
            SOURCE_TYPE_PUB: "notebook-bookmark",
            SOURCE_TYPE_REPO: "square-academic-cap-2",
        }.get(r.source_type, "global")

        meta_row = Table([[
            _icon(icon_name, 9, 9),
            Paragraph(f'{esc(type_label)}&nbsp;&nbsp;{esc(r.title)[:78]}', st["src_meta"]),
        ]], colWidths=[5 * mm, 128 * mm])
        meta_row.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        text_col = Table([
            [Paragraph(domain_html, st["src_domain"])],
            [meta_row],
        ], colWidths=[135 * mm])
        text_col.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))

        row_tbl = Table([[
            _badge_flowable(r.num, r.badge, 14),
            text_col,
            Paragraph(f"{int(r.share_percent)}%", st["src_pct"]),
        ]], colWidths=[8 * mm, 142 * mm, 18 * mm])
        row_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 1),
            ("RIGHTPADDING", (0, 0), (-1, -1), 1),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, HexColor(LINE)),
        ]))
        items.append(row_tbl)

    if not rows:
        items.append(Paragraph("Совпадений не найдено.", st["body"]))

    return items


def _ai_page1(check, mt_segments, full_text, st, esc, ai_span_ranges) -> list:
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle, Flowable
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm

    items: list = []
    title = check.work_title or check.filename or "Документ"
    items.append(Paragraph(esc(title), st["title"]))
    items.extend(_updated_banner_flowables(check, st, esc))
    items.extend(_meta_grid(check, full_text, st, esc))
    items.append(Spacer(1, 16))

    from app.services.ai_model import detector_version_for_display

    ai_pct = float(check.ai_percent) if check.ai_percent is not None else 0.0
    ai_pct_txt = format_percent_headline(ai_pct, "ru")
    stored_ver = getattr(check, "ai_model_version", None) or ""
    ver = detector_version_for_display(stored_ver)
    heuristic = stored_ver.startswith("heuristic")
    experimental = (not heuristic) and (
        "experimental" in stored_ver.lower() or (getattr(check, "language", None) or "") in ("uz-Cyrl", "en")
    )
    if heuristic:
        pct_tbl = Table([[
            Paragraph("—", st["big_pct"]),
            Paragraph("упрощённая оценка", st["big_label"]),
        ]], colWidths=[32 * mm, 120 * mm])
    elif experimental:
        pct_tbl = Table([[
            Paragraph("—", st["big_pct"]),
            Paragraph("экспериментальная оценка", st["big_label"]),
        ]], colWidths=[32 * mm, 120 * mm])
    else:
        pct_tbl = Table([[
            Paragraph(f"{ai_pct_txt}%", st["big_pct"]),
            Paragraph("похоже на текст ИИ", st["big_label"]),
        ]], colWidths=[32 * mm, 120 * mm])
    pct_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("BOTTOMPADDING", (1, 0), (1, 0), 8),
    ]))
    items.append(pct_tbl)
    if heuristic:
        items.append(Paragraph(
            "Эвристика — процент ИИ не является основным результатом для комиссии.",
            st["hint"],
        ))
    elif experimental:
        items.append(Paragraph(
            "Для языка нет замера FPR≤1% на человеческих текстах. "
            "Крупный процент ИИ не является основным результатом"
            + (f" (служебная оценка модели: {ai_pct_txt}%)." if check.ai_percent is not None else "."),
            st["hint"],
        ))
    else:
        items.append(Paragraph(
            f"Детектор: {ver}. Доля текста, отмеченного как похожий на ИИ (по подсветке). "
            "Это не доказательство авторства.",
            st["hint"],
        ))
    items.append(Spacer(1, 4))

    if not heuristic and not experimental:
        class AiBar(Flowable):
            def __init__(self, pct: float):
                Flowable.__init__(self)
                self.pct = max(0.0, min(100.0, pct))
                self.width = CONTENT_W_MM * mm
                self.height = 7

            def draw(self):
                self.canv.setFillColor(HexColor(SOFT))
                self.canv.roundRect(0, 0, self.width, self.height, 2, fill=1, stroke=0)
                fill_w = self.width * self.pct / 100.0
                if fill_w > 0.5:
                    self.canv.setFillColor(HexColor(AI_BAR))
                    self.canv.roundRect(0, 0, fill_w, self.height, 2, fill=1, stroke=0)

        items.append(AiBar(ai_pct))
        items.append(Spacer(1, 14))
    else:
        items.append(Spacer(1, 14))

    spans = list(ai_span_ranges or [])
    ai_words, total_words = count_ai_words(full_text or "", spans)
    ai_paras_n, total_paras = count_ai_paragraphs(full_text or "", spans)
    n_fmt, total_fmt = format_int(ai_words, "ru"), format_int(total_words, "ru")
    ai_cap = f"{ai_pct_txt}% текста · {n_fmt} из {total_fmt} слов"
    ai_detail = f"{format_int(ai_paras_n, 'ru')} из {format_int(total_paras, 'ru')} абзацев"

    sty = check.stylometry_score
    sty_txt = format_percent(sty, "ru", digits=2) if sty is not None else "—"
    sty_cap = "стилометрия: отличие от прошлых работ студента" if sty is not None else "стилометрия"

    if check.mt_flag:
        mt_txt = "да"
        mt_cap = "перевод через онлайн-переводчик" + (
            f" · {format_percent_headline(check.mt_percent, 'ru')}%"
            if check.mt_percent is not None else ""
        )
    else:
        mt_txt = "нет"
        mt_cap = "перевода через онлайн-переводчик"

    def _stat_box(big: str, cap: str):
        t = Table([
            [Paragraph(esc(big), st["stat_big"])],
            [Paragraph(esc(cap), st["stat_cap"])],
        ], colWidths=[52 * mm])
        t.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.7, HexColor(LINE)),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (0, 0), 10),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
            ("BACKGROUND", (0, 0), (-1, -1), HexColor("#FFFFFF")),
        ]))
        return t

    stats = Table([[
        _stat_box(f"{n_fmt} из {total_fmt} слов", f"{ai_cap}\n{ai_detail}"),
        _stat_box(sty_txt, sty_cap),
        _stat_box(mt_txt, mt_cap),
    ]], colWidths=[58 * mm, 58 * mm, 58 * mm])
    stats.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    items.append(stats)
    items.append(Spacer(1, 16))

    warn = Table([
        [Paragraph("Нужна проверка учителем", st["warn_title"])],
        [Paragraph(
            "Оценка ИИ вероятностная и может ошибаться, особенно на коротких и шаблонных текстах. "
            "Не используйте её как единственное основание для решения о работе студента.",
            st["warn_body"],
        )],
    ], colWidths=[CONTENT_W_MM * mm])
    warn.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), HexColor(WARN_BG)),
        ("BOX", (0, 0), (-1, -1), 0.6, HexColor(WARN_BORDER)),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (0, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
    ]))
    items.append(warn)
    return items


def _expand_spans_to_paragraphs(text: str, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """В образце ИИ подсвечены целые абзацы, а не отдельные предложения."""
    if not text or not spans:
        return []
    paras: list[tuple[int, int]] = []
    start = 0
    while start <= len(text):
        nl = text.find("\n", start)
        end = len(text) if nl < 0 else nl
        if end > start and text[start:end].strip():
            paras.append((start, end))
        if nl < 0:
            break
        start = nl + 1
    hit: list[tuple[int, int]] = []
    for ps, pe in paras:
        if any(not (e <= ps or s >= pe) for s, e in spans):
            hit.append((ps, pe))
    return hit


def _highlighted_body(full_text, spans, segmentize_fn, st, esc, *, prefix_nums: bool) -> list:
    """Текст с подсветкой; у совпадений — кружок с номером источника."""
    from reportlab.platypus import Paragraph, Spacer

    if not full_text:
        return []
    items = [
        Paragraph("Текст работы", st["section"]),
        Paragraph(
            "Номер у фрагмента — источник из списка на первой странице, цвет подсветки — цвет источника. "
            "Цитаты в кавычках и список литературы не исключались"
            if prefix_nums else
            "Голубым подсвечены абзацы, которые по стилю похожи на текст ИИ",
            st["hint"],
        ),
        Spacer(1, 4),
    ]

    para_markups: list[str] = [""]
    for seg in segmentize_fn(full_text, spans):
        seg_text = seg[0]
        color = seg[1] if len(seg) > 1 else None
        src_num = seg[2] if len(seg) > 2 else None
        parts = seg_text.split("\n")
        for i, part in enumerate(parts):
            if i > 0:
                para_markups.append("")
            piece = esc(part)
            if color and part:
                prefix = ""
                if prefix_nums and src_num and i == 0:
                    badge = SOURCE_BADGE[(int(src_num) - 1) % len(SOURCE_BADGE)]
                    img = _badge_png(int(src_num), badge, 26)
                    prefix = f'<img src="{img}" width="11" height="11" valign="middle"/>&nbsp;'
                piece = f'{prefix}<font backColor="#{color}">{piece}</font>'
            para_markups[-1] += piece

    for mk in para_markups:
        if mk.strip():
            items.append(Paragraph(mk, st["body_text"]))
        else:
            items.append(Spacer(1, 5))
    return items


def render_pdf_report(
    check: Check,
    flags: list[FlagOut],
    matches: list[MatchOut],
    mt_segments: list[MTSegmentOut],
    full_text: Optional[str],
    kind: str,
    *,
    highlight_spans_fn=None,
    segmentize_fn=None,
) -> bytes:
    from reportlab.platypus import PageBreak

    _ensure_pdf_fonts()
    st = _styles()
    esc = sx.escape
    sid = _submission_id(check)
    verify = _verify_short(check)

    # сегментация: локальная, без зависимости от checks.py
    def _segmentize(text: str, spans: list[tuple]):
        ordered = sorted(spans, key=lambda x: x[0])
        segs: list[tuple[str, str | None, int | None]] = []
        pos = 0
        for span in ordered:
            start, end, color = span[0], span[1], span[2]
            num = span[4] if len(span) > 4 else None
            if start < pos or start >= len(text):
                continue
            if start > pos:
                segs.append((text[pos:start], None, None))
            segs.append((text[start:min(end, len(text))], color, num))
            pos = min(end, len(text))
        if pos < len(text):
            segs.append((text[pos:], None, None))
        return segs

    seg_fn = segmentize_fn or _segmentize

    story: list = []
    if kind == "ai":
        from app.services.ai_detector import ai_spans
        ai_ranges = (
            ai_spans(full_text, check.language or "unknown", check_id=check.id)
            if full_text else []
        )
        story.extend(_ai_page1(check, mt_segments, full_text, st, esc, ai_ranges))
        if full_text:
            story.append(PageBreak())
            para_ranges = _expand_spans_to_paragraphs(full_text, ai_ranges)
            spans = [(s, e, AI_HL, "Похоже на ИИ", None) for s, e in para_ranges]
            story.extend(_highlighted_body(
                full_text, spans, seg_fn, st, esc, prefix_nums=False,
            ))
    elif kind == "flagged":
        from reportlab.platypus import Paragraph, Spacer
        story.append(Paragraph(esc(check.work_title or check.filename or "Документ"), st["title"]))
        story.extend(_meta_grid(check, full_text, st, esc))
        story.append(Spacer(1, 12))
        fp = getattr(check, "flagged_percent", None)
        if fp is None and flags and full_text:
            from app.services.flagged import FlagResult, flagged_coverage_percent
            tmp = [
                FlagResult(type=f.type, severity=f.severity, count=f.count, details=f.details or {})
                for f in flags
            ]
            fp = flagged_coverage_percent(full_text, tmp)
        fp = float(fp or 0.0)
        story.append(Paragraph(f"{format_percent_headline(fp, 'ru')}%", st["big_pct"]))
        story.append(Paragraph(
            f"доля текста с признаками обхода · {len(flags)} сигналов",
            st["big_label"],
        ))
        labels = {
            "homoglyph": "Подмена букв",
            "invisible_char": "Невидимые символы",
            "hidden_text": "Скрытый текст",
            "spaced_text": "Разрядка",
            "quote_abuse": "Цитаты в кавычках",
        }
        for f in flags:
            story.append(Paragraph(
                f"• {esc(labels.get(f.type, f.type))} — {esc(f.severity)} · {f.count}",
                st["body"],
            ))
        if not flags:
            story.append(Paragraph("Подозрительных приёмов не найдено.", st["body"]))
    else:
        story.extend(_plagiarism_page1(check, matches, flags, full_text, st, esc))
        if full_text:
            story.append(PageBreak())
            if highlight_spans_fn:
                spans, _ = highlight_spans_fn("plagiarism", check, matches, full_text)
            else:
                spans = exclusive_highlight_spans(full_text, matches)
            story.extend(_highlighted_body(
                full_text, spans, seg_fn, st, esc, prefix_nums=True,
            ))

    buf = io.BytesIO()
    doc = _MarklyDocTemplate(
        buf,
        title=f"Markly — {_kind_title(kind)}",
        submission_id=sid,
        kind=kind,
        verify_path=verify,
    )
    doc.build(story)
    buf.seek(0)
    return buf.getvalue()
