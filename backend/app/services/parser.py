"""
Парсинг DOCX и PDF файлов.

Извлекает:
- raw_text: исходный текст (до нормализации)
- position_map: карта позиций параграфов/страниц для подсветки
- hidden_paragraphs: скрытый текст в DOCX (w:vanish, белый цвет, размер ≤ 2pt)
- footnotes_text: текст сносок/концевых сносок (python-docx их не отдаёт — читаем XML)
- page_count: число страниц (PDF)
- ocr_used: был ли задействован OCR (Tesseract, опционально)
"""
from __future__ import annotations

import os
import re
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_REL_TAG = re.compile(r"<Relationship\b[^>]*/>", re.IGNORECASE)
_REL_ATTR = re.compile(r'\b(Target|TargetMode)="([^"]*)"')


@dataclass
class ParseResult:
    raw_text: str
    position_map: list[dict]
    file_type: str
    page_count: int | None = None
    hidden_paragraphs: list[str] = field(default_factory=list)
    footnotes_text: str = ""
    ocr_used: bool = False


def _docx_notes_text(path: str) -> str:
    """Читает word/footnotes.xml и word/endnotes.xml — python-docx их пропускает."""
    parts: list[str] = []
    try:
        with zipfile.ZipFile(path) as zf:
            for name in ("word/footnotes.xml", "word/endnotes.xml"):
                try:
                    root = ET.fromstring(zf.read(name))
                except KeyError:
                    continue
                for note in root:
                    tag = note.tag.rsplit("}", 1)[-1]
                    if tag not in ("footnote", "endnote"):
                        continue
                    ntype = note.attrib.get(f"{{{_W_NS}}}type", "")
                    if ntype in ("separator", "continuationSeparator", "continuationNotice"):
                        continue
                    # Между runs часто нет пробела → «2030По»; вставляем пробел между w:t
                    chunks: list[str] = []
                    for t_el in note.iter(f"{{{_W_NS}}}t"):
                        if t_el.text:
                            chunks.append(t_el.text)
                    text = " ".join(chunks).strip()
                    text = " ".join(text.split())
                    if text:
                        parts.append(text)
    except (OSError, zipfile.BadZipFile, ET.ParseError):
        return ""
    return "\n".join(parts)


def _rels_base(rels_name: str) -> str:
    if "/_rels/" in rels_name:
        return rels_name.split("/_rels/", 1)[0]
    return ""


def _resolve_part(base: str, target: str) -> str:
    target = unquote(target.split("?", 1)[0]).replace("\\", "/")
    raw = target.lstrip("/") if target.startswith("/") else (f"{base}/{target}" if base else target)
    parts: list[str] = []
    for piece in raw.split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            if parts:
                parts.pop()
            continue
        parts.append(piece)
    return "/".join(parts)


def _drop_missing_relationships(rels_xml: bytes, base: str, names: set[str]) -> bytes | None:
    text = rels_xml.decode("utf-8")
    changed = False

    def keep(match: re.Match[str]) -> str:
        nonlocal changed
        tag = match.group(0)
        attrs = {key: value for key, value in _REL_ATTR.findall(tag)}
        if attrs.get("TargetMode") == "External":
            return tag
        target = attrs.get("Target") or ""
        if target.startswith(("#", "http://", "https://", "mailto:", "file:")):
            return tag
        if _resolve_part(base, target) in names:
            return tag
        changed = True
        return ""

    repaired = _REL_TAG.sub(keep, text)
    if not changed:
        return None
    return repaired.encode("utf-8")


def _repair_docx(path: str) -> str | None:
    """Копия DOCX без связей на отсутствующие части. None — чинить нечего."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            replacements: dict[str, bytes] = {}
            for name in names:
                if not name.endswith(".rels"):
                    continue
                repaired = _drop_missing_relationships(zf.read(name), _rels_base(name), names)
                if repaired is not None:
                    replacements[name] = repaired
            if not replacements:
                return None
            fd, tmp_path = tempfile.mkstemp(suffix=".docx")
            os.close(fd)
            try:
                with zipfile.ZipFile(tmp_path, "w") as out:
                    for info in zf.infolist():
                        data = replacements.get(info.filename, zf.read(info.filename))
                        out.writestr(info, data)
            except Exception:
                os.unlink(tmp_path)
                raise
            return tmp_path
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError):
        return None


@contextmanager
def open_docx(path: str):
    from docx import Document

    repaired = _repair_docx(path)
    try:
        yield Document(repaired or path)
    finally:
        if repaired:
            os.unlink(repaired)


def _parse_docx(path: str) -> ParseResult:
    with open_docx(path) as doc:
        return _parse_docx_document(doc, path)


def _parse_docx_document(doc, path: str) -> ParseResult:
    from docx.oxml.ns import qn

    paragraphs: list[str] = []
    hidden_paras: list[str] = []
    position_map: list[dict] = []
    char_offset = 0

    for i, para in enumerate(doc.paragraphs):
        visible_parts: list[str] = []
        hidden_parts: list[str] = []

        for run in para.runs:
            rpr = run._r.find(qn("w:rPr"))
            is_run_hidden = False

            if rpr is not None:
                # w:vanish — hidden attribute
                if rpr.find(qn("w:vanish")) is not None:
                    is_run_hidden = True

                # White text colour
                color_el = rpr.find(qn("w:color"))
                if color_el is not None:
                    val = color_el.get(qn("w:val"), "").upper().replace(" ", "")
                    if val in ("FFFFFF",):
                        is_run_hidden = True

                # Font size ≤ 2pt (sz value is in half-points, so ≤ 4)
                sz_el = rpr.find(qn("w:sz"))
                if sz_el is not None:
                    try:
                        if int(sz_el.get(qn("w:val"), "24")) <= 4:
                            is_run_hidden = True
                    except ValueError:
                        pass

            if is_run_hidden:
                hidden_parts.append(run.text)
            else:
                visible_parts.append(run.text)

        para_text = "".join(visible_parts)
        hidden_text = "".join(hidden_parts)

        if hidden_text.strip():
            hidden_paras.append(hidden_text.strip())

        if para_text:
            start = char_offset
            end = char_offset + len(para_text)
            position_map.append(
                {"para_idx": i, "start": start, "end": end, "preview": para_text[:80]}
            )
            paragraphs.append(para_text)
            char_offset = end + 1

    raw_text = "\n".join(paragraphs)
    footnotes_text = _docx_notes_text(path)
    # Сноски нужны веб-поиску (прямые URL) и попадают в normalized_text через raw_text.
    if footnotes_text:
        raw_text = f"{raw_text}\n\n{footnotes_text}"
    return ParseResult(
        raw_text=raw_text,
        position_map=position_map,
        file_type="docx",
        hidden_paragraphs=hidden_paras,
        footnotes_text=footnotes_text,
    )


_OCR_LANG = "uzb+uzb_cyrl+rus+eng"


def _ocr_pdf_page(path: str, page_index: int) -> str | None:
    """Рендер страницы PDF → Tesseract (uz/ru). None если OCR недоступен."""
    try:
        import pypdfium2 as pdfium
        import pytesseract
        from PIL import Image
    except ImportError:
        return None
    try:
        doc = pdfium.PdfDocument(path)
        page = doc[page_index]
        bitmap = page.render(scale=2)
        pil = bitmap.to_pil()
        if not isinstance(pil, Image.Image):
            pil = Image.fromarray(pil)
        text = pytesseract.image_to_string(pil, lang=_OCR_LANG) or ""
        return text.strip() or None
    except Exception:
        return None


def _parse_pdf(path: str) -> ParseResult:
    from pypdf import PdfReader

    from app.services.text_structure import merge_pdf_lines, strip_repeating_headers

    reader = PdfReader(path)
    pages: list[str] = []
    ocr_used = False

    for page_num, page in enumerate(reader.pages):
        text = page.extract_text() or ""

        # Мало текста — вероятно скан → OCR (uz-Latn / uz-Cyrl / ru)
        if len(text.strip()) < 50:
            ocr_text = _ocr_pdf_page(path, page_num)
            if ocr_text:
                text = ocr_text
                ocr_used = True

        if text.strip():
            pages.append(text)

    cleaned_pages = strip_repeating_headers(pages)
    # Доп. вычищение номеров страниц меняет текст для ИИ — только под флагом (калибровка).
    from app.config import settings

    if settings.AI_PDF_STRUCTURE:
        from app.services.text_structure import strip_page_number_lines

        cleaned_pages = strip_page_number_lines(cleaned_pages)
    # Абзацы: сначала по страницам (сохраняем разрыв страницы как \n\n), потом склейка строк
    merged_pages = [merge_pdf_lines(p) for p in cleaned_pages]
    raw_text = "\n\n".join(p for p in merged_pages if p.strip())

    position_map: list[dict] = []
    char_offset = 0
    for page_num, text in enumerate(merged_pages):
        if not text.strip():
            continue
        start = char_offset
        end = char_offset + len(text)
        position_map.append(
            {"page": page_num + 1, "start": start, "end": end, "preview": text[:80]}
        )
        char_offset = end + 2  # \n\n между страницами

    return ParseResult(
        raw_text=raw_text,
        position_map=position_map,
        file_type="pdf",
        page_count=len(reader.pages),
        ocr_used=ocr_used,
    )


def _parse_txt(path: str) -> ParseResult:
    """Парсинг обычного текстового файла (вставка текста пользователем)."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    paragraphs = [p.strip() for p in text.splitlines() if p.strip()]
    position_map: list[dict] = []
    char_offset = 0
    for i, para in enumerate(paragraphs):
        position_map.append(
            {"para_idx": i, "start": char_offset, "end": char_offset + len(para), "preview": para[:80]}
        )
        char_offset += len(para) + 1
    return ParseResult(
        raw_text="\n".join(paragraphs),
        position_map=position_map,
        file_type="txt",
    )


def parse_file(path: str, filename: str) -> ParseResult:
    """Определяет тип файла и вызывает нужный парсер."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".docx":
        return _parse_docx(path)
    elif suffix == ".pdf":
        return _parse_pdf(path)
    elif suffix == ".txt":
        return _parse_txt(path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}. Supported: .docx, .pdf, .txt")
