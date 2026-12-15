"""
Загрузка ZIP-архива работ вуза.

  POST   /org/archive/batches              school_admin
  GET    /org/archive/batches
  GET    /org/archive/batches/{id}
  GET    /org/archive/batches/{id}/errors
  GET    /org/archive/documents            список работ из архивов (CorpusDocument)
  DELETE /org/archive/documents/{id}       удалить работу из базы сравнения

  POST   /admin/archive/batches?org_id=    superadmin
  GET    /admin/archive/batches?org_id=
  GET    /admin/archive/batches/{id}
  GET    /admin/archive/documents?org_id=
  DELETE /admin/archive/documents/{id}
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import school_admin_only, superadmin_only
from app.config import settings
from app.database import get_db
from app.models.archive_batch import ArchiveBatch
from app.models.corpus import CorpusDocument
from app.models.organization import Organization
from app.models.user import User
from app.services.archive_ingest import list_zip_members, process_archive_batch
from app.services.check_queue import enqueue_archive
from app.services import corpus as corpus_service
from app.services import embedder as embedder_service

org_router = APIRouter(prefix="/org/archive", tags=["archive"])
admin_router = APIRouter(prefix="/admin/archive", tags=["archive-admin"])

MAX_ZIP = settings.ARCHIVE_ZIP_MAX_BYTES


class ArchiveBatchOut(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    status: str
    original_zip_name: str
    total_files: int
    processed_files: int
    skipped_duplicates: int
    error_count: int
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ArchiveDocOut(BaseModel):
    id: uuid.UUID
    title: str
    student_name: Optional[str] = None
    group_name: Optional[str] = None
    year: Optional[int] = None
    work_type: Optional[str] = None
    word_count: int
    language: str
    archive_batch_id: Optional[uuid.UUID] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ArchiveErrorOut(BaseModel):
    file: str
    error: str


async def _delete_archive_doc(db: AsyncSession, doc: CorpusDocument) -> None:
    await asyncio.to_thread(corpus_service.delete_document, str(doc.id))
    await asyncio.to_thread(embedder_service.delete_corpus_doc, str(doc.id))
    await db.delete(doc)
    await db.commit()


async def _save_upload(upload: UploadFile, dest: Path, max_bytes: int) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with open(dest, "wb") as f:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                f.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=f"File too large (max {max_bytes // (1024 * 1024)} MB)",
                )
            f.write(chunk)
    return size


async def _create_batch(
    *,
    db: AsyncSession,
    org_id: uuid.UUID,
    user: User,
    zip_file: UploadFile,
    csv_file: Optional[UploadFile],
    background_tasks: BackgroundTasks,
) -> ArchiveBatch:
    org = (
        await db.execute(select(Organization).where(Organization.id == org_id))
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(404, "Organization not found")

    name = zip_file.filename or "archive.zip"
    if not name.lower().endswith(".zip"):
        raise HTTPException(400, "Expected a .zip file")

    batch_id = uuid.uuid4()
    base = Path(settings.UPLOAD_DIR) / "archives" / str(org_id) / str(batch_id)
    zip_path = base / "upload.zip"
    await _save_upload(zip_file, zip_path, MAX_ZIP)

    csv_path: Optional[str] = None
    if csv_file and csv_file.filename:
        dest = base / "meta.csv"
        await _save_upload(csv_file, dest, 50 * 1024 * 1024)
        csv_path = str(dest)

    try:
        total = len(list_zip_members(zip_path))
    except Exception as exc:
        raise HTTPException(400, f"Invalid ZIP: {exc}") from exc

    batch = ArchiveBatch(
        id=batch_id,
        org_id=org_id,
        uploaded_by=user.id,
        status="pending",
        zip_path=str(zip_path),
        csv_path=csv_path,
        original_zip_name=name[:500],
        total_files=total,
    )
    db.add(batch)
    await db.commit()
    await db.refresh(batch)

    if enqueue_archive(batch_id):
        return batch

    # Redis down
    if settings.ENV.lower() == "production":
        batch.status = "failed"
        batch.error_message = "Redis queue unavailable"
        await db.commit()
        raise HTTPException(503, "Queue unavailable. Try again later.")

    import logging

    logging.getLogger(__name__).warning(
        "DEV: Redis unavailable — running archive batch %s via BackgroundTasks",
        batch_id,
    )
    background_tasks.add_task(process_archive_batch, batch_id)
    return batch


def _to_out(b: ArchiveBatch) -> ArchiveBatchOut:
    return ArchiveBatchOut.model_validate(b)


@org_router.post("/batches", response_model=ArchiveBatchOut, status_code=201)
async def org_upload_archive(
    background_tasks: BackgroundTasks,
    zip_file: UploadFile = File(...),
    csv_file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(school_admin_only),
):
    if not current_user.org_id:
        raise HTTPException(400, "User has no organization")
    batch = await _create_batch(
        db=db,
        org_id=current_user.org_id,
        user=current_user,
        zip_file=zip_file,
        csv_file=csv_file,
        background_tasks=background_tasks,
    )
    return _to_out(batch)


@org_router.get("/batches", response_model=list[ArchiveBatchOut])
async def org_list_batches(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(school_admin_only),
):
    rows = (
        await db.execute(
            select(ArchiveBatch)
            .where(ArchiveBatch.org_id == current_user.org_id)
            .order_by(ArchiveBatch.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [_to_out(b) for b in rows]


@org_router.get("/batches/{batch_id}", response_model=ArchiveBatchOut)
async def org_get_batch(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(school_admin_only),
):
    batch = (
        await db.execute(select(ArchiveBatch).where(ArchiveBatch.id == batch_id))
    ).scalar_one_or_none()
    if not batch or batch.org_id != current_user.org_id:
        raise HTTPException(404, "Batch not found")
    return _to_out(batch)


@org_router.get("/batches/{batch_id}/errors", response_model=list[ArchiveErrorOut])
async def org_batch_errors(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(school_admin_only),
):
    batch = (
        await db.execute(select(ArchiveBatch).where(ArchiveBatch.id == batch_id))
    ).scalar_one_or_none()
    if not batch or batch.org_id != current_user.org_id:
        raise HTTPException(404, "Batch not found")
    return [ArchiveErrorOut(file=e.get("file", ""), error=e.get("error", "")) for e in (batch.errors or [])]


@org_router.get("/documents", response_model=list[ArchiveDocOut])
async def org_list_archive_docs(
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(school_admin_only),
):
    """Работы из ZIP-архивов своей организации (CorpusDocument.source_type=archive)."""
    rows = (
        await db.execute(
            select(CorpusDocument)
            .where(
                CorpusDocument.org_id == current_user.org_id,
                CorpusDocument.source_type == "archive",
            )
            .order_by(CorpusDocument.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
    ).scalars().all()
    return [ArchiveDocOut.model_validate(r) for r in rows]


@org_router.delete("/documents/{doc_id}", status_code=204)
async def org_delete_archive_doc(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(school_admin_only),
):
    doc = (
        await db.execute(
            select(CorpusDocument).where(
                CorpusDocument.id == doc_id,
                CorpusDocument.org_id == current_user.org_id,
                CorpusDocument.source_type == "archive",
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "Document not found")
    await _delete_archive_doc(db, doc)
    return Response(status_code=204)


@admin_router.post("/batches", response_model=ArchiveBatchOut, status_code=201)
async def admin_upload_archive(
    background_tasks: BackgroundTasks,
    org_id: uuid.UUID = Query(...),
    zip_file: UploadFile = File(...),
    csv_file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(superadmin_only),
):
    batch = await _create_batch(
        db=db,
        org_id=org_id,
        user=current_user,
        zip_file=zip_file,
        csv_file=csv_file,
        background_tasks=background_tasks,
    )
    return _to_out(batch)


@admin_router.get("/batches", response_model=list[ArchiveBatchOut])
async def admin_list_batches(
    org_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(superadmin_only),
):
    del current_user
    q = select(ArchiveBatch).order_by(ArchiveBatch.created_at.desc()).limit(100)
    if org_id:
        q = q.where(ArchiveBatch.org_id == org_id)
    rows = (await db.execute(q)).scalars().all()
    return [_to_out(b) for b in rows]


@admin_router.get("/batches/{batch_id}", response_model=ArchiveBatchOut)
async def admin_get_batch(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(superadmin_only),
):
    del current_user
    batch = (
        await db.execute(select(ArchiveBatch).where(ArchiveBatch.id == batch_id))
    ).scalar_one_or_none()
    if not batch:
        raise HTTPException(404, "Batch not found")
    return _to_out(batch)


@admin_router.get("/batches/{batch_id}/errors", response_model=list[ArchiveErrorOut])
async def admin_batch_errors(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(superadmin_only),
):
    del current_user
    batch = (
        await db.execute(select(ArchiveBatch).where(ArchiveBatch.id == batch_id))
    ).scalar_one_or_none()
    if not batch:
        raise HTTPException(404, "Batch not found")
    return [ArchiveErrorOut(file=e.get("file", ""), error=e.get("error", "")) for e in (batch.errors or [])]


@admin_router.get("/documents", response_model=list[ArchiveDocOut])
async def admin_list_archive_docs(
    org_id: uuid.UUID = Query(...),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(superadmin_only),
):
    rows = (
        await db.execute(
            select(CorpusDocument)
            .where(
                CorpusDocument.org_id == org_id,
                CorpusDocument.source_type == "archive",
            )
            .order_by(CorpusDocument.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
    ).scalars().all()
    return [ArchiveDocOut.model_validate(r) for r in rows]


@admin_router.delete("/documents/{doc_id}", status_code=204)
async def admin_delete_archive_doc(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(superadmin_only),
):
    doc = (
        await db.execute(
            select(CorpusDocument).where(
                CorpusDocument.id == doc_id,
                CorpusDocument.source_type == "archive",
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "Document not found")
    await _delete_archive_doc(db, doc)
    return Response(status_code=204)
