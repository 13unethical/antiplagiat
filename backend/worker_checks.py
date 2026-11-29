#!/usr/bin/env python3
"""Markly check worker: BRPOP from Redis and run process_check."""
from __future__ import annotations

import asyncio
import logging
import signal
import uuid

from app.services.check_queue import QUEUE_KEY, REDIS_URL, _client
from app.services.processor import process_check

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("markly-worker")

_stop = False


def _handle_sig(*_args) -> None:
    global _stop
    _stop = True


async def _reclaim(*, all_processing: bool = False) -> None:
    """Re-queue checks stuck in processing (worker crash / SEGV)."""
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


async def main() -> None:
    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)
    # после рестарта — все processing (могли оборваться на SEGV)
    await _reclaim(all_processing=True)
    r = _client()
    log.info("worker listening on %s (%s)", QUEUE_KEY, REDIS_URL)
    idle_ticks = 0
    while not _stop:
        item = await asyncio.to_thread(r.blpop, QUEUE_KEY, 5)
        if not item:
            idle_ticks += 1
            if idle_ticks >= 12:  # ~1 мин простоя
                idle_ticks = 0
                try:
                    await _reclaim(all_processing=False)
                except Exception:
                    log.exception("reclaim failed")
            continue
        idle_ticks = 0
        _key, raw = item
        try:
            cid = uuid.UUID(raw)
        except ValueError:
            log.error("bad job id: %s", raw)
            continue
        log.info("processing %s", cid)
        try:
            await process_check(cid)
            log.info("done %s", cid)
        except Exception:
            log.exception("failed %s", cid)


if __name__ == "__main__":
    asyncio.run(main())
