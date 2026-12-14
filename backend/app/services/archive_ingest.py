"""
Загрузка ZIP-архива студенческих работ в корпус организации.

Поток:
  1. API сохраняет ZIP (+ CSV) на диск, создаёт ArchiveBatch, enqueue в Redis
  2. worker вызывает process_archive_batch(batch_id)
  3. Для каждого .docx/.pdf/.txt: parse → normalize → content_hash →
     dedupe по (org_id, hash) → CorpusDocument + shingles + Qdrant
"""
from __future__ import annotations

import csv
import hashlib
import io
import logging
import re
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.archive_batch import ArchiveBatch
from app.models.corpus import CorpusDocument
from app.services.corpus import archive_display_title, index_document
from app.services.language import detect_language
from app.services.normalizer import normalize_text
from app.services.parser import parse_file

logger = logging.getLogger(__name__)

ALLOWED_SUFFIXES = {".docx", ".pdf", ".txt"}
MAX_ERRORS_STORED = 500


@dataclass
class CsvMeta:
    student_name: Optional[str] = None
    group_name: Optional[str] = None
    year: Optional[int] = None
    work_type: Optional[str] = None
    title: Optional[str] = None


_HEADER_MAP = {
    "filename": "filename",
    "file": "filename",
    "файл": "filename",
    "path": "filename",
    "student": "student_name",
    "student_name": "student_name",
    "студент": "student_name",
    "fio": "student_name",
    "group": "group_name",
    "group_name": "group_name",
    "группа": "group_name",
    "year": "year",
    "год": "year",
    "type": "work_type",
    "work_type": "work_type",
    "тип": "work_type",
    "title": "title",
    "работа": "title",
    "work_title": "title",
}


def _norm_header(h: str) -> str:
    return re.sub(r"\s+", "_", h.strip().lower())


def parse_metadata_csv(path: str | Path) -> dict[str, CsvMeta]:
    """filename (basename) → meta. Пустой dict если файла нет/битый."""
    p = Path(path)
    if not p.is_file():
        return {}
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            text = None
    if text is None:
        return {}

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {}
    colmap: dict[str, str] = {}
    for h in reader.fieldnames:
        key = _HEADER_MAP.get(_norm_header(h or ""))
        if key:
            colmap[h] = key

    out: dict[str, CsvMeta] = {}
    for row in reader:
        mapped = {colmap[k]: (v or "").strip() for k, v in row.items() if k in colmap}
        fn = mapped.get("filename") or ""
        if not fn:
            continue
        base = Path(fn).name.lower()
        year_val: Optional[int] = None
        if mapped.get("year"):
            try:
                year_val = int(re.sub(r"\D", "", mapped["year"])[:4] or "0") or None
            except ValueError:
                year_val = None
        out[base] = CsvMeta(
            student_name=mapped.get("student_name") or None,
            group_name=mapped.get("group_name") or None,
            year=year_val,
            work_type=mapped.get("work_type") or None,
            title=mapped.get("title") or None,
        )
    return out


def archive_url(org_id: uuid.UUID, doc_id: uuid.UUID) -> str:
    return f"archive://{org_id}/{doc_id}"


def parse_archive_url(source_url: str) -> tuple[str, str] | None:
    m = re.match(r"^archive://([^/]+)/(.+)$", source_url or "")
    if not m:
        return None
    return m.group(1), m.group(2)


def list_zip_members(zip_path: str | Path) -> list[str]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("__MACOSX/") or "/." in f"/{name}":
                continue
            suf = Path(name).suffix.lower()
            if suf in ALLOWED_SUFFIXES:
                names.append(name)
        return names


async def process_archive_batch(batch_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        batch = (
            await db.execute(select(ArchiveBatch).where(ArchiveBatch.id == batch_id))
        ).scalar_one_or_none()
        if not batch:
            logger.error("Archive batch %s not found", batch_id)
            return
        if batch.status == "done":
            return

        first_run = batch.status == "pending"
        batch.status = "processing"
        batch.started_at = batch.started_at or datetime.now(timezone.utc)
        if first_run:
            batch.errors = []
            batch.error_count = 0
            batch.processed_files = 0
            batch.skipped_duplicates = 0
        await db.commit()

        zip_path = Path(batch.zip_path)
        if not zip_path.is_file():
            batch.status = "failed"
            batch.error_message = "ZIP file missing on disk"
            batch.completed_at = datetime.now(timezone.utc)
            await db.commit()
            return

        meta_map = parse_metadata_csv(batch.csv_path) if batch.csv_path else {}

        try:
            members = list_zip_members(zip_path)
        except zipfile.BadZipFile as exc:
            batch.status = "failed"
            batch.error_message = f"Invalid ZIP: {exc}"
            batch.completed_at = datetime.now(timezone.utc)
            await db.commit()
            return

        batch.total_files = len(members)
        await db.commit()

        extract_root = zip_path.parent / "extract"
        extract_root.mkdir(parents=True, exist_ok=True)
        errors: list[dict[str, Any]] = list(batch.errors or [])

        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for member in members:
                    try:
                        result = await _ingest_one(
                            db,
                            zf=zf,
                            member=member,
                            extract_root=extract_root,
                            org_id=batch.org_id,
                            batch_id=batch.id,
                            meta_map=meta_map,
                        )
                        if result == "duplicate":
                            batch.skipped_duplicates += 1
                        elif result == "ok":
                            batch.processed_files += 1
                    except Exception as exc:  # noqa: BLE001
                        logger.exception("Archive file failed: %s", member)
                        batch.error_count += 1
                        if len(errors) < MAX_ERRORS_STORED:
                            errors.append({"file": member, "error": str(exc)[:500]})
                        batch.errors = errors
                    # progress flush every file
                    await db.commit()
        except Exception as exc:  # noqa: BLE001
            batch.status = "failed"
            batch.error_message = str(exc)[:1000]
            batch.completed_at = datetime.now(timezone.utc)
            batch.errors = errors
            await db.commit()
            return

        batch.status = "done"
        batch.errors = errors
        batch.completed_at = datetime.now(timezone.utc)
        await db.commit()
        logger.info(
            "Archive batch %s done: ok=%d dup=%d err=%d",
            batch_id,
            batch.processed_files,
            batch.skipped_duplicates,
            batch.error_count,
        )


async def _ingest_one(
    db,
    *,
    zf: zipfile.ZipFile,
    member: str,
    extract_root: Path,
    org_id: uuid.UUID,
    batch_id: uuid.UUID,
    meta_map: dict[str, CsvMeta],
) -> str:
    base = Path(member).name
    meta = meta_map.get(base.lower()) or meta_map.get(member.lower()) or CsvMeta()

    # extract safely (no zip-slip)
    target = (extract_root / base).resolve()
    if not str(target).startswith(str(extract_root.resolve())):
        raise ValueError("Unsafe path in ZIP")
    with zf.open(member) as src, open(target, "wb") as dst:
        while True:
            chunk = src.read(1024 * 1024)
            if not chunk:
                break
            dst.write(chunk)

    parsed = parse_file(str(target), base)
    if not (parsed.raw_text or "").strip():
        raise ValueError("Empty text after parse")
    normalized = normalize_text(parsed.raw_text)
    content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    existing = (
        await db.execute(
            select(CorpusDocument.id).where(
                CorpusDocument.org_id == org_id,
                CorpusDocument.content_hash == content_hash,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return "duplicate"

    language = detect_language(normalized)
    doc_id = uuid.uuid4()
    # Внутренний title; в отчёте для своей org подставляется archive_display_title
    if meta.title:
        title = meta.title
    elif meta.student_name:
        title = f"{meta.student_name} — {base}"
    else:
        title = base

    db.add(
        CorpusDocument(
            id=doc_id,
            title=title[:500],
            url=archive_url(org_id, doc_id),
            language=language or "other",
            source_type="archive",
            content_hash=content_hash,
            content=normalized,
            word_count=len(normalized.split()),
            opensearch_id=str(doc_id),
            org_id=org_id,
            year=meta.year,
            group_name=meta.group_name,
            student_name=meta.student_name,
            work_type=meta.work_type,
            archive_batch_id=batch_id,
        )
    )
    # Шинглы пишутся отдельной сессией и ссылаются на corpus_documents по FK —
    # строка документа должна быть закоммичена до индексации.
    await db.commit()

    # shingles + embeddings (sync, in thread would be better — keep simple)
    import asyncio

    await asyncio.to_thread(
        index_document,
        str(doc_id),
        title,
        normalized,
        archive_url(org_id, doc_id),
        language or "other",
        "archive",
    )
    try:
        from app.services import embedder as embedder_service

        await asyncio.to_thread(
            embedder_service.index_corpus_doc,
            str(doc_id),
            title,
            normalized,
            archive_url(org_id, doc_id),
            language or "other",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Qdrant index skipped for %s: %s", doc_id, exc)

    return "ok"
