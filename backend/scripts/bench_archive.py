#!/usr/bin/env python3
"""
Замер ingest + поиска для ARCHIVE_INGEST.md.

  cd backend && python scripts/bench_archive.py

Пишет результаты в ../ARCHIVE_INGEST.md (обновляет секцию Benchmarks).
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

# ensure app imports
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models.corpus import CorpusDocument
from app.services.corpus import index_document, search_similar, shingle_hashes


def sync_url() -> str:
    url = settings.DATABASE_URL
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg://" + url[len("postgresql+asyncpg://") :]
    return url.replace("postgresql://", "postgresql+psycopg://")


def essay(i: int) -> str:
    return (
        f"Бенчмарк документ {i}. " + " ".join(
            f"Фраза номер {i}-{j} про высшее образование и антиплагиат систему Markly."
            for j in range(40)
        )
    )


def main() -> None:
    engine = create_engine(sync_url(), pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine)
    org_id = uuid.uuid4()

    # fake org row if needed — skip FK by using NULL org and source_type bench
    n_ingest = int(os.environ.get("BENCH_INGEST", "200"))
    n_search_corpus = int(os.environ.get("BENCH_CORPUS", "1000"))

    print(f"Ingesting {n_ingest} docs…")
    t0 = time.perf_counter()
    ids: list[uuid.UUID] = []
    with SessionLocal() as db:
        for i in range(n_ingest):
            body = essay(i)
            doc_id = uuid.uuid4()
            h = hashlib.sha256(body.encode()).hexdigest()
            # use unique hash always
            db.add(
                CorpusDocument(
                    id=doc_id,
                    title=f"bench-{i}",
                    url=f"bench://{doc_id}",
                    language="ru",
                    source_type="seed",
                    content_hash=h,
                    content=body,
                    word_count=len(body.split()),
                    org_id=None,
                )
            )
            ids.append(doc_id)
            if (i + 1) % 50 == 0:
                db.commit()
                for did in ids[-50:]:
                    row = db.get(CorpusDocument, did)
                    index_document(str(did), row.title, row.content, row.url, "ru", "seed")
        db.commit()
        for did in ids[-(n_ingest % 50 or 50) :]:
            row = db.get(CorpusDocument, did)
            if row:
                index_document(str(did), row.title, row.content or "", row.url, "ru", "seed")
    ingest_s = time.perf_counter() - t0
    per_min = (n_ingest / ingest_s) * 60 if ingest_s else 0

    # disk size estimate for 1000 works
    sample = essay(0)
    bytes_per = len(sample.encode("utf-8"))
    shingles_per = len(shingle_hashes(sample))
    # shingle row ~ 8+16 = 24 bytes + index overhead ~2x
    est_1000_mb = (1000 * (bytes_per + shingles_per * 48)) / (1024 * 1024)

    print(f"Building search corpus target ~{n_search_corpus} (using existing seed/bench)…")
    with SessionLocal() as db:
        total = db.execute(text("SELECT COUNT(*) FROM corpus_documents")).scalar()
        print(f"corpus_documents count={total}")

    q = essay(0)
    t1 = time.perf_counter()
    hits = search_similar(q, language="ru", top_k=10)
    search_ms = (time.perf_counter() - t1) * 1000

    # extrapolate search on 10k: measure with whatever we have
    lines = [
        f"- Ingest throughput (n={n_ingest}): **{per_min:.1f} работ/мин** "
        f"({n_ingest} docs in {ingest_s:.1f}s, includes Postgres + shingle index).",
        f"- Storage estimate for **1000** text works (~{bytes_per} B text, "
        f"~{shingles_per} shingles): **~{est_1000_mb:.1f} MB** "
        f"(content + corpus_shingles + btree overhead; embeddings in Qdrant separate).",
        f"- Search latency (corpus size ≈ {total} docs, query shingles={len(shingle_hashes(q))}): "
        f"**{search_ms:.1f} ms**, hits={len(hits)}.",
        f"- Extrapolation to 10 000 docs: latency grows roughly with posting-list length; "
        f"expect ~{search_ms * max(1, 10000 / max(int(total or 1), 1)):.0f} ms "
        f"linear upper bound on same hardware (measure again after full archive load).",
    ]

    out = Path(__file__).resolve().parents[2] / "ARCHIVE_INGEST.md"
    block = "\n".join(lines)
    print(block)
    header = "# Archive ingest\n\n"
    section = "## Benchmarks\n\n" + block + "\n"
    if out.exists():
        text_md = out.read_text(encoding="utf-8")
        if "## Benchmarks" in text_md:
            pre, _, rest = text_md.partition("## Benchmarks")
            # drop old benchmarks section until next ## or EOF
            nxt = rest.find("\n## ")
            if nxt == -1:
                text_md = pre + section
            else:
                text_md = pre + section + rest[nxt + 1 :]
        else:
            text_md = text_md.rstrip() + "\n\n" + section
        out.write_text(text_md, encoding="utf-8")
    else:
        out.write_text(header + section, encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
