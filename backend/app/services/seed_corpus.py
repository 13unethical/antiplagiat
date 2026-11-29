"""
Стартовый корпус для антиплагиата (без Docker).

Демо-документы example.org удалены — они давали ложные совпадения.
Реальные тексты можно класть в backend/corpus_seed/ (*.txt / *.md).
При старте: чистим мусор example.org, грузим кэш шинглов, опционально Qdrant.
"""
from __future__ import annotations

import hashlib
import logging
import uuid

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.corpus import CorpusDocument

logger = logging.getLogger(__name__)

# Cap in-memory shingle cache (8GB VPS with DocMaxxing)
MARKLY_CORPUS_CACHE_LIMIT = 4000

# Демо-корпус отключён (раньше example.org — ложные совпадения).
STARTER_DOCS: list[tuple[str, str, str, str]] = []


def _load_dir_docs() -> list[tuple[str, str, str, str]]:
    """Читает .txt/.md из backend/corpus_seed/ как документы корпуса.
    Язык определяется автоматически, заголовок — имя файла."""
    import pathlib
    from app.services.language import detect_language

    base = pathlib.Path(__file__).resolve().parents[2] / "corpus_seed"
    docs: list[tuple[str, str, str, str]] = []
    if not base.is_dir():
        return docs
    for p in sorted(base.glob("**/*")):
        if p.suffix.lower() not in (".txt", ".md") or not p.is_file():
            continue
        if p.name.upper() == "README.MD":
            continue
        try:
            content = p.read_text(encoding="utf-8").strip()
        except Exception:
            continue
        if len(content.split()) < 20:
            continue
        try:
            lang = detect_language(content)
        except Exception:
            lang = "ru"
        docs.append((p.stem, lang, f"file://corpus_seed/{p.name}", content))
    return docs


async def purge_demo_corpus(db: AsyncSession) -> int:
    """Удаляет демо-документы example.org из Postgres. Возвращает число удалённых.

    Сначала отвязывает check_matches.corpus_doc_id (FK), чтобы старые отчёты
    не блокировали очистку.
    """
    from app.models.match import CheckMatch

    demo_ids = (
        await db.execute(
            select(CorpusDocument.id).where(
                or_(
                    CorpusDocument.url.ilike("%example.org%"),
                    CorpusDocument.url.ilike("%example.com%"),
                )
            )
        )
    ).scalars().all()
    if not demo_ids:
        return 0

    await db.execute(
        CheckMatch.__table__.update()
        .where(CheckMatch.corpus_doc_id.in_(demo_ids))
        .values(corpus_doc_id=None)
    )
    result = await db.execute(
        delete(CorpusDocument).where(CorpusDocument.id.in_(demo_ids))
    )
    n = result.rowcount or 0
    await db.commit()
    # Чистим семантический индекс (иначе FK/ghost-matches валят проверки)
    try:
        from app.services import embedder as embedder_service
        for doc_id in demo_ids:
            embedder_service.delete_corpus_doc(str(doc_id))
        embedder_service.purge_demo_urls()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Qdrant demo purge failed: %s", exc)
    logger.info("Corpus: purged %d demo document(s) (example.org)", n)
    return n


async def seed_and_load(db: AsyncSession) -> None:
    """Чистит демо-корпус, добавляет файлы из corpus_seed/, загружает кэш шинглов."""
    from app.services import corpus as corpus_service

    await purge_demo_corpus(db)
    # Даже если демо уже удалены из Postgres — дочистить призраки в Qdrant
    try:
        from app.services.embedder import purge_demo_urls
        purge_demo_urls()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Qdrant demo URL purge skipped: %s", exc)

    candidates = list(STARTER_DOCS) + _load_dir_docs()

    existing = set(
        (await db.execute(select(CorpusDocument.content_hash))).scalars().all()
    )
    added = 0
    for title, lang, url, content in candidates:
        h = hashlib.sha256(content.encode()).hexdigest()
        if h in existing:
            continue
        existing.add(h)
        doc_id = uuid.uuid4()
        db.add(CorpusDocument(
            id=doc_id, title=title, url=url, language=lang,
            source_type="seed", content_hash=h, content=content,
            word_count=len(content.split()), opensearch_id=str(doc_id),
        ))
        added += 1
    if added:
        await db.commit()
        logger.info("Corpus: added %d new document(s)", added)

    rows = (
        await db.execute(
            select(CorpusDocument)
            .order_by(CorpusDocument.created_at.desc())
            .limit(MARKLY_CORPUS_CACHE_LIMIT)
        )
    ).scalars().all()
    corpus_service.load_cache(rows)
    logger.info("Corpus cache loaded %d / limit %d", len(rows), MARKLY_CORPUS_CACHE_LIMIT)


async def index_semantics() -> None:
    """Индексирует корпус в Qdrant (эмбеддинги). Запускается в фоне — первый раз
    скачивает модель (~0.22 ГБ), поэтому не должен блокировать старт сервера."""
    import asyncio
    from app.database import AsyncSessionLocal
    from app.services import embedder as embedder_service

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(CorpusDocument)
                .order_by(CorpusDocument.created_at.desc())
                .limit(MARKLY_CORPUS_CACHE_LIMIT)
            )
        ).scalars().all()
    for r in rows:
        if not r.content:
            continue
        try:
            await asyncio.to_thread(
                embedder_service.index_corpus_doc,
                str(r.id), r.title, r.content, r.url, r.language,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Qdrant index failed (semantic disabled): %s", exc)
            return
    logger.info("Semantic corpus indexing complete (%d docs)", len(rows))
