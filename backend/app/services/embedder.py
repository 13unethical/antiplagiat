"""
Слой векторного поиска: fastembed (ONNX, без PyTorch) + Qdrant.

Функции:
  ensure_collection()         — создать коллекцию при необходимости
  index_corpus_doc(...)       — нарезать на чанки, эмбеддировать, upsert в Qdrant
  delete_corpus_doc(doc_id)   — удалить все чанки документа из Qdrant
  search_similar_chunks(...)  — найти семантически близкие чанки к запросу

Модель (настраивается через EMBED_MODEL в .env):
  intfloat/multilingual-e5-large — сильная мультиязычная (рек. для prod)
  sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 — dev, слабее
  ВНИМАНИЕ: BAAI/bge-m3 fastembed 0.9.1 не поддерживает — _get_model() вернёт
  None и семантика молча отключится (одна из причин дыры в покрытии).

Graceful degradation: если fastembed или Qdrant недоступны — функции
возвращают False/[] и не прерывают обработку проверки.
"""
from __future__ import annotations

import logging
import uuid
from typing import Optional

logger = logging.getLogger(__name__)

COLLECTION_NAME = "corpus_embeddings"
_CHUNK_WINDOW = 3   # sentences per chunk
_CHUNK_STEP = 1     # sliding step

# ── Module-level singletons (lazy init) ──────────────────────────────────────
_model = None
_client = None
_vector_size: int | None = None


def _get_model():
    global _model
    if _model is not None:
        return _model
    try:
        from fastembed import TextEmbedding
        from app.config import settings
        _model = TextEmbedding(model_name=settings.EMBED_MODEL)
        logger.info("Loaded embedding model: %s", settings.EMBED_MODEL)
    except Exception as exc:
        logger.warning("Cannot load embedding model: %s", exc)
    return _model


# ── E5 prefixes ──────────────────────────────────────────────────────────────
# Модели семейства E5 (multilingual-e5-*) обучены с префиксами: запросы —
# «query: », документы корпуса — «passage: ». Без них кросс-лингвал заметно хуже.

def uses_e5_prefixes() -> bool:
    from app.config import settings

    return "e5" in (settings.EMBED_MODEL or "").lower()


def as_query(text: str) -> str:
    if uses_e5_prefixes() and not text.startswith("query:"):
        return f"query: {text}"
    return text


def as_passage(text: str) -> str:
    if uses_e5_prefixes() and not text.startswith("passage:"):
        return f"passage: {text}"
    return text


def embed_queries(texts: list[str]) -> list:
    model = _get_model()
    return list(model.embed([as_query(t) for t in texts]))


def embed_passages(texts: list[str]) -> list:
    model = _get_model()
    return list(model.embed([as_passage(t) for t in texts]))


def _get_client():
    global _client
    if _client is not None:
        return _client
    try:
        from qdrant_client import QdrantClient
        from app.config import settings
        if settings.QDRANT_URL:
            # Удалённый сервер Qdrant (например, через Docker)
            c = QdrantClient(url=settings.QDRANT_URL, timeout=5)
            c.get_collections()
        else:
            # Локальный режим на диске — без сервера и Docker
            c = QdrantClient(path=settings.QDRANT_PATH)
            c.get_collections()
        _client = c
    except Exception as exc:
        logger.warning("Qdrant unavailable: %s", exc)
    return _client


def warmup() -> dict:
    """Прогрев при старте воркера: модель эмбеддингов + клиент Qdrant."""
    import time

    t0 = time.perf_counter()
    model = _get_model()
    ok = model is not None
    if ok:
        try:
            list(model.embed([as_query("прогрев модели эмбеддингов")]))
        except Exception:  # noqa: BLE001
            ok = False
    client_ok = _get_client() is not None
    return {
        "available": bool(ok),
        "qdrant": bool(client_ok),
        "load_plus_warmup_s": round(time.perf_counter() - t0, 2),
    }


def _get_vector_size(model) -> int:
    global _vector_size
    if _vector_size is None:
        import numpy as np
        dummy = list(model.embed([as_passage("test")]))
        _vector_size = len(dummy[0])
    return _vector_size


# ── Collection setup ─────────────────────────────────────────────────────────

def ensure_collection() -> bool:
    """Create Qdrant collection if it doesn't exist. Returns True on success."""
    model = _get_model()
    client = _get_client()
    if model is None or client is None:
        return False
    try:
        from qdrant_client.models import Distance, VectorParams
        existing = {c.name for c in client.get_collections().collections}
        vec_size = _get_vector_size(model)
        if COLLECTION_NAME not in existing:
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=vec_size, distance=Distance.COSINE),
            )
            logger.info("Created Qdrant collection '%s' (dim=%d)", COLLECTION_NAME, vec_size)
            return True
        # Смена EMBED_MODEL при старой коллекции: размерности не совпадут,
        # upsert будет падать по каждому документу. Явная ошибка вместо тишины:
        # коллекцию нужно удалить и переиндексировать (кнопка в суперадминке).
        info = client.get_collection(COLLECTION_NAME)
        current = info.config.params.vectors.size
        if current != vec_size:
            logger.error(
                "Qdrant collection dim mismatch: collection=%s model=%s (%s). "
                "Delete the collection and reindex.",
                current, vec_size, COLLECTION_NAME,
            )
            return False
        return True
    except Exception as exc:
        logger.error("ensure_collection failed: %s", exc)
        return False


# ── Chunking ─────────────────────────────────────────────────────────────────

def _chunk_with_positions(text: str) -> list[tuple[str, int, int]]:
    """
    Split text into overlapping sentence windows.
    Returns [(chunk_text, start_char, end_char), ...]
    """
    from app.services.shingles import split_sentences

    sentences = split_sentences(text)
    # Build char positions for each sentence
    pos_map: list[tuple[str, int, int]] = []
    pos = 0
    for sent in sentences:
        idx = text.find(sent, pos)
        if idx == -1:
            idx = pos
        pos_map.append((sent, idx, idx + len(sent)))
        pos = idx + len(sent)

    chunks: list[tuple[str, int, int]] = []
    n = len(pos_map)
    for i in range(0, max(1, n - _CHUNK_WINDOW + 1), _CHUNK_STEP):
        window = pos_map[i : i + _CHUNK_WINDOW]
        chunk_text = " ".join(s for s, _, _ in window)
        start = window[0][1]
        end = window[-1][2]
        if len(chunk_text.split()) >= 8:
            chunks.append((chunk_text, start, end))

    return chunks


def _chunk_id(corpus_doc_id: str, chunk_idx: int) -> str:
    """Deterministic UUID for a chunk."""
    return str(uuid.uuid5(uuid.NAMESPACE_OID, f"{corpus_doc_id}:{chunk_idx}"))


# ── Indexing ──────────────────────────────────────────────────────────────────

def index_corpus_doc_result(
    corpus_doc_id: str,
    title: str,
    content: str,
    url: Optional[str],
    language: str,
) -> dict:
    """Как index_corpus_doc, но с причиной: {ok, chunks, error, empty}.

    empty=True — в документе нет ни одного чанка ≥8 слов (не ошибка).
    """
    model = _get_model()
    client = _get_client()
    if model is None:
        return {"ok": False, "chunks": 0, "error": "embedding model unavailable", "empty": False}
    if client is None:
        return {"ok": False, "chunks": 0, "error": "qdrant unavailable", "empty": False}
    if not ensure_collection():
        return {"ok": False, "chunks": 0, "error": "qdrant collection unavailable", "empty": False}

    try:
        from qdrant_client.models import PointStruct

        chunks = _chunk_with_positions(content or "")
        if not chunks:
            return {"ok": False, "chunks": 0, "error": "no chunks >=8 words", "empty": True}

        texts = [c[0] for c in chunks]
        embeddings = list(model.embed([as_passage(t) for t in texts]))

        points = [
            PointStruct(
                id=_chunk_id(corpus_doc_id, idx),
                vector=emb.tolist(),
                payload={
                    "corpus_doc_id": corpus_doc_id,
                    "chunk_idx": idx,
                    "chunk_text": text[:400],
                    "source_title": title,
                    "source_url": url or "",
                    "source_lang": language,
                },
            )
            for idx, ((text, _s, _e), emb) in enumerate(zip(chunks, embeddings))
        ]

        # upsert in batches of 100
        for i in range(0, len(points), 100):
            client.upsert(collection_name=COLLECTION_NAME, points=points[i : i + 100])

        logger.info("Indexed %d chunks for corpus_doc %s", len(points), corpus_doc_id)
        return {"ok": True, "chunks": len(points), "error": None, "empty": False}
    except Exception as exc:
        logger.error("index_corpus_doc %s failed: %s", corpus_doc_id, exc)
        return {"ok": False, "chunks": 0, "error": str(exc)[:500], "empty": False}


def index_corpus_doc(
    corpus_doc_id: str,
    title: str,
    content: str,
    url: Optional[str],
    language: str,
) -> bool:
    """Chunk content, embed, upsert all chunks into Qdrant."""
    return bool(
        index_corpus_doc_result(corpus_doc_id, title, content, url, language)["ok"]
    )


def collection_stats() -> dict:
    """{available, points, status} по коллекции Qdrant (без скана payload)."""
    client = _get_client()
    if client is None:
        return {"available": False, "points": None, "status": None}
    try:
        info = client.get_collection(COLLECTION_NAME)
        return {
            "available": True,
            "points": int(info.points_count or 0),
            "status": str(info.status),
        }
    except Exception as exc:
        logger.warning("collection_stats failed: %s", exc)
        return {"available": False, "points": None, "status": None}


def delete_corpus_doc(corpus_doc_id: str) -> bool:
    """Delete all Qdrant points belonging to a corpus document."""
    client = _get_client()
    if client is None:
        return False
    try:
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=Filter(
                must=[FieldCondition(key="corpus_doc_id", match=MatchValue(value=corpus_doc_id))]
            ),
        )
        return True
    except Exception as exc:
        logger.error("delete_corpus_doc %s failed: %s", corpus_doc_id, exc)
        return False


def purge_demo_urls(substrings: tuple[str, ...] = ("example.org", "example.com")) -> int:
    """Удаляет из Qdrant чанки с демо-URL (остатки после purge Postgres)."""
    client = _get_client()
    if client is None:
        return 0
    try:
        deleted = 0
        offset = None
        while True:
            points, offset = client.scroll(
                collection_name=COLLECTION_NAME,
                limit=256,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            ids = []
            for p in points:
                url = str((p.payload or {}).get("url") or "").lower()
                if any(sub in url for sub in substrings):
                    ids.append(p.id)
            if ids:
                client.delete(collection_name=COLLECTION_NAME, points_selector=ids)
                deleted += len(ids)
            if offset is None:
                break
        if deleted:
            logger.info("Qdrant: purged %d demo chunk(s)", deleted)
        return deleted
    except Exception as exc:
        logger.error("purge_demo_urls failed: %s", exc)
        return 0


# ── Search ────────────────────────────────────────────────────────────────────

def _is_cross_lingual(doc_lang: str, source_lang: str) -> bool:
    """True if doc and source are in clearly different languages."""
    if not doc_lang or not source_lang or doc_lang == "mixed" or source_lang == "mixed":
        return False

    def base(lang: str) -> str:
        # uz-Latn and uz-Cyrl → "uz"
        return "uz" if lang.startswith("uz") else lang.split("-")[0]

    return base(doc_lang) != base(source_lang)


def search_similar_chunks(
    text: str,
    doc_language: str,
    threshold_same: float = 0.82,
    threshold_cross: float = 0.78,
    top_k: int = 5,
) -> list[dict]:
    """
    Find semantically similar corpus chunks for text.

    Returns list of:
      {start_char, end_char, chunk_text, score,
       source_title, source_url, source_lang, corpus_doc_id, is_cross_lingual}
    """
    model = _get_model()
    client = _get_client()
    if model is None or client is None:
        return []
    if not ensure_collection():
        return []

    chunks = _chunk_with_positions(text)
    if not chunks:
        return []

    results: list[dict] = []
    seen_ranges: set[tuple[int, int]] = set()

    # Эмбеддинги всех чанков одним батч-вызовом (не по одному на чанк)
    try:
        vectors = [v.tolist() for v in model.embed([as_query(c[0]) for c in chunks])]
    except Exception as exc:  # noqa: BLE001
        logger.warning("search_similar_chunks embed failed: %s", exc)
        return []

    # Пакетами: по запросу на чанк 20k-словная работа делала ~1000 HTTP-вызовов подряд
    from qdrant_client import models

    score_floor = min(threshold_same, threshold_cross)
    hits_per_chunk: list[list] = []
    try:
        for i in range(0, len(vectors), 64):
            responses = client.query_batch_points(
                collection_name=COLLECTION_NAME,
                requests=[
                    models.QueryRequest(
                        query=vec, limit=top_k, score_threshold=score_floor, with_payload=True
                    )
                    for vec in vectors[i : i + 64]
                ],
            )
            hits_per_chunk.extend(r.points for r in responses)
    except Exception as exc:  # noqa: BLE001
        logger.warning("search_similar_chunks query failed: %s", exc)
        return []

    for (chunk_text, start, end), hits in zip(chunks, hits_per_chunk):
        range_key = (start, end)
        if range_key in seen_ranges:
            continue
        try:
            for hit in hits:
                payload = hit.payload or {}
                source_lang = payload.get("source_lang", "")
                cross = _is_cross_lingual(doc_language, source_lang)
                threshold = threshold_cross if cross else threshold_same

                if hit.score < threshold:
                    continue

                seen_ranges.add(range_key)
                results.append({
                    "start_char": start,
                    "end_char": end,
                    "chunk_text": chunk_text,
                    "score": float(hit.score),
                    "source_title": payload.get("source_title", ""),
                    "source_url": payload.get("source_url") or None,
                    "source_lang": source_lang,
                    "corpus_doc_id": payload.get("corpus_doc_id"),
                    "is_cross_lingual": cross,
                })
                break  # best hit per chunk position
        except Exception as exc:
            logger.warning("search_similar_chunks error at %d-%d: %s", start, end, exc)

    return results
