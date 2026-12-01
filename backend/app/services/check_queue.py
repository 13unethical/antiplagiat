"""Durable queues via Redis lists.

Keys:
  markly:checks   — UUID проверки
  markly:archive  — UUID archive batch

Prod: Redis обязателен (иначе enqueue → False, API отдаёт 503).
Dev: при недоступном Redis вызывающий может упасть на BackgroundTasks
     с предупреждением в логах (ALLOW_INPROCESS_QUEUE / ENV).
"""
from __future__ import annotations

import logging
import os
import uuid

logger = logging.getLogger(__name__)

QUEUE_KEY = os.environ.get("MARKLY_CHECK_QUEUE", "markly:checks")
ARCHIVE_QUEUE_KEY = os.environ.get("MARKLY_ARCHIVE_QUEUE", "markly:archive")


def _redis_url() -> str:
    url = os.environ.get("REDIS_URL")
    if url:
        return url
    try:
        from app.config import settings

        return settings.REDIS_URL
    except Exception:
        return "redis://127.0.0.1:6379/0"


REDIS_URL = _redis_url()


def _client():
    import redis

    return redis.Redis.from_url(_redis_url(), decode_responses=True, socket_connect_timeout=2)


def redis_available() -> bool:
    try:
        r = _client()
        r.ping()
        return True
    except Exception:
        return False


def enqueue_check(check_id: uuid.UUID) -> bool:
    """Push check id to Redis. Returns False if Redis unavailable."""
    try:
        r = _client()
        r.rpush(QUEUE_KEY, str(check_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue check failed: %s", exc)
        return False


def enqueue_archive(batch_id: uuid.UUID) -> bool:
    try:
        r = _client()
        r.rpush(ARCHIVE_QUEUE_KEY, str(batch_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue archive failed: %s", exc)
        return False


def reclaim_stuck_processing(older_than_sec: int = 120) -> int:
    return 0
