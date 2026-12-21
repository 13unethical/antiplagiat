"""Очередь бесплатных проверок с главной.

Текст живёт только в Redis/памяти до скоринга и в базу сравнения не пишется.
Платные проверки и проверки преподавателей идут раньше демо.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.database import AsyncSessionLocal
from app.models.check import Check
from app.models.public import DemoCheck
from app.services.check_queue import QUEUE_KEY, _client, enqueue_demo

logger = logging.getLogger(__name__)

_TEXT_PREFIX = "markly:demo-text:"
_memory: dict[str, tuple[float, str]] = {}
_TTL = 3600


def store_demo_text(demo_id: uuid.UUID, text: str) -> None:
    key = str(demo_id)
    try:
        _client().setex(_TEXT_PREFIX + key, _TTL, text)
        return
    except Exception as exc:  # noqa: BLE001
        logger.warning("demo text redis store failed: %s", exc)
    _memory[key] = (time.time(), text)


def load_demo_text(demo_id: uuid.UUID) -> str | None:
    key = str(demo_id)
    try:
        val = _client().get(_TEXT_PREFIX + key)
        if val:
            return val
    except Exception:  # noqa: BLE001
        pass
    item = _memory.get(key)
    if not item:
        return None
    ts, text = item
    if time.time() - ts > _TTL:
        _memory.pop(key, None)
        return None
    return text


def drop_demo_text(demo_id: uuid.UUID) -> None:
    key = str(demo_id)
    _memory.pop(key, None)
    try:
        _client().delete(_TEXT_PREFIX + key)
    except Exception:  # noqa: BLE001
        pass


async def paid_queue_busy() -> bool:
    async with AsyncSessionLocal() as db:
        recent = datetime.now(timezone.utc) - timedelta(minutes=20)
        n = (
            await db.execute(
                select(func.count()).where(
                    Check.status.in_(("pending", "processing")),
                    Check.created_at >= recent,
                )
            )
        ).scalar() or 0
    if n:
        return True
    try:
        return int(_client().llen(QUEUE_KEY) or 0) > 0
    except Exception:  # noqa: BLE001
        return False


async def wait_for_priority(max_wait: float = 90.0) -> None:
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        if not await paid_queue_busy():
            return
        await asyncio.sleep(1)


def schedule_demo(demo_id: uuid.UUID) -> None:
    queued = enqueue_demo(demo_id)
    from app.config import settings

    # Локально Redis может быть, а воркер — нет: считаем в процессе API.
    if not queued or settings.ENV.lower() != "production":
        asyncio.create_task(process_demo(demo_id))


async def process_demo(demo_id: uuid.UUID) -> None:
    from app.api.v1.public import _score_ai

    await wait_for_priority()
    text = load_demo_text(demo_id)
    async with AsyncSessionLocal() as db:
        row = await db.get(DemoCheck, demo_id)
        if not row or row.status == "done":
            drop_demo_text(demo_id)
            return
        if not text:
            row.status = "failed"
            row.error = "expired"
            await db.commit()
            return
        row.status = "processing"
        await db.commit()
        language = row.language or "ru"
    try:
        ai_percent, _version, _spans = await asyncio.to_thread(_score_ai, text, language)
    except Exception:
        logger.exception("demo score failed %s", demo_id)
        async with AsyncSessionLocal() as db:
            row = await db.get(DemoCheck, demo_id)
            if row:
                row.status = "failed"
                row.error = "score_failed"
                await db.commit()
        drop_demo_text(demo_id)
        return
    async with AsyncSessionLocal() as db:
        row = await db.get(DemoCheck, demo_id)
        if row:
            row.ai_percent = ai_percent
            row.status = "done"
            row.error = None
            await db.commit()
    drop_demo_text(demo_id)