#!/usr/bin/env python3
"""Markly worker: BRPOP checks + archive batches from Redis."""
from __future__ import annotations

import asyncio
import logging
import signal
import uuid

from app.services.check_queue import ARCHIVE_QUEUE_KEY, DEMO_QUEUE_KEY, QUEUE_KEY, REDIS_URL, _client
from app.services.processor import process_check

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("markly-worker")

_stop = False


def _handle_sig(*_args) -> None:
    global _stop
    _stop = True


async def _reclaim_checks(*, all_processing: bool = False) -> None:
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from app.database import AsyncSessionLocal
    from app.models.check import Check
    from app.services.check_queue import enqueue_check

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=3)
    async with AsyncSessionLocal() as db:
        q = select(Check.id).where(Check.status == "processing")
        if not all_processing:
            q = q.where(Check.created_at < cutoff)
        rows = (await db.execute(q)).scalars().all()
    for cid in rows:
        enqueue_check(cid)
    if rows:
        log.info("reclaimed %d stuck checks", len(rows))


async def _reclaim_archives() -> None:
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from app.database import AsyncSessionLocal
    from app.models.archive_batch import ArchiveBatch
    from app.services.check_queue import enqueue_archive

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(ArchiveBatch.id).where(
                    ArchiveBatch.status == "processing",
                    ArchiveBatch.started_at < cutoff,
                )
            )
        ).scalars().all()
    for bid in rows:
        enqueue_archive(bid)
    if rows:
        log.info("reclaimed %d stuck archive batches", len(rows))


async def main() -> None:
    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)
    await _reclaim_checks(all_processing=True)
    await _reclaim_archives()
    r = _client()
    log.info("worker listening on %s + %s + %s (%s)", QUEUE_KEY, ARCHIVE_QUEUE_KEY, DEMO_QUEUE_KEY, REDIS_URL)
    idle_ticks = 0
    while not _stop:
        item = await asyncio.to_thread(r.blpop, [QUEUE_KEY], 1)
        if not item:
            item = await asyncio.to_thread(r.blpop, [ARCHIVE_QUEUE_KEY, DEMO_QUEUE_KEY], 4)
        if not item:
            idle_ticks += 1
            if idle_ticks >= 12:
                idle_ticks = 0
                try:
                    await _reclaim_checks(all_processing=False)
                    await _reclaim_archives()
                except Exception:
                    log.exception("reclaim failed")
            continue
        idle_ticks = 0
        key, raw = item
        try:
            job_id = uuid.UUID(raw)
        except ValueError:
            log.error("bad job id: %s", raw)
            continue

        if key == DEMO_QUEUE_KEY:
            log.info("demo check %s", job_id)
            try:
                from app.services.demo_jobs import process_demo

                await process_demo(job_id)
                log.info("demo done %s", job_id)
            except Exception:
                log.exception("demo failed %s", job_id)
            continue

        if key == ARCHIVE_QUEUE_KEY:
            log.info("archive batch %s", job_id)
            try:
                from app.services.archive_ingest import process_archive_batch

                await process_archive_batch(job_id)
                log.info("archive done %s", job_id)
            except Exception:
                log.exception("archive failed %s", job_id)
            continue

        log.info("processing check %s", job_id)
        try:
            await process_check(job_id)
            log.info("done %s", job_id)
        except Exception:
            log.exception("failed %s", job_id)


if __name__ == "__main__":
    asyncio.run(main())
