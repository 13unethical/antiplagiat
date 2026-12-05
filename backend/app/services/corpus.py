"""
Корпус для точного/почти-точного поиска плагиата.

Почему Postgres, а не OpenSearch
--------------------------------
Текст корпуса уже в PostgreSQL (`corpus_documents`). Инвертированный индекс
шинголов (`corpus_shingles`: blake2b→int64 + btree) даёт поиск по 100k+
документов без отдельного JVM-сервиса, в одной транзакции с метаданными
архива вуза (org_id, год, группа) и проще в бэкапе. OpenSearch убран из
docker-compose. Семантика (перефраз / межъязыковое) — в Qdrant (`embedder.py`).

Публичный API синхронный (вызывать через asyncio.to_thread):
  index_document(...)   — записать/обновить шинглы документа
  search_similar(...)   — кандидаты по пересечению шинглов
  delete_document(id)   — удалить шинглы
  get_document_count()  — число документов в corpus_documents
  load_cache(rows)      — no-op совместимость (раньше RAM-кэш)
  backfill_missing_shingles() — догнать шинглы для старых строк
"""
from __future__ import annotations

import hashlib
import logging
import re
import uuid
from typing import Optional

from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_SHINGLE_SIZE = 5
_MASK = (1 << 64) - 1

_engine = None
_SessionLocal: sessionmaker | None = None


def _sync_url() -> str:
    from app.config import settings

    url = settings.DATABASE_URL
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg://" + url[len("postgresql+asyncpg://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _get_session() -> Session:
    global _engine, _SessionLocal
    if _SessionLocal is None:
        _engine = create_engine(_sync_url(), pool_pre_ping=True, pool_size=5)
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _SessionLocal()


def shingle_hashes(text: str, size: int = _SHINGLE_SIZE) -> list[int]:
    """Стабильные хэши (не python hash() — он солёный между процессами)."""
    words = _WORD_RE.findall(text.lower())
    if len(words) < size:
        return []
    out: list[int] = []
    seen: set[int] = set()
    for i in range(len(words) - size + 1):
        raw = " ".join(words[i : i + size])
        h = int.from_bytes(hashlib.blake2b(raw.encode("utf-8"), digest_size=8).digest(), "big")
        # signed int64 for PostgreSQL BIGINT
        if h >= (1 << 63):
            h -= 1 << 64
        if h not in seen:
            seen.add(h)
            out.append(h)
    return out


def index_document(
    doc_id: str,
    title: str,
    content: str,
    url: str | None,
    language: str,
    source_type: str,
) -> bool:
    """Перезаписывает шинглы документа. Строку corpus_documents пишет вызывающий код."""
    del title, url, language, source_type  # метаданные уже в Postgres
    if not content:
        return False
    try:
        uid = uuid.UUID(str(doc_id))
    except ValueError:
        return False
    hashes = shingle_hashes(content)
    with _get_session() as db:
        from app.models.corpus import CorpusShingle

        db.execute(delete(CorpusShingle).where(CorpusShingle.doc_id == uid))
        if hashes:
            rows = [{"shingle_hash": h, "doc_id": uid} for h in hashes]
            # chunk inserts
            for i in range(0, len(rows), 2000):
                chunk = rows[i : i + 2000]
                stmt = pg_insert(CorpusShingle).values(chunk).on_conflict_do_nothing()
                db.execute(stmt)
        db.commit()
    return True


def delete_document(doc_id: str) -> bool:
    try:
        uid = uuid.UUID(str(doc_id))
    except ValueError:
        return False
    with _get_session() as db:
        from app.models.corpus import CorpusShingle

        db.execute(delete(CorpusShingle).where(CorpusShingle.doc_id == uid))
        db.commit()
    return True


def get_document_count() -> int:
    with _get_session() as db:
        from app.models.corpus import CorpusDocument

        return int(db.execute(select(func.count()).select_from(CorpusDocument)).scalar() or 0)


def load_cache(rows) -> int:
    """Совместимость со стартом API: шинглы уже в Postgres — при необходимости backfill."""
    del rows
    return backfill_missing_shingles(limit=500)


def backfill_missing_shingles(limit: int = 2000) -> int:
    """Индексирует документы, у которых ещё нет шинглов (после миграции)."""
    with _get_session() as db:
        from app.models.corpus import CorpusDocument, CorpusShingle

        subq = select(CorpusShingle.doc_id).distinct()
        rows = (
            db.execute(
                select(CorpusDocument)
                .where(CorpusDocument.content.is_not(None))
                .where(CorpusDocument.id.not_in(subq))
                .limit(limit)
            )
        ).scalars().all()
    n = 0
    for r in rows:
        if r.content and index_document(
            str(r.id), r.title, r.content, r.url, r.language, r.source_type
        ):
            n += 1
    if n:
        logger.info("Corpus: backfilled shingles for %d document(s)", n)
    return n


def common_shingle_hashes(hashes: list[int], min_docs: int) -> set[int]:
    """Шинглы, встречающиеся в ≥ min_docs документах корпуса (общие фразы)."""
    if not hashes or min_docs <= 0:
        return set()
    sql = text(
        """
        SELECT shingle_hash
        FROM corpus_shingles
        WHERE shingle_hash = ANY(:hashes)
        GROUP BY shingle_hash
        HAVING COUNT(*) >= :n
        """
    )
    with _get_session() as db:
        return {int(r[0]) for r in db.execute(sql, {"hashes": hashes, "n": min_docs}).all()}


def _candidates_for_hashes(db, hashes: list[int], limit: int) -> list:
    """Один запрос: COUNT совпавших шинглов по документам (индекс по shingle_hash)."""
    sql = text(
        """
        SELECT s.doc_id, COUNT(*)::int AS score
        FROM corpus_shingles s
        WHERE s.shingle_hash = ANY(:hashes)
        GROUP BY s.doc_id
        ORDER BY score DESC
        LIMIT :lim
        """
    )
    return db.execute(sql, {"hashes": hashes, "lim": limit}).all()


def _hits_to_docs(db, hits, top_k: int) -> list[dict]:
    if not hits:
        return []
    from app.models.corpus import CorpusDocument

    ids = [row.doc_id for row in hits]
    score_map = {row.doc_id: row.score for row in hits}
    docs = (
        db.execute(select(CorpusDocument).where(CorpusDocument.id.in_(ids)))
    ).scalars().all()
    by_id = {d.id: d for d in docs}

    out: list[dict] = []
    for doc_id in ids:
        d = by_id.get(doc_id)
        if not d or not d.content:
            continue
        out.append({
            "doc_id": str(d.id),
            "title": d.title,
            "url": d.url or "",
            "language": d.language,
            "content": d.content,
            "score": score_map.get(doc_id, 0),
            "org_id": str(d.org_id) if d.org_id else None,
            "year": d.year,
            "group_name": d.group_name,
            "work_type": d.work_type,
            "source_type": d.source_type,
        })
        if len(out) >= top_k:
            break
    return out


def search_similar(
    query_text: str,
    language: str | None = None,
    top_k: int = 10,
) -> list[dict]:
    """
    Кандидаты по пересечению шинглов:
      [{doc_id, title, url, language, content, score, org_id, year, group_name, source_type}]
    """
    del language  # мягкий фильтр не применяется (межъязыковое ловит embedder)
    qh = shingle_hashes(query_text)
    if not qh:
        return []
    with _get_session() as db:
        hits = _candidates_for_hashes(db, qh, top_k * 3)
        return _hits_to_docs(db, hits, top_k)


def search_candidates(
    query_text: str,
    top_k: int = 10,
) -> list[dict]:
    """Кандидаты по всему документу одним запросом (вместо запроса на каждое окно)."""
    qh = shingle_hashes(query_text)
    if not qh:
        return []
    with _get_session() as db:
        hits = _candidates_for_hashes(db, qh, top_k * 3)
        return _hits_to_docs(db, hits, top_k)


def ensure_index() -> bool:
    return True


def archive_display_title(
    *,
    year: Optional[int],
    group_name: Optional[str],
    work_type: Optional[str] = None,
) -> str:
    """Заголовок источника для своей организации."""
    parts = ["Работа из архива вуза"]
    if year:
        parts.append(str(year))
    if group_name:
        parts.append(group_name)
    if work_type:
        parts.append(work_type)
    return ", ".join(parts)
