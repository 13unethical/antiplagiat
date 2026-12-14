"""
Интеграционные тесты архива вуза.

Покрывают:
  - ZIP из 20 файлов
  - дедупликация по content_hash
  - поиск совпадения новой работы с архивом
  - изоляция между организациями
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models.archive_batch import ArchiveBatch
from app.models.corpus import CorpusDocument
from app.api.v1.checks import _apply_match_filters
from app.schemas.match import MatchOut
from app.services.archive_ingest import archive_url, process_archive_batch
from app.services.corpus import index_document, search_similar
from app.services.plagiarism import detect_plagiarism
from tests.conftest import auth_header, make_zip_with_texts, unique_essay

pytestmark = pytest.mark.asyncio


async def test_zip_20_files_and_dedup(two_orgs, db):
    admin = two_orgs["admin_a"]
    org = two_orgs["org_a"]

    shared = unique_essay(999, "ОБЩИЙ ХВОСТ ДЛЯ ДЕДУПА ABCDEF")
    texts = [(f"work_{i:02d}.txt", unique_essay(i)) for i in range(19)]
    texts.append(("work_dup.txt", shared))
    texts.append(("work_dup2.txt", shared))  # duplicate content
    zip_bytes = make_zip_with_texts(texts)

    batch_id = uuid.uuid4()
    base = Path(settings.UPLOAD_DIR) / "archives" / str(org.id) / str(batch_id)
    base.mkdir(parents=True, exist_ok=True)
    zip_path = base / "upload.zip"
    zip_path.write_bytes(zip_bytes)

    db.add(
        ArchiveBatch(
            id=batch_id,
            org_id=org.id,
            uploaded_by=admin.id,
            status="pending",
            zip_path=str(zip_path),
            original_zip_name="papers.zip",
            total_files=21,
        )
    )
    await db.commit()

    await process_archive_batch(batch_id)

    batch = (
        await db.execute(select(ArchiveBatch).where(ArchiveBatch.id == batch_id))
    ).scalar_one()
    assert batch.status == "done", batch.error_message
    assert batch.total_files == 21
    assert batch.processed_files == 20
    assert batch.skipped_duplicates >= 1

    count = (
        await db.execute(
            select(func.count()).where(
                CorpusDocument.org_id == org.id,
                CorpusDocument.source_type == "archive",
                CorpusDocument.archive_batch_id == batch_id,
            )
        )
    ).scalar()
    assert count == 20


async def test_plagiarism_hits_archive(two_orgs, db):
    org = two_orgs["org_a"]
    seed = uuid.uuid4().int % 10**9  # корпус локальной БД копится между прогонами
    body = unique_essay(seed, f"УНИКАЛЬНЫЙ_МАРКЕР_ПЛАГИАТА_XYZ_{seed}")
    doc_id = uuid.uuid4()
    h = hashlib.sha256(body.encode()).hexdigest()
    db.add(
        CorpusDocument(
            id=doc_id,
            title="archive paper",
            url=archive_url(org.id, doc_id),
            language="ru",
            source_type="archive",
            content_hash=h,
            content=body,
            word_count=len(body.split()),
            org_id=org.id,
            year=2024,
            group_name="ЭК-21",
        )
    )
    await db.commit()
    assert index_document(
        str(doc_id), "archive paper", body, archive_url(org.id, doc_id), "ru", "archive"
    )

    hits = search_similar(body, language="ru", top_k=5)
    assert any(h["doc_id"] == str(doc_id) for h in hits)

    result = detect_plagiarism(body, language="ru")
    assert result.similarity_percent > 0
    assert any(
        (m.source_url or "").startswith("archive://")
        or (m.source_title or "").startswith("Работа из архива")
        for m in result.matches
    )


async def test_org_isolation_archive(client, two_orgs, db):
    org_a = two_orgs["org_a"]
    org_b = two_orgs["org_b"]
    admin_a = two_orgs["admin_a"]
    admin_b = two_orgs["admin_b"]

    body = unique_essay(777, "SECRET_ORG_A_ONLY_MARKER")
    doc_id = uuid.uuid4()
    db.add(
        CorpusDocument(
            id=doc_id,
            title="secret a",
            url=archive_url(org_a.id, doc_id),
            language="ru",
            source_type="archive",
            content_hash=hashlib.sha256(body.encode()).hexdigest(),
            content=body,
            word_count=len(body.split()),
            org_id=org_a.id,
            year=2023,
            group_name="A-1",
        )
    )
    await db.commit()
    index_document(str(doc_id), "secret a", body, archive_url(org_a.id, doc_id), "ru", "archive")

    raw = MatchOut(
        id=uuid.uuid4(),
        start_char=0,
        end_char=200,
        matched_text=body[:200],
        source_title="Работа из архива вуза, 2023, A-1",
        source_url=archive_url(org_a.id, doc_id),
        source_lang="ru",
        match_kind="exact",
        score=0.99,
        created_at=datetime.now(timezone.utc),
    )
    filtered_b, _, _ = _apply_match_filters([raw], org_b.id, [], 8)
    assert filtered_b[0].source_title == "Работа из другой организации"
    assert filtered_b[0].source_url is None

    filtered_a, _, _ = _apply_match_filters([raw], org_a.id, [], 8)
    assert filtered_a[0].source_title.startswith("Работа из архива")

    # API: admin B cannot read org A batches
    batch_id = uuid.uuid4()
    db.add(
        ArchiveBatch(
            id=batch_id,
            org_id=org_a.id,
            uploaded_by=admin_a.id,
            status="done",
            zip_path="/tmp/x.zip",
            original_zip_name="a.zip",
            total_files=1,
            processed_files=1,
        )
    )
    await db.commit()

    r = await client.get(
        f"/api/v1/org/archive/batches/{batch_id}",
        headers=auth_header(admin_b),
    )
    assert r.status_code == 404

    r_ok = await client.get(
        f"/api/v1/org/archive/batches/{batch_id}",
        headers=auth_header(admin_a),
    )
    assert r_ok.status_code == 200
